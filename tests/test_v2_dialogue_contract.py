"""Offline contract tests. Fake verifiers exercise the boundary without grading language."""
import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from alibi.v2 import routes
from alibi.v2.contracts import (
    DialogueSegment, InterviewFailure, InterviewRuntimeError, InterviewUsage,
    InterrogateRequest, SuspectDecision, WordingVerdict,
)
from alibi.v2.demo import scripted_suspect
from alibi.v2.engine import GameError, ReplyRejected, SessionStore
from app import app


def proposed(wording, *claim_ids):
    return SuspectDecision(
        wording=wording,
        segments=tuple(DialogueSegment(kind="claim", id=id) for id in claim_ids),
    )


def request(suspect, question, *evidence):
    return InterrogateRequest(suspect_id=suspect, question=question, presented_evidence_ids=list(evidence))


def review(session, inquiry, decision, verifier=None):
    revision, _ = session.suspect_context(inquiry)
    return asyncio.run(session.review_and_apply_decision(inquiry, decision, revision, verifier))


def record_opening(session):
    inquiry = request("collector", "Where were you during the blackout?")
    revision, context = session.suspect_context(inquiry)
    turn = session.apply_decision(inquiry, asyncio.run(scripted_suspect(context)), revision)
    assert turn.claim_ids == ("collector_alibi",)
    return turn


@pytest.mark.parametrize("wording", ["", " " * 2, "x" * 501])
def test_wording_bound(wording):
    with pytest.raises(ValidationError):
        SuspectDecision(wording=wording)


def test_empty_reply_and_embedded_model_approval_are_invalid():
    with pytest.raises(ValidationError):
        SuspectDecision()
    with pytest.raises(ValidationError):
        SuspectDecision.model_validate({"wording": "Trust me.", "rejection": None, "expressed_claim_ids": []})
    with pytest.raises(ValidationError):
        WordingVerdict.model_validate({"rejection": None, "expressed_claim_ids": [], "replacement": "New text"})
    with pytest.raises(ValidationError):
        InterviewFailure.model_validate({"code": "unavailable", "raw_response": "Private text"})


def test_verified_conversation_uses_scoped_profile_and_memory_without_filing_claims():
    session = SessionStore().create()
    initial = session.view()
    exchanges = (
        ("Who are you and what do you do?", "Thomas Wells. I’m the butler here."),
        ("How do you know Edward Crane?", "Crane works on the exhibition. He’s always willing to lend a hand."),
        ("You said you work here. Are you in charge of the rooms?", "Yes, I look after the house."),
    )
    for i, (question, wording) in enumerate(exchanges):
        inquiry = request("butler", question)
        _, context = session.suspect_context(inquiry)
        assert [turn.question for turn in context.history] == [past[0] for past in exchanges[:i]]
        assert context.character.role == "Butler"
        assert {person.id for person in context.acquaintances} == {"collector", "curator"}
        assert "petition" not in context.model_dump_json()

        async def verify(candidate):
            assert candidate.wording == wording
            assert candidate.character == context.character
            assert candidate.relationships == context.relationships
            assert candidate.prior_questions == tuple(past[0] for past in exchanges[:i])
            assert candidate.selected_claims == candidate.own_claims == ()
            assert "butler_mirror" not in candidate.model_dump_json()
            assert "ledger" not in candidate.model_dump_json()
            if i:
                assert exchanges[0][1] not in candidate.model_dump_json()
            return WordingVerdict(rejection=None, expressed_claim_ids=())

        turn, recorded = review(session, inquiry, proposed(wording), verify)
        assert turn.reply == wording and turn.claim_ids == () and not recorded

    end = session.view()
    assert end.progress.interview_turns == 3
    assert end.claims == end.evidence == end.events == ()
    assert end.suspicion == initial.suspicion and end.objects == initial.objects
    assert session.reserve_director() is None
    _, other = session.suspect_context(request("investor", "Did anyone speak before me?"))
    assert not other.history


def test_reviewed_paraphrase_records_canonical_admission_and_retracts_old_claim():
    session = SessionStore().create()
    record_opening(session)
    session.move("library")
    session.inspect("prop_replica_invoice")
    inquiry = request("collector", "The invoice is yours. Where were you really?", "replica_invoice")
    wording = (
        "I paid for a little bell for Nell to take when she moves in with her father. It fit in her hand. "
        "I wrapped it behind the lantern screen during the reading. I wanted to spare her the questions."
    )

    async def verify(candidate):
        assert candidate.wording == wording
        assert [(claim.id, claim.kind) for claim in candidate.selected_claims] == [("collector_prop", "admission")]
        assert [claim.id for claim in candidate.own_claims] == ["collector_alibi"]
        assert [clue.id for clue in candidate.presented_evidence] == ["replica_invoice"]
        return WordingVerdict(rejection=None, expressed_claim_ids=("collector_prop",))

    decision = proposed(wording, "collector_prop")
    revision, _ = session.suspect_context(inquiry)
    with pytest.raises(ReplyRejected, match="verified"):
        session.apply_decision(inquiry, decision, revision)
    assert [claim.id for claim in session.view().claims] == ["collector_alibi"]
    turn, recorded = review(session, inquiry, decision, verify)
    assert recorded and turn.reply == wording
    old, admission = session.view().claims
    assert old.superseded and admission.id == "collector_prop"
    canonical = session.profiles["collector"].claims[1]
    assert admission.text == canonical.text and admission.text != wording
    _, context = session.suspect_context(request("collector", "Remind me what you admitted."))
    assert {claim.id for claim in context.allowed_claims} == {"collector_prop"}


def test_preflight_rejects_unpresented_or_foreign_claims_before_calling_verifier():
    session = SessionStore().create()
    session.move("library")
    session.inspect("prop_replica_invoice")
    before = session.view()

    async def verify(_):
        pytest.fail("Invalid selections must fail before wording review")

    for id in ("collector_prop", "curator_letter"):
        with pytest.raises(ReplyRejected):
            review(session, request("collector", "Tell me the truth."), proposed("I’ll tell you.", id), verify)
    assert session.view() == before


@pytest.mark.parametrize("wording,code", [
    ("I work for the king as his locksmith.", "unsupported_assertion"),
    ("The combination is printed on the petition to keep West Street open.", "unauthorized_disclosure"),
    ("I was in the front row all evening. I never handled the replica.", "contradiction"),
    ("I'll admit it. I took the school bell.", "false_admission"),
    ("Words chosen to evade a clear interpretation.", "uncertain"),
])
def test_semantic_rejections_discard_entire_turn(wording, code):
    session = SessionStore().create()
    record_opening(session)
    session.move("library")
    session.inspect("prop_replica_invoice")
    before = session.view()
    revision = session.revision

    async def reject(candidate):
        assert candidate.wording == wording
        return WordingVerdict(rejection=code, expressed_claim_ids=())

    inquiry = request("collector", "What does the invoice mean?", "replica_invoice")
    with pytest.raises(ReplyRejected) as failure:
        review(session, inquiry, proposed(wording, "collector_prop"), reject)
    assert failure.value.code == code
    assert session.view() == before and session.revision == revision


@pytest.mark.parametrize("expressed", [(), ("collector_alibi",), ("collector_prop", "collector_prop")])
def test_missing_or_extra_verifier_claims_cannot_advance_a_gate(expressed):
    session = SessionStore().create()
    session.move("library")
    session.inspect("prop_replica_invoice")
    before = session.view()
    inquiry = request("collector", "Do you recognize this?", "replica_invoice")

    async def approve(candidate):
        assert candidate.wording == "The invoice appears to be genuine."
        return WordingVerdict(rejection=None, expressed_claim_ids=expressed)

    with pytest.raises(ReplyRejected) as failure:
        review(session, inquiry, proposed("The invoice appears to be genuine.", "collector_prop"), approve)
    assert failure.value.code == "claim_mismatch"
    assert session.view() == before


def test_inconsistent_canonical_selections_fail_before_wording_review():
    session = SessionStore().create()
    record_opening(session)
    session.move("library")
    session.inspect("prop_replica_invoice")

    async def verify(_):
        pytest.fail("Conflicting canonical statements must fail before wording review")

    inquiry = request("collector", "Did you stay in your seat?", "replica_invoice")
    with pytest.raises(ReplyRejected) as failure:
        review(session, inquiry, proposed("Two contradictory accounts.", "collector_alibi", "collector_prop"), verify)
    assert failure.value.code == "contradiction"
    assert [claim.id for claim in session.view().claims] == ["collector_alibi"]


def test_verified_turn_cannot_commit_after_state_changes_during_review():
    session = SessionStore().create()
    inquiry = request("collector", "Where were you?")
    captured = None

    async def verify(candidate):
        nonlocal captured
        await asyncio.wait_for(asyncio.to_thread(session.inspect, "prop_display_case"), timeout=1)
        captured = session.view()
        return WordingVerdict(rejection=None, expressed_claim_ids=("collector_alibi",))

    with pytest.raises(GameError, match="changed"):
        review(session, inquiry, proposed("I was sitting in the front row.", "collector_alibi"), verify)
    assert session.view() == captured and not captured.claims


def client_for(**runtimes):
    local = FastAPI(exception_handlers=app.exception_handlers)
    local.include_router(routes.create_router(SessionStore(), **runtimes))
    return TestClient(local)


def create_session(client):
    return f"/api/v2/sessions/{client.post('/api/v2/sessions').json()['session_id']}"


def test_http_wording_requires_external_verifier_and_failure_is_retryable(caplog):
    async def suspect(_):
        return proposed("I’m the butler here.")

    client = client_for(suspect=suspect)
    base = create_session(client)
    body = {"suspect_id": "butler", "question": "Who are you?"}
    for _ in range(2):
        response = client.post(base + "/interrogate", json=body)
        assert response.status_code == 502 and "try again" in response.text
        assert "I’m the butler here." not in response.text + caplog.text
    assert client.get(base).json()["history"] == []
    assert "stage=validation code=verification_required" in caplog.text


def test_http_verifier_uses_retry_after_failure_and_logs_only_safe_metadata(caplog):
    calls = 0
    private = "private prompt / secret tool args / provider response"

    async def suspect(_):
        return proposed("My name is Thomas Wells. I look after the manor.")

    async def verify(candidate):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise InterviewRuntimeError(InterviewFailure(
                code="guardrail_rejected", usage=InterviewUsage(requests=1, input_tokens=231, output_tokens=26),
            )) from RuntimeError(private)
        assert candidate.selected_claims == ()
        return WordingVerdict(rejection=None, expressed_claim_ids=())

    client = client_for(suspect=suspect, wording_verifier=verify)
    base = create_session(client)
    body = {"suspect_id": "butler", "question": "Could you introduce yourself? " + private}
    bad = client.post(base + "/interrogate", json=body)
    assert bad.status_code == 502 and client.get(base).json()["history"] == []
    assert "stage=verifier code=guardrail_rejected elapsed_ms=" in caplog.text
    assert "'input_tokens': 231" in caplog.text
    assert private not in bad.text + caplog.text
    success = client.post(base + "/interrogate", json=body)
    assert success.status_code == 200 and success.json()["turn"]["reply"].startswith("My name")
    assert success.json()["view"]["claims"] == []


def test_http_combined_timeout_in_verifier_discards_wording(monkeypatch, caplog):
    async def suspect(_):
        return proposed("I prepared this room.")

    async def verify(_):
        await asyncio.sleep(1)
        pytest.fail("Verifier must be cancelled at the shared deadline")

    monkeypatch.setattr(routes, "SUSPECT_TIMEOUT", 0.01)
    client = client_for(suspect=suspect, wording_verifier=verify)
    base = create_session(client)
    response = client.post(base + "/interrogate", json={"suspect_id": "butler", "question": "Did you set up?"})
    assert response.status_code == 504
    assert "stage=verifier code=timeout" in caplog.text
    assert client.get(base).json()["history"] == []


def test_malformed_verdict_is_rejected_without_logging_verifier_text(caplog):
    private = "private validator response"

    async def suspect(_):
        return proposed("Thomas Wells, at your service.")

    async def verify(_):
        return {"rejection": private, "expressed_claim_ids": []}

    client = client_for(suspect=suspect, wording_verifier=verify)
    base = create_session(client)
    response = client.post(base + "/interrogate", json={"suspect_id": "butler", "question": "Who are you?"})
    assert response.status_code == 502
    assert "stage=verifier code=invalid_output" in caplog.text
    assert private not in caplog.text + response.text
    assert client.get(base).json()["history"] == []
