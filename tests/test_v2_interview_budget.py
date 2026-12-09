"""Boundary tests for the per-session live character budget and its input reservation."""
from random import Random

import pytest

from evaluation.v2_generation_creative_fixtures import DRAFTS
from pretext.v2.contracts import (
    InterrogateRequest, InterviewRuntimeError, InterviewTurn, InterviewUsage, PublicClaim, PublicEvidence,
    SuspectDecision, WordingReview, WordingVerdict,
)
from pretext.v2.engine import GameSession
from pretext.v2.interview_budget import (
    INPUT_RESERVATION, SESSION_CALLS, SESSION_INPUT_TOKENS, SESSION_OUTPUT_TOKENS, SUSPECT_OUTPUT_TOKENS,
    VERIFIER_OUTPUT_TOKENS, CharacterBudget,
)
from pretext.v2.playtest import SAMPLE_NAMES, offline_sample
from pretext.v2.reference import reference_case
from pretext_agents.v2_generation_creative import compile_creative
from pretext_agents.v2_suspect import SUSPECT_INSTRUCTIONS
from pretext_agents.v2_suspect_verifier import VERIFIER_INSTRUCTIONS

SUSPECT_FIXED = len(SUSPECT_INSTRUCTIONS) + len(SuspectDecision.model_json_schema().__str__())
VERIFIER_FIXED = len(VERIFIER_INSTRUCTIONS) + len(WordingVerdict.model_json_schema().__str__())


def usage(input_tokens=1500, output_tokens=100):
    return InterviewUsage(requests=1, input_tokens=input_tokens, output_tokens=output_tokens)


def test_configured_limits_are_the_reviewed_values():
    assert (INPUT_RESERVATION, SESSION_CALLS) == (32_768, 80)
    assert SESSION_INPUT_TOKENS == SESSION_CALLS * INPUT_RESERVATION and SESSION_OUTPUT_TOKENS == 65_536


def worst_packets(case):
    """The largest suspect and verifier packets: everything collected, recorded and presented, full history."""
    longest = max(len(claim.text) for profile in case.knowledge for claim in profile.claims)
    sizes = []
    for who in ("curator", "collector", "butler", "investor"):
        session = GameSession(case)
        for clue in case.evidence:
            session.collected[clue.id] = PublicEvidence(
                id=clue.id, room_id=clue.room_id, object_id=clue.object_id, title=clue.title, text=clue.text)
        for profile in case.knowledge:
            for claim in profile.claims:
                session.recorded[claim.id] = PublicClaim(
                    id=claim.id, suspect_id=profile.suspect_id, text=claim.text, superseded=False)
        for n in range(12):
            session.history[who].append(InterviewTurn(
                sequence=n + 1, suspect_id=who, question="q" * 500, reply="r" * max(500, longest),
                attitude="neutral", claim_ids=(), provenance="verified"))
        evidence = sorted(session.collected.values(), key=lambda item: -len(item.text))[:8]
        claims = sorted(session.recorded.values(), key=lambda item: -len(item.text))[:8]
        _, context = session.suspect_context(InterrogateRequest(
            suspect_id=who, question="q" * 500, presented_evidence_ids=[item.id for item in evidence],
            presented_claim_ids=[item.id for item in claims]))
        review = WordingReview(
            wording="w" * 500, character=context.character, acquaintances=context.acquaintances,
            relationships=context.relationships, question=context.question,
            prior_questions=tuple(t.question for t in context.history), prior_replies=tuple(t.reply for t in context.history),
            selected_claims=tuple(context.allowed_claims[:4]), own_claims=context.own_claims,
            presented_evidence=context.presented_evidence, presented_claims=context.presented_claims,
            background=context.background, selected_facts=context.conversation_facts[:4])
        sizes.append((len(context.model_dump_json()) + SUSPECT_FIXED, len(review.model_dump_json()) + VERIFIER_FIXED))
    return max(size[0] for size in sizes), max(size[1] for size in sizes)


def test_reservation_bounds_the_largest_packet_even_at_one_character_per_token():
    cases = [reference_case()]
    cases += [offline_sample(name) for name in SAMPLE_NAMES for _ in range(2)]
    cases += [compile_creative(draft, Random(7)) for draft in DRAFTS]
    # Real requests measured about 4.1 characters per token, so this is more than a 4x margin.
    for case in cases:
        suspect, verifier = worst_packets(case)
        assert max(suspect, verifier) < INPUT_RESERVATION


def test_the_session_admits_exactly_its_call_budget_and_then_refuses():
    budget = CharacterBudget()
    for _ in range(SESSION_CALLS):
        budget.reserve(SUSPECT_OUTPUT_TOKENS)
    with pytest.raises(InterviewRuntimeError) as refused:
        budget.reserve(VERIFIER_OUTPUT_TOKENS)
    assert refused.value.failure.code == "budget_exhausted"
    assert (budget.calls, budget.input) == (SESSION_CALLS, SESSION_INPUT_TOKENS)


def test_unknown_usage_keeps_its_reservation_and_measured_usage_releases_space():
    budget = CharacterBudget()
    budget.reserve(SUSPECT_OUTPUT_TOKENS)
    assert (budget.input, budget.output) == (INPUT_RESERVATION, SUSPECT_OUTPUT_TOKENS)
    budget.reserve(SUSPECT_OUTPUT_TOKENS)
    budget.settle(SUSPECT_OUTPUT_TOKENS, usage(1500, 100), 1600)
    assert (budget.input, budget.output) == (INPUT_RESERVATION + 1500, SUSPECT_OUTPUT_TOKENS + 100)


def test_admission_needs_room_for_a_suspect_and_a_verifier_call():
    budget = CharacterBudget()
    for _ in range(SESSION_CALLS - 2):
        budget.reserve(VERIFIER_OUTPUT_TOKENS)
    assert budget.begin_interview(metered=True) == "admitted"
    budget.end_interview()
    budget.reserve(VERIFIER_OUTPUT_TOKENS)
    assert budget.begin_interview(metered=True) == "budget_exhausted"


def test_stalled_requests_no_longer_lock_a_session_after_a_handful_of_turns():
    budget = CharacterBudget()
    for _ in range(40):  # twenty stalled turns, each a timed-out call and its retry, none settled
        budget.reserve(SUSPECT_OUTPUT_TOKENS)
    assert budget.begin_interview(metered=True) == "admitted"
    assert budget.output < SESSION_OUTPUT_TOKENS


def test_a_request_larger_than_its_reservation_suspends_the_session():
    budget = CharacterBudget()
    budget.reserve(SUSPECT_OUTPUT_TOKENS)
    with pytest.raises(InterviewRuntimeError):
        budget.settle(SUSPECT_OUTPUT_TOKENS, usage(INPUT_RESERVATION + 1, 100), INPUT_RESERVATION + 101)
    assert budget.suspended and budget.begin_interview(metered=True) == "budget_exhausted"
    with pytest.raises(InterviewRuntimeError):
        budget.reserve(VERIFIER_OUTPUT_TOKENS)
