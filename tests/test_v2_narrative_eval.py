"""Validate the review harness with authored examples and fake model outputs."""

import asyncio
import json
import logging
from random import Random

import pytest
from pydantic import ValidationError

from alibi.v2.contracts import Gate
from alibi.v2.engine import GameSession
from alibi.v2.validation import combination, indexed
from alibi_agents.v2_critic import CriticInvestigation
from alibi_agents.v2_generation import Stage, V2Generator, review_case
from alibi_agents.v2_generation_case import compile_mystery
from alibi_agents.v2_narrative_fidelity import FidelityFinding, FidelityVerdict, assess_fidelity
from alibi_agents.v2_narrative_review import NarrativeNote, NarrativeReview, review_narrative
from evaluation.generation_fake import ScriptedModel
from evaluation.v2_generation_fixtures import GOLD, OfflineModels, draft
from evaluation.v2_generation_creative_fixtures import DRAFTS, CreativeModels, MockDetective, MockWriter, walkthrough
from evaluation.v2_narrative_fixtures import BRIEFING, EXAMPLES, STATEMENT, MockNarrativeDetective, mock_narrative_verdict

SCENARIO = "wren_clock"


@pytest.fixture
def case():
    return compile_mystery(draft(SCENARIO), Random(10))


def replace_item(case, field, item, **updates):
    return case.model_copy(update={field: tuple(
        row.model_copy(update=updates) if row is item else row for row in getattr(case, field)
    )})


def replace_claim(case, profile, claim, **updates):
    return replace_item(case, "knowledge", profile, claims=tuple(
        row.model_copy(update=updates) if row is claim else row for row in profile.claims
    ))


def example_note(example, reference, *, impact):
    return NarrativeNote(
        criterion=example.criterion, impact=impact, reference=reference, excerpt=example.candidate[:80].strip(),
        observation=example.observation, revision=example.revision,
    )


@pytest.mark.parametrize("name", EXAMPLES)
def test_fidelity_examples_use_only_the_changed_passage(case, name):
    example = EXAMPLES[name]
    if example.source == BRIEFING:
        def with_text(text):
            return case.model_copy(update={"briefing": text})
        key = "briefing"
    elif example.source == STATEMENT:
        profile = next(p for p in case.knowledge if any(c.gates != (Gate(),) for c in p.claims))
        claim = next(c for c in profile.claims if c.gates != (Gate(),))

        def with_text(text):
            return replace_claim(case, profile, claim, text=text)
        key = f"statement:{claim.id}"
    else:
        prereqs = {ref for puzzle in case.puzzles for ref in puzzle.requires}
        evidence = next(item for item in case.evidence if item.id not in prereqs and item.puzzle_id is None)

        def with_text(text):
            return replace_item(case, "evidence", evidence, text=text)
        key = f"evidence:{evidence.id}"

    async def mock_verifier(passages):
        assert [item.model_dump() for item in passages] == [{
            "key": key, "source": example.source, "candidate": example.candidate,
        }]
        return FidelityVerdict(findings=[FidelityFinding(
            key=key, issue=example.fidelity_issue,
            reason=example.observation if example.fidelity_issue != "faithful" else None,
        )])

    result = asyncio.run(assess_fidelity(with_text(example.source), with_text(example.candidate), mock_verifier))
    assert result.status == ("pass" if example.fidelity_issue == "faithful" else "semantic_rejection")
    assert result.findings[0].issue == example.fidelity_issue


async def never_verify(_):
    pytest.fail("Deterministic checks should finish before any verifier call")


def test_structural_changes_and_lock_disclosure_stop_before_semantic_review(case):
    profile = next(p for p in case.knowledge if any(c.gates != (Gate(),) for c in p.claims))
    gated = next(c for c in profile.claims if c.gates != (Gate(),))
    puzzle = case.puzzles[0]
    evidence = indexed(case.evidence)
    mark_source = evidence[puzzle.digits[0][0]]
    index = evidence[next(ref for ref in puzzle.requires if ref != mark_source.id)]
    theory = case.crime.theory.model_copy(update={"suspect_id": "collector"})
    mutations = [
        case.model_copy(update={"crime": case.crime.model_copy(update={"theory": theory})}),
        case.model_copy(update={"proof": case.proof[1:]}),
        case.model_copy(update={"rules": case.rules[1:]}),
        replace_claim(case, profile, gated, gates=(Gate(),)),
        replace_item(case, "knowledge", profile, relationships={"player": "My sister."}),
        replace_item(case, "puzzles", puzzle, digits=puzzle.digits[::-1]),
        replace_item(case, "evidence", mark_source, marks={}),
        replace_item(case, "evidence", index, room_id="study" if index.room_id != "study" else "gallery"),
        replace_item(case, "ledger", case.ledger[0], minute=0),
    ]
    for candidate in mutations:
        assert asyncio.run(assess_fidelity(case, candidate, never_verify)).status == "structural_change"
    for clue in (mark_source, index):
        candidate = replace_item(case, "evidence", clue, text=clue.text + " Another sentence.")
        assert asyncio.run(assess_fidelity(case, candidate, never_verify)).status == "puzzle_text_changed"
    code = combination(puzzle, evidence)
    candidate = case.model_copy(update={"briefing": f"Try {code} first."})
    assert asyncio.run(assess_fidelity(case, candidate, never_verify)).status == "lock_code_disclosed"
    assert asyncio.run(assess_fidelity(case, case, never_verify)).status == "pass"
    blank = case.model_copy(update={"briefing": "   "})
    assert asyncio.run(assess_fidelity(case, blank, never_verify)).status == "invalid_input"


@pytest.mark.parametrize("failure,expected", [
    ("empty", "invalid_review"), ("omitted", "invalid_review"), ("duplicate", "invalid_review"),
    ("invented", "invalid_review"), ("unexplained", "invalid_review"), ("uncertain", "semantic_rejection"),
    ("exception", "unavailable"), ("timeout", "timeout"),
])
def test_fidelity_fails_closed(case, failure, expected):
    candidate = case.model_copy(update={"briefing": "New opening prose.", "title": "New title."})
    cancelled = []

    async def mock_verifier(passages):
        title, opening = [FidelityFinding(key=pair.key, issue="faithful", reason=None) for pair in passages]
        if failure == "exception":
            raise RuntimeError("PRIVATE DETAILS")
        if failure == "timeout":
            try:
                await asyncio.Future()
            finally:
                cancelled.append(True)
        results = {
            "empty": [], "omitted": [title], "duplicate": [title, title],
            "invented": [title, opening.model_copy(update={"key": "made_up"})],
            "unexplained": [title, opening.model_copy(update={"issue": "omission"})],
            "uncertain": [title, opening.model_copy(update={"issue": "uncertain", "reason": "Attribution unclear."})],
        }
        return {"findings": results[failure]}

    result = asyncio.run(assess_fidelity(case, candidate, mock_verifier, timeout=0.05))
    assert result.status == expected
    assert "PRIVATE DETAILS" not in repr(result)
    assert bool(cancelled) == (failure == "timeout")


@pytest.mark.parametrize("impact,failure", [("polish", None), ("blocking", "narrative_quality")])
def test_narrative_criticism_is_independent_of_a_supported_filing(case, impact, failure):
    example = EXAMPLES["weak_stakes"]
    case = case.model_copy(update={"briefing": example.candidate})
    note = example_note(example, "briefing", impact=impact)
    detective = MockNarrativeDetective(SCENARIO, opening=note)
    models = OfflineModels(drafts=[], critics=[detective])
    review = asyncio.run(review_case(case, models, Stage("critic"), timeout=1.0))
    assert review.logical_failure is None and review.narrative_failure == failure
    assert review.verdict.narrative.notes[0] == note
    assert models.calls == ["critic"] and len(detective.requests) == 4
    assert GameSession(case).view().evidence == ()


def test_narrative_quotes_must_match_public_sources(case):
    session = GameSession(case)
    survey = json.loads(CriticInvestigation(session).opening())
    review = mock_narrative_verdict(GOLD[SCENARIO].verdict(), survey).narrative
    assert review_narrative(session.view(), review) is None
    locked = next(item for item in case.evidence if item.puzzle_id)
    hidden = next(c for p in case.knowledge for c in p.claims if c.gates != (Gate(),))
    for ref, excerpt in [(locked.id, locked.text[:50]), (hidden.id, hidden.text[:50]), ("briefing", "Fabricated quote")]:
        note = review.notes[0].model_copy(update={"reference": ref, "excerpt": excerpt})
        assert review_narrative(session.view(), NarrativeReview(notes=[note, *review.notes[1:]])) == "invalid_review"
    with pytest.raises(ValidationError):
        NarrativeReview(notes=[review.notes[0]] * 5)
    with pytest.raises(ValidationError):
        NarrativeNote.model_validate(review.notes[0].model_dump() | {"impact": "blocking"})


@pytest.mark.parametrize("repeat_blocker", [True, False])
def test_narrative_blocker_revises_writing_with_scoped_feedback(caplog, repeat_blocker):
    caplog.set_level(logging.INFO, logger="alibi_agents.v2_generation")
    secret = "PRIVATE CRITIC NOTES MUST STAY SERVER SIDE"
    premise = DRAFTS[0]
    blocker = NarrativeNote(
        criterion="opening", impact="blocking", reference="briefing", excerpt="Someone stole",
        observation=secret, revision="Make the player's personal stake explicit.",
    )
    revised_writer = MockWriter()
    models = CreativeModels(
        drafts=[premise], writers=[MockWriter(), revised_writer],
        critics=[MockDetective(premise, opening=blocker),
                 MockDetective(premise, opening=blocker if repeat_blocker else None)],
    )
    outcome, run = asyncio.run(V2Generator(models, rng=Random(10)).generate())
    assert models.calls == ["generator", "writer", "verifier", "critic", "writer", "verifier", "critic"]
    assert outcome.source == ("fallback" if repeat_blocker else "generated")
    assert run.attempts[0].logic == "pass" and run.attempts[0].narrative == "narrative_quality"
    assert run.attempts[1].narrative == ("narrative_quality" if repeat_blocker else "pass")
    prompt = json.loads(revised_writer.requests[0][1][0]["content"])
    assert prompt["revision_feedback"]["edits"][0]["key"] == "briefing"
    assert "personal stake" in prompt["revision_feedback"]["edits"][0]["instruction"]
    assert secret not in json.dumps(prompt) and secret not in outcome.model_dump_json() and secret not in caplog.text


def test_missing_narrative_review_is_a_rejected_structured_output(caplog):
    caplog.set_level(logging.INFO, logger="alibi_agents.v2_generation")
    premise = DRAFTS[0]
    detective = ScriptedModel(["Ready to file.", walkthrough(premise).verdict().model_dump_json()])
    models = CreativeModels(drafts=[premise], critics=[detective, ScriptedModel([TimeoutError()])])
    outcome, run = asyncio.run(V2Generator(models).generate())
    assert outcome.source == "fallback"
    assert run.attempts[0].logic == run.attempts[0].narrative == "invalid_review"
    assert run.metrics[-1].reason == "timeout"
    assert "reason=critic_invalid_verdict" in caplog.text
