"""Run the V2 SDK flow through the pinned Vertex adapter using fake HTTP and ADC."""

import asyncio
import json
from random import Random

import httpx
import pytest

from alibi.v2.engine import GameSession
from alibi_agents.model import FLASH_LITE_MODEL, FLASH_MODEL
from alibi_agents.v2_critic import CriticInvestigation, NarrativeCriticVerdict
from alibi_agents.v2_generation import EXTENDED_TIMEOUTS, MAX_OUTPUT, SYNCHRONOUS_TIMEOUTS
from alibi_agents.v2_generation_creative import compile_creative
from alibi_agents.v2_generation_draft import MysteryDraft
from alibi_agents.v2_generation_writer import (
    GenerationFidelityVerdict, PresentationOverlay, apply_overlay, fact_packets,
)
from evaluation.live_budget import INPUT_TOKEN_RESERVATION, BudgetedModel, LiveBudget
from evaluation.v2_generation_creative_fixtures import DRAFTS, mock_fidelity, mock_writer_edits, walkthrough
from evaluation.v2_generation_eval import compare_writers, live_eval, main
from evaluation.v2_generation_fixtures import investigation_steps
from evaluation.v2_narrative_fixtures import mock_narrative_verdict
from test_generation_vertex import vertex_http, vertex_reply


def replies_for(case, premise):
    packets = fact_packets(case)
    edits = mock_writer_edits([packet.model_dump() for packet in packets])
    candidate = apply_overlay(case, packets, PresentationOverlay(edits=edits))
    survey = json.loads(CriticInvestigation(GameSession(candidate)).opening())
    gold = walkthrough(premise)
    steps = investigation_steps(gold, survey, mock_narrative_verdict(gold.verdict(), survey))
    return [json.dumps({"edits": edits}), json.dumps(mock_fidelity(edits)), *steps]


@pytest.mark.parametrize(("critic_model", "timeouts", "stage_seconds", "provider_seconds"), [
    (FLASH_MODEL, SYNCHRONOUS_TIMEOUTS, (14, 18, 13, 25), (13, 17, 12, 12)),
    (FLASH_LITE_MODEL, EXTENDED_TIMEOUTS, (30, 40, 30, 50), (29, 39, 29, 49)),
])
def test_v2_structured_generation_and_batched_critic_use_verified_vertex_route(
    monkeypatch, vertex_http, critic_model, timeouts, stage_seconds, provider_seconds,
):
    requests, auth_providers, replies = vertex_http
    monkeypatch.setenv("ALIBI_V2_CRITIC_MODEL", critic_model)
    monkeypatch.setenv("ALIBI_V2_WRITER_MODEL", FLASH_LITE_MODEL)
    monkeypatch.setenv("ALIBI_V2_VERIFIER_MODEL", FLASH_MODEL)
    monkeypatch.setenv("ALIBI_V2_GENERATOR_MODEL", FLASH_MODEL)
    monkeypatch.setattr("alibi_agents.v2_generation.SystemRandom", lambda: Random(9))
    premise = DRAFTS[0]
    case = compile_creative(premise, Random(9))
    replies.extend(map(vertex_reply, [premise.model_dump_json(), *replies_for(case, premise)]))

    sdk_settings = []
    original_response = BudgetedModel.get_response

    async def capture_settings(self, system_instructions, input, model_settings, *args, **kwargs):
        sdk_settings.append(model_settings)
        return await original_response(self, system_instructions, input, model_settings, *args, **kwargs)

    monkeypatch.setattr(BudgetedModel, "get_response", capture_settings)
    report = asyncio.run(live_eval(1, LiveBudget(6, INPUT_TOKEN_RESERVATION + 5000), timeouts=timeouts))
    assert report["generated"] == 1 and report["budget"]["calls_started"] == len(requests) == 6
    assert report["budget"]["input_tokens_reserved_or_spent"] == 78
    assert report["budget"]["output_tokens_reserved_or_spent"] == 42
    assert auth_providers == ["vertex_ai"] * 6 and not replies
    assert report["runs"][0]["calls_started"] == 6
    assert report["timeouts"]["deadline"] == timeouts.deadline
    for metric, seconds, provider in zip(report["runs"][0]["stages"], stage_seconds, provider_seconds, strict=True):
        assert seconds - 0.5 < metric["timeout_seconds"] <= seconds
        assert seconds - 0.5 < metric["sdk_timeout_seconds"] <= seconds
        assert metric["provider_timeout_seconds"] == provider
        assert metric["timeout_boundary"] is None
    assert all(report["runs"][0]["attempts"][0][key] == "pass" for key in ("fidelity", "logic", "narrative"))

    expected = [
        ("generator", FLASH_MODEL, MysteryDraft),
        ("writer", FLASH_LITE_MODEL, PresentationOverlay),
        ("verifier", FLASH_MODEL, GenerationFidelityVerdict),
        *(("critic", critic_model, NarrativeCriticVerdict),) * 3,
    ]
    for index, (request, (role, model, schema)) in enumerate(zip(requests, expected, strict=True)):
        assert request.url.host == "aiplatform.googleapis.com"
        assert request.url.path.endswith(f"/{model.rsplit('/', 1)[-1]}:generateContent")
        stage_index = min(index, 3)
        assert request.extensions["timeout"]["read"] == provider_seconds[stage_index]
        settings = sdk_settings[index]
        assert stage_seconds[stage_index] - 0.5 < settings.timeout <= stage_seconds[stage_index]
        assert settings.retry.max_retries == 0 and settings.extra_args["num_retries"] == 0
        body = json.loads(request.content)
        config = body["generationConfig"]
        assert set(config["response_json_schema"]["properties"]) == set(schema.model_fields)
        assert config["max_output_tokens"] == MAX_OUTPUT[role]
        assert config["thinkingConfig"] == {"thinkingLevel": "MINIMAL" if role == "generator" else "LOW"}
        payload = json.dumps(body["contents"], ensure_ascii=False)
        assert case.crime.reconstruction not in payload
        if role == "critic":
            assert [item["name"] for tool in body["tools"] for item in tool["function_declarations"]] == ["investigate"]
            if index == 3:
                assert "display_trace" not in payload and "objection_account" not in payload
            if index == 4:
                assert "display_trace" in payload and "objection_account" not in payload
            if index == 5:
                assert "objection_account" in payload
        if role == "writer":
            assert "display_trace" not in payload and premise.exposure not in payload
        if role == "verifier":
            assert "display_trace" not in payload and "archive_letter" not in payload


@pytest.mark.parametrize("calls,tokens", [(1, 2 * INPUT_TOKEN_RESERVATION),
                                        (10, INPUT_TOKEN_RESERVATION + MAX_OUTPUT["generator"])])
def test_v2_live_eval_denies_unreserved_requests(vertex_http, calls, tokens):
    requests, _, replies = vertex_http
    replies.append(vertex_reply(DRAFTS[0].model_dump_json()))
    report = asyncio.run(live_eval(4, LiveBudget(calls, tokens), timeouts=EXTENDED_TIMEOUTS))
    assert len(requests) == report["budget"]["calls_started"] == 1
    assert report["budget"]["denied"] == 1
    assert report["generated"] == 0 and len(report["runs"]) == 1
    assert report["runs"][0]["source"] == "fallback"


def test_writer_comparison_reuses_identical_authorized_payload(vertex_http, tmp_path):
    requests, _, replies = vertex_http
    premise = DRAFTS[0]
    case = compile_creative(premise, Random(36))
    steps = replies_for(case, premise)
    replies.extend(map(vertex_reply, [premise.model_dump_json(), *steps, *steps]))
    report = asyncio.run(compare_writers(LiveBudget(15, INPUT_TOKEN_RESERVATION + 6000),
                                         timeouts=EXTENDED_TIMEOUTS, output_dir=tmp_path,
                                         rates={FLASH_LITE_MODEL: [1, 3], FLASH_MODEL: [2, 4]}))
    assert report["budget"]["calls_started"] == len(requests) == 11
    assert {run["writer"] for run in report["runs"]} == {FLASH_LITE_MODEL, FLASH_MODEL}
    assert all(run["source"] == "generated" for run in report["runs"])
    assert all(run["stages"][0]["estimated_reported_cost_usd"] > 0 for run in report["runs"])
    assert (tmp_path / "arm-A.json").is_file() and (tmp_path / "arm-B.json").is_file()
    first, second = (json.loads(requests[index].content) for index in (1, 6))
    assert first["contents"] == second["contents"]
    assert first["generationConfig"] == second["generationConfig"]
    assert requests[1].url.path != requests[6].url.path


def test_extended_architect_timeout_preserves_unsettled_reservation(monkeypatch, caplog, capsys, vertex_http, tmp_path):
    requests, _, _ = vertex_http
    private = "PRIVATE_TIMEOUT_DETAILS"

    async def timeout(self, request, **kwargs):
        requests.append(request)
        raise httpx.ReadTimeout(private, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", timeout)
    case_path = tmp_path / "case.json"
    monkeypatch.setattr("sys.argv", [
        "v2_generation_eval", "--live", "--samples", "1", "--timeout-profile", "extended",
        "--deadline", "150", "--max-calls", "16", "--max-tokens", "1200000", "--save-case", str(case_path),
    ])
    assert main() == 1
    report = json.loads(capsys.readouterr().out)
    run = report["runs"][0]
    assert run["source"] == "fallback" and run["calls_started"] == len(requests) == 1
    assert requests[0].extensions["timeout"]["read"] == 29
    assert run["attempts"][0]["compilation"] == "not_run"
    assert report["budget"]["input_tokens_reserved_or_spent"] == INPUT_TOKEN_RESERVATION
    assert report["budget"]["output_tokens_reserved_or_spent"] == MAX_OUTPUT["generator"]
    stage, = run["stages"]
    assert stage["reason"] == "timeout"
    assert stage["timeout_boundary"] == "provider"
    assert not stage["requests"] and not stage["input_tokens"] and not stage["output_tokens"]
    assert not case_path.exists()
    assert private not in json.dumps(report) and private not in caplog.text
