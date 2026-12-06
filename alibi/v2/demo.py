"""Deterministic reference runtimes. These perform no model calls."""
import re

from alibi.v2.contracts import (
    DialogueSegment, DirectorContext, DirectorDecision, GenerationOutcome, SuspectContext,
    SuspectDecision, TraceEvent,
)
from alibi.v2.reference import reference_case

TOPICS = {
    "alibi": {"alibi", "where", "recital", "blackout", "study", "passage", "reading", "row", "seat", "aisle", "names"},
    "replica": {"replica", "copy", "invoice", "metalworker", "parcel", "wrapper", "paint", "nell", "gift", "wrapping"},
    "letter": {"letter", "vale", "receipt", "buyers", "felt", "wages", "payroll"},
    "hood": {"hood", "lantern", "crane", "shutter", "lamp", "handles", "latch", "held", "holding"},
    "mirror": {"mirror", "screen", "ashford", "evelyn", "sightline", "reflection", "ribbon"},
    "envelope": {"envelope", "sealed", "petition"},
    "sale": {"buyer", "sale", "book", "merchant", "hotel", "offer", "call", "pounds"},
}


async def scripted_suspect(context: SuspectContext) -> SuspectDecision:
    # Reference profiles author a pause line. The generated templates have their own topics.
    if not any(phrase.id == "pause" for phrase in context.phrases):
        from alibi_agents.v2_critic import simulate_witness

        decision = simulate_witness(context)
        # A single eligible confrontation can answer a generic question about a presented clue.
        confronted = [line for line in context.allowed_claims if line.confronted]
        if decision.segments[0].kind == "phrase" and len(confronted) == 1:
            return SuspectDecision(segments=(
                DialogueSegment(kind="claim", id=confronted[0].id),
            ))
        return decision

    words = set(re.findall(r"[a-z0-9]+", context.question.lower()))
    matched = [line for line in context.allowed_claims if words & TOPICS.get(line.topic, set())]
    # Prefer an eligible confrontation over opening dialogue when both match the question.
    line = next((line for line in matched if line.confronted), matched[0] if matched else None)
    if line is None:
        return SuspectDecision(segments=(DialogueSegment(kind="phrase", id="deflect"),), attitude="guarded")
    segments = [DialogueSegment(kind="claim", id=line.id)]
    if line.confronted and line.id not in {claim.id for claim in context.own_claims}:
        segments.insert(0, DialogueSegment(kind="phrase", id="pause"))
    return SuspectDecision(segments=tuple(segments), attitude="guarded" if line.kind == "cover_story" else "neutral")


async def scripted_director(context: DirectorContext) -> DirectorDecision:
    return DirectorDecision(option_id=context.options[0].id)


async def starter_fallback() -> GenerationOutcome:
    return GenerationOutcome(case=reference_case(), source="fallback",
                             trace=(TraceEvent(role="generator", event="unavailable"),))
