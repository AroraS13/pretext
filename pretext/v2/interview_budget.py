"""Server-only accounting for character requests in one game session."""

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
from typing import Literal

from pretext.v2.contracts import InterviewFailure, InterviewRuntimeError, InterviewUsage

# Reserve a bounded input ceiling per started request. The largest interview packet the engine can build is
# about 5K tokens (tests/test_v2_interview_budget.py), so this leaves wide headroom and fails closed if a
# request is ever larger. Unknown or canceled call usage retains the whole reservation. Known usage releases space.
INPUT_RESERVATION = 32_768
SESSION_CALLS = 80
SESSION_INPUT_TOKENS = SESSION_CALLS * INPUT_RESERVATION
SESSION_OUTPUT_TOKENS = 65_536
SUSPECT_OUTPUT_TOKENS = 768
VERIFIER_OUTPUT_TOKENS = 320


class CharacterBudget:
    def __init__(self, max_calls=SESSION_CALLS, max_input=SESSION_INPUT_TOKENS, max_output=SESSION_OUTPUT_TOKENS):
        self.max_calls = max_calls
        self.max_input = max_input
        self.max_output = max_output
        self.calls = 0
        self.input = 0
        self.output = 0
        self.in_interview = False
        self.suspended = False
        self._lock = Lock()

    def _fits(self, calls: int, output: int) -> bool:
        return (
            not self.suspended
            and self.calls + calls <= self.max_calls
            and self.input + calls * INPUT_RESERVATION <= self.max_input
            and self.output + output <= self.max_output
        )

    def begin_interview(self, *, metered: bool) -> Literal["admitted", "busy", "budget_exhausted"]:
        with self._lock:
            if self.in_interview:
                return "busy"
            if metered and not self._fits(2, SUSPECT_OUTPUT_TOKENS + VERIFIER_OUTPUT_TOKENS):
                return "budget_exhausted"
            self.in_interview = True
            return "admitted"

    def end_interview(self) -> None:
        with self._lock:
            self.in_interview = False

    def reserve(self, output: int) -> None:
        with self._lock:
            if not self._fits(1, output):
                raise InterviewRuntimeError(InterviewFailure(code="budget_exhausted"))
            self.calls += 1
            self.input += INPUT_RESERVATION
            self.output += output

    def settle(self, output: int, usage: InterviewUsage, total_tokens: int) -> None:
        with self._lock:
            if (usage.requests > 1 or usage.input_tokens > INPUT_RESERVATION or usage.output_tokens > output
                    or total_tokens > INPUT_RESERVATION + output):
                self.suspended = True
                raise InterviewRuntimeError(InterviewFailure(code="budget_exhausted", usage=usage))
            if (usage.requests == 1 and usage.input_tokens > 0 and usage.output_tokens > 0
                    and total_tokens == usage.input_tokens + usage.output_tokens):
                self.input -= INPUT_RESERVATION - usage.input_tokens
                self.output -= output - usage.output_tokens


active_budget: ContextVar[CharacterBudget | None] = ContextVar("v2_character_budget", default=None)


@contextmanager
def meter_characters(budget: CharacterBudget):
    token = active_budget.set(budget)
    try:
        yield
    finally:
        active_budget.reset(token)
