"""Multi-turn interviews across the reference case and every offline sample.

The suspect and verifier are scripted policies, so these tests check the pipeline's behavior (gates, continuity,
canonical testimony and recovery) rather than model wording. Nothing here depends on one authored mystery.
"""
import json
import logging
from collections import deque

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import app
from pretext.v2.contracts import (
    DialogueSegment, InterviewFailure, InterviewRuntimeError, SuspectDecision, WordingVerdict,
)
from pretext.v2.engine import SessionStore
from pretext.v2.playtest import SAMPLE_NAMES, offline_sample
from pretext.v2.reference import reference_case
from pretext.v2.routes import create_router

CASES = ("queens_fare", *SAMPLE_NAMES)
TIMEOUT = InterviewRuntimeError(InterviewFailure(code="timeout", timeout_boundary="stage"))


def build_case(name):
    return reference_case() if name == "queens_fare" else offline_sample(name)


def opened_by_evidence(case):
    """A claim opened by presenting ordinary, unlocked evidence, wherever the case authors one."""
    evidence = {clue.id: clue for clue in case.evidence}
    for profile in case.knowledge:
        for claim in profile.claims:
            for gate in claim.gates:
                if (gate.present and not gate.recorded and all(
                        id in evidence and evidence[id].puzzle_id is None for id in gate.present)):
                    return profile.suspect_id, claim, [evidence[id] for id in gate.present]
    raise AssertionError("The case has no claim opened by presenting ordinary evidence.")


class Suspect:
    """A reasonable model: voices a freshly opened claim, otherwise talks or declines without facts."""

    def __init__(self):
        self.contexts = []
        self.script = deque()

    async def __call__(self, context):
        self.contexts.append(context)
        if self.script:
            step = self.script.popleft()
            if isinstance(step, Exception):
                raise step
            return step
        recorded = {claim.id for claim in context.own_claims}
        fresh = [line for line in context.allowed_claims if line.confronted and line.id not in recorded]
        turn = len(context.history) + 1
        if fresh:
            return SuspectDecision(
                segments=(DialogueSegment(kind="claim", id=fresh[0].id),), attitude="cooperative",
                wording=f"All right, you've found it. Here is how it went, as I remember it (turn {turn}).",
            )
        if "role" in context.question:
            return SuspectDecision(
                segments=(DialogueSegment(kind="fact", id="introduction"),),
                wording=f"I'm {context.character.name}, the {context.character.role.lower()}. Ask away.",
            )
        return SuspectDecision(wording=f"Why do you ask? I'm not discussing that yet (turn {turn}).", attitude="guarded")


class Verifier:
    """Approves by default. Script an exception, a rejection code, or (code, answers_question)."""

    def __init__(self):
        self.reviews = []
        self.script = deque()

    async def __call__(self, review):
        self.reviews.append(review)
        step = self.script.popleft() if self.script else None
        if isinstance(step, Exception):
            raise step
        code, answers = step if isinstance(step, tuple) else (step, True)
        expressed = () if code else tuple(line.id for line in review.selected_claims)
        return WordingVerdict(rejection=code, expressed_claim_ids=expressed, answers_question=answers)


class Conversation:
    def __init__(self, name):
        self.case = build_case(name)
        self.who, self.claim, self.clues = opened_by_evidence(self.case)
        self.suspect, self.verifier = Suspect(), Verifier()
        store = SessionStore()
        self.session = store.create(self.case, interview_mode="agent")
        api = FastAPI(exception_handlers=app.exception_handlers)
        api.include_router(create_router(
            store, suspect=self.suspect, wording_verifier=self.verifier, recover_failed_interviews=True,
        ))
        self.client = TestClient(api)
        self.base = f"/api/v2/sessions/{self.session.id}"

    def collect(self):
        for clue in self.clues:
            self.session.move(clue.room_id)
            self.session.inspect(clue.object_id)

    def ask(self, question, *, present=True, claims=()):
        body = {"suspect_id": self.who, "question": question, "presented_claim_ids": list(claims),
                "presented_evidence_ids": [clue.id for clue in self.clues] if present else []}
        response = self.client.post(self.base + "/interrogate", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    @property
    def claim_ids(self):
        return [claim.id for claim in self.session.view().claims]


CONFRONT = "Why did you do that, and what did you do with it afterwards?"


@pytest.fixture(params=CASES)
def talk(request):
    return Conversation(request.param)


def test_conversation_moves_from_small_talk_to_voiced_testimony_and_follow_up(talk):
    deflect = next((p.text for p in talk.case.knowledge[0].phrases if p.id == "deflect"), None)

    intro = talk.ask("What is your role in all this?", present=False)
    assert intro["turn"]["provenance"] == "generated_unverified" and talk.claim_ids == []

    early = talk.ask("What was that thing made for, and what became of it?", present=False)
    assert early["turn"]["provenance"] == "generated_unverified" and early["turn"]["reply"] != deflect
    assert talk.claim_ids == [] and talk.claim.id not in {line.id for line in talk.suspect.contexts[-1].allowed_claims}

    # Collecting evidence without presenting it opens nothing.
    talk.collect()
    held = talk.ask("What was that thing made for, and what became of it?", present=False)
    assert held["turn"]["provenance"] == "generated_unverified" and held["turn"]["reply"] != early["turn"]["reply"]
    assert talk.claim_ids == [] and not talk.suspect.contexts[-1].presented_evidence
    assert not talk.verifier.reviews

    # Presenting it discloses the claim in the model's own words, while the record stays canonical.
    confrontation = talk.ask(CONFRONT)
    turn = confrontation["turn"]
    assert turn["provenance"] == "verified" and turn["reply"].startswith("All right, you've found it.")
    assert turn["reply"] != talk.claim.text and turn["claim_ids"] == [talk.claim.id]
    assert [claim.text for claim in talk.session.view().claims] == [talk.claim.text]
    review = talk.verifier.reviews[-1]
    assert [line.id for line in review.selected_claims] == [talk.claim.id] and review.selected_claims[0].confronted
    assert [clue.id for clue in review.presented_evidence] == [clue.id for clue in talk.clues]

    # A follow-up recalls the recorded claim in verified wording. Earlier replies are context only.
    talk.suspect.script.append(SuspectDecision(
        segments=(DialogueSegment(kind="claim", id=talk.claim.id),), wording="As I said, that is all I know about it.",
    ))
    follow_up = talk.ask("And is that the whole story?", present=False)
    assert follow_up["turn"]["provenance"] == "verified" and talk.claim_ids == [talk.claim.id]
    assert talk.verifier.reviews[-1].prior_replies[-1] == turn["reply"]
    assert [len(context.history) for context in talk.suspect.contexts] == [0, 1, 2, 3, 4]


def test_failed_voicing_falls_back_to_authorized_testimony_without_publishing_unverified_text(talk):
    talk.collect()
    talk.suspect.script.append(TIMEOUT)
    stalled = talk.ask("Tell me about yourself.", present=False)
    assert stalled["turn"]["provenance"] == "deterministic_recovery" and stalled["turn"]["claim_ids"] == []
    assert "not discussing" not in stalled["turn"]["reply"] and talk.claim_ids == []

    # The reference opens one claim, so a suspect timeout still records its authored text.
    talk.suspect.script.append(TIMEOUT)
    fallback = talk.ask(CONFRONT)
    assert fallback["turn"]["provenance"] == "deterministic_recovery"
    assert fallback["turn"]["reply"] == talk.claim.text and talk.claim_ids == [talk.claim.id]
    assert "Here is how it went" not in fallback["turn"]["reply"]

    # A failed follow-up repeats the recorded testimony instead of a generic prompt.
    talk.suspect.script.append(SuspectDecision(
        segments=(DialogueSegment(kind="claim", id=talk.claim.id),), wording="Unverified embellishment.",
    ))
    talk.verifier.script.append(TIMEOUT)
    repeated = talk.ask("Once more, in your own words?", present=False)
    assert repeated["turn"]["reply"] == talk.claim.text and talk.claim_ids == [talk.claim.id]


def test_rejected_voicing_falls_back_on_unique_confrontation_but_not_off_topic_recall(talk):
    talk.collect()
    talk.verifier.script.append(("unsupported_assertion", False))
    confronted = talk.ask(CONFRONT)
    assert confronted["turn"]["provenance"] == "deterministic_recovery"
    assert confronted["turn"]["reply"] == talk.claim.text and talk.claim_ids == [talk.claim.id]

    talk.suspect.script.append(SuspectDecision(
        segments=(DialogueSegment(kind="claim", id=talk.claim.id),), wording="An irrelevant repeat of the account.",
    ))
    talk.verifier.script.append(("unsupported_assertion", False))
    off_topic = talk.ask("Who else was in the house tonight?", present=False)
    assert off_topic["turn"]["provenance"] == "deterministic_recovery" and off_topic["turn"]["claim_ids"] == []
    assert talk.claim.text not in off_topic["turn"]["reply"] and talk.claim_ids == [talk.claim.id]


def test_unopened_testimony_stays_closed_even_if_the_model_proposes_it(talk):
    talk.collect()
    talk.suspect.script.append(SuspectDecision(
        segments=(DialogueSegment(kind="claim", id=talk.claim.id),), wording="Fine. I'll tell you everything.",
    ))
    reply = talk.ask("Why did you do that?", present=False)
    assert reply["turn"]["provenance"] == "deterministic_recovery"
    assert talk.claim.text not in reply["turn"]["reply"] and talk.claim_ids == []
    assert not talk.verifier.reviews


def test_diagnostics_are_opt_in_and_record_proposals_and_verdicts(caplog, monkeypatch):
    logger = "pretext.v2.interview_diagnostics"
    caplog.set_level(logging.INFO, logger=logger)

    def play(conversation):
        conversation.collect()
        conversation.verifier.script.append("unsupported_assertion")
        conversation.ask("Tell me about yourself.", present=False)
        conversation.ask(CONFRONT)

    play(Conversation("queens_fare"))
    assert not [record for record in caplog.records if record.name == logger]

    monkeypatch.setenv("PRETEXT_V2_INTERVIEW_DIAGNOSTICS", "1")
    play(Conversation("queens_fare"))
    events = [json.loads(record.getMessage().removeprefix("v2_dialogue "))
              for record in caplog.records if record.name == logger]
    proposals = [event for event in events if event["event"] == "proposal"]
    assert [event["segments"] for event in proposals] == [[], ["claim:curator_copy"]]
    assert "Why do you ask?" in proposals[0]["wording"] and proposals[1]["presented"] == ["replica_invoice"]
    assert [(e["rejection"], e["answers_question"]) for e in events if e["event"] == "verdict"] == [
        ("unsupported_assertion", True),
    ]
    assert [(e["provenance"], e["claims"]) for e in events if e["event"] == "reply"] == [
        ("generated_unverified", []), ("deterministic_recovery", ["curator_copy"]),
    ]
    assert len({event["attempt"] for event in events}) == 2
