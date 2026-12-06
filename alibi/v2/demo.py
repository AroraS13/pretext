"""Deterministic reference runtimes. These perform no model calls."""
import re

from alibi.v2.contracts import (
    DialogueSegment, DirectorContext, DirectorDecision, GenerationOutcome, SuspectContext,
    SuspectDecision, TraceEvent,
)
from alibi.v2.reference import reference_case

TOPICS = {
    "alibi": {"alibi", "where", "recital", "blackout", "station", "study", "west", "passage", "reading", "row", "seat", "desk"},
    "replica": {"replica", "prop", "screw", "ashford", "copy", "invoice", "packing"},
    "rider": {"rider", "c17", "pledge", "borrower", "collateral", "signed", "counterfoil", "audit"},
    "hood": {"hood", "rope", "crane", "shutter", "lamp", "handles", "spring"},
    "mirror": {"mirror", "hatch", "screen", "ashford", "sightline"},
    "envelope": {"envelope", "sealed", "wage", "petition"},
    "sale": {"buyer", "sale", "market", "merchant"},
}


async def scripted_suspect(context: SuspectContext) -> SuspectDecision:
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
