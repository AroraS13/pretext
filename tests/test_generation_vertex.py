"""Exercise the pinned LiteLLM Vertex route with fake ADC and HTTP responses."""

import asyncio
import json
from collections import deque
from dataclasses import replace

import httpx
import pytest

from alibi.contracts import CaseDraft, CriticVerdict
from alibi_agents.generation_runtime import generation_model
from evaluation import generation_eval
from evaluation.generation_fake import FIXTURES, draft_script, investigation, verdict
from evaluation.live_budget import LiveBudget

SIGNATURE = "b2ZmbGluZQ=="


@pytest.fixture
def vertex_http(monkeypatch):
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    for name in ("ALIBI_MODEL", "ALIBI_CRITIC_MODEL", "ALIBI_VERTEX_LOCATION", "VERTEXAI_API_BASE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "fallback-project")
    monkeypatch.setenv("VERTEXAI_PROJECT", "offline-course-project")
    monkeypatch.setenv("VERTEXAI_LOCATION", "global")
    from litellm.llms.vertex_ai.vertex_llm_base import VertexBase

    requests, auth_providers, responses = [], [], deque()

    async def fake_auth(self, credentials, project_id, custom_llm_provider):
        assert project_id == "offline-course-project"
        auth_providers.append(custom_llm_provider)
        return "fake-access-token", project_id

    async def fake_send(self, request, **kwargs):
        requests.append(request)
        status, body = responses.popleft()
        return httpx.Response(status, json=body, request=request)

    def unexpected_sync_http(*args, **kwargs):
        pytest.fail("Unexpected synchronous HTTP request in offline test")

    monkeypatch.setattr(VertexBase, "_ensure_access_token_async", fake_auth)
    monkeypatch.setattr(httpx.AsyncClient, "send", fake_send)
    monkeypatch.setattr(httpx.Client, "send", unexpected_sync_http)
    return requests, auth_providers, responses


def vertex_reply(step):
    if isinstance(step, tuple):
        name, args = step
        part = {"functionCall": {"name": name, "args": args}, "thoughtSignature": SIGNATURE}
    else:
        part = {"text": step}
    return 200, {
        "candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 13, "candidatesTokenCount": 7, "totalTokenCount": 20},
    }


def test_real_litellm_routing_serializes_tools_schemas_and_limits(vertex_http, capsys):
    requests, auth_providers, responses = vertex_http
    fixture = FIXTURES["gold"][0]
    steps = draft_script(fixture["draft"]) + investigation(fixture["expected_code"], verdict(fixture["expected_culprit"]))
    responses.extend(map(vertex_reply, steps))
    report = asyncio.run(generation_eval.live_eval(1, LiveBudget(12, 1_250_000), diagnostics=True))
    assert report["reviewed_generation_success"]["count"] == 1
    assert report["budget"]["calls_started"] == len(requests) == 12
    assert report["budget"]["tokens_reserved_or_spent"] == 240
    assert report["diagnostics"] == []
    assert auth_providers == ["vertex_ai"] * 12
    assert "Provider List" not in capsys.readouterr().out

    for index, request in enumerate(requests):
        generator = index < 2
        model = "gemini-3.5-flash-lite" if generator else "gemini-3.5-flash"
        schema = CaseDraft if generator else CriticVerdict
        assert request.url.host == "aiplatform.googleapis.com"
        assert request.url.path == f"/v1/projects/offline-course-project/locations/global/publishers/google/models/{model}:generateContent"
        assert request.extensions["timeout"]["read"] == 25
        body = json.loads(request.content)
        config = body["generationConfig"]
        assert config["max_output_tokens"] == 1024
        assert config["response_mime_type"] == "application/json"
        assert set(config["response_json_schema"]["properties"]) == set(schema.model_fields)
        assert config["thinkingConfig"] == {"thinkingLevel": "MINIMAL" if generator else "LOW"}
        assert body["tools"]

    followup = json.loads(requests[1].content)
    parts = [part for message in followup["contents"] for part in message["parts"]]
    assert any(part.get("thoughtSignature") == SIGNATURE for part in parts)
    assert any("function_response" in part for part in parts)


def test_original_reasoning_parameter_reproduces_failure_before_vertex(monkeypatch, vertex_http):
    requests, auth_providers, _ = vertex_http

    def original_settings(role):
        model, settings = generation_model(role)
        extra_args = {**settings.extra_args, "reasoning_effort": "minimal"}
        del extra_args["extra_body"]
        return model, replace(settings, extra_args=extra_args)

    monkeypatch.setattr(generation_eval, "generation_model", original_settings)
    report = asyncio.run(generation_eval.live_eval(1, LiveBudget(2, 1_250_000), diagnostics=True))
    assert report["diagnostics"] == [{"role": "generator", "category": "unsupported_parameter", "status_code": 400}]
    assert report["budget"]["calls_started"] == 1
    assert report["sdk_reported_usage"]["generator"]["requests"] == 0
    assert report["sdk_reported_usage"]["critic"]["runs"] == 0
    assert not auth_providers and not requests


@pytest.mark.parametrize("diagnostics", [False, True])
def test_provider_error_diagnostics_are_opt_in_and_redacted(vertex_http, diagnostics, capsys):
    requests, _, responses = vertex_http
    private = "PRIVATE_TEST_CREDENTIAL_OR_CASE_CONTENT"
    responses.append((403, {"error": {"code": 403, "message": private, "status": "PERMISSION_DENIED"}}))
    report = asyncio.run(generation_eval.live_eval(1, LiveBudget(2, 1_250_000), diagnostics=diagnostics))
    assert report["fallback_rate"]["count"] == 1
    assert report["budget"]["calls_started"] == len(requests) == 1
    assert report["budget"]["tokens_reserved_or_spent"] == generation_eval.CALL_TOKEN_RESERVATION
    if diagnostics:
        assert report["diagnostics"] == [{"role": "generator", "category": "permission_denied", "status_code": 403}]
    else:
        assert "diagnostics" not in report
    assert private not in json.dumps(report)
    captured = capsys.readouterr()
    assert private not in captured.out + captured.err
