"""The Queen’s Fare dossiers add conversation without changing what counts as proof."""

import pytest

from pretext.v2.contracts import DialogueSegment, InterrogateRequest, SuspectDecision
from pretext.v2.engine import GameSession, ReplyRejected
from pretext.v2.reference import reference_case


@pytest.mark.parametrize(("suspect", "relationship", "opening", "reply"), [
    ("curator", "Kersey", "I’m Edwin Saye.", "Kersey recommended me"),
    ("collector", "Fenn", "I’m Beatrice Vale,", "My family has trusted Fenn"),
    ("butler", "Saye", "I’m Martin Fenn,", "In my view, it’s hard for Saye"),
    ("investor", "Saye", "I’m Hugh Kersey.", "I recommended Saye"),
])
def test_authored_intro_and_relationship_are_dialogue_without_testimony(suspect, relationship, opening, reply):
    session = GameSession(reference_case())
    for question, prefix in (("Who are you?", opening), (f"How do you know {relationship}?", reply)):
        request = InterrogateRequest(suspect_id=suspect, question=question)
        revision, _ = session.suspect_context(request)
        turn, recorded = session.recover_interview(request, revision)
        assert turn.reply.startswith(prefix)
        assert turn.provenance == "deterministic_recovery" and not recorded
    assert session.view().claims == ()


def test_generated_raw_relationship_can_ground_verification_but_cannot_be_rendered():
    from random import Random

    from pretext_agents.v2_generation_creative import compile_creative
    from evaluation.v2_generation_creative_fixtures import DRAFTS

    case = compile_creative(DRAFTS[0], Random(19), legacy_grounding=True)
    session = GameSession(case)
    profile = next(p for p in case.knowledge if p.relationships)
    target, raw = next(iter(profile.relationships.items()))
    subject = session.characters[target]
    request = InterrogateRequest(suspect_id=profile.suspect_id, question=f"How do you know {subject.name}?")
    revision, context = session.suspect_context(request)
    assert context.relationships[target] == raw and context.suggested_source is None
    with pytest.raises(ReplyRejected, match="could not be verified"):
        session.apply_decision(request, SuspectDecision(
            segments=(DialogueSegment(kind="fact", id=f"relationship_{target}"),),
        ), revision)
    turn, added = session.recover_interview(request, revision)
    assert turn.reply and raw not in turn.reply and not added and session.view().claims == ()
    introduction = request.model_copy(update={"question": "Who are you?"})
    revision, _ = session.suspect_context(introduction)
    turn, added = session.recover_interview(introduction, revision)
    assert turn.reply.startswith(f"I’m {context.character.name}, the ")
    assert context.character.introduction not in turn.reply and not added


def scope(session, suspect_id, question="What brings you here?"):
    return session.suspect_context(
        InterrogateRequest(suspect_id=suspect_id, question=question),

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
