"""Canonical room template, deterministic case compiler, and known starter case."""
from uuid import uuid4
from alibi.contracts import CaseDraft, CaseDefinition, Room, Character, Evidence, CharacterKnowledge, TestimonyOption

ROOMS = [
    Room(id="gallery", name="Exhibition Gallery", description="The empty display case stands beneath a dim chandelier.", objects=["display_case"]),
    Room(id="library", name="Library", description="Old correspondence and ledgers line the shelves.", objects=["catalog_card", "private_letter"]),
    Room(id="security", name="Security Office", description="A ledger records the credentials issued for the exhibition.", objects=["access_register"]),
    Room(id="study", name="Private Study", description="A locked safe holds a sealed witness report.", objects=["safe"]),
]
CHARACTERS = [
    Character(id="curator", name="Edward Crane", role="Curator", personality="Formal and protective of his reputation"),
    Character(id="collector", name="Evelyn Ashford", role="Collector", personality="Witty and guarded"),
    Character(id="butler", name="Thomas Wells", role="Butler", personality="Reserved and observant"),
    Character(id="investor", name="Julian Mercer", role="Investor", personality="Charming and evasive"),
]
NAMES = {c.id: c.name for c in CHARACTERS}
MOTIVES = {"debt": "to cover a debt", "revenge": "to embarrass the exhibition's patron", "private_collection": "to keep it in a private collection", "career": "to conceal a professional scandal"}
SECRETS = {"replica_purchase": "a purchase of a replica", "unpaid_debt": "an unpaid personal debt", "secret_letter": "a private correspondence", "forged_receipt": "an unrelated altered receipt"}
STARTER = CaseDraft(culprit_id="curator", access_candidates=["curator", "collector"], sighting_candidates=["curator", "investor"], red_herring_id="collector", motive="debt", red_herring_secret="replica_purchase", safe_code="731")

def compile_case(draft: CaseDraft, case_id: str | None = None) -> CaseDefinition:
    """Constrained variation, no unconstrained model prose becomes a physical clue."""
    a, b = set(draft.access_candidates), set(draft.sighting_candidates)
    if len(a) != len(draft.access_candidates) or len(b) != len(draft.sighting_candidates):
        raise ValueError("candidate lists must not contain duplicates")
    if a & b != {draft.culprit_id} or draft.red_herring_id == draft.culprit_id:
        raise ValueError("the two evidence constraints must uniquely identify the culprit; red herring must be innocent")
    names = lambda xs: " or ".join(NAMES[x] for x in xs)
    evidence = [
        Evidence(id="crime_scene", title="Exhibition report", text="The artifact was removed at 9:12 PM. Investigators established the thief used an issued, non-transferable credential and appeared on the service corridor recording. No accomplice was involved.", object_id="display_case", room_id="gallery"),
        Evidence(id="safe_hint", title="Catalog card", text=f"The study safe combination is the three-digit catalog number: {draft.safe_code}.", object_id="catalog_card", room_id="library"),
        Evidence(id="red_herring", title="Private letter", text=f"The letter links {NAMES[draft.red_herring_id]} to {SECRETS[draft.red_herring_secret]}.", object_id="private_letter", room_id="library"),
        Evidence(id="access_log", title="Credential register", text=f"The only credentials active at 9:12 PM belonged to {names(draft.access_candidates)}. Credentials were verified as non-transferable.", object_id="access_register", room_id="security", candidates=draft.access_candidates),
        Evidence(id="witness_report", title="Sealed corridor report", text=f"The recording conclusively limits the person who carried the artifact out at 9:12 PM to {names(draft.sighting_candidates)}.", object_id="safe", room_id="study", requires_unlock=True, candidates=draft.sighting_candidates),
    ]
    knowledge = []
    for c in CHARACTERS:
        # Agents receive only currently eligible, canonical claims, not the solution.
        is_access = c.id in a
        options = [
            TestimonyOption(id="initial", text="I was attending the exhibition. I have nothing to add about the missing artifact."),
            TestimonyOption(id="deny_access", text="I do not recall using an active credential that evening."),
            TestimonyOption(id="deflect", text="There were many guests in the gallery. You should examine the records rather than trust my memory."),
            TestimonyOption(id="access", text=("The register is accurate. My credential was active at that time." if is_access else "The register is accurate. My credential was not active at that time."), requires_evidence=["access_log"], supersedes=["initial", "deny_access"]),
        ]
        if c.id == draft.red_herring_id:
            options += [TestimonyOption(id="secret", text=f"Very well. I was hiding {SECRETS[draft.red_herring_secret]}, but that has nothing to do with this theft.", requires_evidence=["red_herring"], supersedes=["initial"])]
        knowledge.append(CharacterKnowledge(suspect_id=c.id, objective="Protect your reputation; acknowledge credible evidence when pressed.", options=options))
    return CaseDefinition(id=case_id or str(uuid4()), title="The Blackwood Incident", briefing="An artifact disappeared at Blackwood Manor. Inspect the rooms, examine the register and corridor report, and determine who took it.", rooms=ROOMS, characters=CHARACTERS, evidence=evidence, knowledge=knowledge, culprit_id=draft.culprit_id, motive=draft.motive, safe_code=draft.safe_code, required_evidence=["crime_scene", "access_log", "witness_report"], reconstruction=f"{NAMES[draft.culprit_id]} took the artifact {MOTIVES[draft.motive]}. The credential register and corridor report intersect on only this suspect.")

def starter_case() -> CaseDefinition:
    return compile_case(STARTER, "blackwood-starter")

def validate_case(case: CaseDefinition) -> None:
    """Check supported evidence constraints and puzzle reachability, not arbitrary prose."""
    ids = {c.id for c in case.characters}
    evidence = {e.id: e for e in case.evidence}
    if len(evidence) != len(case.evidence) or len(ids) != len(case.characters):
        raise ValueError("duplicate identifiers")
    if not set(case.required_evidence) <= evidence.keys():
        raise ValueError("unknown required evidence")
    candidates = set(ids)
    for e in case.evidence:
        if not any(r.id == e.room_id and e.object_id in r.objects for r in case.rooms):
            raise ValueError("unreachable evidence")
        if e.candidates is not None:
            if not set(e.candidates) <= ids or e.id not in case.required_evidence:
                raise ValueError("bad formal constraint")
            candidates &= set(e.candidates)
    if candidates != {case.culprit_id}:
        raise ValueError("ambiguous case")
    if "safe_hint" not in evidence or evidence["safe_hint"].requires_unlock or case.safe_code not in evidence["safe_hint"].text:
        raise ValueError("safe hint unavailable")
    if "witness_report" not in evidence or not evidence["witness_report"].requires_unlock:
        raise ValueError("safe puzzle not connected")
    for k in case.knowledge:
        if k.suspect_id not in ids or any(not set(o.requires_evidence) <= evidence.keys() for o in k.options):
            raise ValueError("invalid testimony knowledge")
