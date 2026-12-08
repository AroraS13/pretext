"""Player-scoped investigation for an independent V2 critic."""

import json
import re
from dataclasses import dataclass, field
from typing import Annotated, Literal

from agents import ModelBehaviorError, RunContextWrapper, function_tool
from pydantic import Field, StringConstraints, ValidationError

from alibi.v2.contracts import (
    ID, DialogueSegment, InterrogateRequest, Model, Question, SuspectContext, SuspectDecision, SuspectID, Theory,
    UnlockRequest,
)
from alibi.v2.engine import GameError, GameSession
from alibi_agents.v2_generation_activity import investigate_observed
from alibi_agents.v2_generation_draft import DraftProblem
from alibi_agents.v2_generation_vertex import ReviewOutputSchema
from alibi_agents.v2_narrative_review import COVERAGE_CONSTRAINT, REVISION_CONSTRAINT, NarrativeNote, NarrativeReview

MAX_BATCHES = 4
CITATION_MIN, CITATION_MAX = 1, 9
DEDUCTION_MIN, DEDUCTION_MAX = 12, 500
ID_CONSTRAINT = "Use a 1–48 character ID starting with a lowercase ASCII letter, followed by lowercase letters, digits or underscores"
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
    citations: Annotated[list[ID], Field(min_length=CITATION_MIN, max_length=CITATION_MAX)]
    deduction: Annotated[str, StringConstraints(strip_whitespace=True, min_length=DEDUCTION_MIN, max_length=DEDUCTION_MAX)]


class CriticVerdict(Model):
    issue: Literal["none", "physical_giveaway", "contradiction", "unreachable", "ambiguous", "unconvincing"]
    theory: Theory | None
    who: Finding | None
    how: Finding | None
    why: Finding | None


class NarrativeCriticVerdict(CriticVerdict):
    narrative: NarrativeReview


class InvalidCriticVerdict(ModelBehaviorError):
    """The final filing failed format or public-reference validation."""


_VERDICT_FIELDS = set().union(*(model.model_fields for model in (
    NarrativeCriticVerdict, Theory, Finding, NarrativeReview, NarrativeNote,
)))
_VERDICT_CONSTRAINTS = {
    "missing": "Include this required field",
    "extra_forbidden": "Remove unrecognized fields from this object",
    "string_type": "Supply a JSON string",
    "model_type": "Supply a JSON object with the required fields",
    "list_type": "Supply a JSON array",
    "string_pattern_mismatch": ID_CONSTRAINT,
}


def critic_problems(error: ValidationError) -> tuple[DraftProblem, ...]:
    problems = []
    for item in error.errors(include_input=False, include_url=False)[:8]:
        code = item["type"]
        if code == "json_invalid":
            problems.append(DraftProblem("schema_parsing", "verdict", "Return one complete JSON object"))
            continue
        location = item["loc"][:-1] if code == "extra_forbidden" else item["loc"]
        path = ""
        for part in location:
            if isinstance(part, int):
                path += f"[item {part + 1}]"
            elif part in _VERDICT_FIELDS:
                path += ("." if path else "") + part
            else:
                break
        context = item.get("ctx", {})
        constraint = _VERDICT_CONSTRAINTS.get(code, "Use the required schema type")
        category = "field_constraint"
        if code == "narrative_revision":
            path += ".revision"
            constraint = REVISION_CONSTRAINT
            category = "cross_field_validation"
        elif code == "narrative_coverage" or (path == "narrative.notes" and code in {"too_short", "too_long"}):
            path = "narrative.notes"
            constraint = COVERAGE_CONSTRAINT
            category = "cross_field_validation"
        elif code in {"too_short", "too_long"} and path.endswith(".citations"):
            constraint = f"Supply {CITATION_MIN}–{CITATION_MAX} distinct citation IDs per finding"
        elif code == "string_too_short":
            constraint = f"Use at least {context['min_length']} characters after trimming"
        elif code == "string_too_long":
            constraint = f"Use at most {context['max_length']} characters after trimming"
        elif code == "literal_error":
            constraint = f"Use one of the permitted values: {context['expected']}"
        problems.append(DraftProblem(category, path or "verdict", constraint))
    return tuple(problems)


class CriticOutputSchema(ReviewOutputSchema):
    def __init__(self):
        super().__init__(NarrativeCriticVerdict)
        self.problems: tuple[DraftProblem, ...] = ()

    def validate_json(self, json_str: str) -> NarrativeCriticVerdict:
        try:
            verdict = NarrativeCriticVerdict.model_validate_json(json_str, strict=True)
        except ValidationError as error:
            self.problems = critic_problems(error)
        else:
            # Five notes are readable in legacy payloads, but cannot pass a live review.
            if len(verdict.narrative.notes) == 6:
                return verdict
            self.problems = (DraftProblem("cross_field_validation", "narrative.notes", COVERAGE_CONSTRAINT),)
        raise InvalidCriticVerdict("Critic verdict failed local validation") from None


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
