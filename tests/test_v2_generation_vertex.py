"""Run the V2 SDK flow through the pinned Vertex adapter using fake HTTP and ADC."""

import asyncio
import json
from random import Random

import pytest

from alibi.v2.engine import GameSession
from alibi_agents.model import FLASH_LITE_MODEL, FLASH_MODEL
from alibi_agents.v2_critic import CriticInvestigation, NarrativeCriticVerdict
from alibi_agents.v2_generation import MAX_OUTPUT
from alibi_agents.v2_generation_case import SCENARIO_BRIEFS, MysteryDraft, compile_mystery
from evaluation.live_budget import INPUT_TOKEN_RESERVATION, LiveBudget
from evaluation.v2_generation_eval import live_eval
from evaluation.v2_generation_fixtures import GOLD, draft, investigation_steps
from evaluation.v2_narrative_fixtures import mock_narrative_verdict
from test_generation_vertex import vertex_http, vertex_reply


@pytest.mark.parametrize("critic_model", [FLASH_MODEL, FLASH_LITE_MODEL])
def test_v2_structured_generation_and_batched_critic_use_verified_vertex_route(
    monkeypatch, vertex_http, critic_model,
):
    requests, auth_providers, replies = vertex_http
    monkeypatch.setenv("ALIBI_CRITIC_MODEL", critic_model)
    monkeypatch.setattr("alibi_agents.v2_generation.SystemRandom", lambda: Random(9))

    selection = draft("wren_clock")
    rng = Random(9)
    rng.shuffle(list(SCENARIO_BRIEFS))
    case = compile_mystery(selection, rng)
    survey = json.loads(CriticInvestigation(GameSession(case)).opening())
    gold = GOLD["wren_clock"]
    steps = investigation_steps(gold, survey, mock_narrative_verdict(gold.verdict(), survey))
    replies.extend(map(vertex_reply, [selection.model_dump_json(), *steps]))

    report = asyncio.run(live_eval(1, LiveBudget(4, INPUT_TOKEN_RESERVATION + 5000)))
    assert report["generated"] == 1 and report["budget"]["calls_started"] == len(requests) == 4
    assert report["budget"]["input_tokens_reserved_or_spent"] == 52
    assert report["budget"]["output_tokens_reserved_or_spent"] == 28
    assert auth_providers == ["vertex_ai"] * 4
    assert not replies

    for index, request in enumerate(requests):
        role = "generator" if index == 0 else "critic"
        model = FLASH_LITE_MODEL if index == 0 else critic_model
        assert request.url.host == "aiplatform.googleapis.com"
        assert request.url.path.endswith(f"/{model.rsplit('/', 1)[-1]}:generateContent")
        assert request.extensions["timeout"]["read"] == (9 if index == 0 else 10)
        body = json.loads(request.content)
        config = body["generationConfig"]
        schema = MysteryDraft if index == 0 else NarrativeCriticVerdict
        assert set(config["response_json_schema"]["properties"]) == set(schema.model_fields)
        assert config["max_output_tokens"] == MAX_OUTPUT[role]
        assert config["thinkingConfig"] == {"thinkingLevel": "MINIMAL" if index == 0 else "LOW"}
        if index:
            assert [item["name"] for tool in body["tools"] for item in tool["function_declarations"]] == ["investigate"]
            payload = json.dumps(body["contents"], ensure_ascii=False)
            assert case.crime.reconstruction not in payload
            assert "The exhibits list says it is original." not in payload
            if index == 1:
                assert "lift_strip" not in payload and "sender_account" not in payload
            if index == 2:
                assert "lift_strip" in payload and "sender_account" not in payload
            if index == 3:
                assert "sender_account" in payload


@pytest.mark.parametrize("calls,tokens", [(1, 2 * INPUT_TOKEN_RESERVATION), (10, INPUT_TOKEN_RESERVATION + 384)])
def test_v2_live_eval_denies_unreserved_requests(vertex_http, calls, tokens):
    requests, _, replies = vertex_http
    replies.append(vertex_reply(draft("winter_prism").model_dump_json()))
    report = asyncio.run(live_eval(4, LiveBudget(calls, tokens)))
    assert len(requests) == report["budget"]["calls_started"] == 1
    assert report["budget"]["denied"] == 1
    assert report["generated"] == 0 and len(report["runs"]) == 1
    assert report["runs"][0]["source"] == "fallback"
