import asyncio
import json
from functools import partial
from threading import Event

import pytest
from agents import ModelSettings
from fastapi.testclient import TestClient

from alibi.cases import validate_case
from alibi.contracts import CaseDraft, CriticVerdict, InterrogateRequest, SuspectDecision
from alibi.engine import GameSession, store
from alibi_agents import generation_routes
from alibi_agents.generation_pipeline import generate_case
from alibi_agents.generation_runtime import MAX_OUTPUT_TOKENS
from alibi_agents.suspect import MAX_OUTPUT_TOKENS as SUSPECT_OUTPUT_TOKENS, run_interrogation
from app import app
from evaluation.generation_eval import CALL_TOKEN_RESERVATION, offline_eval
from evaluation.generation_fake import (
    FIXTURES, REQUIRED, ScriptedModel, ScriptedRuns, draft_script, investigation, verdict,
)
from evaluation.live_budget import BudgetedModel, LiveBudget

GOLD = FIXTURES["gold"]
FIRST, SECOND = GOLD[:2]


def solve_script(fixture):
    return investigation(fixture["expected_code"], verdict(fixture["expected_culprit"]))


def events(report):
    return [entry.event for entry in report.trace]


@pytest.mark.parametrize("fixture", GOLD, ids=[entry["expected_culprit"] for entry in GOLD])
def test_generated_gold_case_through_api(monkeypatch, fixture):
    scripts = ScriptedRuns(
        generator=[draft_script(fixture["draft"])], critic=[solve_script(fixture)],
    )
    monkeypatch.setattr(generation_routes, "generate_case", partial(generate_case, scripts))
    client = TestClient(app)
    registered = set(store.sessions)
    response = client.post("/api/sessions/generated")
    assert response.status_code == 200
    view = response.json()
    session_id = view["session_id"]
    assert set(store.sessions) - registered == {session_id}
    assert view["source"] == "generated"
    assert view["evidence"] == []
    assert view["result"] is None
    assert view["current_room"] == "gallery"
    assert not view["safe_unlocked"]
    assert set(entry["event"] for entry in view["trace"]) >= {"template_read", "review_passed"}
    for private_key in ("culprit_id", "safe_code", "knowledge", "reconstruction", "candidates"):
        assert f'"{private_key}"' not in response.text
    assert fixture["expected_code"] not in view["briefing"]

    session = store.get(session_id)
    assert session.case.safe_code == fixture["expected_code"]
    candidate_sets = [set(clue.candidates) for clue in session.case.evidence if clue.candidates]
    assert len(candidate_sets) == 2
    assert set.intersection(*candidate_sets) == {fixture["expected_culprit"]}
    assert session.case.motive == fixture["draft"]["motive"]

    def play(action, body, status=200):
        response = client.post(f"/api/sessions/{session_id}/{action}", json=body)
        assert response.status_code == status
        return response.json()

    play("inspect", {"object_id": "display_case"})
    play("move", {"room_id": "security"})
    play("inspect", {"object_id": "access_register"})
    play("move", {"room_id": "study"})
    play("inspect", {"object_id": "safe"}, status=400)
    play("accuse", {"suspect_id": fixture["expected_culprit"], "evidence_ids": REQUIRED}, status=400)
    play("move", {"room_id": "library"})
    card = play("inspect", {"object_id": "catalog_card"})["evidence"]
    assert any(fixture["expected_code"] in e["text"] for e in card if e["id"] == "safe_hint")
    play("move", {"room_id": "study"})
    play("unlock", {"code": fixture["expected_code"]})
    play("inspect", {"object_id": "safe"})
    result = play("accuse", {"suspect_id": fixture["expected_culprit"], "evidence_ids": REQUIRED})
    assert result["result"]["correct"] is True
    assert result["result"]["culprit_id"] == fixture["expected_culprit"]


@pytest.mark.parametrize("draft", [
    FIXTURES["invalid"]["ambiguous"],
    FIXTURES["invalid"]["malformed"],
    {**FIRST["draft"], "access_candidates": ["curator", "curator"]},
    {**FIRST["draft"], "red_herring_id": "curator"},
    {**FIRST["draft"], "sighting_candidates": ["collector", "investor"]},
    {**FIRST["draft"], "safe_code": "1234"},
    "{broken",
])
def test_invalid_drafts_are_rejected_before_critic(draft):
    scripts = ScriptedRuns(generator=[draft_script(draft), draft_script(draft)])
    case, report = asyncio.run(generate_case(scripts))
    assert scripts.started == ["generator", "generator"]
    assert [a.formal_valid for a in report.attempts] == [False, False]
    assert events(report).count("draft_rejected") == 2
    assert events(report).count("revision_requested") == 1
    assert case.id == "blackwood-starter"
    validate_case(case)


def test_valid_output_without_tool_read_is_rejected():
    output = json.dumps(FIRST["draft"])
    scripts = ScriptedRuns(generator=[[output], [output]])
    _, report = asyncio.run(generate_case(scripts))
    assert "template_read" not in events(report)
    assert "Call read_world_template" in str(scripts.models["generator"][1].requests[0][1])
    assert events(report)[-1] == "fallback"


def test_revision_passes_feedback_only_to_generator_and_starts_fresh_critic():
    feedback = "PRIVATE_FEEDBACK_MARKER"
    first_verdict = verdict("investor", suggested_revision=feedback)
    scripts = ScriptedRuns(
        generator=[draft_script(FIRST["draft"]), draft_script(SECOND["draft"])],
        critic=[investigation(FIRST["expected_code"], first_verdict), solve_script(SECOND)],
    )
    case, report = asyncio.run(generate_case(scripts))
    assert case.culprit_id == SECOND["expected_culprit"]
    assert scripts.started == ["generator", "critic", "generator", "critic"]
    assert [a.accepted for a in report.attempts] == [False, True]
    assert [a.critic_correct for a in report.attempts] == [False, True]
    assert [u.requests for u in report.usage] == [2, 10, 2, 10]
    assert [u.total_tokens for u in report.usage] == [30, 150, 30, 150]
    assert all(u.duration_ms >= 0 for u in report.usage)

    generator_requests = scripts.models["generator"][1].requests
    assert generator_requests[0][2] == ["read_world_template"]
    assert generator_requests[0][3].name() == CaseDraft.__name__
    revision_prompt = str(generator_requests[0][1])
    assert feedback in revision_prompt and "previous_draft" in revision_prompt
    assert "did not identify" in revision_prompt

    for model, fixture in zip(scripts.models["critic"], GOLD):
        system, initial, tools, schema = model.requests[0]
        assert tools == ["public_view", "move", "inspect", "unlock"]
        assert schema.name() == CriticVerdict.__name__
        assert not model.steps
        all_inputs = json.dumps(model.requests[-1][1])
        outputs = {
            item["call_id"]: item["output"]
            for item in model.requests[-1][1] if item.get("type") == "function_call_output"
        }
        assert set(initial[0]) == {"content", "role"}
        assert feedback not in system + all_inputs
        for output in outputs.values():
            for private_key in ("culprit_id", "safe_code", "candidates", "knowledge", "reconstruction"):
                assert f'"{private_key}"' not in output
        assert json.loads(outputs["call_1"])["evidence"] == []
        assert "Exhibition report" in outputs["call_2"]
        code = fixture["expected_code"]
        assert code not in json.dumps(model.requests[3][1])
        assert code in outputs["call_4"]
        assert "Sealed corridor report" not in json.dumps(model.requests[8][1])
        assert "Sealed corridor report" in outputs["call_9"]

    trace = json.dumps([entry.model_dump() for entry in report.trace])
    assert feedback not in trace and "culprit_id" not in trace and "previous_draft" not in trace
    assert "review_rejected" in events(report) and "review_passed" in events(report)


@pytest.mark.parametrize("critic_script", [
    lambda f: [verdict(f["expected_culprit"])],
    lambda f: investigation(f["expected_code"], verdict(f["expected_culprit"], ["crime_scene"])),
    lambda f: investigation(f["expected_code"], verdict(f["expected_culprit"], REQUIRED + ["red_herring"])),
    lambda f: investigation(f["expected_code"], verdict(f["expected_culprit"], REQUIRED + ["crime_scene"])),
    lambda f: investigation(f["expected_code"], verdict(f["expected_culprit"], ambiguity="Two suspects")),
    lambda f: investigation(f["expected_code"], verdict(None, [], solvable=False)),
    lambda f: investigation(f["expected_code"], "{malformed"),
    lambda f: [("accuse", {"suspect_id": f["expected_culprit"]})],
    lambda f: [("unlock", {"code": "oops"})],
])
def test_unsupported_critic_results_trigger_bounded_fallback(critic_script):
    scripts = ScriptedRuns(
        generator=[draft_script(f["draft"]) for f in (FIRST, SECOND)],
        critic=[critic_script(f) for f in (FIRST, SECOND)],
    )
    case, report = asyncio.run(generate_case(scripts))
    assert scripts.started == ["generator", "critic", "generator", "critic"]
    assert events(report).count("review_rejected") == 2
    assert events(report).count("revision_requested") == 1
    assert events(report)[-1] == "fallback"
    assert case.id == "blackwood-starter"


def test_reordered_candidate_lists_do_not_pass_as_revision():
    draft = FIRST["draft"]
    reordered = {**draft, "access_candidates": list(reversed(draft["access_candidates"]))}
    scripts = ScriptedRuns(
        generator=[draft_script(draft), draft_script(reordered)],
        critic=[[verdict(FIRST["expected_culprit"])]],
    )
    _, report = asyncio.run(generate_case(scripts))
    assert events(report)[-2:] == ["revision_rejected", "fallback"]
    assert scripts.started == ["generator", "critic", "generator"]


def test_fallback_api_labels_safe_starter_and_can_retry(monkeypatch):
    failed = ScriptedRuns(generator=[[RuntimeError("PRIVATE_PROVIDER_PAYLOAD")]])
    recovered = ScriptedRuns(generator=[draft_script(FIRST["draft"])], critic=[solve_script(FIRST)])
    runs = iter([failed, recovered])

    async def retryable():
        return await generate_case(next(runs))

    monkeypatch.setattr(generation_routes, "generate_case", retryable)
    client = TestClient(app)
    response = client.post("/api/sessions/generated")
    data = response.json()
    assert response.status_code == 200
    assert data["source"] == "fallback"
    assert data["case_id"] == "blackwood-starter"
    assert data["result"] is None
    assert not data["evidence"]
    assert "diagnostics" not in data
    assert "PRIVATE_PROVIDER_PAYLOAD" not in response.text
    assert data["trace"][-1]["event"] == "fallback"
    assert "retry" in data["trace"][-1]["detail"]
    assert failed.started == ["generator"]
    assert client.post("/api/sessions/generated").json()["source"] == "generated"


def test_overall_timeout_cancels_in_flight_run(monkeypatch):
    scripts = ScriptedRuns(generator=[draft_script(FIRST["draft"])], critic=[solve_script(FIRST)])
    observed = Event()
    model = scripts.models["critic"][0]
    first_response = model.get_response

    async def stall_after_first_response(*args, **kwargs):
        if not model.requests:
            return await first_response(*args, **kwargs)
        try:
            await asyncio.Future()
        finally:
            observed.set()

    monkeypatch.setattr(model, "get_response", stall_after_first_response)
    case, report = asyncio.run(generate_case(scripts, timeout=1))
    assert observed.is_set()
    assert case.id == "blackwood-starter"
    assert events(report)[-2:] == ["timed_out", "fallback"]
    assert [u.requests for u in report.usage] == [2, 1]
    assert scripts.started == ["generator", "critic"]


def test_turn_limit_retains_usage_before_rejection():
    scripts = ScriptedRuns(generator=[[("read_world_template", {})] * 10] * 2)
    _, report = asyncio.run(generate_case(scripts))
    assert events(report).count("draft_rejected") == 2
    assert events(report)[-1] == "fallback"
    assert [u.requests for u in report.usage] == [3, 3]


def test_offline_evaluation_compares_the_same_initial_drafts():
    summary = asyncio.run(offline_eval())
    assert all(summary["checks"].values())
    assert summary["generator_only_initial_formal_validity"]["count"] == 6
    assert summary["reviewed_generation_success"]["count"] == 5
    assert summary["fallback_rate"]["count"] == 2
    assert summary["independent_critic_accuracy"]["count"] == 7
    assert summary["sdk_reported_usage"]["critic"]["input_tokens"] > 0


@pytest.mark.parametrize("limit, tokens", [(1, CALL_TOKEN_RESERVATION + 100), (2, CALL_TOKEN_RESERVATION)])
def test_live_budget_stops_before_next_sdk_model_call(limit, tokens):
    scripts = ScriptedModel(["{}", "{}"])
    budget = LiveBudget(limit, tokens)
    model = BudgetedModel(scripts, budget)

    async def call_twice():
        args = (None, [], ModelSettings(max_tokens=MAX_OUTPUT_TOKENS), [], None, [], None)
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
        settings = ModelSettings(max_tokens=MAX_OUTPUT_TOKENS)
        asyncio.run(model.get_response(None, [], settings, [], None, [], None))
    assert budget.tokens_reserved_or_spent == CALL_TOKEN_RESERVATION
    with pytest.raises(RuntimeError, match="budget exhausted"):
        budget.reserve(MAX_OUTPUT_TOKENS)


def test_course_model_adapter_with_mocked_litellm_completion(monkeypatch):
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    monkeypatch.delenv("ALIBI_MODEL", raising=False)
    monkeypatch.delenv("ALIBI_CRITIC_MODEL", raising=False)
    monkeypatch.delenv("ALIBI_VERTEX_LOCATION", raising=False)
    monkeypatch.delenv("VERTEXAI_LOCATION", raising=False)
    monkeypatch.delenv("VERTEXAI_PROJECT", raising=False)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "offline-course-project")
    import litellm
    from litellm.types.utils import Choices, ModelResponse

    steps = iter(draft_script(FIRST["draft"]) + solve_script(FIRST) + [
        ("read_interview", {}), json.dumps({"testimony_id": "access", "tone": "guarded"}),
    ])
    requests = []

    async def completion(**kwargs):
        requests.append(kwargs)
        step = next(steps)
        message = {"role": "assistant"}
        if isinstance(step, tuple):
            name, args = step
            message["tool_calls"] = [{
                "id": f"call_{len(requests)}", "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }]
        else:
            message["content"] = step
        return ModelResponse(
            choices=[Choices(message=message, finish_reason="stop")],
            usage={"prompt_tokens": 13, "completion_tokens": 7, "total_tokens": 20},
        )

    monkeypatch.setattr(litellm, "acompletion", completion)
    case, report = asyncio.run(generate_case())
    assert report.source == "generated"
    session = GameSession(case)
    session.move("security")
    session.inspect("access_register")
    reply, _ = asyncio.run(run_interrogation(session, InterrogateRequest(
        suspect_id=case.culprit_id, question="Was your credential active?", presented_evidence_ids=["access_log"],
    )))
    assert reply.testimony.testimony_id == "access"
    assert len(requests) == 14
    assert requests[0]["model"] == "vertex_ai/gemini-3.5-flash-lite"
    assert requests[2]["model"] == "vertex_ai/gemini-3.5-flash"
    draft_properties = requests[0]["response_format"]["json_schema"]["schema"]["properties"]
    verdict_properties = requests[2]["response_format"]["json_schema"]["schema"]["properties"]
    assert set(draft_properties) == set(CaseDraft.model_fields)
    assert set(verdict_properties) == set(CriticVerdict.model_fields)
    suspect_properties = requests[12]["response_format"]["json_schema"]["schema"]["properties"]
    assert set(suspect_properties) == set(SuspectDecision.model_fields)
    for index, request in enumerate(requests):
        assert request["timeout"] == (25 if index < 12 else 12)
        assert request["num_retries"] == request["max_retries"] == 0
        assert request["max_tokens"] == (MAX_OUTPUT_TOKENS if index < 12 else SUSPECT_OUTPUT_TOKENS)
        assert request["no-log"] is True and request["caching"] is False
        assert request["reasoning_effort"] is None
        thinking_config = request["extra_body"]["generationConfig"]["thinkingConfig"]
        assert thinking_config == {"thinkingLevel": "LOW" if 2 <= index < 12 else "MINIMAL"}
        assert request["vertex_location"] == "global"
        assert request["vertex_project"] == "offline-course-project"
    assert [run.requests for run in report.usage] == [2, 10]
    assert [run.total_tokens for run in report.usage] == [40, 200]
