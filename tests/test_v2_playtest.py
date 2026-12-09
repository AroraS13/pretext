"""Exercise the shared V2 playtest launcher and router with zero provider calls."""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app as application
from pretext.config import getenv
from pretext.v2 import playtest
from pretext.v2.engine import SessionStore
from pretext_agents.v2_generation import V2Generator
from evaluation.generation_fake import ScriptedModel
from evaluation.v2_generation_creative_fixtures import DRAFTS, CreativeModels, MockDetective
from evaluation.v2_generation_fixtures import GOLD, investigation_steps

SESSIONS = "/api/v2/sessions"


def test_pretext_settings_take_precedence_over_legacy_names(monkeypatch):
    key = "PRETEXT_V2_PREGENERATED_PATH"
    monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ALIBI_V2_PREGENERATED_PATH", "/tmp/accepted-case.json")
    assert getenv(key) == "/tmp/accepted-case.json"
    monkeypatch.setenv(key, "")
    assert getenv(key) == ""
    monkeypatch.setenv(key, "/tmp/new-case.json")
    assert getenv(key) == "/tmp/new-case.json"


def test_launcher_only_offers_ai_generation_when_enabled(monkeypatch):
    client = TestClient(application.app)
    monkeypatch.setattr(application, "V2_LIVE_GENERATION", False)
    launcher = client.get("/").text
    assert 'value="reference"' in launcher
    assert "<title>Pretext · The Lorn Estate</title>" in launcher
    assert "The Queen's Fare · authored investigation" in launcher
    assert all(f'value="offline/{item}"' in launcher for item in GOLD)
    assert 'value="generated"' not in launcher
    monkeypatch.setattr(application, "V2_LIVE_GENERATION", True)
    launcher = client.get("/").text
    assert 'value="generated">AI mystery generation · experimental (live)</option>' in launcher
    assert 'value="replay"' not in launcher


def test_launcher_distinguishes_accepted_replay_from_live_generation(monkeypatch):
    client = TestClient(application.app)
    monkeypatch.setattr(application, "V2_LIVE_GENERATION", True)
    monkeypatch.setenv("PRETEXT_V2_PREGENERATED_PATH", "/tmp/accepted-case.json")
    monkeypatch.setattr(playtest, "accepted_replay_available", lambda path: True)
    launcher = client.get("/").text
    assert 'value="replay">Factually verified case replay · no live generation</option>' in launcher
    assert 'value="generated"' not in launcher

    monkeypatch.setattr(playtest, "accepted_replay_available", lambda path: False)
    launcher = client.get("/").text
    assert 'value="replay" disabled>Factually verified case replay unavailable</option>' in launcher
    assert 'value="generated"' not in launcher


def test_offline_router_never_constructs_live_generator(monkeypatch):
    def unexpected_model():
        pytest.fail("Offline mode must not construct a live generator")

    monkeypatch.setattr(playtest, "V2Generator", unexpected_model)
    app = FastAPI()
    app.include_router(playtest.playtest_router(SessionStore(), live_generation=False))
    client = TestClient(app)
    fallback = client.post(SESSIONS + "/generated").json()
    assert fallback["source"] == "fallback"
    assert fallback["case_id"] == "meridian_at_blackwood" and fallback["title"] == "The Queen’s Fare"
    assert client.post(SESSIONS + "/offline/unknown").status_code == 404


def action(client, base, name, body):
    response = client.post(f"{base}/{name}", json=body)
    assert response.status_code == 200, (name, response.text)
    return response.json()


def test_reference_case_replays_and_can_start_again():
    client = TestClient(application.app)
    opening = client.post(SESSIONS).json()
    base = f"{SESSIONS}/{opening['session_id']}"
    walkthrough = Path(__file__).parent / "fixtures" / "v2" / "walkthrough.json"
    for name, body in json.loads(walkthrough.read_text()):
        action(client, base, name, body)
    done = client.get(base).json()
    assert done["source"] == "handcrafted" and done["interview_mode"] == "scripted"
    assert done["result"]["correct"] and done["result"]["score"] == 3
    new_case = client.post(SESSIONS + "/offline/wren_clock").json()
    assert new_case["session_id"] != opening["session_id"] and new_case["result"] is None
    assert new_case["evidence"] == new_case["claims"] == []
    assert client.get(base).json()["result"]["correct"]


@pytest.mark.parametrize("scenario", GOLD)
def test_each_offline_sample_is_solvable_through_the_shared_router(scenario):
    client = TestClient(application.app)
    opening = client.post(f"{SESSIONS}/offline/{scenario}").json()
    assert opening["source"] == "handcrafted" and opening["result"] is None
    assert opening["interview_mode"] == opening["director_mode"] == "scripted"
    assert len(opening["objects"]) == 17
    base = f"{SESSIONS}/{opening['session_id']}"

    for item in opening["objects"]:
        if item["puzzle_id"] is None:
            action(client, base, "move", {"room_id": item["room_id"]})
            action(client, base, "inspect", {"object_id": item["id"]})
    pre_interview = client.get(base).json()
    assert len(pre_interview["evidence"]) == 15 and pre_interview["claims"] == []

    walkthrough = GOLD[scenario]
    verdict = walkthrough.verdict()
    steps = investigation_steps(walkthrough, pre_interview, verdict)
    props = {item["puzzle_id"]: item for item in opening["objects"]}
    for request in steps[0][1]["locks"]:
        prop = props[request["puzzle_id"]]
        action(client, base, "move", {"room_id": prop["room_id"]})
        assert action(client, base, "hint", {"puzzle_id": request["puzzle_id"]})["hint"]
        action(client, base, "unlock", request)
        action(client, base, "inspect", {"object_id": prop["id"]})

    claims = set()
    for _, step in steps[:2]:
        for inquiry in step["interviews"]:
            refs = set(inquiry["presented_ids"])
            response = action(client, base, "interrogate", {
                "suspect_id": inquiry["suspect_id"], "question": inquiry["question"],
                "presented_evidence_ids": sorted(refs - claims), "presented_claim_ids": sorted(refs & claims),
            })
            assert response["view"]["interview_mode"] == "scripted"
            claims.update(item["id"] for item in response["view"]["claims"])
    citations = set().union(*(set(ids) for _, ids in walkthrough.proof))
    filing = verdict.theory.model_dump() | {"claim_ids": sorted(citations & claims),
                                           "evidence_ids": sorted(citations - claims)}
    assert action(client, base, "accuse", filing)["result"] is None
    final = action(client, base, "accuse", filing | {"confirmed": True})
    assert final["result"]["correct"] and final["result"]["score"] == 3


def test_generic_question_only_discloses_an_eligible_confrontation():
    client = TestClient(application.app)
    opening = client.post(SESSIONS + "/offline/wren_clock").json()
    base = f"{SESSIONS}/{opening['session_id']}"
    action(client, base, "inspect", {"object_id": "prop_pledge_blotter"})
    question = {"suspect_id": "collector", "question": "Could you explain this?"}
    assert action(client, base, "interrogate", question)["turn"]["claim_ids"] == []
    answer = action(client, base, "interrogate", question | {"presented_evidence_ids": ["pledge_blotter"]})
    assert answer["turn"]["claim_ids"] == ["copy_account"]


@pytest.mark.parametrize("success", [True, False])
def test_opted_in_router_runs_injected_generation_and_labels_the_outcome(monkeypatch, success):
    premise = DRAFTS[0]
    critic = MockDetective(premise) if success else ScriptedModel([TimeoutError()])
    models = CreativeModels(drafts=[premise], critics=[critic])
    monkeypatch.setattr(playtest, "V2Generator", lambda: V2Generator(models))

    app = FastAPI()
    store = SessionStore()
    app.include_router(playtest.playtest_router(store, live_generation=True))
    client = TestClient(app)
    view = client.post(SESSIONS + "/generated").json()
    assert models.calls == ["generator", "writer", "verifier", "critic"]
    assert view["source"] == "generated"
    assert view["trace"][-1]["event"] == ("review_passed" if success else "timeout")
    assert view["interview_mode"] == "scripted"
    assert view["result"] is None and view["evidence"] == view["claims"] == []
    assert len(store.sessions) == 1
