"""Exercise the production V2 wiring with blocked and failed offline SDK transports."""

import asyncio
from functools import partial
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from pretext.v2 import playtest
from pretext.v2.activity_routes import LAUNCH_HEADER, SESSION_HEADER
from pretext.v2.agent_activity import ActivityStore, Stage, Status, mark
from pretext.v2.contracts import Theory
from pretext.v2.engine import SessionStore
from pretext.v2.routes import create_router
from pretext_agents.v2_director import run_director
from pretext_agents.v2_generation import V2Generator, save_pregenerated
from pretext_agents.v2_suspect import run_suspect
from pretext_agents.v2_suspect_verifier import verify_wording
from evaluation.generation_fake import ScriptedModel
from evaluation.v2_generation_creative_fixtures import CreativeModels, DRAFTS, MockDetective, MockVerifier
from evaluation.v2_suspect_offline import OfflineModel

SESSIONS = "/api/v2/sessions"
LAUNCHES = f"{SESSIONS}/activity/launches"
SESSION_FEED = f"{SESSIONS}/activity/session"
PRIVATE = "PRIVATE-QUESTION-413"
REPLY = "Ask about what I saw."


def app_with(router):
    app = FastAPI()
    app.include_router(router)
    return app


def test_interview_visible_while_running_and_isolated_between_concurrent_cases():
    async def exercise():
        entered, release = asyncio.Event(), asyncio.Event()
        reply = {"wording": REPLY, "segments": [], "attitude": "neutral"}

        async def slow_response():
            entered.set()
            await release.wait()
            return reply

        app = app_with(create_router(
            SessionStore(), suspect=partial(run_suspect, model=OfflineModel(slow_response, reply)),
            wording_verifier=partial(verify_wording, model=OfflineModel(
                {"invalid": True},
                {"expressed_claim_ids": [], "rejection": "false_admission"},
            )),
        ))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            first, second = [(await client.post(SESSIONS)).json()["session_id"] for _ in range(2)]
            base, other = f"{SESSIONS}/{first}", f"{SESSIONS}/{second}"
            correlation = str(uuid4())
            pending = asyncio.create_task(client.post(base + "/interrogate",
                                                       headers={"X-Alibi-Activity-Correlation": correlation}, json={
                "suspect_id": "collector", "question": PRIVATE,
            }))
            try:
                await asyncio.wait_for(entered.wait(), 3)
                packet = (await client.get(SESSION_FEED, headers={SESSION_HEADER: first})).json()
                prepared, context, event = packet["events"]
                assert prepared["stage"] == "prepare_interview" and context["status"] == "completed"
                assert context["details"]["casebook_evidence"] == 0
                assert event["request_id"] == correlation
                assert event["details"] == {"character": "collector", "evidence_supplied": 0,
                                            "history_turns": 0, "statements_supplied": 0}
                assert event["status"] == "running" and event["stage"] == "suspect" and event["kind"] == "mock"
                assert event["started_at_ms"] and event["elapsed_ms"] is event["usage"] is None
                assert not pending.done()
                assert (await client.get(SESSION_FEED, headers={SESSION_HEADER: second})).json()["events"] == []
                assert (await client.get(SESSION_FEED, headers={SESSION_HEADER: "guessed"})).status_code == 404
                assert (await client.get(SESSION_FEED)).status_code == 404
                other_reply = await client.post(other + "/interrogate", json={
                    "suspect_id": "butler", "question": "Could you tell me what you saw?",
                })
                assert other_reply.status_code == 502
            finally:
                release.set()
                result = await pending
            assert result.status_code == 200, result.text
            response = await client.get(SESSION_FEED, headers={SESSION_HEADER: first},
                                        params={"after": packet["cursor"], "stream": packet["stream"]})
            assert response.headers["cache-control"] == "no-store"
            assert PRIVATE not in response.text and REPLY not in response.text
            events = response.json()["events"]
            assert [row["seq"] for row in events] == list(range(packet["cursor"] + 1, response.json()["cursor"] + 1))
            assert {row["request_id"] for row in events} == {event["request_id"]}
            assert events[0]["id"] == event["id"] and events[0]["status"] == "completed"
            assert events[0]["usage"] == {"requests": 1, "input_tokens": 30, "output_tokens": 10}
            assert set(events[0]) == {"seq", "id", "request_id", "stage", "kind", "status", "model",
                                      "started_at_ms", "ended_at_ms", "elapsed_ms", "historical_status", "usage", "details"}
            assert [(row["stage"], row["status"]) for row in events[-5:]] == [
                ("wording_verifier", "running"), ("wording_verifier", "completed"),
                ("verify_wording_result", "rejected"), ("check_reply", "rejected"),
                ("recover_reply", "recovered"),
            ]
            assert events[-1]["kind"] == "recovery" and events[-1]["usage"] is None
            assert events[-1]["details"]["reason"] == "false_admission"
            other_feed = (await client.get(SESSION_FEED, headers={SESSION_HEADER: second})).json()
            assert other_feed["stream"] != packet["stream"]
            assert {row["request_id"] for row in other_feed["events"]}.isdisjoint({event["request_id"]})
            assert any(row["status"] == "rejected" for row in other_feed["events"])
            assert all(row["stage"] != "recover_reply" for row in other_feed["events"])

    asyncio.run(exercise())


def test_generation_launch_keeps_verified_case_after_advisory_timeout(monkeypatch):
    async def exercise():
        entered, release = asyncio.Event(), asyncio.Event()
        premise = DRAFTS[0]
        models = CreativeModels(drafts=[premise], critics=[ScriptedModel([TimeoutError("private provider body")])])

        class DelayedArchitect(ScriptedModel):
            async def get_response(self, *args, **kwargs):
                entered.set()
                await release.wait()
                return await super().get_response(*args, **kwargs)

        def factory(role):
            model, settings = models(role)
            if role == "generator":
                model = DelayedArchitect([premise.model_dump_json()])
            return model, settings

        monkeypatch.delenv("PRETEXT_V2_PREGENERATED_PATH", raising=False)
        monkeypatch.setattr(playtest, "V2Generator", lambda: V2Generator(factory))
        app = app_with(playtest.playtest_router(SessionStore(), live_generation=True))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            launch, other = [(await client.post(LAUNCHES)).json()["launch_id"] for _ in range(2)]
            pending = asyncio.create_task(client.post(f"{SESSIONS}/generated", headers={LAUNCH_HEADER: launch}))
            try:
                await asyncio.wait_for(entered.wait(), 3)
                attempt, event = (await client.get(LAUNCHES, headers={LAUNCH_HEADER: launch})).json()["events"]
                assert attempt["stage"] == "generation_attempt" and event["details"] == {"attempt": 1}
                assert (event["stage"], event["status"], event["kind"]) == ("architect", "running", "mock")
                assert (await client.get(LAUNCHES, headers={LAUNCH_HEADER: other})).json()["events"] == []
                assert (await client.get(LAUNCHES, headers={LAUNCH_HEADER: "guessed"})).status_code == 404
                assert (await client.post(f"{SESSIONS}/generated", headers={LAUNCH_HEADER: launch})).status_code == 409
                assert not pending.done()
            finally:
                release.set()
                result = await pending
            assert result.status_code == 200 and result.json()["source"] == "generated"
            assert result.json()["trace"][-1]["event"] == "timeout"
            session = result.json()["session_id"]
            game = f"{SESSIONS}/{session}"
            in_game = (await client.get(SESSION_FEED, headers={SESSION_HEADER: session})).json()["events"]
            launch_events = (await client.get(LAUNCHES, headers={LAUNCH_HEADER: launch})).json()["events"]
            assert in_game == launch_events and "private provider body" not in str(in_game)
            assert models.calls == ["generator", "writer", "verifier", "critic"]
            assert [(row["stage"], row["status"]) for row in in_game if row["kind"] == "mock"] == [
                ("architect", "running"), ("architect", "completed"), ("writer", "running"),
                ("writer", "completed"), ("factual_verifier", "running"), ("factual_verifier", "completed"),
                ("critic", "running"), ("critic", "timeout"),
            ]
            assert in_game[-1]["stage"] == "publish_case" and in_game[-1]["status"] == "completed"
            assert not any(row["stage"] == "generation_fallback" for row in in_game)
            critic_timeout, = [row for row in in_game if row["stage"] == "critic" and row["status"] == "timeout"]
            assert critic_timeout["usage"] is None
            assert not any(row["stage"] == "critic_tool" for row in in_game)
            await client.post(f"{game}/interrogate", json={"suspect_id": "collector", "question": "What did you see?"})
            assert (await client.get(LAUNCHES, headers={LAUNCH_HEADER: launch})).json()["events"] == launch_events
            game_events = (await client.get(SESSION_FEED, headers={SESSION_HEADER: session})).json()["events"]
            assert any(row["stage"] == "suspect" and row["kind"] == "scripted" for row in game_events)

    asyncio.run(exercise())


def test_accepted_replay_has_only_historical_provenance_and_scripted_gameplay(tmp_path, monkeypatch):
    premise = DRAFTS[0]
    accepted, run = asyncio.run(V2Generator(CreativeModels(drafts=[premise], critics=[MockDetective(premise)])).generate())
    path = tmp_path / "accepted.json"
    save_pregenerated(path, accepted, run)
    monkeypatch.setenv("PRETEXT_V2_PREGENERATED_PATH", str(path))

    def unexpected_call(role):
        raise AssertionError("The replay must not select a model")

    monkeypatch.setattr(playtest, "V2Generator", lambda: V2Generator(unexpected_call))
    client = TestClient(app_with(playtest.playtest_router(SessionStore(), live_generation=True)))
    view = client.post(f"{SESSIONS}/generated").json()
    packet = client.get(SESSION_FEED, headers={SESSION_HEADER: view["session_id"]}).json()
    stages = [row for row in packet["events"] if row["kind"] != "deterministic"]
    assert len(stages) == len(accepted.trace) and view["source"] == "generated" and view["replayed"]
    assert {(row["kind"], row["status"]) for row in stages} == {("replay", "replay")}
    assert stages[-1]["stage"] == "critic_replay" and stages[-1]["historical_status"] == "completed"
    assert all(row["started_at_ms"] is row["ended_at_ms"] is row["model"] is None for row in stages)


def test_ring_reconnect_and_launch_limits_cleanup():
    store = ActivityStore(limit=3, launch_limit=1, session_limit=1)
    key = store.create_launch()
    feed = store.claim_launch(key)
    assert feed and store.claim_launch(key) is None
    assert store.create_launch() is None
    mark(Stage.INSPECT, Status.COMPLETED)
    with store.bind(feed):
        for _ in range(6):
            mark(Stage.INSPECT, Status.COMPLETED)
        assert store.create_launch() is None
    overrun = store.read(key, 2, None, launch=True)
    assert overrun["reset"] and [row["seq"] for row in overrun["events"]] == [4, 5, 6]
    assert store.read(key, 5, overrun["stream"], launch=True)["events"] == overrun["events"][-1:]
    assert store.read(key, 6, "old-stream", launch=True)["reset"]
    feed.updated -= store.launch_ttl + 1
    assert store.read(key, 0, None, launch=True) is None
    assert store.create_launch() != key
    with store.for_session("first"):
        assert store.session_feed("second") is None
    assert store.session_feed("second") is not None
    assert store.read("first", 0, None) is None


def test_activity_poll_does_not_extend_session_lease():
    games = SessionStore()
    client = TestClient(app_with(create_router(games)))
    session = client.post(SESSIONS).json()["session_id"]
    updated = games.sessions[session].updated
    assert client.get(SESSION_FEED, headers={SESSION_HEADER: session}).status_code == 200
    assert games.sessions[session].updated == updated
    games.sessions[session].updated -= games.ttl + 1
    assert client.get(SESSION_FEED, headers={SESSION_HEADER: session}).status_code == 404


def test_discoveries_emit_game_rules_until_the_director_is_eligible():
    model = OfflineModel({"option_id": "envelope_doubt"})
    client = TestClient(app_with(create_router(SessionStore(), director=partial(run_director, model=model))))
    view = client.post(SESSIONS).json()
    base = f"{SESSIONS}/{view['session_id']}"
    for prop in ("prop_display_case", "prop_cue_sheet"):
        assert client.post(f"{base}/inspect", json={"object_id": prop}).status_code == 200
    headers = {SESSION_HEADER: view["session_id"]}
    before = client.get(SESSION_FEED, headers=headers).json()
    assert {(row["stage"], row["kind"]) for row in before["events"]} == {("inspect", "deterministic")}
    view = client.post(f"{base}/inspect", json={"object_id": "prop_opening_plate"}).json()
    assert len(view["events"]) == 1
    assert client.post(f"{base}/inspect", json={"object_id": "prop_opening_plate"}).status_code == 200
    events = client.get(SESSION_FEED, headers=headers, params={"after": before["cursor"]}).json()["events"]
    assert [(row["status"], row["kind"]) for row in events if row["stage"] == "director"] == [
        ("running", "mock"), ("completed", "mock"),
    ]
    assert any(row["stage"] == "apply_director" and row["status"] == "completed" for row in events)
    assert "envelope_doubt" not in str(events)



def test_activity_labels_timeout_and_real_canonical_recovery():
    provider_body = "private Vertex timeout response"
    app = app_with(create_router(
        SessionStore(),
        suspect=partial(run_suspect, model=OfflineModel(TimeoutError(provider_body), TimeoutError(provider_body))),
        wording_verifier=partial(verify_wording, model=OfflineModel()),
        recover_failed_interviews=True,
    ))
    with TestClient(app) as client:
        session_id = client.post(SESSIONS).json()["session_id"]
        response = client.post(f"{SESSIONS}/{session_id}/interrogate", json={
            "suspect_id": "curator", "question": PRIVATE,
        })
        assert response.status_code == 200, response.text
        turn = response.json()["turn"]
        assert turn["provenance"] == "deterministic_recovery" and turn["claim_ids"] == []
        reply = client.get(SESSION_FEED, headers={SESSION_HEADER: session_id})
        assert provider_body not in reply.text and PRIVATE not in reply.text and turn["reply"] not in reply.text
        events = reply.json()["events"]
        assert [(row["stage"], row["status"]) for row in events[-4:]] == [
            ("suspect", "running"), ("suspect", "timeout"), ("interview_failure", "timeout"),
            ("recover_reply", "recovered"),
        ]
        assert events[-1]["kind"] == "recovery" and events[-1]["usage"] is None
        assert events[-1]["details"] == {
            "character": "curator", "turn": turn["sequence"], "new_testimony": [], "retractions": 0,
            "reason": "timeout", "timeout_at": "provider",
        }


def test_recording_joins_only_to_public_testimony_and_counts_actual_inputs():
    opening = "I stayed by the aisle in the gallery for all three slides."
    follow_up = (
        "Ida Lark is Esther, and she’s still alive. I rang her from the study during the slides. "
        "She asked me seventeen years ago to let people think she was gone, and I kept that promise."
    )
    answers = [
        {"wording": wording, "segments": [{"kind": "claim", "id": claim}], "attitude": "neutral"}
        for wording, claim in ((opening, "collector_alibi"), (follow_up, "collector_call"))
    ]
    suspect = OfflineModel(*answers)
    verifier = OfflineModel(
        {"rejection": None, "expressed_claim_ids": ["collector_alibi"]},
        {"rejection": None, "expressed_claim_ids": ["collector_call"]},
    )
    client = TestClient(app_with(create_router(
        SessionStore(), suspect=partial(run_suspect, model=suspect),
        wording_verifier=partial(verify_wording, model=verifier),
    )))
    session_id = client.post(SESSIONS).json()["session_id"]
    base = f"{SESSIONS}/{session_id}"
    assert client.post(f"{base}/interrogate", json={"suspect_id": "collector", "question": "Where were you?"}).status_code == 200
    assert client.post(f"{base}/move", json={"room_id": "study"}).status_code == 200
    assert client.post(f"{base}/inspect", json={"object_id": "prop_call_slip"}).status_code == 200
    response = client.post(f"{base}/interrogate", json={
        "suspect_id": "collector", "question": "Who did you speak to on this call?", "presented_evidence_ids": ["call_slip"],
    })
    assert response.status_code == 200, response.text
    view = response.json()["view"]
    feed = client.get(SESSION_FEED, headers={SESSION_HEADER: session_id})
    assert all(text not in feed.text for text in (opening, follow_up, "call_slip", "collector_call", "speak to"))
    events = feed.json()["events"]
    commit = [row for row in events if row["stage"] == "record_interview"][-1]
    assert commit["details"] == {"character": "collector", "turn": 2, "new_testimony": [2], "retractions": 1}
    position, = commit["details"]["new_testimony"]
    assert view["claims"][position - 1]["id"] == "collector_call" and view["claims"][0]["superseded"]
    invocation, wording, verdict = [
        row for row in events if row["request_id"] == commit["request_id"] and row["status"] == "completed"
        and row["stage"] in {"suspect", "wording_verifier", "verify_wording_result"}
    ]
    assert invocation["details"]["evidence_supplied"] == len(suspect.calls[1][0]["presented_evidence"]) == 1
    assert invocation["details"]["history_turns"] == len(suspect.calls[1][0]["history"]) == 1
    assert wording["details"]["prior_questions"] == len(verifier.calls[1][0]["prior_questions"]) == 1
    assert verdict["stage"] == "verify_wording_result"


def test_advisory_mismatch_and_real_critic_tool_results_are_safe(monkeypatch):
    premise = DRAFTS[0]
    wrong = Theory(suspect_id=premise.culprit, method_id="glass_lid", motive_id="prevent_comparison")
    models = CreativeModels(drafts=[premise], verifiers=[MockVerifier("unsupported_detail")],
                            critics=[MockDetective(premise, theory=wrong)])
    monkeypatch.delenv("PRETEXT_V2_PREGENERATED_PATH", raising=False)
    monkeypatch.setattr(playtest, "V2Generator", lambda: V2Generator(models))
    client = TestClient(app_with(playtest.playtest_router(SessionStore(), live_generation=True)))
    view = client.post(f"{SESSIONS}/generated").json()
    assert view["source"] == "generated"
    response = client.get(SESSION_FEED, headers={SESSION_HEADER: view["session_id"]})
    assert all(secret not in response.text for secret in (
        premise.title, premise.exposure, "parcel_account", "playback_drawer", "How did you", "rear_shelf",
    ))
    events = response.json()["events"]
    assert [row["details"]["attempt"] for row in events if row["stage"] == "generation_attempt"] == [1]
    disposition, = [row["details"] for row in events if row["stage"] == "fidelity_validation"]
    assert disposition == {"attempt": 1, "edits_accepted": 0, "edits_discarded": 3}
    check, = [row for row in events if row["stage"] == "critic_validation"]
    assert check["status"] == "rejected" and check["details"]["reason"] == "critic_mismatch"
    completed = {(row["stage"], row.get("details", {}).get("attempt")) for row in events if row["status"] == "completed"}
    assert {(stage, attempt) for stage, attempt in completed if stage in (
        "compile_case", "overlay_validation", "fidelity_validation"
    )} == {(stage, 1) for stage in ("compile_case", "overlay_validation", "fidelity_validation")}
    calls = [row for row in events if row["stage"] == "critic_tool" and row["status"] == "completed"]
    assert calls and all(row["details"]["attempt"] == 1 for row in calls)
    assert [row["details"]["batch"] for row in calls] == list(range(1, len(calls) + 1))
    assert sum(row["details"]["locks_requested"] for row in calls) == 2
    assert sum(row["details"]["evidence_returned"] for row in calls) == 2
    assert sum(row["details"]["statements_updated"] for row in calls) >= 4
