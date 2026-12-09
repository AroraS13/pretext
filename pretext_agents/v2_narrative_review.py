"""Grounded editorial feedback for the player-scoped detective critic."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from pretext.v2.contracts import ID, GameView, Model

Criterion = Literal["opening", "characters", "prose", "investigation", "fairness", "causality"]
EXCERPT_MIN, EXCERPT_MAX = 3, 120
NOTE_MIN, NOTE_MAX = 12, 240
COVERAGE_CONSTRAINT = "Supply exactly six notes, one for each of opening, characters, prose, investigation, fairness and causality"
REVISION_CONSTRAINT = f"Set revision to null for strength. Supply a {NOTE_MIN}–{NOTE_MAX} character revision for polish or blocking"

NARRATIVE_RUBRIC = f"""Separately review the presentation under each of these six criteria:
- opening: The briefing makes the crime and the player's stake clear, gives a reason to act now,
  and puts the estate's atmosphere and history to work in the present mystery.
- characters: Distinct voices, believable relationships, personal stakes, and secrets give at least
  two people credible motives. Innocent red herrings have understandable causes and resolutions.
- prose: Clear, connected sentences and paragraphs explain unfamiliar objects and terms where needed.
  A receipt can be terse; a letter should sound like its writer, dialogue like its speaker, and a
  photograph, clipping or physical observation like something a player could actually find or see.
  Flag fragments or jargon when they obscure meaning, rather than counting short sentences.
- investigation: A discovery invites a specific next question or action. Historical material earns
  its place by changing what the present crime means. Evidence and testimony combine to earn
  revelations that change a plausible theory, rather than providing disconnected facts.
- fairness: Look for credible alternatives until corroboration, conclusions the player must draw,
  and clues with enough context even if found in a different legal order. Consider other orders
  without claiming to have played them. Flag premature certainty and deductions stated for the player.
- causality: The physical exhibit and archive must identify the same artifact and establish a
  specific, conflicting ownership entry. The transaction record must show what discovering the
  discrepancy changes and what concrete benefit the culprit loses. Require documentary support for
  each link; an objection or confession alone is not proof. Mark blocking if any link is absent,
  contradictory, or supported only by testimony. Anchor this note to discovered evidence, never a statement.

The required narrative object contains only notes. {COVERAGE_CONSTRAINT}. Every note requires
criterion, impact, reference, excerpt, observation and revision. Only revision can be null.
Use the strongest concrete example. Set reference to title, briefing, alibi, a room ID (name or
description), a suspect ID (introduction), a discovered evidence ID (title or text), or a recorded
statement ID. Use a discovered evidence ID for causality. Copy a contiguous, case-sensitive excerpt
of {EXCERPT_MIN}–{EXCERPT_MAX} characters from a single field at that reference, preserving internal
whitespace and punctuation. For missing context, quote where the player needed it. Use {NOTE_MIN}–{NOTE_MAX}
characters for observation and describe the effect on the player. The text limits apply after trimming.
Set impact to strength when satisfactory, polish for a localized weakness, or blocking when the
writing materially undermines comprehension, motivation, deduction, or fairness. {REVISION_CONSTRAINT}.
For a weakness, give a specific revision that preserves facts and gates. Aim for one short sentence
per observation and revision. A narrative blocker can accompany a fully supported filing. Assess visible
coherence here; you do not have an authoritative comparison text for a factual fidelity verdict."""


class NarrativeNote(Model):
    criterion: Criterion
    impact: Literal["strength", "polish", "blocking"]
    reference: ID
    excerpt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=EXCERPT_MIN, max_length=EXCERPT_MAX)]
    observation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=NOTE_MIN, max_length=NOTE_MAX)]
    revision: Annotated[str, StringConstraints(strip_whitespace=True, min_length=NOTE_MIN, max_length=NOTE_MAX)] | None

    @model_validator(mode="after")
    def require_revision_for_weakness(self):
        if (self.impact == "strength") != (self.revision is None):
            raise PydanticCustomError("narrative_revision", REVISION_CONSTRAINT)
        return self


class NarrativeReview(Model):
    notes: Annotated[list[NarrativeNote], Field(min_length=5, max_length=6)]

    @model_validator(mode="after")
    def cover_each_criterion(self):
        criteria = {note.criterion for note in self.notes}
        legacy = {"opening", "characters", "prose", "investigation", "fairness"}
        if not (criteria == legacy and len(self.notes) == 5
                or criteria == legacy | {"causality"} and len(self.notes) == 6):
            raise PydanticCustomError("narrative_coverage", COVERAGE_CONSTRAINT)
        return self


NarrativeFailure = Literal["invalid_review", "narrative_quality"]


def narrative_anchor_issues(view: GameView, review: NarrativeReview) -> list[tuple[str, str]]:
    """Describe invalid anchors using only positions and fixed constraints."""
    sources = [("title", view.title), ("briefing", view.briefing), ("alibi", view.player_alibi)]
    sources.extend((room.id, text) for room in view.rooms for text in (room.name, room.description))
    sources.extend((person.id, person.introduction) for person in view.characters)
    sources.extend((item.id, text) for item in view.evidence for text in (item.title, item.text))
    sources.extend((item.id, item.text) for item in view.claims)
    evidence_ids = {item.id for item in view.evidence}
    issues = []
    for index, note in enumerate(review.notes, 1):
        path = f"narrative.notes[item {index}]"
        if note.criterion == "causality" and note.reference not in evidence_ids:
            issues.append((f"{path}.reference", "Use a discovered evidence ID for the causality note"))
        elif not any(note.reference == ref for ref, _ in sources):
            issues.append((f"{path}.reference", "Use a reference present in the survey or investigation transcript"))
        elif not any(note.reference == ref and note.excerpt in text for ref, text in sources):
            issues.append((f"{path}.excerpt", "Copy an exact, case-sensitive substring from the referenced passage"))
    if not any(note.criterion == "causality" for note in review.notes):
        issues.append(("narrative.notes", COVERAGE_CONSTRAINT))
    return issues


def review_narrative(view: GameView, review: NarrativeReview) -> NarrativeFailure | None:
    if narrative_anchor_issues(view, review):
        return "invalid_review"
    if any(note.impact == "blocking" for note in review.notes):
        return "narrative_quality"
    return None
