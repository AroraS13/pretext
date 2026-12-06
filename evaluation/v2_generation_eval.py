"""Offline V2 gold suite and opt-in, call-and-token-budgeted Vertex benchmark."""

import argparse
import asyncio
import json
from hashlib import sha256
from math import isfinite
from pathlib import Path
from dataclasses import asdict, replace
from random import Random
from statistics import median
from time import monotonic

from alibi.v2.contracts import Gate, Rule
from alibi.v2.validation import validate_case
from alibi_agents.model import FLASH_LITE_MODEL, FLASH_MODEL, MODEL_TIMEOUT_ERRORS
from alibi_agents.v2_generation import (
    EXTENDED_TIMEOUTS, REJECTED_OUTPUT, SYNCHRONOUS_TIMEOUTS, GenerationRun,
    V2Generator, generation_model, save_pregenerated, verify_presentation,
)
from alibi_agents.v2_generation_creative import compile_creative
from alibi_agents.v2_generation_vertex import provider_failure
from alibi_agents.v2_generation_writer import fact_packets
from alibi_agents.v2_narrative_fidelity import FidelityPassage, assess_findings
from alibi_agents.v2_generation_case import compile_mystery
from evaluation.live_budget import BudgetedModel, LiveBudget, require_budgeted_model

TIMEOUT_PROFILES = {"synchronous": SYNCHRONOUS_TIMEOUTS, "extended": EXTENDED_TIMEOUTS}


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


def measure(outcome, started, run, *, names=None, rates=None):
    stages = [asdict(metric) for metric in run.metrics]
    if names:
        for item in stages:
            item["model"] = names[item["stage"]]
            rate = (rates or {}).get(item["model"])
            item["estimated_reported_cost_usd"] = (
                (item["input_tokens"] * rate[0] + item["output_tokens"] * rate[1]) / 1_000_000
                if rate and item["requests"] else None
            )
    return {
        "source": outcome.source,
        "duration_ms": round((monotonic() - started) * 1000),
        "attempts": [asdict(attempt) for attempt in run.attempts],
        "stages": stages,
    }


async def offline_eval(*, timeouts=SYNCHRONOUS_TIMEOUTS):
    from evaluation.generation_fake import ScriptedModel
    from evaluation.v2_generation_creative_fixtures import DRAFTS, CreativeModels, MockDetective, MockVerifier, walkthrough
    from evaluation.v2_generation_fixtures import draft

    checks = {}
    runs = {}
    for label, case, reason in invalid_cases(compile_mystery(draft("wren_clock"), Random(1))):
        try:
            validate_case(case)
        except ValueError as error:
            checks[label] = reason in str(error)
        else:
            checks[label] = False

    async def run(label, **kwargs):
        started = monotonic()
        outcome, report = await V2Generator(CreativeModels(**kwargs), rng=Random(10)).generate(timeouts=timeouts)
        runs[label] = measure(outcome, started, report)
        return outcome, report

    for index, premise in enumerate(DRAFTS, 1):
        label = f"creative_premise_{index}"
        outcome, report = await run(label, drafts=[premise], critics=[MockDetective(premise)])
        checks[label] = (outcome.source == "generated" and outcome.case.crime.theory == walkthrough(premise).verdict().theory
                         and [event.requests for event in outcome.trace] == [1, 1, 1, 3]
                         and all(getattr(report.attempts[0], axis) == "pass"
                                 for axis in ("compilation", "fidelity", "logic", "narrative")))

    first, second = DRAFTS
    outcome, report = await run("unearned_proof_then_timeout", drafts=[first, second],
                                critics=[MockDetective(first, investigate=False), ScriptedModel([TimeoutError()])])
    checks["unearned_proof_then_timeout"] = (
        outcome.source == "fallback" and outcome.case.id == "meridian_at_blackwood"
        and report.attempts[0].logic == "unsupported_proof" and report.metrics[-1].reason == "timeout"
    )
    outcome, report = await run("fidelity_revision", drafts=[first], critics=[MockDetective(first)],
                                verifiers=[MockVerifier("unsupported_detail"), MockVerifier()])
    checks["fidelity_revision"] = (
        outcome.source == "generated" and report.attempts[0].fidelity == "semantic_rejection"
        and report.attempts[0].logic == "not_run" and report.attempts[1].fidelity == "pass"
    )
    return {"mode": "offline_mocked", "timeouts": asdict(timeouts), "checks": checks, "runs": runs}


def live_models(budget, *, writer=None):
    stages = {}
    names = {}
    for role in ("generator", "writer", "verifier", "critic"):
        model, settings = generation_model(role, override=writer if role == "writer" else None)
        require_budgeted_model(model)
        names[role] = model.model
        stages[role] = BudgetedModel(model, budget), settings
    return stages.__getitem__, names


async def live_eval(samples: int, budget: LiveBudget, *, timeouts=SYNCHRONOUS_TIMEOUTS, output=None, rates=None):
    if samples < 1 or budget.max_calls < 1 or budget.max_tokens is None or budget.max_tokens < 1:
        raise ValueError("A positive sample, call and total token budget is required")
    models, names = live_models(budget)
    generator = V2Generator(models)
    runs = []
    for _ in range(samples):
        started = monotonic()
        calls_before = budget.calls_started
        outcome, report = await generator.generate(timeouts=timeouts)
        runs.append(measure(outcome, started, report, names=names, rates=rates)
                    | {"calls_started": budget.calls_started - calls_before})
        if output and outcome.source == "generated":
            save_pregenerated(output, outcome, report, models=names)
        if budget.denied or budget.accounting_failed or any(e.event == "unavailable" for e in outcome.trace):
            break
    return {
        "mode": "live_vertex",
        "timeouts": asdict(timeouts),
        "generated": sum(run["source"] == "generated" for run in runs),
        "median_duration_ms": median([run["duration_ms"] for run in runs]),
        "budget": asdict(budget),
        "runs": runs,
    }


async def compare_writers(budget: LiveBudget, *, timeouts=SYNCHRONOUS_TIMEOUTS, output_dir=None, rates=None):
    """Generate one architecture, then vary only the writer model for two non-revised arms."""
    seed = 36
    models, names = live_models(budget)
    generator = V2Generator(models)
    deadline = monotonic() + timeouts.deadline
    author = generator.start_stage("generator", timeouts, deadline)
    shared = GenerationRun()
    calls_before = budget.calls_started
    report = {"mode": "live_writer_comparison", "timeouts": asdict(timeouts), "runs": []}
    canonical = None
    try:
        draft = await generator.architect(author)
        canonical = compile_creative(draft, Random(seed))
    except Exception as error:
        # Exceptions can carry a private prompt or credential lookup diagnostics.
        reason = "timeout" if isinstance(error, MODEL_TIMEOUT_ERRORS) else provider_failure(error)
        shared.record(author, "unavailable", reason)
    else:
        shared.record(author, "validated")
    architecture_calls = budget.calls_started - calls_before
    if canonical is not None:
        arm_seconds = deadline - monotonic()
        packets = [packet.model_dump() for packet in fact_packets(canonical)]
        report["shared_packet_sha256"] = sha256(json.dumps(packets, ensure_ascii=False).encode()).hexdigest()
        for slot, name in (("A", FLASH_LITE_MODEL), ("B", FLASH_MODEL)):
            if arm_seconds <= 0 or budget.denied or budget.accounting_failed:
                break
            models, arm_names = live_models(budget, writer=name)
            started = monotonic()
            calls_at_arm_start = budget.calls_started
            outcome, run = await V2Generator(models, rng=Random(seed)).generate(
                timeouts=timeouts, deadline_seconds=arm_seconds, fixed_draft=draft, max_attempts=1,
            )
            arm = measure(outcome, started, run, names=arm_names, rates=rates)
            arm["calls_started"] = budget.calls_started - calls_at_arm_start
            arm["arm"] = slot
            arm["writer"] = name
            arm["synchronous_ms_with_shared_architect"] = arm["duration_ms"] + shared.metrics[0].duration_ms
            if output_dir and outcome.source == "generated":
                outcome = outcome.model_copy(update={"trace": (*shared.trace, *outcome.trace)})
                run.metrics[:0] = shared.metrics
                save_pregenerated(output_dir / f"arm-{slot}.json", outcome, run, models=arm_names)
            report["runs"].append(arm)
    report["architecture"] = asdict(shared.metrics[0]) | {
        "model": names["generator"], "calls_started": architecture_calls,
    }
    rate = (rates or {}).get(names["generator"])
    metric = shared.metrics[0]
    report["architecture"]["estimated_reported_cost_usd"] = (
        (metric.input_tokens * rate[0] + metric.output_tokens * rate[1]) / 1_000_000
        if rate and metric.requests else None
    )
    report["budget"] = asdict(budget)
    return report


async def verifier_probe(budget: LiveBudget, *, timeouts=SYNCHRONOUS_TIMEOUTS, rates=None):
    """Send the production verifier schema and two synthetic comparisons in a single request."""
    if budget.max_calls != 1 or budget.max_tokens is None or budget.max_tokens < 1:
        raise ValueError("The verifier probe requires a one-call budget and a positive token limit")
    model, settings = generation_model("verifier")
    require_budgeted_model(model)
    wrapped = BudgetedModel(model, budget)

    def factory(_role):
        return wrapped, settings

    verifier = V2Generator(factory)
    stage = verifier.start_stage("verifier", timeouts, monotonic() + timeouts.deadline)
    run = GenerationRun()
    passages = (
        FidelityPassage(key="evidence:delivery_memo", source="The parcel arrived on Monday and was left unopened.",
                        candidate="The parcel was left unopened when it arrived on Monday."),
        FidelityPassage(key="evidence:supply_receipt", source="The receipt lists three paper folders.",
                        candidate="The receipt lists four paper folders."),
    )
    checks = {}
    try:
        verdict = await verify_presentation(factory, stage, passages, None)
    except REJECTED_OUTPUT:
        run.record(stage, "rejected", "invalid_review")
    except MODEL_TIMEOUT_ERRORS:
        run.record(stage, "unavailable", "timeout")
    except Exception as error:
        run.record(stage, "unavailable", provider_failure(error))
    else:
        assessment = assess_findings(passages, verdict)
        issues = {item.key: item.issue for item in assessment.findings}
        checks = {
            "one_valid_finding_per_passage": assessment.status == "semantic_rejection",
            "equivalent_wording_accepted": issues.get(passages[0].key) == "faithful",
            "changed_quantity_rejected": issues.get(passages[1].key) in {"altered_fact", "contradiction"},
            "draft_issue_absent": verdict.draft_issue is None,
        }
        passed = all(checks.values())
        run.record(stage, "review_passed" if passed else "rejected", None if passed else "probe_mismatch")

    metric = asdict(run.metrics[0])
    rate = (rates or {}).get(model.model)
    if rate and metric["requests"]:
        metric["estimated_reported_cost_usd"] = (
            metric["input_tokens"] * rate[0] + metric["output_tokens"] * rate[1]
        ) / 1_000_000
    return {
        "mode": "live_verifier_probe",
        "model": model.model,
        "stage": metric,
        "passed": bool(checks) and all(checks.values()),
        "checks": checks,
        "budget": asdict(budget),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use billable Vertex requests after owner approval.")
    parser.add_argument("--samples", type=int)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--timeout-profile", choices=tuple(TIMEOUT_PROFILES), default="synchronous",
                        help="Use extended stage and provider limits for evaluation or pre-generation.")
    parser.add_argument("--deadline", type=float, help="Shorten the profile's overall generation deadline.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--compare-writers", action="store_true")
    modes.add_argument("--verifier-only", action="store_true",
                       help="Send one synthetic, case-free request through the factual verifier.")
    parser.add_argument("--save-case", type=Path, help="New private path for one accepted generated case.")
    parser.add_argument("--save-arms", type=Path, help="Existing private directory for accepted comparison arms.")
    parser.add_argument("--rates", type=Path, help="JSON keyed by exact model ID, with [input, output] USD per million.")
    args = parser.parse_args()
    bounds = (args.samples, args.max_calls, args.max_tokens)
    timeouts = TIMEOUT_PROFILES[args.timeout_profile]
    if args.live:
        if any(value is None or value < 1 for value in bounds):
            parser.error("--live requires positive --samples, --max-calls and --max-tokens")
        if args.deadline is not None:
            if not 0 < args.deadline <= timeouts.deadline:
                parser.error(f"--deadline must be positive and at most {timeouts.deadline:g} seconds for this profile")
            timeouts = replace(timeouts, deadline=args.deadline)
        if args.verifier_only and (args.samples != 1 or args.max_calls != 1 or args.save_case or args.save_arms):
            parser.error("--verifier-only requires --samples 1 and --max-calls 1 and does not save cases")
        if (args.compare_writers or args.save_case) and args.samples != 1:
            parser.error("A saved case or writer comparison requires one sample")
        if (args.compare_writers and args.save_case) or (args.save_arms and not args.compare_writers):
            parser.error("Use --save-case for generation or --save-arms for a writer comparison")
        paths = [args.save_case] if args.save_case else []
        if args.save_arms:
            paths.extend(args.save_arms / f"arm-{slot}.json" for slot in ("A", "B"))
        if any(path.exists() or not path.parent.is_dir() for path in paths):
            parser.error("Artifact paths must be new files in an existing directory")
        try:
            rates = json.loads(args.rates.read_text()) if args.rates else {}
            if not isinstance(rates, dict) or any(
                not isinstance(pair, list) or len(pair) != 2
                or any(type(rate) not in (float, int) or not isfinite(rate) or rate <= 0 for rate in pair)
                for pair in rates.values()
            ):
                raise ValueError
        except (OSError, ValueError):
            parser.error("--rates must contain JSON model IDs mapped to two positive USD rates")
        budget = LiveBudget(args.max_calls, args.max_tokens)
        if args.verifier_only:
            report = asyncio.run(verifier_probe(budget, timeouts=timeouts, rates=rates))
            passed = report["passed"]
        elif args.compare_writers:
            report = asyncio.run(compare_writers(budget, timeouts=timeouts, output_dir=args.save_arms, rates=rates))
            passed = len(report["runs"]) == 2 and all(item["source"] == "generated" for item in report["runs"])
        else:
            report = asyncio.run(live_eval(args.samples, budget, timeouts=timeouts, output=args.save_case, rates=rates))
            passed = report["generated"] == args.samples
        passed = passed and not report["budget"]["accounting_failed"] and not report["budget"]["denied"]
    else:
        if args.verifier_only or args.compare_writers or any(value is not None for value in (
            *bounds, args.deadline, args.save_case, args.save_arms, args.rates,
        )):
            parser.error("Live options require --live")
        report = asyncio.run(offline_eval(timeouts=timeouts))
        passed = all(report["checks"].values())
    print(json.dumps(report, indent=2))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
