import pytest
from fastapi.testclient import TestClient
from alibi.cases import STARTER, compile_case, starter_case, validate_case
from alibi.contracts import InterrogateRequest, SuspectDecision
from alibi.engine import SessionStore, GameError
from app import app


def test_starter_constraints():
    validate_case(starter_case())
    with pytest.raises(ValueError):
        compile_case(STARTER.model_copy(update={"sighting_candidates": ["curator", "collector"]}))


def test_game_path():
    s = SessionStore().create()
    with pytest.raises(GameError): s.inspect("access_register")
    s.inspect("display_case")
    s.move("library"); s.inspect("catalog_card")
    s.move("security"); s.inspect("access_register")
    s.move("study")
    with pytest.raises(GameError): s.inspect("safe")
    with pytest.raises(GameError): s.unlock("000")
    s.unlock("731"); s.inspect("safe")
    result = s.accuse("curator", ["crime_scene", "access_log", "witness_report"]).result
    assert result.correct
    with pytest.raises(GameError): s.move("gallery")


def test_public_no_answer():
    s = SessionStore().create()
    view = s.view().model_dump()
    assert "culprit_id" not in view and "safe_code" not in view and "knowledge" not in view
    assert not view["evidence"] and view["result"] is None
    assert "731" not in s.view().model_dump_json()


def test_session_isolation():
    st = SessionStore(); a=st.create(); b=st.create()
    a.inspect("display_case")
    assert a.view().evidence and not b.view().evidence


def test_disclosure_gate_and_stale_revision():
    s = SessionStore().create()
    req=InterrogateRequest(suspect_id="curator",question="Did you enter the vault?")
    ctx=s.suspect_context(req)
    assert {o.id for o in ctx['options']} == {"initial", "deny_access", "deflect"}
    with pytest.raises(GameError): s.apply_decision(req,SuspectDecision(testimony_id="access"),ctx['revision'])
    s.move("security"); s.inspect("access_register")
    req=InterrogateRequest(suspect_id="curator",question="Explain this",presented_evidence_ids=["access_log"])
    ctx=s.suspect_context(req)
    t,_=s.apply_decision(req,SuspectDecision(testimony_id="access"),ctx['revision'])
    assert t.testimony_id == "access"
    assert {o.id for o in s.suspect_context(InterrogateRequest(suspect_id="curator",question="Again?"))["options"]} == {"access", "deflect"}
    with pytest.raises(GameError): s.apply_decision(req,SuspectDecision(testimony_id="access"),ctx['revision'])


def test_unknown_evidence_and_early_accusation():
    s=SessionStore().create()
    with pytest.raises(GameError): s.suspect_context(InterrogateRequest(suspect_id="butler",question="Explain this",presented_evidence_ids=["witness_report"]))
    with pytest.raises(GameError): s.accuse("curator",["access_log"])


def test_api_smoke():
    c=TestClient(app)
    assert c.get('/healthz').json()=={"ok":True}
    assert c.get('/').status_code==200
    game=c.post('/api/sessions').json(); sid=game['session_id']
    assert c.post(f'/api/sessions/{sid}/inspect',json={'object_id':'display_case'}).status_code==200
    assert c.post(f'/api/sessions/{sid}/inspect',json={'object_id':'safe'}).status_code==400
