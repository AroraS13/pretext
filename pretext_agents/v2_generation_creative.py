"""Compile the rear-shelf mechanism with an architect's story and a private ledger."""

import re
from random import Random

from pretext.v2.contracts import BackgroundFact, CaseDefinition, Checkpoint, Claim, Crime, EventOption, Gate, Rule, Theory
from pretext.v2.validation import require, validate_case
from pretext_agents.v2_generation_draft import MysteryDraft, cast
from pretext_agents.v2_generation_templates import CURRENT_SETTING, LEGACY_SETTING, GenerationSetting, Ledger, Story, profile, proof

ROOMS = (
    ("gallery", "Exhibition Gallery", "The manor's display cabinet stands in front of a service passage."),
    ("library", "Library", "Tonight's paperwork shares a table with the household books."),
    ("security", "Security Office", "A locked recorder drawer holds the display cabinet's paper trace."),
    ("study", "Private Study", "The desk faces the library's delivery hatch. The archive is in the safe."),
    ("music", "Music Room", "The table beside the bell has been set aside for tonight's inventory."),
)
WHO = ("desk_record", "bell_register", "passage_plan", "parcel_receipt", "parcel_account", "hatch_account")
HOW = ("empty_display", "mount_photo", "display_trace", "mount_account")
WHY = ("decision_notice", "cash_receipt", "archive_letter", "objection_account")
ESSENTIAL = ("parcel_account", "hatch_account", "mount_account", "objection_account")
DISCLOSURE_GATES = {
    "parcel_account": Gate(present=("parcel_receipt",)),
    "hatch_account": Gate(present=("desk_record",), recorded=("parcel_account",)),
    "mount_account": Gate(present=("mount_photo",)),
    "objection_account": Gate(present=("archive_letter",)),
}
CHARACTER_OBJECTIVE = "Explain your role and speak from your authorized knowledge. Protect undisclosed details."


def sentence_start(fragment: str) -> str:
    return fragment[0].upper() + fragment[1:]


def _legacy_dossiers(draft: MysteryDraft) -> bool:
    return all(all(value is None for value in (
        guest.relationship_opinion, guest.other_relationships, guest.voice, guest.public_background,
    )) for guest in draft.guests)


def _sentence(fragment: str) -> str:
    return fragment if fragment.endswith((".", "!", "?")) else f"{fragment}."


def creative_relationships(draft: MysteryDraft, setting: GenerationSetting):
    """Project all authored relationships while retaining the old checkpoint shape."""
    names = {ident: name for ident, name, _ in setting.characters}
    legacy = _legacy_dossiers(draft)
    result = {}
    for guest in draft.guests:
        if legacy:
            result[guest.id] = {
                guest.relationship_to: f"{names[guest.id]} {guest.relationship} {names[guest.relationship_to]}."
            }
            continue
        relationships = [(guest.relationship_to, guest.relationship, guest.relationship_opinion)]
        relationships.extend((item.target_id, item.relationship, item.opinion)
                             for item in guest.other_relationships or ())
        result[guest.id] = {
            target: f"I {relationship} {names[target]}. {_sentence(opinion or '')}"
            for target, relationship, opinion in relationships
        }
    return result


def creative_background(draft: MysteryDraft, setting: GenerationSetting):
    """Project public architect fields and individually scoped compiler facts."""
    culprit, rival, observer, partner = cast(draft)
    names = {ident: name for ident, name, _ in setting.characters}
    professions = {ident: role.lower() for ident, _, role in setting.characters}
    if _legacy_dossiers(draft):
        followups = {
            rival: BackgroundFact(text=f"{names[rival]} waited at the library hatch with the parcel.",
                                 requires=("parcel_account",)),
            observer: BackgroundFact(
                text=f"{names[observer]} signed the switchboard slip at the study desk at the second bell.",
                requires=("desk_record",),
            ),
            partner: BackgroundFact(
                text=f"{names[partner]} and the investigator were taking inventory in the music room at the second bell.",
                requires=("bell_register",),
            ),
            culprit: BackgroundFact(
                text="The comparison notice requires the guests to postpone the decision if the original is unavailable.",
                requires=("decision_notice",),
            ),
        }
        return {guest.id: (
            BackgroundFact(text=f"{names[guest.id]} is the {professions[guest.id]}."),
            BackgroundFact(text=f"{names[guest.id]} {guest.role_at_gathering}."),
            BackgroundFact(text=f"The guests gathered to {draft.gathering}."),
            followups[guest.id],
        ) for guest in draft.guests}

    followups = {
        rival: (
            BackgroundFact(text=f"I waited at the library hatch with the {draft.rival_parcel}.",
                           requires=("parcel_account",)),
            BackgroundFact(text=_sentence(draft.rival_errand), requires=("parcel_account",)),
        ),
        observer: (
            BackgroundFact(text="I signed for the telephone connection at the study desk at the second bell.",
                           requires=("desk_record",)),
            BackgroundFact(text=f"From the study desk I saw {names[rival]} remain at the hatch through the call.",
                           requires=("desk_record", "parcel_account")),
        ),
        partner: (
            BackgroundFact(text=f"I checked {draft.identifying_detail} on {draft.object_name} at the first bell.",
                           requires=("mount_photo",)),
            BackgroundFact(text="I took inventory with you at the music-room table at the second bell.",
                           requires=("bell_register",)),
        ),
        culprit: (
            BackgroundFact(text="The comparison notice requires the guests to postpone the decision if the original is unavailable.",
                           requires=("decision_notice",)),
            BackgroundFact(text=f"I asked {names[partner]} to call off the comparison.",
                           requires=("objection_account",)),
        ),
    }
    return {guest.id: (
        BackgroundFact(text=f"I am the {professions[guest.id]} at {setting.venue}."),
        *(BackgroundFact(text=_sentence(fact)) for fact in guest.public_background or ()),
        BackgroundFact(text=f"{names[guest.id]} {guest.role_at_gathering}."),
        BackgroundFact(text=f"The guests gathered to {draft.gathering}."),
        *followups[guest.id],
    ) for guest in draft.guests}


def creative_setting(case: CaseDefinition) -> GenerationSetting:
    cast = tuple((person.id, person.name, person.role) for person in case.characters)
    return LEGACY_SETTING if cast == LEGACY_SETTING.characters else CURRENT_SETTING


def with_creative_grounding(case: CaseDefinition, draft: MysteryDraft) -> CaseDefinition:
    setting = creative_setting(case)
    background = creative_background(draft, setting)
    relationships = creative_relationships(draft, setting)
    guests = {guest.id: guest for guest in draft.guests}
    legacy = _legacy_dossiers(draft)
    return case.model_copy(update={"knowledge": tuple(
        profile.model_copy(update={
            "speakable_facts": background[profile.suspect_id],
            "relationships": relationships[profile.suspect_id],
            "objective": (CHARACTER_OBJECTIVE if legacy else
                          f"{_sentence(guests[profile.suspect_id].voice or '')} {CHARACTER_OBJECTIVE}"),
        })
        for profile in case.knowledge
    )})


def validate_creative_grounding(case: CaseDefinition, draft: MysteryDraft) -> None:
    """Require only grounded projections, and keep the mechanism's admissions gated."""
    causal_fields = (draft.marked_owner, draft.recorded_owner, draft.archive_record,
                     draft.decision_consequence, draft.culprit_benefit)
    if any(value is None for value in causal_fields):
        raise ValueError("Legacy drafts do not contain the new causal evidence contract")
    assert draft.marked_owner is not None and draft.recorded_owner is not None
    assert draft.archive_record is not None and draft.decision_consequence is not None
    assert draft.culprit_benefit is not None
    setting = creative_setting(case)
    expected = creative_background(draft, setting)
    expected_relationships = creative_relationships(draft, setting)
    legacy = _legacy_dossiers(draft)
    guests = {guest.id: guest for guest in draft.guests}
    names = {ident: name for ident, name, _ in setting.characters}
    evidence = {item.id: item.text for item in case.evidence}
    observed_gates = {}
    require({"mount_photo", "archive_letter", "decision_notice"} <= evidence.keys(),
            "Required documentary evidence for the causal explanation is incomplete")
    require(draft.marked_owner.casefold() != draft.recorded_owner.casefold(),
            "The artifact mark and archive record must document a real ownership discrepancy")
    require(draft.culprit_benefit.casefold() in draft.exposure.casefold(),
            "The culprit's exposure must name the benefit threatened by discovery")
    require(
        draft.identifying_detail.casefold() in evidence["mount_photo"].casefold()
        and draft.marked_owner.casefold() in evidence["mount_photo"].casefold()
        and draft.identifying_detail.casefold() in evidence["archive_letter"].casefold()
        and draft.archive_record.casefold() in evidence["archive_letter"].casefold()
        and draft.recorded_owner.casefold() in evidence["archive_letter"].casefold(),
        "The physical mark and documentary record must establish conflicting owners for the same identified artifact",
    )
    decision_notice = evidence["decision_notice"].casefold()
    require(
        draft.disputed_entry.casefold() in decision_notice
        and draft.decision_consequence.casefold() in decision_notice
        and draft.culprit_benefit.casefold() in decision_notice
        and names[draft.culprit].casefold() in decision_notice,
        "The transaction record must connect the ownership comparison to its consequence and the culprit's benefit",
    )
    require(len(draft.gathering.split()) >= 2, "Generated gathering needs a concrete purpose")
    for profile in case.knowledge:
        guest = guests[profile.suspect_id]
        objective = (CHARACTER_OBJECTIVE if legacy else
                 f"{_sentence(guest.voice or '')} {CHARACTER_OBJECTIVE}")
        require(profile.speakable_facts == expected[profile.suspect_id] and profile.objective == objective
            and profile.concern == guest.private_concern,
            "Generated background must match authorized facts and prerequisites")
        require(len(guest.role_at_gathering.split()) >= 2
            and profile.relationships == expected_relationships[profile.suspect_id],
            "Each generated suspect needs duties and authorized relationships")
        if not legacy:
            require(6 <= len(profile.speakable_facts) <= 10,
                "Each generated dossier needs 6–10 authorized speakable facts")
            exposed = " ".join((profile.objective, *(fact.text for fact in profile.speakable_facts),
                    *profile.relationships.values()))
            require(guest.private_concern.casefold() not in exposed.casefold(),
                "Private authoring concerns must not enter speakable dossier context")
        for claim in profile.claims:
            if claim.id in DISCLOSURE_GATES:
                observed_gates[claim.id] = claim.gates
    require(observed_gates == {claim: (gate,) for claim, gate in DISCLOSURE_GATES.items()},
            "Generated revelations must retain discovery prerequisites")


def compile_creative(
    draft: MysteryDraft, rng: Random, *, legacy_grounding: bool = False, legacy_checkpoint: bool = False,
    setting: GenerationSetting = CURRENT_SETTING,
):
    draft = MysteryDraft.model_validate(draft.model_dump(), context={"generation_setting": setting})
    legacy_causality = all(value is None for value in (
        draft.marked_owner, draft.recorded_owner, draft.archive_record,
        draft.decision_consequence, draft.culprit_benefit,
    ))
    if legacy_causality and not legacy_checkpoint:
        raise ValueError("Legacy drafts may only be reproduced from saved checkpoints")
    if not legacy_causality and any(value is None for value in (
        draft.marked_owner, draft.recorded_owner, draft.archive_record,
        draft.decision_consequence, draft.culprit_benefit,
    )):
        raise ValueError("Causal draft fields must be complete")
    if not legacy_causality:
        assert draft.marked_owner is not None and draft.recorded_owner is not None
        assert draft.archive_record is not None and draft.decision_consequence is not None
        assert draft.culprit_benefit is not None
    printed_triplets = frozenset(re.findall(r"(?=([0-9]{3}))", draft.model_dump_json()))
    log = Ledger(rng.choice((1240, 1290)), rng, avoid_codes=printed_triplets)
    culprit, rival, observer, partner = cast(draft)
    names = {ident: name for ident, name, _ in setting.characters}
    rival_name, observer_name, partner_name = (names[person] for person in (rival, observer, partner))
    artifact = f"the {draft.object_name}"
    first, second = log.clock(-4), log.clock()
    commercial = "Private sale" if draft.commercial_lead == "sale" else "Loan secured against a pledge"
    profit = "Sell the exhibit privately" if draft.commercial_lead == "sale" else "Pledge the exhibit for a private loan"

    exhibited = log.event("original_display", "gallery", -4, -4, (partner,),
                          f"{partner_name} checked {draft.identifying_detail} on {artifact} at the first bell.")
    objection = log.event("objection", "music", -2, -2, (culprit, partner),
                          f"{names[culprit]} told {partner_name}, “Showing the entry would {draft.exposure}.”")
    theft = log.event("theft", "gallery", 0, 1, (culprit,),
                      f"{names[culprit]} drew the rear shelf into the passage, took {artifact} and pushed it back.")
    waiting = log.event("parcel", "library", 0, 1, (rival,),
                        f"{rival_name} waited at the delivery hatch with the {draft.rival_parcel}. "
                        f"Privately, {rival_name} explained: “{draft.rival_errand}.”")
    desk = log.event("desk_call", "study", 0, 1, (observer,),
                     f"{observer_name} signed for a telephone connection at the study desk at the second bell "
                     f"and watched {rival_name} at the hatch throughout it.")
    register = log.event("inventory", "music", 0, 1, ("player", partner),
                         f"The player and {partner_name} were taking inventory at the second bell.")

    log.record("empty_display", "gallery", "Display cabinet",
               "The glass lid still has its paper seal. The shelf below it is empty. "
               "A narrow line in the dust runs toward the back of the cabinet.", theft)
    photo_text = f"The photograph shows {artifact} through glass. You can make out {draft.identifying_detail}. "
    if not legacy_causality:
        photo_text += f"The ownership mark reads: {draft.marked_owner}. "
    photo_text += "On the back, someone has written “First bell — inventory photograph.”"
    log.record("mount_photo", "gallery", "Photograph of the cabinet", photo_text, exhibited)
    log.record("passage_plan", "security", "Passage plan",
               "The cabinet can be opened from its rear passage or through the sealed glass. The library "
               "delivery hatch is visible from the study desk. It takes more than a minute to reach the "
               "rear passage from any of the library hatch, study desk or music room.")
    log.record("parcel_receipt", "library", "Delivery receipt",
               f"{setting.document_heading} • PRIVATE DELIVERY\n\nReceived from: {rival_name}\n"
               f"Item: {draft.rival_parcel}\nCollection point: Library hatch\n"
               "Time of delivery: left blank")
    log.record("desk_record", "study", "Switchboard slip",
               f"{setting.document_heading} • TELEPHONE\n\nDesk: Private Study\nConnected: Second bell, {second}\n"
               f"Signed at the desk by: {observer_name}", desk)
    log.record("bell_register", "music", "Inventory register",
               f"SECOND BELL • {second}\n\nAt the music-room table: {partner_name} and you. "
               "Both entries are signed.", register)
    if legacy_causality:
        decision_notice_text = (
            f"Tonight's decision: {draft.decision}.\n\nBefore the decision can go ahead, the guests must "
            f"compare {draft.disputed_entry} on {artifact} with the sealed archive record. "
            "If the original is unavailable, postpone the decision. Insurance begins only after "
            "the comparison is signed off. The signature line is blank."
        )
        cash_receipt_text = (
            f"{setting.document_heading} • RECEIVED IN CASH\n\nPurpose: {commercial}\nItem covered: {draft.commercial_item}\n"
            f"The clerk has struck out the original item line for {artifact} and initialled the correction."
        )
    else:
        decision_notice_text = (
            f"Tonight's decision: {draft.decision}.\n\nBefore the decision can go ahead, the guests must "
            f"compare {draft.disputed_entry} on {artifact} with the sealed archive record. "
            f"If that comparison establishes an ownership discrepancy, {draft.decision_consequence}. "
            f"The agreement grants {names[culprit]} {draft.culprit_benefit} only if the decision proceeds; "
            f"the discrepancy would cost {names[culprit]} that benefit. "
            "If the original is unavailable, postpone the decision. Insurance begins only after "
            "the comparison is signed off. The signature line is blank."
        )
        cash_receipt_text = (
            f"{setting.document_heading} • RECEIVED IN CASH\n\nPurpose: {commercial}\nItem covered: {draft.commercial_item}\n"
            "This receipt covers that item only; it does not list the exhibit."
        )
    log.record("decision_notice", "library", "Comparison notice", decision_notice_text)
    log.record("cash_receipt", "library", "Cash receipt", cash_receipt_text)
    log.record("recorder_index", "gallery", "Recorder index",
               "To open the recorder drawer, use the office legend. Enter the numbers for BELL, SHELF, GLASS, in that order.")
    log.lock("playback_drawer", index_id="recorder_index", legend_id="office_legend", room="security",
             legend_label="Office legend plate", legend="RECORDER DRAWER", order=("bell", "shelf", "glass"),
             hint="The Recorder index in the gallery gives the order. The office legend plate gives the numbers.")
    log.record("display_trace", "security", "Recorder drawer",
               f"DISPLAY CABINET • PAPER TRACE\n\n{first} — first bell, no movement.\n"
               f"{second} — second bell, rear shelf out and back in under a minute.\n"
               "The line for the glass lid stays flat throughout.", theft, lock="playback_drawer")
    log.record("safe_index", "study", "Safe index",
               "To open the study safe, enter the numbers for INK, PRESS, FILE, in that order. Use the library inventory card.")
    log.lock("study_safe", index_id="safe_index", legend_id="inventory_card", room="library",
             legend_label="Library inventory card", legend="ARCHIVE SAFE", order=("ink", "press", "file"),
             hint="The safe index gives the order. The Library inventory card gives the numbers.")
    history = f"{draft.history[0].upper()}{draft.history[1:]}."
    if draft.historical_person:
        person = draft.historical_person
        history = f"{person.name} served as {person.role}. {history}"
    if legacy_causality:
        archive_letter_text = (
            f"To the person chairing tonight's meeting,\n\n{history} Look for {draft.disputed_entry} "
            f"on {artifact} before you {draft.decision}. Compare it with the record in this file before anyone signs. "
            f"If you need to ask about objections, {partner_name} was taking notes.\n\nThe keeper of the archive"
        )
    else:
        archive_letter_text = (
            f"To the person chairing tonight's meeting,\n\n{history} The {draft.archive_record} entry indexed by "
            f"{draft.identifying_detail} identifies {artifact} as belonging to {draft.recorded_owner}. "
            f"The physical mark on the exhibit names {draft.marked_owner}. These records describe different owners. "
            f"Compare {draft.disputed_entry} before you {draft.decision}; the original must be present before anyone signs. "
            f"If you need to ask about objections, {partner_name} was taking notes.\n\nThe keeper of the archive"
        )
    log.record("archive_letter", "study", "Archive letter", archive_letter_text, lock="study_safe")

    claims = {
        rival: [Claim(id="parcel_account", topic="parcel", kind="admission", ledger_ids=(waiting,),
                      gates=(DISCLOSURE_GATES["parcel_account"],),
                      text=f"The {draft.rival_parcel} was mine. {sentence_start(draft.rival_errand)}. "
                           "I waited at the library hatch, but I couldn't see the clock from there.")],
        observer: [Claim(id="hatch_account", topic="hatch", kind="observation", ledger_ids=(desk, waiting),
                         gates=(DISCLOSURE_GATES["hatch_account"],),
                         text="From the study desk I could see the person carrying that parcel. I signed the "
                              "switchboard slip at the second bell. They were still at the hatch a minute later.")],
        partner: [
            Claim(id="mount_account", topic="photograph", kind="observation", ledger_ids=(exhibited,),
                  gates=(DISCLOSURE_GATES["mount_account"],),
                  text=f"I checked {draft.identifying_detail} myself before I took that photograph at the first bell. "
                       "That's how I knew the exhibit was the original."),
            Claim(id="objection_account", topic="comparison", kind="observation", ledger_ids=(objection,),
                  gates=(DISCLOSURE_GATES["objection_account"],),
                  text=f"{names[culprit]} asked me to call off the comparison. The words I remember were "
                       f"“Showing the entry would {draft.exposure}.”"),
        ],
        culprit: [Claim(id="decision_account", topic="decision", kind="belief",
                        text="We should wait until the exhibit turns up before we sign anything.")],
    }
    guests = {guest.id: guest for guest in draft.guests}
    relationships = {
        ident: f"{guests[ident].relationship} {names[guests[ident].relationship_to]}"
        for ident in names
    }
    dossier_relationships = creative_relationships(draft, setting)
    legacy_dossiers = _legacy_dossiers(draft)
    if legacy_causality:
        reconstruction = (
            f"{names[culprit]} took {artifact} at {second}, during the second bell. "
            "The cabinet's paper trace records the shelf sliding into the passage while the lid stayed sealed. "
            f"{observer_name} saw {rival_name} at the hatch. You and {partner_name} were in the music room.\n\n"
            f"The guests needed to compare {draft.disputed_entry} before they could {draft.decision}. "
            f"The archive records what happened. {sentence_start(draft.history)}. {names[culprit]} told "
            f"{partner_name}, “Showing the entry would {draft.exposure}.” "
            "Taking the original postponed the comparison. The other cash receipt concerned a different item."
        )
    else:
        reconstruction = (
            f"{names[culprit]} took {artifact} at {second}, during the second bell. "
            "The cabinet's paper trace records the shelf sliding into the passage while the lid stayed sealed. "
            f"{observer_name} saw {rival_name} at the hatch. You and {partner_name} were in the music room.\n\n"
            f"The photograph identifies {artifact} by {draft.identifying_detail} and shows its mark naming "
            f"{draft.marked_owner}. The {draft.archive_record} independently assigns that same item to "
            f"{draft.recorded_owner}. The guests needed this comparison before they could {draft.decision}. "
            f"The notice records that the discrepancy would mean {draft.decision_consequence} and cost "
            f"{names[culprit]} {draft.culprit_benefit}. {sentence_start(draft.history)}. "
            f"{names[culprit]} also told {partner_name}, “Showing the entry would {draft.exposure}.” "
            "Taking the original postponed the comparison. The other cash receipt concerned a different item."
        )
    story = Story(
        title=draft.title,
        opening=f"Someone stole {artifact} from its display at {setting.venue}. "
                f"The guests had gathered to {draft.gathering}. {sentence_start(draft.public_significance)}. "
                f"You came as {draft.player_role}, and {draft.player_stakes}.",
        leads=("The guests cannot make their decision without the original. They are waiting for you in the gallery.",) * 2,
        alibi=f"You and {partner_name} were signing the inventory in the music room at the second bell.",
        rooms=ROOMS,
        introductions=tuple(f"{names[ident]} {guests[ident].role_at_gathering}. "
                            f"{names[ident]} {relationships[ident]}." for ident in names),
        methods=(("rear_shelf", "Slide the shelf out from the rear passage"),
                 ("glass_lid", "Lift the glass and take the exhibit"),
                 ("earlier_removal", "Remove the original before the first bell")),
        motives=(("prevent_comparison", "Stop the guests comparing the exhibit to the archive"),
                 ("private_transaction", profit), ("insurance", "Collect an insurance payment")),
        crime=Crime(theory=Theory(suspect_id=culprit, method_id="rear_shelf", motive_id="prevent_comparison"),
                    event_id=theft, reconstruction=reconstruction),
        knowledge=tuple(profile(
            ident,
            (f"During the interview, {guests[ident].private_concern}." if legacy_dossiers else
             f"{_sentence(guests[ident].voice or '')} {CHARACTER_OBJECTIVE}"),
            guests[ident].private_concern, *claims[ident], relationships=dossier_relationships[ident],
        ) for ident in names),
        rules=(
            Rule(requires=("desk_record", "bell_register", "passage_plan"), suspects=(culprit, rival)),
            Rule(requires=WHO, suspects=(culprit,)),
            Rule(requires=HOW, methods=("rear_shelf",)),
            Rule(requires=WHY, motives=("prevent_comparison",)),
        ),
        proof=(proof(WHO), proof(HOW), proof(WHY)),
        checkpoints=(Checkpoint(at=4, options=(EventOption(
            id="inventory_challenge", actor_id=rival, target_id="player",
            claim="Can you say where you were when the second bell rang?",
            requires=("empty_display",), counterproof=(("bell_register",),), allows_personal_alibi=True,
        ),)),),
    )
    case = log.compile(story, "artifact", rng, setting=setting)
    if not legacy_grounding:
        case = with_creative_grounding(case, draft)
        if not legacy_causality:
            validate_creative_grounding(case, draft)
    validate_case(case)
    return case
