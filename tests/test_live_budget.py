"""Regression coverage for the evaluation budget shared by the active agent flows."""

import asyncio

import pytest
from agents import ModelSettings
from agents.usage import Usage

from evaluation.generation_fake import ScriptedModel
from evaluation.live_budget import INPUT_TOKEN_RESERVATION, MAX_VERTEX_OUTPUT_TOKENS, BudgetedModel, LiveBudget

OUTPUT_LIMIT = 1024
CALL_TOKEN_RESERVATION = INPUT_TOKEN_RESERVATION + OUTPUT_LIMIT


@pytest.mark.parametrize("limit, tokens", [(1, CALL_TOKEN_RESERVATION + 100), (2, CALL_TOKEN_RESERVATION)])
def test_live_budget_stops_before_next_sdk_model_call(limit, tokens):
    scripts = ScriptedModel(["{}", "{}"])
    budget = LiveBudget(limit, tokens)
    model = BudgetedModel(scripts, budget)

    async def call_twice():
        args = (None, [], ModelSettings(max_tokens=OUTPUT_LIMIT), [], None, [], None)
        await model.get_response(*args)
        with pytest.raises(RuntimeError, match="budget exhausted"):
            await model.get_response(*args)

    asyncio.run(call_twice())
    assert len(scripts.requests) == budget.calls_started == 1
    assert budget.tokens_reserved_or_spent == 15
    assert budget.denied == 1


def test_live_budget_keeps_reservation_when_provider_call_fails():
    budget = LiveBudget(2, CALL_TOKEN_RESERVATION)
    model = BudgetedModel(ScriptedModel([RuntimeError("no provider response")]), budget)
    with pytest.raises(RuntimeError, match="no provider response"):
        settings = ModelSettings(max_tokens=OUTPUT_LIMIT)
        asyncio.run(model.get_response(None, [], settings, [], None, [], None))
    assert budget.tokens_reserved_or_spent == CALL_TOKEN_RESERVATION
    with pytest.raises(RuntimeError, match="budget exhausted"):
        budget.reserve(OUTPUT_LIMIT)


@pytest.mark.parametrize("usage", [
    Usage(requests=1),
    Usage(requests=1, input_tokens=10, output_tokens=5, total_tokens=17),
])
def test_live_budget_retains_full_reservation_for_incomplete_usage(usage):
    budget = LiveBudget(2, max_input_tokens=INPUT_TOKEN_RESERVATION)
    budget.reserve(256)
    budget.settle(256, usage)
    assert budget.tokens_reserved_or_spent == INPUT_TOKEN_RESERVATION + 256
    with pytest.raises(RuntimeError, match="budget exhausted"):
        budget.reserve(256)


def test_live_budget_halts_after_usage_exceeds_reservation():
    budget = LiveBudget(2, max_input_tokens=2 * INPUT_TOKEN_RESERVATION)
    budget.reserve(256)
    with pytest.raises(RuntimeError, match="exceeded"):
        budget.settle(256, Usage(requests=1, input_tokens=10, output_tokens=257, total_tokens=267))
    assert budget.accounting_failed
    with pytest.raises(RuntimeError, match="budget exhausted"):
        budget.reserve(256)


@pytest.mark.parametrize("max_tokens", [None, 0, MAX_VERTEX_OUTPUT_TOKENS + 1])
def test_live_budget_rejects_unbounded_model_settings(max_tokens):
    transport = ScriptedModel([])
    model = BudgetedModel(transport, LiveBudget(2, max_input_tokens=INPUT_TOKEN_RESERVATION))
    with pytest.raises(ValueError, match="bounded model output"):
        asyncio.run(model.get_response(None, [], ModelSettings(max_tokens=max_tokens), [], None, [], None))
    assert not transport.requests
