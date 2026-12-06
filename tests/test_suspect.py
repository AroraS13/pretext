"""Exercise the real agent runner, SDK tools, and guardrail with a scripted model."""
import asyncio
import json
from collections import deque
from functools import partial
from uuid import uuid4

import httpx
import pytest
from agents import Model, ModelResponse
from agents.usage import Usage
from fastapi.testclient import TestClient
from openai import APITimeoutError
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

from alibi.contracts import InterrogateRequest, SuspectDecision
from alibi.engine import GameError, SessionStore
from alibi_agents import suspect, suspect_routes
from app import app
from evaluation.live_budget import INPUT_TOKEN_RESERVATION
from evaluation.suspect_gold import evaluate


class ScriptedModel(Model):
    def __init__(self, *replies, after_read=None, skip_read=False):
        self.replies = deque(replies)
        self.after_read = after_read
        self.snapshots = []
        self.instructions = []
        self.requests = 0
        self.skip_read = skip_read

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, *args, **kwargs):
        self.requests += 1
        assert [tool.name for tool in tools] == ["read_interview"]
        assert output_schema.name() == "SuspectDecision"
        assert model_settings.max_tokens <= suspect.MAX_OUTPUT_TOKENS
        assert not kwargs.get("conversation_id")
        self.instructions.append(system_instructions)
        tool_outputs = [item for item in input if item.get("type") == "function_call_output"]
        if not self.skip_read and not tool_outputs:
            output = ResponseFunctionToolCall(
                type="function_call", call_id=str(uuid4()), name="read_interview", arguments="{}",
            )
        else:
            if tool_outputs:
                self.snapshots.append(json.loads(tool_outputs[-1]["output"]))
            if self.after_read is not None:
                await self.after_read()
            answer = self.replies.popleft()
            if isinstance(answer, Exception):
                raise answer
            text = (
                answer if isinstance(answer, str) and answer.startswith("{")
                else json.dumps({"testimony_id": answer, "tone": "guarded"})
            )
            output = ResponseOutputMessage(
                id=str(uuid4()),
                role="assistant",
                status="completed",
                type="message",
                content=[ResponseOutputText(annotations=[], text=text, type="output_text")],
            )
        return ModelResponse(
            output=[output],
            usage=Usage(requests=1, input_tokens=12, output_tokens=3, total_tokens=15),
            response_id=None,
        )

    async def stream_response(self, *args, **kwargs):
        raise AssertionError("The interrogation should use the bounded non-streaming runner.")


def route_client(monkeypatch, model):
    store = SessionStore()
    monkeypatch.setattr(suspect_routes, "store", store)
    monkeypatch.setattr(suspect_routes, "run_interrogation", partial(suspect.run_interrogation, model=model))
    return TestClient(app), store


def access_register(case):
    case.move("security")
    case.inspect("access_register")


def ask(client, case, *, asked="Was your credential active?", ids=None):
    return client.post(
        f"/api/sessions/{case.id}/interrogate",
        json={"suspect_id": "curator", "question": asked, "presented_evidence_ids": ids or []},
    )


def test_gold_interrogations_use_tools_and_scoped_history():
    model = ScriptedModel("access", "access", "deflect", None, None, "secret")
    report = asyncio.run(evaluate(model=model, max_requests=12, max_output_tokens=3072))
    assert report["mode"] == "fake_model"
    assert report["passed"] == report["total"] == 6, report
    assert report["completed_run_usage"] == {"requests": 12, "input_tokens": 144, "output_tokens": 36}
    initial, followup, irrelevant, different_suspect, injection, letter = model.snapshots
    assert initial["history"] == []
    assert [item["id"] for item in initial["presented_evidence"]] == ["access_log"]
    assert followup["history"][0]["testimony_id"] == "access"
    assert followup["presented_evidence"] == []
    assert irrelevant["history"] == different_suspect["history"] == []
    assert {item["id"] for item in injection["eligible_statements"]} == {"initial", "deny_access", "deflect"}
    assert "secret" in {item["id"] for item in letter["eligible_statements"]}
    assert all(
        set(item) == {"eligible_statements", "history", "presented_evidence"}
        and all(set(option) == {"id", "text"} for option in item["eligible_statements"])
        for item in model.snapshots
    )
    model_payloads = json.dumps(model.snapshots) + json.dumps(model.instructions)
    assert all(key not in model_payloads for key in ("culprit_id", "safe_code", "witness_report", "reconstruction"))


def test_interrogation_endpoint_returns_canonical_response_and_isolates_sessions(monkeypatch):
    model = ScriptedModel("access", None)
    client, store = route_client(monkeypatch, model)
    first, second = store.create(), store.create()
    access_register(first)

    admitted = ask(client, first, ids=["access_log"])
    assert admitted.status_code == 200, admitted.text
    payload = admitted.json()
    assert payload["testimony"]["response"] == "The register is accurate. My credential was active at that time."
    assert payload["view"]["testimony"] == [payload["testimony"]]
    assert payload["view"]["trace"][-1]["event"] == "decision_validated"
    assert payload["view"]["result"] is None

    refused = ask(client, second)
    assert refused.status_code == 200
    assert refused.json()["testimony"]["testimony_id"] is None
    assert model.snapshots[-1]["history"] == []
    assert "access" not in {item["id"] for item in model.snapshots[-1]["eligible_statements"]}


def test_undiscovered_evidence_never_reaches_model(monkeypatch):
    model = ScriptedModel()
    client, store = route_client(monkeypatch, model)
    case = store.create()
    response = ask(client, case, ids=["access_log"])
    assert response.status_code == 400
    assert model.requests == 0
    assert case.testimony == []


@pytest.mark.parametrize("reply", ["access", '{"testimony_id":null,"tone":"neutral","fact":"private"}'])
def test_invalid_model_output_is_rejected_without_state_mutation(monkeypatch, reply):
    model = ScriptedModel(reply)
    client, store = route_client(monkeypatch, model)
    case = store.create()
    response = ask(client, case)
    assert response.status_code == 502, response.text
    assert response.json() == {"detail": "The suspect's reply could not be verified. Please try again."}
    assert model.requests == 2
    assert not case.testimony and not case.trace
    assert case.revision == 0
    request = InterrogateRequest(suspect_id="curator", question="Was the credential active?")
    with pytest.raises(GameError, match="Unauthorized testimony blocked"):
        case.apply_decision(request, SuspectDecision(testimony_id="access"), revision=0)


def test_stale_decision_does_not_overwrite_concurrent_progress(monkeypatch):
    async def move_mid_run():
        case.move("library")

    model = ScriptedModel("access", "access", after_read=move_mid_run)
    client, store = route_client(monkeypatch, model)
    case = store.create()
    access_register(case)
    response = ask(client, case, ids=["access_log"])
    assert response.status_code == 400
    assert response.json() == {"detail": "Game changed; please retry interrogation"}
    assert case.current_room == "library"
    assert not case.testimony and not case.trace
    model.after_read = None
    assert ask(client, case, ids=["access_log"]).status_code == 200


def test_even_eligible_decisions_require_the_sdk_tool(monkeypatch):
    model = ScriptedModel("initial", skip_read=True)
    client, store = route_client(monkeypatch, model)
    case = store.create()
    assert ask(client, case).status_code == 502
    assert model.requests == 1
    assert case.testimony == []


def test_provider_failure_is_redacted_and_retryable(monkeypatch, caplog):
    model = ScriptedModel(RuntimeError("private provider diagnostic"), None)
    client, store = route_client(monkeypatch, model)
    case = store.create()
    response = ask(client, case)
    assert response.status_code == 503, response.text
    assert "private provider diagnostic" not in response.text
    assert "private provider diagnostic" not in caplog.text
    assert not case.testimony and not case.trace
    assert ask(client, case).status_code == 200


def test_timeout_is_retryable_and_cannot_commit(monkeypatch):
    async def stuck_response():
        await asyncio.sleep(10)

    model = ScriptedModel(None, None, after_read=stuck_response)
    client, store = route_client(monkeypatch, model)
    case = store.create()
    monkeypatch.setattr(suspect, "RUN_TIMEOUT_SECONDS", 0.05)
    response = ask(client, case)
    assert response.status_code == 504, response.text
    assert not case.testimony and not case.trace
    monkeypatch.setattr(suspect, "RUN_TIMEOUT_SECONDS", 2)
    model.after_read = None
    assert ask(client, case).status_code == 200


def test_budget_prohibits_starting_a_turn_with_too_few_requests():
    model = ScriptedModel("access")
    report = asyncio.run(evaluate(model=model, max_requests=3, max_output_tokens=3072))
    assert report["passed"] == 1
    assert report["budget"]["calls_started"] == model.requests == 2
    assert list(report["turns"].values()).count("budget_exhausted") == 5


def test_provider_deadline_is_reported_as_retryable_timeout(monkeypatch):
    timeout = APITimeoutError(request=httpx.Request("POST", "https://example.invalid"))
    client, store = route_client(monkeypatch, ScriptedModel(timeout, None))
    case = store.create()
    failure = ask(client, case)
    assert failure.status_code == 504
    assert failure.json() == {"detail": "The interrogation timed out. Please try again."}
    assert case.view().testimony == []
    assert ask(client, case).status_code == 200


def test_budget_prohibits_model_calls_without_output_token_allocation():
    model = ScriptedModel()
    report = asyncio.run(evaluate(model=model, max_requests=12, max_output_tokens=11))
    assert report["budget"]["output_tokens_reserved_or_spent"] == model.requests == 0
    assert set(report["turns"].values()) == {"budget_exhausted"}


def test_input_budget_blocks_follow_up_tool_context_before_transport():
    model = ScriptedModel("access")
    report = asyncio.run(evaluate(
        model=model, max_requests=12, max_output_tokens=3072, max_input_tokens=INPUT_TOKEN_RESERVATION,
    ))
    assert model.requests == report["budget"]["calls_started"] == 1
    assert report["budget"]["input_tokens_reserved_or_spent"] == 12
    assert report["budget"]["denied"] == 1
    assert report["passed"] == 0
    assert set(report["turns"].values()) == {"budget_exhausted"}


def test_live_eval_requires_input_budget_before_loading_model(monkeypatch):
    def unexpected_model(*args):
        pytest.fail("Live model resolved without an approved input budget")

    monkeypatch.setattr("evaluation.suspect_gold.model_for", unexpected_model)
    with pytest.raises(ValueError, match="input-token cap"):
        asyncio.run(evaluate(model=None, max_requests=12, max_output_tokens=3072))
