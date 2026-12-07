"""Bounded, redacted SDK execution for the V2 interview and event stages."""
import asyncio
import logging
from time import monotonic
from typing import Literal, TypeVar

from agents import Agent, Model, RunConfig, Runner
from agents.exceptions import (
    AgentsException,
    MaxTurnsExceeded,
    ModelBehaviorError,
    ModelRefusalError,
    OutputGuardrailTripwireTriggered,
)
from agents.retry import ModelRetrySettings
from pydantic import BaseModel, ValidationError

from alibi.v2.contracts import InterviewFailure, InterviewRuntimeError, InterviewUsage
from alibi.v2.interview_budget import active_budget
from alibi_agents.model import MODEL_TIMEOUT_ERRORS, model_for

Context = TypeVar("Context", bound=BaseModel)
Output = TypeVar("Output", bound=BaseModel)
Stage = Literal["suspect", "verifier", "director"]
logger = logging.getLogger(__name__)


def numeric_usage(usage) -> InterviewUsage:
    return InterviewUsage(
        requests=usage.requests,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
    )


async def run_structured(
    stage: Stage,
    template: Agent[Context],
    context: Context,
    output_type: type[Output],
    *,
    model: Model | None,
    timeout: float,
    max_output_tokens: int,
) -> Output:
    started = monotonic()
    budget = active_budget.get()
    measured = None
    try:
        selected_model, settings = model_for("suspect", model=model)
        settings.max_tokens = max_output_tokens
        settings.retry = ModelRetrySettings(max_retries=0)
        settings.extra_args = {
            **(settings.extra_args or {}),
            "timeout": timeout,
            "num_retries": 0,
            "max_retries": 0,
        }
        agent = template.clone(model=selected_model, model_settings=settings)
        packet = context.model_dump_json()
        if budget is not None:
            budget.reserve(max_output_tokens)
        result = await asyncio.wait_for(
            Runner.run(
                agent,
                packet,
                context=context,
                max_turns=1,
                run_config=RunConfig(tracing_disabled=True, trace_include_sensitive_data=False),
            ),
            timeout=timeout,
        )
        measured = result.context_wrapper.usage
        output = output_type.model_validate(result.final_output)
    except InterviewRuntimeError as error:
        failure = error.failure
    except Exception as error:
        # The SDK exception can contain the full input and output. Extract only
        # numeric usage from completed responses. Cancellation must propagate.
        if isinstance(error, AgentsException) and error.run_data is not None and error.run_data.raw_responses:
            measured = error.run_data.context_wrapper.usage
        if isinstance(error, MODEL_TIMEOUT_ERRORS):
            code = "timeout"
        elif isinstance(error, OutputGuardrailTripwireTriggered):
            code = "guardrail_rejected"
        elif isinstance(error, MaxTurnsExceeded):
            code = "turn_limit"
        elif isinstance(error, (ModelBehaviorError, ModelRefusalError, ValidationError)):
            code = "invalid_output"
        else:
            code = "unavailable"
        failure = InterviewFailure(code=code, usage=numeric_usage(measured) if measured is not None else None)
    else:
        failure = None

    usage = numeric_usage(measured) if measured is not None else None
    if budget is not None and usage is not None:
        try:
            budget.settle(max_output_tokens, usage, measured.total_tokens)
        except InterviewRuntimeError as error:
            failure = error.failure

    if failure is None:
        logger.info(
            "v2_agent stage=%s status=completed elapsed_ms=%d requests=%d input_tokens=%d output_tokens=%d",
            stage, round((monotonic() - started) * 1000),
            usage.requests, usage.input_tokens, usage.output_tokens,
        )
        return output

    logger.warning(
        "v2_agent stage=%s code=%s elapsed_ms=%d usage=%s",
        stage, failure.code, round((monotonic() - started) * 1000),
        usage.model_dump() if usage is not None else None,
    )
    raise InterviewRuntimeError(failure)
