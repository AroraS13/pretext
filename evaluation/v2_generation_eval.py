"""Offline V2 gold suite and opt-in, call-and-token-budgeted Vertex benchmark."""

import argparse
import asyncio
import json
from dataclasses import asdict
from random import Random
from statistics import median
from time import monotonic

from alibi.v2.contracts import Gate, Rule
from alibi.v2.validation import validate_case
from alibi_agents.v2_generation import V2Generator, generation_model
from alibi_agents.v2_generation_case import compile_mystery
from evaluation.live_budget import BudgetedModel, LiveBudget, require_budgeted_model


def invalid_cases(case):
    """Keep each malformed story isolated so the validator must catch the intended fault."""
    yield "trivial_physical_solution", case.model_copy(update={"rules": (
        *case.rules, Rule(requires=("empty_dais",), suspects=("curator",)),
    )}), "Physical evidence alone"
    yield "contradictory_evidence", case.model_copy(update={"rules": (
        *case.rules, Rule(requires=("press_plate",), methods=("pre_show",)),
    )}), "contradicts the ledger"
    yield "ambiguous_full_solution", case.model_copy(update={
        "rules": tuple(rule for rule in case.rules if "sender_account" not in rule.requires),
    }), "does not resolve"
    profile = case.knowledge[1]
    admission = profile.claims[1].model_copy(update={"gates": (Gate(recorded=("copy_account",)),)})
    impossible = profile.model_copy(update={"claims": (profile.claims[0], admission, profile.claims[2])})
    yield "unreachable_claim", case.model_copy(update={
        "knowledge": (case.knowledge[0], impossible, *case.knowledge[2:]),
    }), "Unreachable"


def measure(outcome, started):
    return {
        "source": outcome.source,
        "duration_ms": round((monotonic() - started) * 1000),
        "stages": [event.model_dump() for event in outcome.trace],
    }


async def offline_eval():
    from evaluation.generation_fake import ScriptedModel
    from evaluation.v2_generation_fixtures import GOLD, OfflineModels, draft
    from evaluation.v2_narrative_fixtures import MockNarrativeDetective

    checks = {}
    runs = {}
    for label, case, reason in invalid_cases(compile_mystery(draft("wren_clock"), Random(1))):
        try:
            validate_case(case)
        except ValueError as error:
            checks[label] = reason in str(error)
        else:
            checks[label] = False

    async def run(label, drafts, critics):
        started = monotonic()
        models = OfflineModels(drafts=(item.model_dump_json() for item in drafts), critics=critics)
        outcome = await V2Generator(models, rng=Random(10))()
        runs[label] = measure(outcome, started)
        return outcome

    for scenario, expected in GOLD.items():
        outcome = await run(scenario, [draft(scenario)], [MockNarrativeDetective(scenario)])
        theory = outcome.case.crime.theory
        checks[scenario] = (outcome.source == "generated"
                            and (theory.suspect_id, theory.method_id, theory.motive_id) == expected.theory
                            and [event.requests for event in outcome.trace] == [1, 3])

    verdict = GOLD["wren_clock"].verdict()
    wrong = verdict.model_copy(update={"theory": verdict.theory.model_copy(update={"suspect_id": "collector"})})
    outcome = await run("wrong_verdict_then_revision", [draft("wren_clock"), draft("greyhaven_seal")],
                        [MockNarrativeDetective("wren_clock", wrong), MockNarrativeDetective("greyhaven_seal")])
    checks["wrong_verdict_then_revision"] = (
        outcome.source == "generated" and [event.event for event in outcome.trace]
        == ["validated", "rejected", "validated", "review_passed"]
    )
    outcome = await run("guessed_proof_then_timeout", [draft("wren_clock"), draft("winter_prism")],
                        [MockNarrativeDetective("wren_clock", investigate=False), ScriptedModel([TimeoutError()])])
    checks["guessed_proof_then_timeout"] = (
        outcome.source == "fallback" and outcome.case.id == "meridian_at_blackwood"
        and [event.event for event in outcome.trace] == ["validated", "rejected", "validated", "unavailable"]
    )
    return {"mode": "offline_mocked", "checks": checks, "runs": runs}


async def live_eval(samples: int, budget: LiveBudget):
    if samples < 1 or budget.max_calls < 1 or budget.max_tokens is None or budget.max_tokens < 1:
        raise ValueError("A positive sample, call and total token budget is required")
    models = {}
    for role in ("generator", "critic"):
        model, settings = generation_model(role)
        require_budgeted_model(model)
        models[role] = BudgetedModel(model, budget), settings

    generator = V2Generator(models.__getitem__)
    runs = []
    for _ in range(samples):
        started = monotonic()
        outcome = await generator()
        runs.append(measure(outcome, started))
        if budget.denied or budget.accounting_failed or any(e.event == "unavailable" for e in outcome.trace):
            break
    return {
        "mode": "live_vertex",
        "generated": sum(run["source"] == "generated" for run in runs),
        "median_duration_ms": median([run["duration_ms"] for run in runs]),
        "budget": asdict(budget),
        "runs": runs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use billable Vertex requests after owner approval.")
    parser.add_argument("--samples", type=int)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--max-tokens", type=int)
    args = parser.parse_args()
    bounds = (args.samples, args.max_calls, args.max_tokens)
    if args.live:
        if any(value is None or value < 1 for value in bounds):
            parser.error("--live requires positive --samples, --max-calls and --max-tokens")
        report = asyncio.run(live_eval(args.samples, LiveBudget(args.max_calls, args.max_tokens)))
        passed = not report["budget"]["accounting_failed"]
    else:
        if any(value is not None for value in bounds):
            parser.error("Live budget flags require --live")
        report = asyncio.run(offline_eval())
        passed = all(report["checks"].values())
    print(json.dumps(report, indent=2))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
