"""The Queen’s Fare dossiers add conversation without changing what counts as proof."""

import pytest

from alibi.v2.contracts import DialogueSegment, InterrogateRequest, SuspectDecision
from alibi.v2.engine import GameSession
from alibi.v2.reference import reference_case


def scope(session, suspect_id, question="What brings you here?"):
    return session.suspect_context(
        InterrogateRequest(suspect_id=suspect_id, question=question),
        auto_confrontation=True,
    )[1]


@pytest.mark.parametrize(("suspect_id", "ordinary_source", "restricted_source", "initial_claims"), [
    ("curator", "wrote the catalogue", "9:06 p.m.", {"curator_alibi"}),
    ("collector", "younger sister", "Ida Lark", {"collector_alibi", "collector_departure"}),
    ("butler", "used to work with your father", "shelf behind the gallery screen", {"butler_alibi", "butler_departure"}),
    ("investor", "ran the boats", "transit insurance starts", {"investor_alibi"}),
])
def test_each_dossier_has_grounded_opening_material_and_unchanged_initial_claims(
    suspect_id, ordinary_source, restricted_source, initial_claims,
):
    session = GameSession(reference_case())
    dossier = session.profiles[suspect_id]
    context = scope(session, suspect_id)
    assert 6 <= len(dossier.speakable_facts) <= 10
    assert ordinary_source in " ".join(context.background)
    assert restricted_source not in context.model_dump_json()
    assert {line.id for line in context.allowed_claims} == initial_claims
    assert dossier.concern not in context.model_dump_json()
    assert session.view().claims == ()


def test_saye_photo_and_sealing_require_their_own_evidence():
    session = GameSession(reference_case())
    session.inspect("prop_opening_plate")
    photo_context = scope(session, "curator", "Did you take the opening photograph?")
    photo = [fact for fact in photo_context.conversation_facts if fact.text.startswith("I took the 9:06")]
    assert len(photo) == 1
    assert photo_context.suggested_source == DialogueSegment(kind="fact", id=photo[0].id)
    assert not any("I sealed" in fact for fact in photo_context.background)

    session.inspect("prop_display_case")
    context = scope(session, "curator")
    assert any("I sealed the edges of the glass lid with wax" in fact for fact in context.background)
    assert "9:06 p.m." not in " ".join(scope(session, "butler").background)


def test_fenn_shelf_observation_follows_recorded_testimony_and_stays_off_casebook():
    session = GameSession(reference_case())
    session.inspect("prop_replica_invoice")
    _, initial = session.suspect_context(InterrogateRequest(suspect_id="butler", question="Where was the copy?"))
    assert "shelf behind the gallery screen" not in " ".join(initial.background)

    request = InterrogateRequest(
        suspect_id="curator", question="Where did you leave the replica?",
        presented_evidence_ids=["replica_invoice"],
    )
    revision, _ = session.suspect_context(request)
    session.apply_decision(
        request, SuspectDecision(segments=(DialogueSegment(kind="claim", id="curator_copy"),)), revision,
    )
    request = InterrogateRequest(suspect_id="butler", question="Did you see where Saye left the copy?")
    revision, context = session.suspect_context(request)
    source = next(fact for fact in context.conversation_facts if "shelf behind the gallery screen" in fact.text)
    turn = session.apply_decision(
        request, SuspectDecision(segments=(DialogueSegment(kind="fact", id=source.id),)), revision,
    )
    assert turn.reply == source.text and not turn.claim_ids
    assert [claim.id for claim in session.view().claims] == ["curator_copy"]
    assert "shelf behind the gallery screen" not in " ".join(scope(session, "investor").background)


def test_documentary_background_unlocks_with_its_sources_and_preserves_attribution():
    session = GameSession(reference_case())
    session.move("library")
    session.inspect("prop_press_clipping")
    collector = scope(session, "collector")
    assert any(fact.startswith("The newspaper reported that the shipping office said") for fact in collector.background)
    assert "Ida Lark" not in " ".join(collector.background)
    assert "transit insurance" not in " ".join(scope(session, "investor").background)

    session.inspect("prop_sale_notice")
    kersey = scope(session, "investor")
    assert any(fact.startswith("The sale notice sets collection for ten") for fact in kersey.background)
    assert any(fact.startswith("The written terms say transit insurance") for fact in kersey.background)
    assert any("mine faced the study door" in fact for fact in kersey.background)
    assert not any(line.id in {"investor_sighting", "investor_buyer"} for line in kersey.allowed_claims)
