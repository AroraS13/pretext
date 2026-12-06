"""Player filing regression through the real offline V2 router."""
import json
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import app

SESSIONS = "/api/v2/sessions"
WALKTHROUGH = Path(__file__).parent / "fixtures" / "v2" / "walkthrough.json"


@pytest.fixture
def investigation():
    client = TestClient(app)
    opening = client.post(SESSIONS).json()
    base = f"{SESSIONS}/{opening['session_id']}"
    for action, body in json.loads(WALKTHROUGH.read_text()):
        if action == "accuse":
            break
        response = client.post(f"{base}/{action}", json=body)
        assert response.status_code == 200
    theory = {key: body[key] for key in ("suspect_id", "method_id", "motive_id")}
    filing = dict(theory, citations={
        "who": {"evidence_ids": ["duet_cylinder", "passage_plan", "call_slip"],
                "claim_ids": ["collector_call", "collector_crane"]},
        "how": {"evidence_ids": ["opening_plate", "display_case", "tray_log"]},
        "why": {"evidence_ids": ["sale_notice", "safe_papers", "buyer_wire"],
                "claim_ids": ["curator_voss"]},
    })
    return client, base, filing


def test_alternate_proof_extra_citations_and_choice_blind_preview(investigation):
    client, base, filing = investigation
    path = base + "/accuse"
    before = client.get(base).json()
    assert any(claim["id"] == "collector_alibi" and claim["superseded"] for claim in before["claims"])
    preview = client.post(path, json=filing).json()
    assert preview["result"] is None
    assert preview["filing_review"]["support"] == dict.fromkeys(("who", "how", "why"), "supported")
    for choices, field in [("characters", "suspect_id"), ("methods", "method_id"), ("motives", "motive_id")]:
        for option in before[choices]:
            # Whole reply is identical across different picks, not just the support labels.
            assert client.post(path, json={**filing, field: option["id"]}).json() == preview
    assert client.get(base).json() == before

    filing["citations"]["who"]["claim_ids"].append("collector_alibi")
    filing["citations"]["how"]["evidence_ids"].append("replica_invoice")
    final = client.post(path, json={**filing, "confirmed": True})
    assert final.status_code == 200
    result = final.json()["result"]
    assert result["correct"] and result["score"] == 3
    assert result["filing_review"]["support"] == preview["filing_review"]["support"]
    assert result["filing_review"]["excluded_claim_ids"] == ["collector_alibi"]
    assert result["filing_review"]["citations"]["who"]["claim_ids"] == filing["citations"]["who"]["claim_ids"]
    assert client.get(base).json()["result"] == result
    assert client.post(path, json={**filing, "confirmed": True}).json() == final.json()
    assert client.post(path, json={**filing, "suspect_id": "collector", "confirmed": True}).status_code == 400
    assert client.post(path, json=filing).status_code == 400


def test_weak_filing_requires_acknowledgement_and_scores_accuracy_separately(investigation):
    client, base, filing = investigation
    path = base + "/accuse"
    filing["citations"]["who"] = {"claim_ids": ["collector_alibi"]}
    filing["citations"]["why"] = {"evidence_ids": ["sale_notice"]}
    filing["method_id"] = "lift_glass"
    preview = client.post(path, json=filing).json()
    assert preview["filing_review"]["support"] == {"who": "insufficient", "how": "supported", "why": "partial"}
    rejected = client.post(path, json={**filing, "confirmed": True})
    assert rejected.status_code == 400 and "File with weak proof" in rejected.json()["detail"]
    assert client.get(base).json()["result"] is None
    final = client.post(path, json={**filing, "confirmed": True, "accept_weak_proof": True}).json()["result"]
    assert not final["correct"] and final["score"] == 2
    assert final["filing_review"] == preview["filing_review"]


def test_incomplete_invalid_and_uncollected_citations(investigation):
    client, base, filing = investigation
    path = base + "/accuse"
    for key, value in [("evidence_ids", ["missing_record"]), ("claim_ids", ["collector_call"] * 2)]:
        invalid = deepcopy(filing)
        invalid["citations"]["who"][key] = value
        assert client.post(path, json=invalid).status_code == 400
    assert client.post(path, json={**filing, "claim_ids": ["collector_call"]}).status_code == 400
    incomplete = {key: value for key, value in filing.items() if key not in {"motive_id", "citations"}}
    assert client.post(path, json=incomplete).status_code == 422
    incomplete["motive_id"] = filing["motive_id"]
    preview = client.post(path, json=incomplete).json()
    assert preview["filing_review"]["support"] == dict.fromkeys(("who", "how", "why"), "insufficient")
    final = client.post(path, json={**incomplete, "confirmed": True, "accept_weak_proof": True}).json()["result"]
    assert final["score"] == 3
    assert final["filing_review"] == preview["filing_review"]
