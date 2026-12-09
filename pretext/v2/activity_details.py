"""Public, bounded metadata for the expandable activity entries."""

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from pretext.v2.contracts import SuspectID


class Reason(str, Enum):
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    INTERRUPTED = "interrupted"
    INVALID_OUTPUT = "invalid_output"
    GUARDRAIL_REJECTED = "guardrail_rejected"
    TURN_LIMIT = "turn_limit"
    BUDGET_EXHAUSTED = "budget_exhausted"
    PROVIDER_RATE_LIMIT = "provider_rate_limit"
    BUSY = "busy"
    STALE = "stale"
    SELECTION = "selection"
    CLAIM_MISMATCH = "claim_mismatch"
    VERIFICATION_REQUIRED = "verification_required"
    UNSUPPORTED_ASSERTION = "unsupported_assertion"
    UNAUTHORIZED_DISCLOSURE = "unauthorized_disclosure"
    CONTRADICTION = "contradiction"
    FALSE_ADMISSION = "false_admission"
    OFF_TOPIC = "off_topic"
    UNCERTAIN = "uncertain"
    CANONICAL_ANSWER = "canonical_answer"
    INVALID_CASE = "invalid_case"
    DRAFT_REJECTED = "draft_rejected"
    PRESENTATION_REJECTED = "presentation_rejected"
    FACTUAL_REVIEW = "factual_review"
    CRITIC_PROOF = "critic_proof"
    CRITIC_MISMATCH = "critic_mismatch"
    NARRATIVE_QUALITY = "narrative_quality"
    BATCH_LIMIT = "batch_limit"
    NO_DIRECTOR_OPTION = "no_director_option"
    DIRECTOR_OPTION_REJECTED = "director_option_rejected"
    GENERATION_DISABLED = "generation_disabled"
    GENERATION_FALLBACK = "generation_fallback"


def safe_reason(code: str | None, default: Reason) -> Reason:
    try:
        return Reason(code)
    except ValueError:
        return default


Count = Annotated[int, Field(strict=True, ge=0, le=1000)]
TimeoutAt = Literal["provider", "stage", "route", "sdk_request", "model_request", "pipeline_deadline", "stage_deadline"]


class Details(BaseModel):
    """The feed accepts public cast selectors, counters, and fixed diagnostics only."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    character: SuspectID | None = None
    evidence_supplied: Count | None = None
    casebook_evidence: Count | None = None
    history_turns: Count | None = None
    prior_questions: Count | None = None
    statements_supplied: Count | None = None
    turn: Annotated[int, Field(strict=True, ge=1, le=2**53 - 1)] | None = None
    # One-based positions in the append-only public GameView.claims list.
    new_testimony: tuple[Count, ...] | None = Field(default=None, max_length=4)
    retractions: Count | None = None
    added_evidence: Count | None = None
    added_challenges: Count | None = None
    batch: Count | None = None
    locks_requested: Count | None = None
    interviews_requested: Count | None = None
    evidence_returned: Count | None = None
    statements_updated: Count | None = None
    edits_accepted: Count | None = None
    edits_discarded: Count | None = None
    reason: Reason | None = None
    timeout_at: TimeoutAt | None = None
