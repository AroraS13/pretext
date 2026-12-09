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
    ModelTimeoutError,
    OutputGuardrailTripwireTriggered,
)
from agents.retry import ModelRetrySettings
from pydantic import BaseModel, ValidationError

from pretext.v2.contracts import InterviewFailure, InterviewRuntimeError, InterviewUsage
from pretext.v2.interview_budget import active_budget
from pretext.v2.interview_diagnostics import diagnose
from pretext.v2.interview_limits import active_interview, active_stage_deadline
from pretext_agents.model import MODEL_TIMEOUT_ERRORS, model_for
from pretext_agents.provider_errors import provider_failure

Context = TypeVar("Context", bound=BaseModel)
Output = TypeVar("Output", bound=BaseModel)
Stage = Literal["suspect", "verifier", "director"]
logger = logging.getLogger(__name__)


class ProviderTimeout(Exception):
    """The SDK returned a timeout independently of our stage deadline."""


def numeric_usage(usage) -> InterviewUsage:
    return InterviewUsage(
        requests=usage.requests,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
    )


# Normal calls finish in seconds, so a first attempt that stalls is abandoned to leave room for one retry.
FIRST_ATTEMPT_SECONDS = {"suspect": 8, "verifier": 6}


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
    """One bounded SDK turn, with at most one retry after a timeout inside the same stage deadline."""
    first = FIRST_ATTEMPT_SECONDS.get(stage)
    attempt = active_interview.get()
    stage_limit = getattr(attempt.limits, stage) if attempt and stage != "director" else timeout
    started = monotonic()
    try:
        return await _attempt(stage, template, context, output_type, model=model, timeout=timeout,
                              max_output_tokens=max_output_tokens, timeout_cap=first)
    except InterviewRuntimeError as error:
        remaining = stage_limit - (monotonic() - started)
        if first is None or error.failure.code != "timeout" or remaining <= 0:
            raise
        diagnose("retry", stage=stage, boundary=error.failure.timeout_boundary)
        return await _attempt(stage, template, context, output_type, model=model, timeout=timeout,
                              max_output_tokens=max_output_tokens, timeout_cap=remaining)


async def _attempt(
    stage: Stage,
    template: Agent[Context],
    context: Context,
    output_type: type[Output],
    *,
    model: Model | None,
    timeout: float,
    max_output_tokens: int,
    timeout_cap: float | None = None,
) -> Output:
    started = monotonic()
    budget = active_budget.get()
    attempt = active_interview.get()
    attempt_id = attempt.id if attempt else "-"
    if attempt and stage != "director":
        timeout = getattr(attempt.limits, stage)
    if timeout_cap is not None:
        timeout = min(timeout, timeout_cap)
    deadline = started + timeout
    route_deadline = active_stage_deadline.get()
    if route_deadline is not None:
        deadline = min(deadline, route_deadline)
    measured = None
    timeout_boundary = None

    async def request():
        try:
            if budget is not None:
                budget.reserve(max_output_tokens)
            return await Runner.run(
                agent, packet, context=context, max_turns=1,
                run_config=RunConfig(tracing_disabled=True, trace_include_sensitive_data=False),
            )
        except ModelTimeoutError:
            raise
        except MODEL_TIMEOUT_ERRORS:
            raise ProviderTimeout() from None

    try:
        role = {"suspect": "v2_suspect", "verifier": "v2_verifier", "director": "director"}[stage]
        selected_model, settings = model_for(role, model=model)
        packet = context.model_dump_json()
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        provider_timeout = min(remaining, max(0.001, remaining - 1))
        settings.max_tokens = max_output_tokens
        settings.timeout = remaining
        settings.retry = ModelRetrySettings(max_retries=0)
        settings.extra_args = {
            **(settings.extra_args or {}),
            "timeout": provider_timeout,
            "num_retries": 0,
            "max_retries": 0,
        }
        agent = template.clone(model=selected_model, model_settings=settings)
        result = await asyncio.wait_for(request(), timeout=max(0, deadline - monotonic()))
        measured = result.context_wrapper.usage
        output = output_type.model_validate(result.final_output)
    except InterviewRuntimeError as error:
        failure = error.failure
    except asyncio.CancelledError:
        logger.info("v2_agent stage=%s code=cancelled elapsed_ms=%d usage=None attempt=%s",
                    stage, round((monotonic() - started) * 1000), attempt_id)
        raise
    except Exception as error:
        # The SDK exception can contain the full input and output. Extract only
        # numeric usage from completed responses. Cancellation must propagate.
        if isinstance(error, AgentsException) and error.run_data is not None and error.run_data.raw_responses:
            measured = error.run_data.context_wrapper.usage
        if isinstance(error, ProviderTimeout):
            code = "timeout"
            timeout_boundary = "provider"
        elif isinstance(error, (TimeoutError, ModelTimeoutError)):
            code = "timeout"
            timeout_boundary = "stage"
        elif isinstance(error, OutputGuardrailTripwireTriggered):
            code = "guardrail_rejected"
        elif isinstance(error, MaxTurnsExceeded):
            code = "turn_limit"
        elif isinstance(error, (ModelBehaviorError, ModelRefusalError, ValidationError)):
            code = "invalid_output"
        else:
            code = "unavailable"
        failure = InterviewFailure(code=code, usage=numeric_usage(measured) if measured is not None else None,
                                   timeout_boundary=timeout_boundary,
                                   provider_category=provider_failure(error) if code == "unavailable" else None)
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
            "v2_agent stage=%s status=completed elapsed_ms=%d requests=%d input_tokens=%d output_tokens=%d attempt=%s",
            stage, round((monotonic() - started) * 1000),
            usage.requests, usage.input_tokens, usage.output_tokens, attempt_id,
        )
        return output

    logger.warning(
        "v2_agent stage=%s code=%s elapsed_ms=%d usage=%s attempt=%s timeout_boundary=%s provider_category=%s",
        stage, failure.code, round((monotonic() - started) * 1000),
        usage.model_dump() if usage is not None else None, attempt_id, failure.timeout_boundary, failure.provider_category,
    )
    raise InterviewRuntimeError(failure) from None
