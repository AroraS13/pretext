"""SDK run limits and redacted usage for Lane A."""

from dataclasses import dataclass, replace
from time import monotonic
from typing import Callable, TypeVar

from agents import Agent, Model, ModelSettings, RunConfig, RunContextWrapper, Runner

from alibi.contracts import PublicTrace
from alibi_agents.model import model_for

Context = TypeVar("Context")
ModelFactory = Callable[[str], tuple[Model, ModelSettings]]
MAX_OUTPUT_TOKENS = 1024


@dataclass(frozen=True)
class RunUsage:
    role: str
    requests: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    duration_ms: int


def generation_model(role: str) -> tuple[Model, ModelSettings]:
    model, settings = model_for(role)
    return model, replace(settings, max_tokens=MAX_OUTPUT_TOKENS)


async def run_agent(
    agent: Agent[Context],
    prompt: str,
    context: Context,
    *,
    role: str,
    max_turns: int,
    usage: list[RunUsage],
    trace: list[PublicTrace],
):
    wrapper = RunContextWrapper(context=context)
    started = monotonic()
    try:
        return await Runner.run(
            agent,
            prompt,
            context=wrapper,
            max_turns=max_turns,
            run_config=RunConfig(tracing_disabled=True, trace_include_sensitive_data=False),
        )
    finally:
        totals = wrapper.usage
        run = RunUsage(
            role,
            totals.requests,
            totals.input_tokens,
            totals.output_tokens,
            totals.total_tokens,
            round((monotonic() - started) * 1000),
        )
        usage.append(run)
        trace.append(PublicTrace(
            role=role,
            event="run_usage",
            detail=(
                f"SDK-reported requests {run.requests}, input tokens {run.input_tokens}, "
                f"output tokens {run.output_tokens}, total tokens {run.total_tokens}, "
                f"duration {run.duration_ms} ms"
            ),
        ))
