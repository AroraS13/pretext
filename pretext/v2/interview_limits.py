"""Server-side deadlines and log correlation for one character request."""
from contextvars import ContextVar
from dataclasses import dataclass

from pretext.config import getenv


@dataclass(frozen=True)
class InterviewDeadlines:
    suspect: float = 18
    verifier: float = 15
    overall: float = 35

    @classmethod
    def from_env(cls):
        limits = cls(
            suspect=float(getenv("PRETEXT_V2_SUSPECT_TIMEOUT", "18")),
            verifier=float(getenv("PRETEXT_V2_VERIFIER_TIMEOUT", "15")),
            overall=float(getenv("PRETEXT_V2_INTERVIEW_TIMEOUT", "35")),
        )
        if not (2 <= limits.suspect and 2 <= limits.verifier
                and limits.suspect + limits.verifier + 2 <= limits.overall <= 60):
            raise ValueError("Interview stages need at least 2 seconds each and 2 seconds of overall headroom. "
                             "The overall deadline cannot exceed 60 seconds.")
        return limits


@dataclass(frozen=True)
class InterviewAttempt:
    id: str
    limits: InterviewDeadlines


active_interview: ContextVar[InterviewAttempt | None] = ContextVar("v2_interview_attempt", default=None)
active_stage_deadline: ContextVar[float | None] = ContextVar("v2_interview_stage_deadline", default=None)
DIRECTOR_STAGE_SECONDS = 8
