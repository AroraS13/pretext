"""Run the offline gold suite or a separately approved, budgeted Vertex evaluation."""

import argparse
import asyncio
import json
from dataclasses import asdict
from typing import Sequence

from openai import APIConnectionError, APIStatusError

from alibi_agents.generation_pipeline import GenerationReport, generate_case
from alibi_agents.generation_runtime import MAX_OUTPUT_TOKENS, generation_model
from alibi_agents.model import MODEL_TIMEOUT_ERRORS
from evaluation.live_budget import INPUT_TOKEN_RESERVATION, BudgetedModel, LiveBudget, require_budgeted_model

CALL_TOKEN_RESERVATION = INPUT_TOKEN_RESERVATION + MAX_OUTPUT_TOKENS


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


def classify_failure(role: str, error: Exception, budget: LiveBudget) -> dict:
    """Allowlisted labels and numeric status only, even for SDK/provider errors."""
    from google.auth.exceptions import DefaultCredentialsError, RefreshError
    from litellm.exceptions import BadRequestError, UnsupportedParamsError

    status = getattr(error, "status_code", None) if isinstance(error, APIStatusError) else None
    if type(status) is not int or not 100 <= status <= 599:
        status = None

    if budget.denied or budget.accounting_failed:
        category = "budget_accounting_failed" if budget.accounting_failed else "budget_exhausted"
    elif isinstance(error, MODEL_TIMEOUT_ERRORS):
        category = "timeout"
    elif isinstance(error, UnsupportedParamsError):
        category = "unsupported_parameter"
    elif isinstance(error, BadRequestError) and error.llm_provider == "":
        category = "provider_routing_failed"
    elif isinstance(error, (DefaultCredentialsError, RefreshError)):
        category = "adc_failed"
    elif isinstance(error, APIConnectionError):
        category = "connection_failed"
    elif status is not None:
        category = {
            400: "request_rejected", 401: "authentication_failed", 403: "permission_denied",
            404: "model_or_endpoint_not_found", 408: "timeout", 429: "rate_limited",
        }.get(status, "provider_server_error" if status >= 500 else "provider_status_error")
    else:
        category = "runtime_error"

    failure = {"role": role, "category": category}
    if status is not None:
        failure["status_code"] = status
    return failure


async def live_eval(samples: int, budget: LiveBudget, *, diagnostics: bool = False) -> dict:
    if budget.max_tokens is None:
        raise ValueError("Live generation evaluation requires a total token cap")
    # Resolve and check both models before issuing any request.
    models = {}
    for role in ("generator", "critic"):
        model, settings = generation_model(role)
        require_budgeted_model(model)
        models[role] = BudgetedModel(model, budget), settings

    failures = []

    def record_failure(role: str, error: Exception) -> None:
        failures.append(classify_failure(role, error, budget))

    reports = []
    for _ in range(samples):
        _, report = await generate_case(models.__getitem__, on_failure=record_failure if diagnostics else None)
        reports.append(report)
        if budget.denied or any(event.event in {"run_failed", "timed_out"} for event in report.trace):
            break
    result = {
        "mode": "live_vertex",
        "budget": {**asdict(budget), "tokens_reserved_or_spent": budget.tokens_reserved_or_spent},
        **summarize(reports),
    }
    if diagnostics:
        result["diagnostics"] = failures
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Opt in to billable Vertex requests")
    parser.add_argument("--diagnostics", action="store_true", help="Include sanitized failures in the local live report")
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
            result = asyncio.run(live_eval(
                args.samples, LiveBudget(args.max_calls, args.max_tokens), diagnostics=args.diagnostics,
            ))
        except ValueError as error:
            parser.error(str(error))
        print(json.dumps(result, indent=2))
        return int(result["reviewed_generation_success"]["count"] != args.samples)

    if args.diagnostics or any(value is not None for value in (args.samples, args.max_calls, args.max_tokens)):
        parser.error("Budget arguments and --diagnostics are only used with --live")
    result = asyncio.run(offline_eval())
    print(json.dumps(result, indent=2))
    return int(not all(result["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
