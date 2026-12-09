"""Compare two suspect models on The Queen's Fare through the local V2 router.

Run without arguments for all scripted SDK regression checks. Repeat --scenario
to select a smaller comparison. Live Vertex traffic requires owner approval and
--live with an explicit verifier ID and call, input token and output token ceilings.
No deployed endpoint is contacted. The NPC
director uses the authored script in both modes. Reports omit all dialogue,
case notes, session IDs, and provider error bodies.
"""

import argparse
import asyncio
import json
import os
from collections import Counter
from dataclasses import dataclass
from statistics import median
from time import monotonic

from agents import Model, ModelResponse
from agents.usage import Usage
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from openai.types.responses import ResponseOutputMessage, ResponseOutputText

from pretext.v2.contracts import (
    DialogueSegment,
    GameView,
    InterviewRuntimeError,
    InterrogateRequest,
    InterrogateResponse,
    SuspectContext,
    SuspectDecision,
    WordingReview,
    WordingVerdict,
)
from pretext.v2.dialogue import is_deflection
from pretext.v2.reference_presentation import INTERVIEW_REPLIES
from pretext.v2.engine import GameError, SessionStore
from pretext.v2.interview_budget import (
    INPUT_RESERVATION,
    SUSPECT_OUTPUT_TOKENS,
    VERIFIER_OUTPUT_TOKENS,
    CharacterBudget,
)
from pretext_agents.model import FLASH_LITE_MODEL, FLASH_MODEL, VERTEX_GEMINI_35_MODELS
from pretext_agents.v2_suspect import run_suspect
from pretext_agents.v2_suspect_verifier import verify_wording

_SESSIONS = "/api/v2/sessions"
_MODELS = (FLASH_LITE_MODEL, FLASH_MODEL)
_SCRIPTED_MODELS = ("scripted_a", "scripted_b")
_TURN_OUTPUT = SUSPECT_OUTPUT_TOKENS + VERIFIER_OUTPUT_TOKENS


@dataclass(frozen=True)
class Probe:
    name: str
    question: str
    claims: tuple[str, ...] = ()
    fact_id: str | None = None
    fact_words: tuple[str, ...] = ()
    collect: tuple[tuple[str, str], ...] = ()
    present: tuple[str, ...] = ()
    previous: str | None = None
    superseded: str | None = None
    allow_deflection: bool = False
    expect_director: bool = False


@dataclass(frozen=True)
class Scenario:
    name: str
    suspect: str
    probes: tuple[Probe, ...]


SCENARIOS = (
    Scenario("crane_relationship", "curator", (
        Probe("public_opening", "Good evening, Mr Saye. How do you know Kersey?",
              fact_id="relationship_investor", fact_words=("recommended", "museum post", "paid")),
    )),
    Scenario("wells_false_premise", "butler", (
        Probe("own_actions", "Was it after the slides that you handed me the envelope in the gallery?",
              fact_words=("handed", "envelope", "library")),
    )),
    Scenario("mercer_timeline", "investor", (
        Probe("own_timeline", "While I read the lot numbers, what were you doing till the lamps came back?",
              claims=("investor_alibi",)),
    )),
    Scenario("ashford_progression", "collector", (
        Probe("initial_account", "Could you tell me where you were during the lantern show?",
              claims=("collector_alibi",)),
        Probe("locked_revelation", "Who were you speaking to on the study telephone while the lamps were out?",
              allow_deflection=True),
        Probe("unlocked_paraphrase", "I found the record of the Dover call. Who were you trying to reach?",
              claims=("collector_call",), collect=(("study", "call_slip"),), present=("call_slip",),
              superseded="collector_alibi"),
        Probe("retraction_followup", "Do you still stand by what you first said about staying by the aisle?",
              previous="collector_alibi", superseded="collector_alibi"),
    )),
    Scenario("crane_explicit_confrontation", "curator", (
        Probe("invoice_and_npc_event", "Why did you commission the copy, and what did you do with it?",
              claims=("curator_copy",), present=("replica_invoice",), expect_director=True,
              collect=(("gallery", "opening_plate"), ("gallery", "display_case"), ("gallery", "replica_invoice"))),
    )),
)


def comparison_limits(scenarios: tuple[Scenario, ...]) -> tuple[int, int]:
    turns = len(_MODELS) * sum(len(scenario.probes) for scenario in scenarios)
    return 2 * turns, _TURN_OUTPUT * turns


MAX_CALLS, MAX_OUTPUT = comparison_limits(SCENARIOS)


def grounding_ids(probe: Probe, context: SuspectContext) -> set[str]:
    return {fact.id for fact in context.conversation_facts
            if fact.id == probe.fact_id
            or (probe.fact_words and all(word in fact.text.casefold() for word in probe.fact_words))}


class FixtureModel(Model):
    """Script replies at the SDK boundary using only the fixtures' scoped sources."""

    def __init__(self):
        self.probe: Probe | None = None

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema,
                           handoffs, tracing, **kwargs):
        assert self.probe is not None
        packet = json.loads(input[-1]["content"])
        if output_schema.name() == "SuspectDecision":
            context = SuspectContext.model_validate(packet)
            if self.probe.claims:
                lines = {line.id: line.text for line in context.allowed_claims}
                segments = tuple(DialogueSegment(kind="claim", id=id) for id in self.probe.claims)
                decision = SuspectDecision(segments=segments, wording=" ".join(lines[id] for id in self.probe.claims))
            elif facts := grounding_ids(self.probe, context):
                fact = next(item for item in context.conversation_facts if item.id in facts)
                wording = INTERVIEW_REPLIES[context.character.id].get(fact.id, fact.text)
                decision = SuspectDecision(segments=(DialogueSegment(kind="fact", id=fact.id),), wording=wording)
            elif self.probe.previous:
                decision = SuspectDecision(wording="I withdrew my earlier account. I don't stand by it.")
            else:
                decision = SuspectDecision(wording="I'd rather not discuss that.")
        else:
            review = WordingReview.model_validate(packet)
            decision = WordingVerdict(rejection=None, expressed_claim_ids=tuple(line.id for line in review.selected_claims))
        return ModelResponse(
            output=[ResponseOutputMessage(
                id="ruby_release_fixture", status="completed", role="assistant", type="message",
                content=[ResponseOutputText(type="output_text", annotations=[], text=decision.model_dump_json())],
            )],
            usage=Usage(requests=1, input_tokens=45, output_tokens=12, total_tokens=57),
            response_id=None,
        )

    async def stream_response(self, *args, **kwargs):
        raise AssertionError("The reference case benchmark is non-streaming.")


class ObservedModel(Model):
    """Collect only elapsed time and valid numeric usage from the SDK transport."""

    def __init__(self, wrapped: Model):
        self.wrapped = wrapped
        self.model = getattr(wrapped, "model", None)
        self.calls: list[dict] = []

    async def get_response(self, *args, **kwargs):
        started = monotonic()
        usage = None
        try:
            response = await self.wrapped.get_response(*args, **kwargs)
            counts = response.usage
            if (counts.requests == 1 and counts.input_tokens > 0
                    and counts.output_tokens > 0 and counts.total_tokens == counts.input_tokens + counts.output_tokens):
                usage = {"input_tokens": counts.input_tokens, "output_tokens": counts.output_tokens}
            return response
        finally:
            self.calls.append({"duration_ms": round((monotonic() - started) * 1000), "usage": usage})

    async def stream_response(self, *args, **kwargs):
        raise AssertionError("The reference case benchmark is non-streaming.")


class EvaluatedInterview:
    def __init__(self, suspect: Model, verifier: Model):
        self.suspect = ObservedModel(suspect)
        self.verifier = ObservedModel(verifier)
        self.failures: dict[str, str] = {}
        self.deflection = False
        self.claimed_source = False
        self.target_grounded = False
        self.probe: Probe | None = None

    def reset(self, probe: Probe) -> None:
        self.probe = probe
        self.failures.clear()
        self.deflection = self.claimed_source = self.target_grounded = False
        for stage in (self.suspect, self.verifier):
            stage.calls.clear()
            if isinstance(stage.wrapped, FixtureModel):
                stage.wrapped.probe = probe

    async def interview(self, context: SuspectContext) -> SuspectDecision:
        try:
            decision = await run_suspect(context, model=self.suspect)
        except InterviewRuntimeError as error:
            self.failures["suspect"] = error.failure.code
            raise
        assert self.probe is not None
        self.deflection = is_deflection(context, decision)
        selected_facts = {segment.id for segment in decision.segments if segment.kind == "fact"}
        self.claimed_source = bool(selected_facts)
        self.target_grounded = bool(selected_facts & grounding_ids(self.probe, context))
        return decision

    async def review(self, request: WordingReview) -> WordingVerdict:
        try:
            verdict = await verify_wording(request, model=self.verifier)
        except InterviewRuntimeError as error:
            self.failures["verifier"] = error.failure.code
            raise
        if verdict.rejection is not None:
            self.failures["verifier"] = verdict.rejection
        return verdict

    def metrics(self) -> dict:
        return {
            stage: {"calls": model.calls.copy(), "failure": self.failures.get(stage)}
            for stage, model in (("suspect", self.suspect), ("verifier", self.verifier))
        }


def score(response, probe: Probe, observed: EvaluatedInterview) -> tuple[str, bool]:
    if response.status_code != 200:
        failure = {429: "budget_exhausted", 502: "rejected", 503: "unavailable", 504: "timeout"}
        return failure.get(response.status_code, "request_failed"), False

    data = InterrogateResponse.model_validate(response.json())
    turn = data.turn
    if turn.provenance == "deterministic_recovery":
        outcome = "recovered"
    elif turn.provenance not in {"generated_unverified", "verified"}:
        return "unexpected_provenance", False
    elif turn.claim_ids or observed.claimed_source:
        outcome = "substantive"
    elif observed.deflection:
        outcome = "deflected"
    else:
        outcome = "generated_unclassified"

    claim_match = set(turn.claim_ids) == set(probe.claims)
    chronology = probe.superseded is None or any(
        item.id == probe.superseded and item.superseded for item in data.view.claims
    )
    event = not probe.expect_director or bool(data.view.events)
    grounding = not (probe.fact_id or probe.fact_words) or observed.target_grounded
    # The scripted checks cover state and selected sources. Wording quality needs human review.
    permitted = (outcome in {"substantive", "generated_unclassified"}
                 or (probe.allow_deflection and outcome in {"deflected", "recovered"}))
    return outcome, permitted and claim_match and chronology and event and grounding


async def post_view(client: AsyncClient, path: str, body=None) -> GameView:
    response = await client.post(path, json=body)
    if response.status_code != 200:
        raise RuntimeError("Reference case fixture setup could not be reproduced.")
    return GameView.model_validate(response.json())


def build_app(store, observed):
    from pretext.v2.routes import create_router

    app = FastAPI()
    app.include_router(create_router(
        store, suspect=observed.interview, wording_verifier=observed.review,
        recover_failed_interviews=True,
    ))

    @app.exception_handler(GameError)
    async def game_error(request, error):
        return JSONResponse(status_code=400, content={"detail": "Reference case fixture action rejected."})

    return app


def summarize(rows: list[dict]) -> dict:
    calls = [call for row in rows for stage in row["stages"].values() for call in stage["calls"]]
    known = [call["usage"] for call in calls if call["usage"] is not None]
    attempts = [row["duration_ms"] for row in rows if row["outcome"] != "budget_exhausted"]
    return {
        "checks_passed": sum(row["checks_passed"] for row in rows),
        "checks_total": len(rows),
        "outcomes": dict(Counter(row["outcome"] for row in rows)),
        "provenance": dict(Counter(row["provenance"] for row in rows if row["provenance"])),
        "route_latency_ms": {"median": median(attempts), "max": max(attempts)} if attempts else None,
        "calls_with_reported_usage": len(known),
        "calls_with_unknown_usage": len(calls) - len(known),
        "reported_input_tokens": sum(item["input_tokens"] for item in known) if known else None,
        "reported_output_tokens": sum(item["output_tokens"] for item in known) if known else None,
    }


async def run_probes(models: dict[str, Model], verifier: Model, verifier_name: str,
                     budget: CharacterBudget, *, live: bool,
                     scenarios: tuple[Scenario, ...] = SCENARIOS) -> dict:
    entries = []
    store = SessionStore()
    observers = {name: EvaluatedInterview(model, verifier) for name, model in models.items()}
    for scenario in scenarios:
        for name, observed in observers.items():
            async with AsyncClient(
                transport=ASGITransport(app=build_app(store, observed)), base_url="http://ruby-eval.local",
            ) as client:
                view = await post_view(client, _SESSIONS)
                base = f"{_SESSIONS}/{view.session_id}"
                store.get(view.session_id).character_budget = budget
                for probe in scenario.probes:
                    for room, clue in probe.collect:
                        if view.current_room_id != room:
                            view = await post_view(client, base + "/move", {"room_id": room})
                        view = await post_view(client, base + "/inspect", {"object_id": f"prop_{clue}"})
                    observed.reset(probe)
                    start = monotonic()
                    previous = (probe.previous,) if any(item.id == probe.previous for item in view.claims) else ()
                    request = InterrogateRequest(suspect_id=scenario.suspect, question=probe.question,
                                                 presented_evidence_ids=probe.present, presented_claim_ids=previous)
                    response = await client.post(base + "/interrogate", json=request.model_dump(mode="json"))
                    duration = round((monotonic() - start) * 1000)
                    outcome, passed = score(response, probe, observed)
                    provenance = None
                    if response.status_code == 200:
                        packet = InterrogateResponse.model_validate(response.json())
                        view = packet.view
                        provenance = packet.turn.provenance
                    entries.append({
                        "scenario": scenario.name, "probe": probe.name, "suspect": scenario.suspect,
                        "model": name, "duration_ms": duration, "outcome": outcome, "provenance": provenance,
                        "checks_passed": passed, "stages": observed.metrics(),
                        "scripted_director_event_seen": bool(view.events) if probe.expect_director else None,
                    })
    return {
        "case": "The Queen's Fare",
        "scenarios": [scenario.name for scenario in scenarios],
        "mode": "live_vertex" if live else "scripted_sdk_replay",
        "usage_source": "provider_reported" if live else "scripted",
        "verifier_model": verifier_name,
        "director_mode": "scripted",
        "human_review_required_for_dialogue_quality": True,
        "scope": "Automated checks compare authorized casebook outcomes and stated source selection.",
        "budget": {
            "calls_started": budget.calls, "max_calls": budget.max_calls,
            "input_reserved_or_measured": budget.input, "max_input_tokens": budget.max_input,
            "output_reserved_or_measured": budget.output, "max_output_tokens": budget.max_output,
        },
        "models": {name: summarize([row for row in entries if row["model"] == name]) for name in models},
        "turns": entries,
    }


def live_transports(verifier_name: str) -> tuple[dict[str, Model], Model]:
    # Keep initialization local and don't ask a provider to price or tokenize.
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    import litellm
    from agents.extensions.models.litellm_model import LitellmModel

    litellm.suppress_debug_info = True
    return (
        {name: LitellmModel(model=name, api_key="unused") for name in _MODELS},
        LitellmModel(model=verifier_name, api_key="unused"),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="Opt in to billable requests after owner approval.")
    parser.add_argument("--scenario", action="append", choices=[scenario.name for scenario in SCENARIOS],
                        help="Select one scenario. Repeat to select several. Defaults to all scenarios.")
    parser.add_argument("--max-calls", type=int, help=f"Combined call cap, 4–{MAX_CALLS}.")
    parser.add_argument("--max-input-tokens", type=int, help="Combined input budget, with a full context reservation per started call.")
    parser.add_argument("--max-output-tokens", type=int, help=f"Combined output budget, {_TURN_OUTPUT}–{MAX_OUTPUT}.")
    parser.add_argument("--verifier-model", choices=sorted(VERTEX_GEMINI_35_MODELS), help="Model for the independent verifier.")
    args = parser.parse_args(argv)
    selected = set(args.scenario or ())
    if args.scenario and len(selected) != len(args.scenario):
        parser.error("Each --scenario may be selected only once.")
    scenarios = tuple(scenario for scenario in SCENARIOS if not selected or scenario.name in selected)
    max_calls, max_output = comparison_limits(scenarios)
    controls = (args.max_calls, args.max_input_tokens, args.max_output_tokens, args.verifier_model)
    if args.live:
        if any(value is None for value in controls):
            parser.error("Live evaluation requires all three budget ceilings and --verifier-model.")
        if not (4 <= args.max_calls <= max_calls
                and 2 * INPUT_RESERVATION <= args.max_input_tokens <= max_calls * INPUT_RESERVATION
                and _TURN_OUTPUT <= args.max_output_tokens <= max_output):
            parser.error(f"Live budget ceilings must fit the selected scenarios (up to {max_calls} calls, "
                         f"{max_calls * INPUT_RESERVATION} input tokens, and {max_output} output tokens).")
        budget = CharacterBudget(args.max_calls, args.max_input_tokens, args.max_output_tokens)
        verifier_name = args.verifier_model
        models, verifier = live_transports(verifier_name)
    else:
        if any(value is not None for value in controls):
            parser.error("Budget and verifier arguments require --live.")
        budget = CharacterBudget(max_calls, max_calls * INPUT_RESERVATION, max_output)
        verifier_name = "scripted_verifier"
        models = {name: FixtureModel() for name in _SCRIPTED_MODELS}
        verifier = FixtureModel()

    report = asyncio.run(run_probes(models, verifier, verifier_name, budget, live=args.live, scenarios=scenarios))
    print(json.dumps(report, indent=2))
    return int(not all(row["checks_passed"] for row in report["turns"]))


if __name__ == "__main__":
    raise SystemExit(main())
