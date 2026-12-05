"""Run the offline gold suite or a separately approved, budgeted Vertex evaluation."""

import argparse
import asyncio
import json
from dataclasses import asdict, dataclass
from typing import Sequence

from agents import Model

from alibi_agents.generation_pipeline import GenerationReport, generate_case
from alibi_agents.generation_runtime import generation_model

GEMINI_MODELS = {"vertex_ai/gemini-3.5-flash", "vertex_ai/gemini-3.5-flash-lite"}
# Reserve the published context and maximum output capacity. No approximate tokenizer,
# and no additional provider request to count tokens.
CALL_TOKEN_RESERVATION = 1_048_576 + 65_536


@dataclass
class LiveBudget:
    max_calls: int
    max_tokens: int
    calls_started: int = 0
    tokens_reserved_or_spent: int = 0
    denied: int = 0

    def reserve(self) -> None:
        if (self.calls_started >= self.max_calls
                or self.tokens_reserved_or_spent + CALL_TOKEN_RESERVATION > self.max_tokens):
            self.denied += 1
            raise RuntimeError("Live evaluation budget exhausted")
        self.calls_started += 1
        self.tokens_reserved_or_spent += CALL_TOKEN_RESERVATION

    def settle(self, total: int) -> None:
        # Missing or unusable usage leaves the full reservation charged.
        if 0 < total <= CALL_TOKEN_RESERVATION:
            self.tokens_reserved_or_spent -= CALL_TOKEN_RESERVATION - total


class BudgetedModel(Model):
    def __init__(self, model: Model, budget: LiveBudget):
        self.model = model
        self.budget = budget

    async def get_response(self, *args, **kwargs):
        self.budget.reserve()
        response = await self.model.get_response(*args, **kwargs)
        usage = response.usage
        if usage.requests == 1 and usage.input_tokens > 0 and usage.total_tokens > 0:
            self.budget.settle(max(usage.total_tokens, usage.input_tokens + usage.output_tokens))
        return response

    def stream_response(self, *args, **kwargs):
        raise RuntimeError("Live evaluation only supports non-streaming runs")


def summarize(reports: Sequence[GenerationReport]) -> dict:
    def rate(passed, total):
        return {"count": passed, "total": total, "rate": passed / total if total else None}

    attempts = [attempt for report in reports for attempt in report.attempts]
    reviewed = [attempt for attempt in attempts if attempt.critic_started]
    successes = sum(report.source == "generated" for report in reports)
    runs = [run for report in reports for run in report.usage]
    usage = {}
    for role in ("generator", "critic"):
        role_runs = [run for run in runs if run.role == role]
        fields = ("requests", "input_tokens", "output_tokens", "total_tokens", "duration_ms")
        usage[role] = {"runs": len(role_runs), **{
            name: sum(getattr(run, name) for run in role_runs) for name in fields
        }}
    return {
        "generator_only_initial_formal_validity": rate(
            sum(bool(report.attempts and report.attempts[0].formal_valid) for report in reports),
            len(reports),
        ),
        "formal_validity_across_attempts": rate(sum(a.formal_valid for a in attempts), len(attempts)),
        "independent_critic_accuracy": rate(sum(a.critic_correct is True for a in reviewed), len(reviewed)),
        "critic_evidence_supported_acceptance": rate(sum(a.accepted for a in reviewed), len(reviewed)),
        "reviewed_generation_success": rate(successes, len(reports)),
        "fallback_rate": rate(len(reports) - successes, len(reports)),
        "revision_rate": rate(sum(len(report.attempts) == 2 for report in reports), len(reports)),
        "sdk_reported_usage": usage,
        "runs": [asdict(run) for run in runs],
    }


async def offline_eval() -> dict:
    from evaluation.generation_fake import (
        FIXTURES, ScriptedRuns, draft_script, investigation, verdict,
    )

    reports = []
    checks = {}

    async def check(label, scripts, culprit=None, code=None, attempts=1):
        case, report = await generate_case(scripts)
        reports.append(report)
        passed = len(report.attempts) == attempts
        if culprit is None:
            passed = passed and case.id == "blackwood-starter"
        else:
            passed = passed and case.culprit_id == culprit and case.safe_code == code
            passed = passed and report.attempts[-1].accepted
        checks[label] = passed

    gold = FIXTURES["gold"]
    for fixture in gold:
        culprit, code = fixture["expected_culprit"], fixture["expected_code"]
        await check(f"gold_{culprit}", ScriptedRuns(
            generator=[draft_script(fixture["draft"])],
            critic=[investigation(code, verdict(culprit))],
        ), culprit, code)

    first, second = gold[:2]
    await check("wrong_answer_then_revision", ScriptedRuns(
        generator=[draft_script(first["draft"]), draft_script(second["draft"])],
        critic=[
            investigation(first["expected_code"], verdict("investor", suggested_revision="Change a clue.")),
            investigation(second["expected_code"], verdict(second["expected_culprit"])),
        ],
    ), second["expected_culprit"], second["expected_code"], attempts=2)
    await check("malformed_then_ambiguous", ScriptedRuns(
        generator=[draft_script(FIXTURES["invalid"][kind]) for kind in ("malformed", "ambiguous")],
    ), attempts=2)
    await check("missing_and_undiscovered_citations", ScriptedRuns(
        generator=[draft_script(first["draft"]), draft_script(second["draft"])],
        critic=[
            investigation(first["expected_code"], verdict(first["expected_culprit"], ["crime_scene"])),
            [verdict(second["expected_culprit"])],
        ],
    ), attempts=2)
    return {"mode": "offline_mocked", "checks": checks, **summarize(reports)}


async def live_eval(samples: int, budget: LiveBudget) -> dict:
    # Resolve and check both models before issuing any request.
    models = {}
    for role in ("generator", "critic"):
        model, settings = generation_model(role)
        if getattr(model, "model", None) not in GEMINI_MODELS:
            raise ValueError("Live evaluation requires the approved Gemini 3.5 Vertex model IDs")
        models[role] = BudgetedModel(model, budget), settings

    reports = []
    for _ in range(samples):
        _, report = await generate_case(models.__getitem__)
        reports.append(report)
        if budget.denied or any(event.event in {"run_failed", "timed_out"} for event in report.trace):
            break
    return {"mode": "live_vertex", "budget": asdict(budget), **summarize(reports)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Opt in to billable Vertex requests")
    parser.add_argument("--samples", type=int)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--max-tokens", type=int)
    args = parser.parse_args()

    if args.live:
        if args.samples not in range(1, 4) or args.max_calls not in range(1, 41):
            parser.error("--live requires --samples (1–3) and --max-calls (1–40)")
        if args.max_tokens is None or not CALL_TOKEN_RESERVATION <= args.max_tokens <= 2_000_000:
            parser.error(f"--live requires --max-tokens ({CALL_TOKEN_RESERVATION}–2000000)")
        try:
            result = asyncio.run(live_eval(args.samples, LiveBudget(args.max_calls, args.max_tokens)))
        except ValueError:
            parser.error("Live evaluation requires the course Gemini 3.5 Vertex model IDs")
        print(json.dumps(result, indent=2))
        return int(result["reviewed_generation_success"]["count"] != args.samples)

    if any(value is not None for value in (args.samples, args.max_calls, args.max_tokens)):
        parser.error("Budget arguments are only used with --live")
    result = asyncio.run(offline_eval())
    print(json.dumps(result, indent=2))
    return int(not all(result["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
