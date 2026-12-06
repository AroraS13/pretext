"""Offline checks of the V2 authoring, independent review, and public route seam."""

import asyncio
import json
import logging
from itertools import product
from random import Random

import pytest
from agents import ModelSettings
from fastapi import FastAPI
from fastapi.testclient import TestClient

from alibi.v2.contracts import AccusationRequest, InterrogateRequest, UnlockRequest
from alibi.v2.engine import GameSession, SessionStore
from alibi.v2.routes import create_router
from alibi.v2.validation import combination, hypotheses, indexed, reachable, validate_case
from alibi_agents.v2_critic import MAX_BATCHES, CriticInvestigation, Inquiry, simulate_witness
from alibi_agents.v2_critic_review import review_filing
from alibi_agents.v2_generation import V2Generator
from alibi_agents.v2_generation_case import SCENARIO_BRIEFS, compile_mystery
from evaluation.generation_fake import ScriptedModel
from evaluation.v2_generation_eval import invalid_cases, offline_eval
from evaluation.v2_generation_fixtures import GOLD, OfflineModels, draft, investigation_steps
from evaluation.v2_narrative_fixtures import MockNarrativeDetective


@pytest.mark.parametrize("scenario,sitting,lead", tuple(product(GOLD, ("early", "late"), ("artifact", "guests"))))
def test_variants_keep_physical_ambiguity_and_require_confrontations(scenario, sitting, lead):
    case = compile_mystery(draft(scenario, sitting, lead), Random(19))
    reached = reachable(case)
    truth = GOLD[scenario].theory
    assert len(reached.evidence) == 17
    assert len(reached.puzzles) == 2
    assert len({combination(item, indexed(case.evidence)) for item in case.puzzles}) == 2
    assert len({row[0] for row in hypotheses(case, reached.evidence)}) == 3
    assert hypotheses(case, reached.evidence | reached.claims) == {truth}

    for claim in reached.claims.intersection(GOLD[scenario].proof[0][1]):
        partial = reachable(case, blocked=frozenset({claim}))
        assert len({row[0] for row in hypotheses(case, partial.evidence | partial.claims)}) >= 2
    for clue in case.evidence:
        # Public wording was compiled from an observation, rather than from unchecked model text.
        assert indexed(case.ledger)[clue.ledger_ids[0]].fact == clue.text


def test_variations_change_timeline_opening_and_codes():
    early = compile_mystery(draft("greyhaven_seal"), Random(10))
    late = compile_mystery(draft("greyhaven_seal", "late", "guests"), Random(11))
    assert "8:40 p.m." in early.briefing and "9:30 p.m." in late.briefing
    assert "chipped eagle" in early.briefing and "private deliveries" in late.briefing
    assert [e.minute + 50 for e in early.ledger] == [e.minute for e in late.ledger]
    assert [combination(p, indexed(early.evidence)) for p in early.puzzles] != [
        combination(p, indexed(late.evidence)) for p in late.puzzles
    ]
    assert early.id != late.id


def test_offline_eval_runs_gold_cases_and_adversarial_scenarios():
    report = asyncio.run(offline_eval())
    assert report["checks"] and all(report["checks"].values()), report["checks"]
    assert len({v.theory[axis] for v in GOLD.values() for axis in range(3)}) == 9


def test_validator_rejects_entire_candidate_before_an_interview(monkeypatch):
    case = compile_mystery(draft("wren_clock"), Random(1))
    _, invalid, reason = next(invalid_cases(case))

    def bad_compile(*args):
        validate_case(invalid)

    monkeypatch.setattr("alibi_agents.v2_generation.compile_mystery", bad_compile)
    models = OfflineModels(drafts=[draft("wren_clock").model_dump_json(), draft("greyhaven_seal").model_dump_json()])
    outcome = asyncio.run(V2Generator(models)())
    assert models.calls == ["generator", "generator"]
    assert outcome.source == "fallback"
    assert [event.event for event in outcome.trace] == ["rejected", "rejected"]
    assert reason not in outcome.model_dump_json()


def test_public_investigation_enforces_locks_gates_and_supersession():
    case = compile_mystery(draft("wren_clock"), Random(1))
    session = GameSession(case)
    tools = CriticInvestigation(session)
    opening = tools.opening()
    assert case.crime.reconstruction not in opening
    assert indexed(case.ledger)[case.crime.event_id].fact not in opening
    locked = [item for item in case.evidence if item.puzzle_id]
    assert all(item.id not in opening and item.text not in opening for item in locked)
    assert not any(item.text in opening for profile in case.knowledge for item in profile.claims)
    assert set(json.loads(opening)) == {
        "title", "briefing", "alibi", "rooms", "suspects", "methods", "motives", "locks", "evidence",
    }

    step = investigation_steps(GOLD["wren_clock"], json.loads(opening), GOLD["wren_clock"].verdict())
    correct = UnlockRequest.model_validate(step[0][1]["locks"][1])
    wrong = correct.model_copy(update={"code": "000"})
    forge = Inquiry(suspect_id="investor", question="Who signed the invoice?", presented_ids=["restoration_order"])
    jump = Inquiry(suspect_id="collector", question="Who held the lamp pedal?", presented_ids=["pedal_trace"])
    denial = json.loads(tools.batch([wrong], [forge, jump]))
    assert "combination does not fit" in denial["feedback"][0]
    assert denial["evidence"] == denial["claims"] == []
    assert "restoration_order" not in str(denial)

    questions = [Inquiry.model_validate(item) for item in step[0][1]["interviews"]]
    opened = json.loads(tools.batch([correct], [*questions, forge]))
    assert [item["id"] for item in opened["evidence"]] == ["restoration_order"]
    assert {c["id"]: c["superseded"] for c in opened["claims"]} == {"floor_account": True, "copy_account": False}
    assert "sender_account" not in str(opened)
    recorded = json.loads(tools.batch([], [forge, jump]))
    assert {c["id"] for c in recorded["claims"]} == {"sender_account", "lamp_account"}
    assert GameSession(case).view().evidence == GameSession(case).view().claims == ()
    assert session.view().result is None
    for _ in range(MAX_BATCHES):
        tools.batch([], [])
    assert "limit" in tools.batch([], [])


@pytest.mark.parametrize("bad_axis,wrong_value", [
    ("suspect_id", "investor"), ("method_id", "front_rail"), ("motive_id", "sell_clock"),
])
def test_critic_must_match_each_axis(bad_axis, wrong_value):
    case = compile_mystery(draft("wren_clock"), Random(5))
    detective = MockNarrativeDetective("wren_clock")
    verdict = detective.verdict
    detective.verdict = verdict.model_copy(update={"theory": verdict.theory.model_copy(update={bad_axis: wrong_value})})
    models = OfflineModels(drafts=[draft("wren_clock").model_dump_json()] * 2, critics=[detective])
    outcome = asyncio.run(V2Generator(models)())
    # The harness rejects the first review and disallows resubmitting the same template.
    assert outcome.source == "fallback"
    assert models.calls == ["generator", "critic", "generator"]
    assert [e.event for e in outcome.trace] == ["validated", "rejected", "rejected"]


def test_proof_must_be_obtained_current_and_grouped_by_deduction():
    case = compile_mystery(draft("wren_clock"), Random(3))
    session = GameSession(case)
    tools = CriticInvestigation(session)
    verdict = GOLD["wren_clock"].verdict()
    assert review_filing(session, verdict) == "unsupported_proof"
    steps = investigation_steps(GOLD["wren_clock"], json.loads(tools.opening()), verdict)
    for _, actions in steps[:2]:
        tools.batch([UnlockRequest.model_validate(item) for item in actions["locks"]],
                    [Inquiry.model_validate(item) for item in actions["interviews"]])

    assert review_filing(session, verdict) is None
    assert review_filing(session, verdict.model_copy(update={"who": verdict.why, "why": verdict.who})) == "unsupported_proof"
    for extra in ("floor_account", "imagined_record", verdict.who.citations[0]):
        who = verdict.who.model_copy(update={"citations": [*verdict.who.citations, extra]})
        assert review_filing(session, verdict.model_copy(update={"who": who})) == "unsupported_proof"
    assert review_filing(session, verdict.model_copy(update={"issue": "unconvincing"})) == "case_quality"
    assert session.view().result is None


class StallingCritic(ScriptedModel):
    async def get_response(self, *args, **kwargs):
        if not self.requests:
            return await super().get_response(*args, **kwargs)
        await asyncio.Future()


def test_stage_timeout_cancels_and_preserves_completed_usage(caplog):
    caplog.set_level(logging.INFO, logger="alibi_agents.v2_generation")
    critic = StallingCritic([("investigate", {"interviews": [], "locks": []})])
    models = OfflineModels(drafts=[draft("wren_clock").model_dump_json()], critics=[critic])
    outcome = asyncio.run(V2Generator(models, critic_timeout=0.1)())
    assert outcome.source == "fallback" and models.calls == ["generator", "critic"]
    assert outcome.trace[-1].event == "unavailable" and outcome.trace[-1].requests == 1
    assert "reason=timeout" in caplog.text


def test_malformed_draft_and_raw_provider_error_are_redacted(caplog):
    caplog.set_level(logging.INFO, logger="alibi_agents.v2_generation")
    sentinel = "PRIVATE_PAYLOAD_NEVER_RETURNED"
    models = OfflineModels(drafts=[json.dumps({"prose": sentinel}), RuntimeError(sentinel)])
    outcome = asyncio.run(V2Generator(models)())
    assert outcome.source == "fallback" and models.calls == ["generator", "generator"]
    assert [event.event for event in outcome.trace] == ["rejected", "unavailable"]
    assert sentinel not in caplog.text and sentinel not in outcome.model_dump_json()


def test_generated_game_starts_clean_and_can_be_solved_via_http():
    scenario = "winter_prism"
    detective = MockNarrativeDetective(scenario)
    models = OfflineModels(drafts=[draft(scenario).model_dump_json()], critics=[detective])

    async def witness(context):
        return simulate_witness(context)

    app = FastAPI()
    store = SessionStore()
    app.include_router(create_router(store, generator=V2Generator(models), suspect=witness))
    client = TestClient(app)
    opening = client.post("/api/v2/sessions/generated").json()
    assert opening["source"] == "generated" and opening["evidence"] == opening["claims"] == []
    assert opening["result"] is None and len(store.sessions) == 1 and len(detective.requests) == 3
    assert "Scripted positive verdict" not in json.dumps(opening)
    base = "/api/v2/sessions/" + opening["session_id"]

    def action(name, body):
        response = client.post(f"{base}/{name}", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    locks = {}
    for item in opening["objects"]:
        if item["unlocked"]:
            action("move", {"room_id": item["room_id"]})
            action("inspect", {"object_id": item["id"]})
        else:
            locks[item["puzzle_id"]] = item

    steps = investigation_steps(GOLD[scenario], client.get(base).json(), detective.verdict)
    claims = set()
    for _, actions in steps[:2]:
        for request in actions["locks"]:
            prop = locks[request["puzzle_id"]]
            action("move", {"room_id": prop["room_id"]})
            action("unlock", request)
            action("inspect", {"object_id": prop["id"]})
        for inquiry in actions["interviews"]:
            refs = set(inquiry["presented_ids"])
            request = InterrogateRequest(
                suspect_id=inquiry["suspect_id"], question=inquiry["question"],
                presented_evidence_ids=sorted(refs - claims), presented_claim_ids=sorted(refs & claims),
            )
            result = action("interrogate", request.model_dump())
            claims.update(item["id"] for item in result["view"]["claims"])

    refs = set().union(*(set(ids) for _, ids in GOLD[scenario].proof))
    filing = AccusationRequest(**detective.verdict.theory.model_dump(), evidence_ids=sorted(refs - claims),
                              claim_ids=sorted(refs & claims))
    assert action("accuse", filing.model_dump())["result"] is None
    solved = action("accuse", filing.model_copy(update={"confirmed": True}).model_dump())
    assert solved["result"]["score"] == 3 and solved["result"]["correct"]
    assert all(set(trace) == {"role", "event", "requests", "input_tokens", "output_tokens", "duration_ms"}
               for trace in solved["trace"])


def test_revision_prompt_contains_scoped_feedback_only():
    draft_output = draft("wren_clock").model_dump_json()
    judge = MockNarrativeDetective("wren_clock", investigate=False)
    revised = ScriptedModel([draft("greyhaven_seal").model_dump_json()])
    generators = iter((ScriptedModel([draft_output]), revised))
    critics = iter((judge, MockNarrativeDetective("greyhaven_seal")))

    def factory(role):
        return next(generators if role == "generator" else critics), ModelSettings()

    outcome = asyncio.run(V2Generator(factory, rng=Random(10))())
    prompt = json.loads(revised.requests[0][1][0]["content"])
    assert outcome.source == "generated"
    assert "cite" in prompt["revision_feedback"]
    assert {item["id"] for item in prompt["offered_scenarios"]} == set(SCENARIO_BRIEFS) - {"wren_clock"}
    assert "curator" not in json.dumps(prompt)
