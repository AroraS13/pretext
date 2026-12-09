"""Mock Vertex ADC and HTTP responses for offline SDK integration tests."""

from collections import deque

import httpx
import pytest

SIGNATURE = "b2ZmbGluZQ=="


@pytest.fixture
def vertex_http(monkeypatch):
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    for name in ("PRETEXT_MODEL", "PRETEXT_CRITIC_MODEL", "PRETEXT_VERTEX_LOCATION", "VERTEXAI_API_BASE"):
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
