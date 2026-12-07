"""Player-scoped investigation for an independent V2 critic."""

import json
import re
from dataclasses import dataclass, field
from typing import Annotated, Literal

from agents import RunContextWrapper, function_tool
from pydantic import Field, StringConstraints

from alibi.v2.contracts import (
    ID, DialogueSegment, InterrogateRequest, Model, Question, SuspectContext, SuspectDecision, SuspectID, Theory,
    UnlockRequest,
)
from alibi.v2.engine import GameError, GameSession
from alibi_agents.v2_generation_activity import investigate_observed
from alibi_agents.v2_narrative_review import NarrativeReview

MAX_BATCHES = 4
# Topic names are authoring metadata, not sent to the detective. Aliases let ordinary questions
# work without the detective knowing the exact private topic label.
TOPIC_ALIASES = {
    "parcel": {"receipt", "delivery", "package"},
    "hatch": {"switchboard", "desk", "parcel", "sighting", "saw"},
    "photograph": {"photo", "authentic", "original", "checked", "inventory", "detail"},
    "comparison": {"objection", "archive", "letter", "protest", "entry", "postpone"},
    "alibi": {"where", "alibi", "location", "during"},
    "pledge": {"carbon", "blotter", "pledges", "totals"},
    "mirror": {"reflection", "shelf", "alcove", "sightline"},
    "pedal": {"grille", "lamp", "contact", "foot"},
    "invoice": {"casting", "sender", "instruction", "audit", "signed", "conservation", "foundry", "wheel"},
    "restoration": {"treatment", "audit", "conservation"},
    "eagle": {"chip", "intake", "copper"},
    "coat": {"mending", "tag", "lavender", "delivery"},
    "cashier_receipt_debt": {"overdue", "bag", "note", "receipt"},
    "cuff_peg": {"fitted", "fitting", "cuffs", "pegs", "colour", "color", "ivory", "broad"},
    "dealer": {"sale", "plaster", "impression"},
    "affidavit_crest": {"handle", "reading", "signature", "register", "burn"},
    "wax_impression": {"rubbing", "tissue", "press", "diamond", "balcony"},
    "release_comb": {"catches", "lever", "rear", "sequence", "bay"},
    "shutter_spring": {"spring", "wheel", "shutter", "held"},
    "framer_print": {"framing", "cedar", "print"},
    "parish_cottage": {"boundary", "cottages", "notices", "eviction"},
    "parish_dedication": {"clerk", "appointment", "hearing", "eviction", "mount"},
}


def simulate_witness(context: SuspectContext) -> SuspectDecision:
    """Choose one pertinent line from the engine's eligible choices, or deflect."""
    words = set(re.findall(r"[a-z]+", context.question.lower()))
    ranked = [
        (len(words & (set(line.topic.split("_")) | TOPIC_ALIASES.get(line.topic, set()))), line)
        for line in context.allowed_claims
    ]
    topical = [(strength, line) for strength, line in ranked if strength]
    if not topical:
        new_claims = {line.id for line in context.own_claims}
        confronted = [line for line in context.allowed_claims if line.confronted and line.id not in new_claims]
        if len(confronted) == 1:
            return SuspectDecision(segments=(DialogueSegment(kind="claim", id=confronted[0].id),))
        return SuspectDecision(segments=(DialogueSegment(kind="phrase", id="deflect"),), attitude="guarded")
    _, match = max(topical, key=lambda entry: (entry[1].confronted, entry[0]))
    return SuspectDecision(
        segments=(DialogueSegment(kind="claim", id=match.id),),
        attitude="guarded" if match.kind == "cover_story" else "neutral",
    )


class Inquiry(Model):
    suspect_id: SuspectID
    question: Question
    presented_ids: Annotated[list[ID], Field(max_length=8)]


class InvestigationBatch(Model):
    locks: Annotated[list[UnlockRequest], Field(max_length=2)]
    interviews: Annotated[list[Inquiry], Field(max_length=8)]


class InvestigationSnapshot(Model):
    batches: tuple[InvestigationBatch, ...] = Field(max_length=MAX_BATCHES)
    verdict_input: str = Field(max_length=100_000)


class Finding(Model):
    citations: Annotated[list[ID], Field(min_length=1, max_length=9)]
    deduction: Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=500)]


class CriticVerdict(Model):
    issue: Literal["none", "physical_giveaway", "contradiction", "unreachable", "ambiguous", "unconvincing"]
    theory: Theory | None
    who: Finding | None
    how: Finding | None
    why: Finding | None


class NarrativeCriticVerdict(CriticVerdict):
    narrative: NarrativeReview


@dataclass
class CriticInvestigation:
    """Own an unregistered session. Only the returned observations enter the model context."""
    _session: GameSession
    batches: list[InvestigationBatch] = field(default_factory=list)
    transcript: list[dict] = field(default_factory=list)

    def opening(self) -> str:
        """Batch the initial room tour and all visible props, including available lock hints."""
        initial = self._session.view()
        locks = []
        for room in initial.rooms:
            self._session.move(room.id)
            for prop in initial.objects:
                if prop.room_id != room.id:
                    continue
                if prop.unlocked:
                    self._session.inspect(prop.id)
                elif prop.puzzle_id:
                    locks.append({
                        "id": prop.puzzle_id, "room": room.name, "prop": prop.name,
                        "hint": self._session.hint(prop.puzzle_id).hint,
                    })
        return json.dumps({
            "title": initial.title, "briefing": initial.briefing, "alibi": initial.player_alibi,
            "rooms": [item.model_dump() for item in initial.rooms],
            "suspects": [item.model_dump() for item in initial.characters],
            "methods": [item.model_dump() for item in initial.methods],
            "motives": [item.model_dump() for item in initial.motives],
            "locks": locks,
            "evidence": [item.model_dump() for item in self._session.view().evidence],
        }, ensure_ascii=False)

    def batch(self, locks: list[UnlockRequest], interviews: list[Inquiry]) -> str:
        if len(self.batches) >= MAX_BATCHES:
            return '{"status":"Investigation batch limit reached."}'
        self.batches.append(InvestigationBatch(locks=locks, interviews=interviews))
        initial = self._session.view()
        evidence_ids = {item.id for item in initial.evidence}
        claims = {item.id: item for item in initial.claims}
        feedback = []
        lock_objects = {obj.puzzle_id: obj for obj in initial.objects if obj.puzzle_id}
        for attempt in locks:
            prop = lock_objects.get(attempt.puzzle_id)
            if prop is None:
                feedback.append("Choose a lock from the survey.")
                continue
            try:
                self._session.move(prop.room_id)
                self._session.unlock(attempt)
                self._session.inspect(prop.id)
                feedback.append(f"Inspected {prop.name}.")
            except GameError as error:
                feedback.append(str(error))
        for inquiry in interviews:
            cited = inquiry.presented_ids
            if len(cited) != len(set(cited)) or not set(cited) <= evidence_ids | claims.keys():
                feedback.append("Present distinct references from a previous investigation result.")
                continue
            request = InterrogateRequest(
                suspect_id=inquiry.suspect_id, question=inquiry.question,
                presented_evidence_ids=[item for item in cited if item in evidence_ids],
                presented_claim_ids=[item for item in cited if item in claims],
            )
            revision, context = self._session.suspect_context(request)
            turn = self._session.apply_decision(request, simulate_witness(context), revision)
            feedback.append({"suspect_id": turn.suspect_id, "reply": turn.reply, "claim_ids": turn.claim_ids})
        view = self._session.view()
        result = {
            "evidence": [item.model_dump() for item in view.evidence if item.id not in evidence_ids],
            "claims": [item.model_dump() for item in view.claims if item != claims.get(item.id)],
            "feedback": feedback,
        }
        self.transcript.append({"questions": [item.model_dump() for item in interviews], "observations": result})
        return json.dumps(result, ensure_ascii=False)


@function_tool(failure_error_function=None)
async def investigate(
    ctx: RunContextWrapper[CriticInvestigation],
    locks: Annotated[list[UnlockRequest], Field(max_length=2)],
    interviews: Annotated[list[Inquiry], Field(max_length=8)],
) -> str:
    """Try up to two lock codes and ask up to eight targeted questions in one batch.

    Use the survey to solve combinations. A lock attempt also inspects the unlocked object.
    Present evidence or statement IDs returned in the survey or an earlier batch.
    Questions should name the clue and ask about a specific incident. Use empty arrays
    where no lock or interview is needed.
    """
    return investigate_observed(ctx.context, locks, interviews)
