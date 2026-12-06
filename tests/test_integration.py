"""Play a reviewed case through the merged routes with a mocked provider."""

import asyncio
import json
from functools import partial

import pytest
from agents import ModelSettings
from agents.usage import Usage
from fastapi.testclient import TestClient

import app as application
from alibi.engine import SessionStore
from alibi_agents import generation_routes, suspect, suspect_routes
from alibi_agents.generation_pipeline import generate_case
from evaluation.generation_fake import FIXTURES, REQUIRED, ScriptedModel, ScriptedRuns, draft_script, investigation, verdict
from evaluation.live_budget import INPUT_TOKEN_RESERVATION, MAX_VERTEX_OUTPUT_TOKENS, BudgetedModel, LiveBudget


def test_generated_case_with_interrogation_through_closure(monkeypatch):
    fixture = next(entry for entry in FIXTURES["gold"] if entry["expected_code"].startswith("0"))
    culprit = fixture["expected_culprit"]
    code = fixture["expected_code"]
    generator = ScriptedRuns(
        generator=[draft_script(fixture["draft"])],
        critic=[investigation(code, verdict(culprit))],
    )
    interview_steps = []
    for choice in ("secret", "access", "access"):
        interview_steps.extend([("read_interview", {}), json.dumps({"testimony_id": choice, "tone": "guarded"})])
    interviews = ScriptedModel(interview_steps)
    store = SessionStore()
    for module in (application, generation_routes, suspect_routes):
        monkeypatch.setattr(module, "store", store)
    monkeypatch.setattr(generation_routes, "generate_case", partial(generate_case, generator))
    monkeypatch.setattr(suspect_routes, "run_interrogation", partial(suspect.run_interrogation, model=interviews))

    with TestClient(application.app) as client:
        response = client.post("/api/sessions/generated")
        assert response.status_code == 200
        start = response.json()
        assert start["source"] == "generated"
        base = f"/api/sessions/{start['session_id']}"

        def play(action, body, status=200):
            reply = client.post(f"{base}/{action}", json=body)
            assert reply.status_code == status, reply.text
            return reply.json()

        play("inspect", {"object_id": "display_case"})
        play("move", {"room_id": "security"})
        play("inspect", {"object_id": "access_register"})
        request = {"suspect_id": culprit, "question": "Was your credential active?", "presented_evidence_ids": ["access_log"]}
        play("interrogate", request, status=502)
        assert client.get(base).json()["testimony"] == []
        admission = play("interrogate", request)["testimony"]
        assert admission["testimony_id"] == "access"
        recall = play("interrogate", {
            "suspect_id": culprit, "question": "What did you just admit about your credential?",
        })
        assert recall["testimony"]["response"] == admission["response"]
        assert len(recall["view"]["testimony"]) == 2

        play("move", {"room_id": "library"})
        catalog = play("inspect", {"object_id": "catalog_card"})
        assert code in next(item["text"] for item in catalog["evidence"] if item["id"] == "safe_hint")
        play("move", {"room_id": "study"})
        play("unlock", {"code": code})
        view = play("inspect", {"object_id": "safe"})
        assert view["result"] is None
        assert all(key not in view for key in ("culprit_id", "safe_code", "knowledge"))
        result = play("accuse", {"suspect_id": culprit, "evidence_ids": REQUIRED})
        assert result["result"]["correct"] is True
        assert result["result"]["culprit_id"] == culprit
        play("interrogate", request, status=400)
        assert len(interviews.requests) == 6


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
