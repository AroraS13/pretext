"""Offline checks of the V2 authoring, independent review, and public route seam."""

import asyncio
import json
import logging
from itertools import product
from random import Random

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Request
from openai import APIConnectionError

from pretext.v2.contracts import AccusationRequest, InterrogateRequest, ProofGroup, UnlockRequest
from pretext.v2.engine import GameSession, SessionStore
from pretext.v2.routes import GENERATOR_TIMEOUT, create_router
from pretext.v2.validation import combination, hypotheses, indexed, reachable, validate_case
from pretext_agents.v2_critic import MAX_BATCHES, CriticInvestigation, Inquiry, simulate_witness
from pretext_agents.v2_critic_review import review_filing
from pretext_agents.v2_generation import (
    EXTENDED_TIMEOUTS, MAX_OUTPUT, SYNCHRONOUS_TIMEOUTS, V2Generator, load_pregenerated, save_pregenerated,
)
from pretext_agents.v2_generation_case import compile_mystery
from pretext_agents.v2_generation_creative import ESSENTIAL, compile_creative
from pretext_agents.v2_generation_draft import MysteryDraft
from pretext_agents.v2_generation_writer import PresentationOverlay, apply_overlay, fact_packets
from evaluation.generation_fake import ScriptedModel
from evaluation.v2_generation_eval import invalid_cases, offline_eval
from evaluation.v2_generation_creative_fixtures import (
    DRAFTS, CreativeModels, MockDetective, MockVerifier, MockWriter, mock_writer_edits, walkthrough,
)
from evaluation.v2_generation_fixtures import GOLD, draft, investigation_steps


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

    monkeypatch.setattr("pretext_agents.v2_generation.compile_creative", bad_compile)
    models = CreativeModels(drafts=DRAFTS)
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
    ("suspect_id", "investor"), ("method_id", "glass_lid"), ("motive_id", "insurance"),
])
def test_critic_compares_each_axis_once_and_a_mismatch_is_advisory(bad_axis, wrong_value):
    first, _ = DRAFTS
    verdict = walkthrough(first).verdict()
    wrong = verdict.theory.model_copy(update={bad_axis: wrong_value})
    models = CreativeModels(drafts=[first], critics=[MockDetective(first, theory=wrong)])
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "generated" and outcome.case.title == first.title
    assert len(run.attempts) == 1 and run.attempts[0].logic == "wrong_theory"
    assert outcome.trace[-1].event == "rejected" and models.calls.count("critic") == 1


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
    caplog.set_level(logging.INFO, logger="pretext_agents.v2_generation")
    critic = StallingCritic([("investigate", {"interviews": [], "locks": []})])
    models = CreativeModels(drafts=[DRAFTS[0]], critics=[critic])
    outcome = asyncio.run(V2Generator(models, critic_timeout=0.1)())
    assert outcome.source == "generated" and models.calls == ["generator", "writer", "verifier", "critic"]
    assert outcome.trace[-1].event == "timeout" and outcome.trace[-1].requests == 1
    assert "reason=timeout" in caplog.text and "timeout_boundary=stage_deadline" in caplog.text



def test_extended_pipeline_deadline_interrupts_critic_and_preserves_completed_usage():
    critic = StallingCritic([("investigate", {"interviews": [], "locks": []})])
    models = CreativeModels(drafts=[DRAFTS[0]], critics=[critic])
    outcome, run = asyncio.run(V2Generator(models).generate(timeouts=EXTENDED_TIMEOUTS, deadline_seconds=0.3))
    assert outcome.source == "generated" and models.calls == ["generator", "writer", "verifier", "critic"]
    assert run.attempts[0].fidelity == "pass" and run.attempts[0].logic == "timeout"
    timeout = run.metrics[-1]
    assert timeout.reason == "timeout" and timeout.timeout_boundary == "pipeline_deadline"
    assert 0 < timeout.provider_timeout_seconds <= timeout.sdk_timeout_seconds <= timeout.timeout_seconds <= 0.3
    assert timeout.requests == 1


def test_extended_stage_and_fidelity_waits_use_profile_limits(monkeypatch):
    # Examine the waits that actually enforce the timeout, including any fidelity helper wait.
    waits = []
    original_wait_for = asyncio.wait_for

    async def watch_wait(awaitable, timeout):
        code = getattr(awaitable, "cr_code", None)
        if code and code.co_name in {"run_sdk", "verify"}:
            waits.append((code.co_name, timeout))
        return await original_wait_for(awaitable, timeout)

    monkeypatch.setattr(asyncio, "wait_for", watch_wait)
    premise = DRAFTS[0]
    models = CreativeModels(drafts=[premise], critics=[MockDetective(premise)])
    outcome, run = asyncio.run(V2Generator(models).generate(timeouts=EXTENDED_TIMEOUTS))
    assert outcome.source == "generated"
    wrapper_limits = [seconds for name, seconds in waits if name == "run_sdk"]
    assert wrapper_limits == pytest.approx([40, 50, 35, 80, 80], abs=0.5)
    assert all(seconds is None for name, seconds in waits if name == "verify")
    assert run.attempts[0].fidelity == run.attempts[0].logic == "pass"


def test_http_generation_still_uses_the_synchronous_profile(monkeypatch):
    assert GENERATOR_TIMEOUT == 142
    premise = DRAFTS[0]
    generator = V2Generator(CreativeModels(drafts=[premise], critics=[MockDetective(premise)]))
    observed = []
    start_stage = generator.start_stage

    def track(role, timeouts, deadline):
        observed.append(timeouts)
        return start_stage(role, timeouts, deadline)

    monkeypatch.delenv("PRETEXT_V2_PREGENERATED_PATH", raising=False)
    monkeypatch.setattr(generator, "start_stage", track)
    app = FastAPI()
    app.include_router(create_router(SessionStore(), generator=generator))
    response = TestClient(app).post("/api/v2/sessions/generated")
    assert response.status_code == 200 and response.json()["source"] == "generated" and not response.json()["replayed"]
    assert observed == [SYNCHRONOUS_TIMEOUTS] * 4
    assert observed[0].deadline == 135

def test_malformed_draft_and_raw_provider_error_are_redacted(caplog):
    caplog.set_level(logging.INFO, logger="pretext_agents.v2_generation")
    sentinel = "PRIVATE_PAYLOAD_NEVER_RETURNED"
    models = CreativeModels(drafts=[json.dumps({"prose": sentinel}), RuntimeError(sentinel)])
    outcome = asyncio.run(V2Generator(models)())
    assert outcome.source == "fallback" and models.calls == ["generator", "generator"]
    assert [event.event for event in outcome.trace] == ["rejected", "unavailable"]
    assert sentinel not in caplog.text and sentinel not in outcome.model_dump_json()


def test_truncated_architect_gets_one_compact_revision_with_no_partial_draft():
    premise = DRAFTS[0]

    class TruncatedDraft(ScriptedModel):
        async def get_response(self, *args, **kwargs):
            response = await super().get_response(*args, **kwargs)
            response.usage.output_tokens = MAX_OUTPUT["generator"]
            response.usage.total_tokens = response.usage.input_tokens + response.usage.output_tokens
            return response

    first = TruncatedDraft(['{"title":"PRIVATE_TRUNCATED_DRAFT'])
    second = ScriptedModel([premise.model_dump_json()])
    models = CreativeModels(critics=[MockDetective(premise)])
    models.queue["generator"] = iter((first, second))

    def factory(role):
        model, settings = models(role)
        settings.max_tokens = MAX_OUTPUT[role]
        return model, settings

    outcome, run = asyncio.run(V2Generator(factory).generate())
    assert outcome.source == "generated" and len(run.attempts) == 2
    assert run.metrics[0].reason == "output_limit"
    packet = json.loads(second.requests[0][1][0]["content"])
    assert packet["previous_draft"] is None
    assert packet["revision_feedback"]["corrections"][0]["category"] == "output_limit"
    assert "PRIVATE_TRUNCATED_DRAFT" not in json.dumps(packet)


def test_second_writer_failure_keeps_compiler_prose_only_after_audit():
    premise = DRAFTS[0]
    writers = [ScriptedModel(['{"edits":[{"key":"room:private","text":"Unusable"}]}']) for _ in range(2)]
    verifier = MockVerifier()
    models = CreativeModels(drafts=[premise], writers=writers, verifiers=[verifier],
                            critics=[MockDetective(premise)])
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "generated" and run.attempts[1].fidelity == "pass"
    assert models.calls == ["generator", "writer", "writer", "verifier", "critic"]
    passage, = json.loads(verifier.requests[0][1][0]["content"])["passages"]
    assert passage["source"] == passage["candidate"] == outcome.case.briefing
    assert [metric.reason for metric in run.metrics if metric.stage == "writer"] == ["overlay_unknown_key"] * 2


@pytest.mark.parametrize("failure", ["invalid", "transient"])
def test_factual_audit_rechecks_same_candidate_after_transport_or_output_failure(failure):
    premise = DRAFTS[0]
    bad_reply = "malformed" if failure == "invalid" else APIConnectionError(
        request=Request("POST", "https://provider.invalid"),
    )
    unverified, verifier = ScriptedModel([bad_reply]), MockVerifier()
    models = CreativeModels(drafts=[premise], verifiers=[unverified, verifier], critics=[MockDetective(premise)])
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "generated" and run.attempts[1].fidelity == "pass"
    assert run.attempts[0].fidelity == ("invalid_review" if failure == "invalid" else "unavailable")
    assert models.calls == ["generator", "writer", "verifier", "verifier", "critic"]
    assert unverified.requests[0][1] == verifier.requests[0][1]


def test_writer_retry_cannot_consume_the_factual_audit_window():
    premise = DRAFTS[0]

    class SlowWriter(ScriptedModel):
        async def get_response(self, *args, **kwargs):
            await asyncio.sleep(10)

    verifier = MockVerifier()
    models = CreativeModels(drafts=[premise], writers=[SlowWriter([])], verifiers=[verifier],
                            critics=[MockDetective(premise)])
    outcome, run = asyncio.run(V2Generator(models).generate(deadline_seconds=1.2))
    assert outcome.source == "generated" and run.attempts[1].fidelity == "pass"
    assert models.calls == ["generator", "writer", "verifier", "critic"]
    assert run.metrics[1].reason == "timeout" and run.metrics[1].timeout_boundary == "pipeline_deadline"
    assert len(verifier.requests) == 1


def test_generated_game_starts_clean_and_can_be_solved_via_http():
    premise = DRAFTS[1]
    detective = MockDetective(premise)
    gold = walkthrough(premise)
    verdict = gold.verdict()
    models = CreativeModels(drafts=[premise], critics=[detective])

    async def witness(context):
        return simulate_witness(context)

    app = FastAPI()
    store = SessionStore()
    app.include_router(create_router(store, generator=V2Generator(models), suspect=witness))
    client = TestClient(app)
    opening = client.post("/api/v2/sessions/generated").json()
    assert opening["source"] == "generated" and opening["evidence"] == opening["claims"] == []
    assert opening["result"] is None and len(store.sessions) == 1 and len(detective.requests) == 4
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

    steps = investigation_steps(gold, client.get(base).json(), verdict)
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

    refs = set().union(*(set(ids) for _, ids in gold.proof))
    filing = AccusationRequest(**verdict.theory.model_dump(), evidence_ids=sorted(refs - claims),
                              claim_ids=sorted(refs & claims))
    assert action("accuse", filing.model_dump())["result"] is None
    solved = action("accuse", filing.model_copy(update={"confirmed": True}).model_dump())
    assert solved["result"]["score"] == 3 and solved["result"]["correct"]
    assert all(set(trace) == {"role", "event", "requests", "input_tokens", "output_tokens", "duration_ms"}
               for trace in solved["trace"])


@pytest.mark.parametrize("premise", DRAFTS)
def test_creative_mechanism_has_four_essential_revelations(premise):
    case = compile_creative(premise, Random(4))
    reached = reachable(case)
    assert len(case.characters) == 4 and len(case.rooms) == 5
    assert len(reached.evidence) == 14 and len(reached.puzzles) == 2
    assert len({row[0] for row in hypotheses(case, reached.evidence)}) == 2
    assert len(hypotheses(case, reached.evidence | reached.claims)) == 1
    for claim in ESSENTIAL:
        partial = reachable(case, blocked=frozenset({claim}))
        assert len(hypotheses(case, partial.evidence | partial.claims)) > 1


def test_same_mechanism_supports_different_premises_and_all_four_cast_positions():
    first, second = (compile_creative(premise, Random(4)) for premise in DRAFTS)
    assert first.crime.theory.method_id == second.crime.theory.method_id
    assert first.crime.theory.suspect_id != second.crime.theory.suspect_id
    assert first.motives != second.motives
    assert first.briefing != second.briefing
    assert indexed(first.evidence)["archive_letter"].text != indexed(second.evidence)["archive_letter"].text
    for role in ("butler", "investor"):
        extra = DRAFTS[0].model_copy(update={"culprit": role})
        models = CreativeModels(drafts=[extra], critics=[MockDetective(extra)])
        assert asyncio.run(V2Generator(models)()).source == "generated"


def test_draft_rejects_mechanical_fields_duplicate_guests_and_secret_names():
    raw = DRAFTS[0].model_dump()
    for modified in (
        raw | {"puzzle_code": "531"}, raw | {"guests": raw["guests"][:1] * 4},
        raw | {"public_significance": "Edwin Saye took the exhibit at 8"},
        raw | {"player_stakes": "The clerk will arrive at 8:30 p.m."},
        raw | {"title": "The Queen’s Fare", "object_name": "queen’s fare"},
    ):
        with pytest.raises(ValueError):
            MysteryDraft.model_validate(modified)


@pytest.mark.parametrize("invalid_key", ["evidence:archive_letter", "evidence:recorder_index", "statement:objection_account",
                                         "puzzle:playback_drawer", "briefing"])
def test_writer_rejects_unknown_locked_and_duplicate_slots(invalid_key):
    case = compile_creative(DRAFTS[0], Random(7))
    packets = fact_packets(case)
    edits = mock_writer_edits([packet.model_dump() for packet in packets])
    overlay = PresentationOverlay(edits=[*edits, {"key": invalid_key, "text": "An unauthorized edit."}])
    with pytest.raises(ValueError, match="authorized presentation ID"):
        apply_overlay(case, overlay)


@pytest.mark.parametrize(("change", "reason"), [
    (lambda edits: edits.append(edits[0]), "overlay_duplicate_key"),
    (lambda edits: edits.append({"key": "evidence:private_sentinel", "text": "Private edit"}), "overlay_unknown_key"),
])
def test_writer_overlay_diagnostic_is_specific_and_redacted(change, reason, caplog):
    premise = DRAFTS[0]
    models = CreativeModels(drafts=[premise], writers=[MockWriter(change), MockWriter()],
                            critics=[MockDetective(premise)])
    caplog.set_level(logging.INFO, logger="pretext_agents.v2_generation")
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "generated"
    assert run.attempts[0].fidelity == "invalid_overlay"
    assert run.metrics[1].reason == reason
    assert f"reason={reason}" in caplog.text
    assert "private_sentinel" not in caplog.text and "Private quotation" not in caplog.text


def test_writer_preserves_exact_quote_and_ignores_cross_slot_details():
    case = compile_creative(DRAFTS[0], Random(7))
    packets = fact_packets(case)
    edits = mock_writer_edits([packet.model_dump() for packet in packets])
    photo = indexed(case.evidence)["mount_photo"]
    assert photo.id not in {packet.key.removeprefix("evidence:") for packet in packets}
    overlay = PresentationOverlay(edits=[
        *edits, {"key": "evidence:mount_photo", "text": photo.text.replace("First", "Second")},
    ])
    applied = apply_overlay(case, overlay)
    assert applied.report.accepted == 3 and applied.report.discarded == 1
    assert applied.report.reasons == {"quotes_changed": 1}
    assert indexed(applied.case.evidence)["mount_photo"] == photo
    serialized = json.dumps([packet.model_dump() for packet in packets], ensure_ascii=False)
    assert case.crime.reconstruction not in serialized
    assert "archive_letter" not in serialized and "objection_account" not in serialized
    assert "playback_drawer" not in serialized and "display_trace" not in serialized
    assert DRAFTS[0].exposure not in serialized



def test_optional_invalid_edits_are_isolated_and_compiler_briefing_can_be_kept():
    case = compile_creative(DRAFTS[0], Random(7))
    briefing = mock_writer_edits([packet.model_dump() for packet in fact_packets(case)])[0]
    code = combination(case.puzzles[0], indexed(case.evidence))
    overlay = PresentationOverlay(edits=[
        briefing, {"key": "room:gallery", "text": {"invalid": True}},
        {"key": "room:study", "text": "   "},
        {"key": "room:music", "text": "x" * 2001},
        {"key": "evidence:empty_display", "text": f"The drawer code is {code}."},
        {"key": "room:security", "text": 'A voice says "invented quote".'},
    ])
    applied = apply_overlay(case, overlay)
    assert applied.overlay.edits == [overlay.edits[0]]
    assert applied.case == case.model_copy(update={"briefing": briefing["text"]})
    assert applied.report.accepted == 1 and applied.report.discarded == 5
    assert applied.report.reasons == {"invalid_text": 3, "lock_code": 1, "quotes_changed": 1}
    unchanged = apply_overlay(case, PresentationOverlay(edits=[{"key": "briefing", "text": case.briefing.upper() + "!"}]))
    assert unchanged.case == case and unchanged.report.reasons == {"unchanged": 1}


def test_generation_audits_a_case_even_when_the_writer_keeps_all_compiler_prose():
    premise = DRAFTS[0]
    verifier = MockVerifier()
    models = CreativeModels(drafts=[premise], writers=[ScriptedModel(['{"edits":[]}'])],
                            verifiers=[verifier], critics=[MockDetective(premise)])
    outcome, run = asyncio.run(V2Generator(models, rng=Random(10)).generate())
    assert outcome.source == "generated" and run.attempts[0].fidelity == "pass"
    prompt = json.loads(verifier.requests[0][1][0]["content"])
    passage, = prompt["passages"]
    assert passage["key"] == "briefing" and passage["source"] == passage["candidate"]
    assert prompt["architect_fragments"]["object_name"] == premise.object_name

@pytest.mark.parametrize("second_issue", [None, "premature_disclosure"])
def test_mixed_editorial_findings_recheck_the_retained_set_before_the_critic(second_issue):
    premise = DRAFTS[0]
    first = MockVerifier(issues={"briefing": "unsupported_detail", "statement:parcel_account": "uncertain"})
    second = MockVerifier(second_issue)
    models = CreativeModels(drafts=[premise], verifiers=[first, second], critics=[MockDetective(premise)])
    canonical = compile_creative(premise, Random(10))
    outcome, run = asyncio.run(V2Generator(models, rng=Random(10)).generate())
    assert outcome.source == "generated" and len(run.attempts) == 2
    assert models.calls == ["generator", "writer", "verifier", "verifier", "critic"]
    assert run.attempts[0].fidelity == "semantic_rejection" and run.attempts[0].logic == "not_run"
    assert run.attempts[1].fidelity == "pass"
    initial, recheck = [json.loads(verifier.requests[0][1][0]["content"]) for verifier in (first, second)]
    assert "culprit" not in initial["architect_fragments"]
    assert "archive_letter" not in json.dumps(initial)
    assert all(set(pair) == {"key", "source", "candidate"} for pair in initial["passages"])
    assert {pair["key"] for pair in recheck["passages"]} == {"evidence:empty_display", "canonical_briefing"}
    assert run.metrics[2].editorial_findings == {
        "briefing": "unsupported_detail", "statement:parcel_account": "uncertain",
    }
    assert outcome.case.briefing == canonical.briefing
    assert outcome.case.knowledge == canonical.knowledge
    actual = indexed(outcome.case.evidence)["empty_display"]
    expected = indexed(canonical.evidence)["empty_display"]
    assert (actual == expected) is bool(second_issue)
    report = run.metrics[3].writer_edits
    assert (report.accepted, report.discarded) == ((0, 3) if second_issue else (1, 2))
    if second_issue:
        assert report.reasons[second_issue] == 1
    else:
        assert actual.text == next(pair["candidate"] for pair in recheck["passages"]
                                   if pair["key"] == "evidence:empty_display")


@pytest.mark.parametrize("assembly_issue", [None, "inconsistent"])
def test_complete_editorial_reversion_keeps_audited_canonical_case(assembly_issue):
    premise = DRAFTS[0]
    verifier = MockVerifier(None if assembly_issue else "premature_disclosure", assembly_issue=assembly_issue)
    models = CreativeModels(drafts=[premise], verifiers=[verifier], critics=[MockDetective(premise)])
    canonical = compile_creative(premise, Random(10))
    outcome, run = asyncio.run(V2Generator(models, rng=Random(10)).generate())
    assert outcome.source == "generated"
    assert outcome.case.model_dump(exclude={"id"}) == canonical.model_dump(exclude={"id"})
    assert len(run.attempts) == 1 and run.attempts[0].fidelity == "pass"
    assert run.metrics[2].writer_edits.accepted == 0
    assert run.metrics[2].writer_edits.discarded == 3
    assert run.metrics[2].assembly_issue == assembly_issue


@pytest.mark.parametrize("invalid", ["missing_assembly", "missing_baseline", "duplicate_key", "unavailable"])
def test_generation_cannot_publish_without_complete_verifier_approval(invalid):
    from evaluation.v2_generation_creative_fixtures import mock_fidelity

    class InvalidReview(ScriptedModel):
        async def get_response(self, system_instructions, input, *args, **kwargs):
            rows = json.loads(input[0]["content"])["passages"]
            if invalid == "unavailable":
                self.steps.append(APIConnectionError(request=Request("POST", "https://provider.invalid")))
            else:
                verdict = mock_fidelity(rows) | {"assembly_issue": None}
                if invalid == "missing_assembly":
                    del verdict["assembly_issue"]
                elif invalid == "missing_baseline":
                    verdict["findings"].pop()
                else:
                    verdict["findings"][-1] = verdict["findings"][0]
                self.steps.append(json.dumps(verdict))
            return await super().get_response(system_instructions, input, *args, **kwargs)

    models = CreativeModels(drafts=[DRAFTS[0]], verifiers=[InvalidReview([]), InvalidReview([])])
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "fallback" and len(run.attempts) == 2
    assert models.calls == ["generator", "writer", "verifier", "verifier"]
    assert all(attempt.fidelity == ("unavailable" if invalid == "unavailable" else "invalid_review")
               for attempt in run.attempts)


def test_faithful_edits_do_not_make_an_invalid_draft_acceptable():
    issue = {"field": "decision", "correction": "Connect the ownership decision to the original document."}
    models = CreativeModels(drafts=DRAFTS, verifiers=[MockVerifier(draft_issue=issue), MockVerifier(draft_issue=issue)])
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "fallback"
    assert models.calls == ["generator", "writer", "verifier"] * 2
    assert [attempt.fidelity for attempt in run.attempts] == ["draft_rejected", "draft_rejected"]


def test_rejected_canonical_briefing_cannot_be_rescued_by_an_approved_overlay():
    verifiers = [MockVerifier(issues={"canonical_briefing": "premature_disclosure"}) for _ in DRAFTS]
    models = CreativeModels(drafts=DRAFTS, verifiers=verifiers)
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "fallback"
    assert models.calls == ["generator", "writer", "verifier"] * 2
    assert [attempt.fidelity for attempt in run.attempts] == ["canonical_rejected", "canonical_rejected"]


def test_draft_audit_rejection_returns_specific_revision_to_architect():
    first, second = DRAFTS
    draft_issue = {"field": "decision", "correction": "Explain what the guests can authorize after the comparison."}
    models = CreativeModels(drafts=DRAFTS, verifiers=[MockVerifier(draft_issue=draft_issue), MockVerifier()],
                            critics=[MockDetective(second)])
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "generated" and outcome.case.title == second.title
    assert run.metrics[2].reason == "draft_rejected"
    assert models.calls.count("critic") == 1


def test_legacy_proof_review_requires_proof_even_if_player_can_file_without_support(monkeypatch):
    premise = DRAFTS[0]
    case = compile_creative(premise, Random(5))
    session = GameSession(case)
    detective = CriticInvestigation(session)
    gold = walkthrough(premise)
    verdict = gold.verdict()
    for _, batch in investigation_steps(gold, json.loads(detective.opening()), verdict)[:2]:
        detective.batch([UnlockRequest.model_validate(item) for item in batch["locks"]],
                        [Inquiry.model_validate(item) for item in batch["interviews"]])
    monkeypatch.setattr(session, "accuse", lambda _: pytest.fail("Critic must never call the player filing endpoint"))
    assert review_filing(session, verdict) is None
    session.case = case.model_copy(update={"proof": (*case.proof, ProofGroup(alternatives=(("decision_account",),)))})
    diagnostics = []
    assert review_filing(session, verdict, diagnostics=diagnostics) == "unsupported_proof"
    issue, = diagnostics
    assert issue.field == "citations" and issue.constraint == "Cite a complete corroborating proof path across the three findings"
    assert "decision_account" not in repr(diagnostics)


def test_pregenerated_outcome_retains_trace_without_requesting_models(tmp_path, monkeypatch):
    premise = DRAFTS[0]
    outcome, run = asyncio.run(V2Generator(CreativeModels(drafts=[premise], critics=[MockDetective(premise)])).generate())
    artifact = tmp_path / "case.json"
    save_pregenerated(artifact, outcome, run)
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert load_pregenerated(artifact) == outcome
    with pytest.raises(FileExistsError):
        save_pregenerated(artifact, outcome, run)
    monkeypatch.setenv("PRETEXT_V2_PREGENERATED_PATH", str(artifact))
    models = CreativeModels()
    assert asyncio.run(V2Generator(models)()) == outcome.model_copy(update={"replayed": True})
    changed = json.loads(artifact.read_text())
    changed["outcome"]["case"]["briefing"] = "Manually rewritten."
    artifact.write_text(json.dumps(changed))
    fallback = asyncio.run(V2Generator(models)())
    assert fallback.source == "fallback" and fallback.case.id == "meridian_at_blackwood"
    assert models.calls == []


def test_critic_model_refusal_has_a_distinct_diagnostic():
    from agents import ModelRefusalError

    secret = "PRIVATE_REFUSAL"
    models = CreativeModels(drafts=[DRAFTS[0]], critics=[ScriptedModel(["Ready to file.", ModelRefusalError(secret)])])
    outcome, run = asyncio.run(V2Generator(models).generate(max_attempts=1))
    assert outcome.source == "generated" and outcome.trace[-1].event == "rejected"
    assert run.metrics[-1].reason == "critic_model_refusal"
    assert secret not in repr(run.metrics)
