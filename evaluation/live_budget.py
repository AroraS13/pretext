"""Reserve Vertex evaluation exposure at every SDK model request."""

from dataclasses import dataclass

from agents import Model, ModelSettings
from agents.usage import Usage
from pretext_agents.generation_runtime import GenerationBudgetExceeded

from pretext_agents.model import VERTEX_GEMINI_35_MODELS

# Published context bound for both models. This includes schemas, tool results,
# and repeated history without relying on an estimate of LiteLLM's payload.
INPUT_TOKEN_RESERVATION = 1_048_576
MAX_VERTEX_OUTPUT_TOKENS = 65_536


def require_budgeted_model(model: Model) -> None:
    if getattr(model, "model", None) not in VERTEX_GEMINI_35_MODELS:
        raise ValueError("Live evaluation requires the course Gemini 3.5 Vertex model IDs")


@dataclass
class LiveBudget:
    max_calls: int
    max_tokens: int | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    calls_started: int = 0
    input_tokens_reserved_or_spent: int = 0
    output_tokens_reserved_or_spent: int = 0
    denied: int = 0
    accounting_failed: bool = False

    @property
    def tokens_reserved_or_spent(self) -> int:
        return self.input_tokens_reserved_or_spent + self.output_tokens_reserved_or_spent

    def reserve(self, output_limit: int) -> None:
        next_input = self.input_tokens_reserved_or_spent + INPUT_TOKEN_RESERVATION
        next_output = self.output_tokens_reserved_or_spent + output_limit
        if (
            self.accounting_failed
            or self.calls_started >= self.max_calls
            or (self.max_input_tokens is not None and next_input > self.max_input_tokens)
            or (self.max_output_tokens is not None and next_output > self.max_output_tokens)
            or (self.max_tokens is not None and next_input + next_output > self.max_tokens)
        ):
            self.denied += 1
            raise GenerationBudgetExceeded("Live evaluation budget exhausted")
        self.calls_started += 1
        self.input_tokens_reserved_or_spent = next_input
        self.output_tokens_reserved_or_spent = next_output

    def settle(self, output_limit: int, usage: Usage) -> None:
        if (
            usage.requests > 1
            or usage.input_tokens > INPUT_TOKEN_RESERVATION
            or usage.output_tokens > output_limit
            or usage.total_tokens > INPUT_TOKEN_RESERVATION + output_limit
        ):
            self.accounting_failed = True
            raise GenerationBudgetExceeded("Reported usage exceeded the live evaluation reservation")
        # Only refund when both parts of the provider total are accounted for.
        # Failed, canceled, and unreported calls keep their full reservations.
        if (
            usage.requests == 1
            and usage.input_tokens > 0
            and usage.output_tokens > 0
            and usage.total_tokens == usage.input_tokens + usage.output_tokens
        ):
            self.input_tokens_reserved_or_spent -= INPUT_TOKEN_RESERVATION - usage.input_tokens
            self.output_tokens_reserved_or_spent -= output_limit - usage.output_tokens


class BudgetedModel(Model):
    def __init__(self, model: Model, budget: LiveBudget):
        self.model = model
        self.budget = budget

    async def get_response(self, system_instructions, input, model_settings: ModelSettings, *args, **kwargs):
        # Vertex maxOutputTokens covers response and thinking tokens. Use the
        # limit that this request actually sends through the LiteLLM adapter.
        output_limit = model_settings.max_tokens
        if output_limit is None or not 1 <= output_limit <= MAX_VERTEX_OUTPUT_TOKENS:
            raise ValueError("Live evaluation requires a bounded model output limit")
        self.budget.reserve(output_limit)
        response = await self.model.get_response(system_instructions, input, model_settings, *args, **kwargs)
        self.budget.settle(output_limit, response.usage)
        return response

    def stream_response(self, *args, **kwargs):
        raise RuntimeError("Live evaluation only supports non-streaming runs")
