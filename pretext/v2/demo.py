"""Deterministic reference runtimes. These perform no model calls."""
import re

from pretext.v2.contracts import (
    DialogueSegment, DirectorContext, DirectorDecision, GenerationOutcome, SuspectContext,
    SuspectDecision, TraceEvent,
)
from pretext.v2.reference import reference_case

TOPICS = {
    "alibi": {"alibi", "where", "blackout", "slides", "seat", "aisle", "lights", "prices", "recording"},
    "replica": {"replica", "copy", "invoice", "jeweller", "glass", "fake", "counterfeit", "sitting"},
    "departure": {"sister", "esther", "departed", "vanished", "missing", "disappeared", "train", "quarrel", "boat"},
    "call": {"lark", "ida", "dover", "alive", "sister", "esther", "called", "telephone", "phone", "reached", "slip"},
    "company": {"saye", "edwin", "else", "with", "receiver", "catalogue", "beside", "chair"},
    "sighting": {"see", "saw", "seen", "beatrice", "vale", "phone", "telephone", "sighting", "door", "watch"},
    "passage": {"ticket", "tickets", "fares", "sailed", "coat", "landing", "passenger", "girl", "photograph", "boat"},
    "envelope": {"envelope", "handed", "carbon", "copy"},
    "buyer": {"buyer", "sale", "dacre", "letter", "address", "telegram", "claim", "file", "handover", "papers"},
}


async def scripted_suspect(context: SuspectContext) -> SuspectDecision:
    if context.suggested_source and context.suggested_source.kind == "fact":
        return SuspectDecision(segments=(context.suggested_source,))
    # Reference profiles author a pause line. The generated templates have their own topics.
    if not any(phrase.id == "pause" for phrase in context.phrases):
        from pretext_agents.v2_critic import simulate_witness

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
        recorded = {claim.id for claim in context.own_claims}
        confronted = [claim for claim in context.allowed_claims if claim.confronted and claim.id not in recorded]
        if len(confronted) == 1:
            line = confronted[0]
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
