"""Creative decisions for the live architect. No field can set a mechanical fact."""

import re
from dataclasses import dataclass
from unicodedata import category, normalize
from typing import Annotated, Literal

from agents import AgentOutputSchema, ModelBehaviorError
from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, ValidationError, ValidationInfo, model_validator
from pydantic_core import PydanticCustomError

from pretext.v2.contracts import Model, SuspectID
from pretext_agents.v2_generation_templates import CHARACTERS, CURRENT_SETTING, LEGACY_SETTING, GenerationSetting

LABEL_MAX = 70
FRAGMENT_MAX = 180
CAST_NAMES = {setting: tuple(name for _, name, _ in setting.characters)
              for setting in (CURRENT_SETTING, LEGACY_SETTING)}
CAST_ALIASES = {setting: re.compile(r"\b(?:" + "|".join(re.escape(word) for name in names for word in name.split()) + r")\b")
                for setting, names in CAST_NAMES.items()}
CLOCK = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b|\b\d{1,2}\s*[ap]\.?m\.?\b", re.I)


def draft_setting(info: ValidationInfo) -> GenerationSetting:
    return (info.context or {}).get("generation_setting", CURRENT_SETTING)


def normalize_fragment(value):
    if not isinstance(value, str):
        return value
    if any(category(char) in {"Cc", "Cf"} and not char.isspace() for char in value):
        raise PydanticCustomError("invisible_character", "Remove invisible control or formatting characters")
    return " ".join(normalize("NFC", value).split()).rstrip(".!?").rstrip()


def check_fragment(value: str, info: ValidationInfo) -> str:
    if CLOCK.search(value):
        raise PydanticCustomError("clock_time", "Leave clock times to the compiler")
    setting = draft_setting(info)
    if CAST_ALIASES[setting].search(value) or any(name.casefold() in value.casefold() for name in CAST_NAMES[setting]):
        raise PydanticCustomError("cast_name", "Use the assigned guest IDs for identities and omit cast names from fragments")
    return value


Label = Annotated[str, StringConstraints(min_length=3, max_length=LABEL_MAX, strict=True),
                  BeforeValidator(normalize_fragment), AfterValidator(check_fragment)]
Fragment = Annotated[str, StringConstraints(min_length=3, max_length=FRAGMENT_MAX, strict=True),
                     BeforeValidator(normalize_fragment), AfterValidator(check_fragment)]


class GuestRelationshipResponse(Model):
    target_id: SuspectID
    relationship: str
    opinion: str


class GuestRelationshipDraft(GuestRelationshipResponse):
    relationship: Fragment
    opinion: Fragment


class GuestResponse(Model):
    id: SuspectID
    role_at_gathering: str
    relationship_to: SuspectID
    relationship: str
    relationship_opinion: str
    other_relationships: Annotated[list[GuestRelationshipResponse], Field(min_length=2, max_length=2)]
    voice: str
    public_background: Annotated[list[str], Field(min_length=3, max_length=4)]
    private_concern: str


class HistoricalResponse(Model):
    name: str
    role: str


class ArchitectResponse(Model):
    """Provider contract. Creative text limits and normalization are local decisions."""

    title: str
    object_name: str
    identifying_detail: str
    public_significance: str
    gathering: str
    player_role: str
    player_stakes: str
    history: str
    historical_person: HistoricalResponse | None
    disputed_entry: str
    marked_owner: str
    recorded_owner: str
    archive_record: str
    decision: str
    decision_consequence: str
    culprit_benefit: str
    culprit: SuspectID
    exposure: str
    rival_parcel: str
    rival_errand: str
    commercial_lead: Literal["sale", "pledge"]
    commercial_item: str
    guests: Annotated[list[GuestResponse], Field(min_length=4, max_length=4)]


class GuestDraft(GuestResponse):
    role_at_gathering: Fragment
    relationship: Fragment
    relationship_opinion: Fragment | None = None
    other_relationships: Annotated[list[GuestRelationshipDraft], Field(min_length=2, max_length=2)] | None = None
    voice: Fragment | None = None
    public_background: Annotated[list[Fragment], Field(min_length=3, max_length=4)] | None = None
    private_concern: Fragment


class HistoricalPerson(HistoricalResponse):
    name: Label
    role: Fragment


class MysteryDraft(ArchitectResponse):
    title: Label
    object_name: Label
    identifying_detail: Fragment
    public_significance: Fragment
    gathering: Fragment
    player_role: Fragment
    player_stakes: Fragment
    history: Fragment
    historical_person: HistoricalPerson | None
    disputed_entry: Fragment
    marked_owner: Label | None = None
    recorded_owner: Label | None = None
    archive_record: Label | None = None
    decision: Fragment
    decision_consequence: Fragment | None = None
    culprit_benefit: Label | None = None
    exposure: Fragment
    rival_parcel: Label
    rival_errand: Fragment
    commercial_item: Label
    guests: Annotated[list[GuestDraft], Field(min_length=4, max_length=4)]

    @model_validator(mode="after")
    def check_consistency(self, info: ValidationInfo):
        if len({guest.id for guest in self.guests}) != 4:
            raise PydanticCustomError("duplicate_guest", "Use each of the four guest IDs once", {"field": "guests"})
        guest_ids = {guest.id for guest in self.guests}
        for index, guest in enumerate(self.guests):
            if guest.id == guest.relationship_to:
                raise PydanticCustomError("self_relationship", "Choose a different guest ID for the relationship",
                                          {"field": f"guests[{index}].relationship_to"})
        legacy_dossiers = []
        for index, guest in enumerate(self.guests):
            fields = (guest.relationship_opinion, guest.other_relationships, guest.voice, guest.public_background)
            is_legacy = all(value is None for value in fields)
            legacy_dossiers.append(is_legacy)
            if is_legacy:
                continue
            if any(value is None for value in fields):
                raise PydanticCustomError("missing_dossier_fields", "Supply every generated dossier field",
                                          {"field": f"guests[{index + 1}].dossier"})
            assert guest.other_relationships is not None and guest.public_background is not None
            targets = [guest.relationship_to, *(relation.target_id for relation in guest.other_relationships)]
            if len(set(targets)) != 3 or set(targets) != guest_ids - {guest.id}:
                raise PydanticCustomError("relationship_coverage", "Describe each of the other three guests once",
                                          {"field": f"guests[{index + 1}].relationships"})
            if len({fact.casefold() for fact in guest.public_background}) != len(guest.public_background):
                raise PydanticCustomError("duplicate_background", "Use distinct public background facts",
                                          {"field": f"guests[{index + 1}].public_background"})
        if any(legacy_dossiers) and not all(legacy_dossiers):
            raise PydanticCustomError("mixed_legacy_dossiers", "Supply dossiers for all guests or use a legacy checkpoint",
                                      {"field": "guests.dossier"})
        items = {re.sub(r"^(?:the|a|an) ", "", label.casefold())
                 for label in (self.object_name, self.rival_parcel, self.commercial_item)}
        if len(items) != 3:
            raise PydanticCustomError("duplicate_item", "Use distinct objects for the exhibit, parcel and transaction",
                                      {"field": "object_name,rival_parcel,commercial_item"})
        causal_fields = (self.marked_owner, self.recorded_owner, self.archive_record,
                         self.decision_consequence, self.culprit_benefit)
        if not all(value is None for value in causal_fields):
            if any(value is None for value in causal_fields):
                raise PydanticCustomError("missing_causal_fields", "Supply every field in the causal contract",
                                          {"field": "marked_owner,recorded_owner,archive_record,decision_consequence,culprit_benefit"})
            assert self.marked_owner is not None and self.recorded_owner is not None
            assert self.culprit_benefit is not None
            title_words = set(re.findall(r"[a-z0-9]+", self.title.casefold()))
            artifact_words = set(re.findall(r"[a-z0-9]+", self.object_name.casefold())) - {"the", "a", "an"}
            if not title_words & artifact_words:
                raise PydanticCustomError("title_unrelated", "Name the exhibit in the title", {"field": "title"})
            owners = {re.sub(r"^(?:the|a|an) ", "", owner.casefold())
                      for owner in (self.marked_owner, self.recorded_owner)}
            if len(owners) != 2:
                raise PydanticCustomError("owner_conflict", "The physical mark and archive record must name different owners",
                                          {"field": "marked_owner,recorded_owner"})
            if self.culprit_benefit.casefold() not in self.exposure.casefold():
                raise PydanticCustomError("benefit_not_exposed", "Explain how discovering the dispute costs the culprit the named benefit",
                                          {"field": "culprit_benefit,exposure"})
        if self.title.casefold().replace("’", "'") == draft_setting(info).reference_title.casefold():
            raise PydanticCustomError("reference_title", "Choose an original title", {"field": "title"})
        return self


@dataclass(frozen=True)
class DraftProblem:
    category: str
    field: str
    constraint: str


_CROSS_FIELD = {
    "duplicate_guest": "Use the four distinct guest IDs once each",
    "self_relationship": "Choose a different guest ID for the relationship",
    "duplicate_item": "Use three distinct objects for the exhibit, parcel and transaction",
    "missing_dossier_fields": "Supply voice, personal background, and relationships for every guest",
    "relationship_coverage": "Describe each other guest exactly once with an attributed opinion",
    "duplicate_background": "Use distinct personal background facts",
    "mixed_legacy_dossiers": "Supply the complete generated dossier for every guest",
    "missing_causal_fields": "Supply the complete ownership, archive and consequence fields",
    "title_unrelated": "Name the exhibit in the title",
    "owner_conflict": "Give the artifact mark and archive record different owners",
    "benefit_not_exposed": (
        "Repeat the full culprit_benefit text verbatim as a contiguous substring within exposure. "
        "Explain in first person how the comparison would cost the culprit that benefit"
    ),
    "reference_title": "Choose an original title",
}
_FIELD_CONSTRAINTS = {
    "missing": "Supply this required field",
    "extra_forbidden": "Remove the unrecognized field from this object",
    "string_type": "Supply a JSON string",
    "model_type": "Supply a JSON object with the required fields",
    "list_type": "Supply a JSON array",
    "literal_error": "Use a value listed for this field in the schema",
    "string_too_short": "Supply a meaningful fragment of at least three characters",
    "string_too_long": f"Keep labels within {LABEL_MAX} characters and other fragments within {FRAGMENT_MAX}",
    "invisible_character": "Remove invisible control or formatting characters",
    "clock_time": "Leave clock times to the compiler",
    "cast_name": "Reference guests through their typed IDs and omit their names from prose fragments",
}
_LIST_CONSTRAINTS = {
    "guests": "Supply exactly four guest records",
    "other_relationships": "Supply exactly two relationship records",
    "public_background": "Supply three or four distinct public background facts",
}
_FIELDS = (set(ArchitectResponse.model_fields) | set(GuestResponse.model_fields)
           | set(GuestRelationshipResponse.model_fields) | set(HistoricalResponse.model_fields))


def draft_problems(error: ValidationError) -> tuple[DraftProblem, ...]:
    problems = []
    for item in error.errors(include_input=False, include_url=False)[:6]:
        code = item["type"]
        if code == "json_invalid":
            problems.append(DraftProblem("schema_parsing", "draft", "Return a valid JSON object"))
            continue
        if code in _CROSS_FIELD:
            problems.append(DraftProblem("cross_field_validation", item["ctx"]["field"], _CROSS_FIELD[code]))
            continue
        path = ""
        for part in item["loc"]:
            if isinstance(part, int):
                path += "[item {}]".format(part + 1)
            elif part in _FIELDS:
                path += ("." if path else "") + part
            else:
                # An unknown key can contain model prose. Report only its containing object.
                break
        constraint = _FIELD_CONSTRAINTS.get(code, "Use the required schema type")
        limit = item.get("ctx", {}).get("max_length")
        if code == "string_too_long" and limit in (LABEL_MAX, FRAGMENT_MAX):
            constraint = f"Use at most {limit} characters for this field"
        elif code in ("too_short", "too_long"):
            constraint = _LIST_CONSTRAINTS.get(path.rsplit(".", 1)[-1], constraint)
        problems.append(DraftProblem("field_constraint" if path or code == "extra_forbidden" else "schema_parsing",
                                     path or "draft", constraint))
    return tuple(problems)


class ArchitectOutputSchema(AgentOutputSchema):
    def __init__(self):
        super().__init__(ArchitectResponse)
        self.problems: tuple[DraftProblem, ...] = ()

    def validate_json(self, json_str: str) -> MysteryDraft:
        try:
            draft = MysteryDraft.model_validate_json(json_str, strict=True)
            if any(value is None for value in (draft.marked_owner, draft.recorded_owner, draft.archive_record,
                                               draft.decision_consequence, draft.culprit_benefit)):
                self.problems = (DraftProblem(
                    "cross_field_validation", "causal_fields", _CROSS_FIELD["missing_causal_fields"],
                ),)
                raise ModelBehaviorError("Architect output omitted causal fields") from None
            if any(any(value is None for value in (
                guest.relationship_opinion, guest.other_relationships, guest.voice, guest.public_background,
            )) for guest in draft.guests):
                self.problems = (DraftProblem(
                    "cross_field_validation", "guests.dossier", _CROSS_FIELD["missing_dossier_fields"],
                ),)
                raise ModelBehaviorError("Architect output omitted dossier fields") from None
            return draft
        except ValidationError as error:
            self.problems = draft_problems(error)
        raise ModelBehaviorError("Architect output failed local validation") from None

def cast(draft: MysteryDraft):
    """Assign the consistent alibi, witness and false lead positions around the chosen culprit."""
    ids = [ident for ident, _, _ in CHARACTERS]
    index = ids.index(draft.culprit)
    return tuple(ids[index:] + ids[:index])


ARCHITECT_INSTRUCTIONS = f"""Invent a new, compact theft mystery set at {CURRENT_SETTING.venue}. Create
the reason this particular object matters, why four guests have been drawn together, what the
player stands to lose and why a past decision has come back to trouble the house. Use concrete
human consequences in everyday words. Prefer one familiar object, one ownership dispute and one direct
consequence. Keep guest backgrounds simple. Invent an original plot and title. Use each guest ID
exactly once in guests (curator, collector, butler, investor).

The Python mechanism is fixed: an exhibit authentic at first bell is stolen at second bell
through a display's rear sliding shelf. Before the end of the evening the assembled guests must
compare an identifying entry on the original exhibit with a sealed archive record before they
can make a decision. Without the original the decision is postponed. The culprit takes it to
prevent that comparison. A suspicious parcel carried by the rival is unrelated, as is a cash
transaction tied to a third object. Insurance has not begun. Do not put times, rooms, alibis,
the theft mechanics or disclosures into any prose field.

Return one complete JSON object with all required fields and no surrounding prose. Aim for short
labels and one brief clause per field. Use 3–{LABEL_MAX} characters for each label (title, object_name, historical_person.name, marked_owner,
recorded_owner, archive_record, culprit_benefit, rival_parcel and commercial_item). Use 3–{FRAGMENT_MAX}
characters for each other free-text fragment. Ordinary punctuation, historical dates and
descriptive quantities are fine. Omit invisible control and formatting characters. Leave clock
times and combination codes to the compiler. Refer to guests by ID in identity fields and omit
their first and last names from prose. Use three distinct items for object_name, rival_parcel and
commercial_item, with no leading articles on those labels. The exhibit should be portable and its
identifying detail (a noun phrase such as 'a recessed copper tally') visible through glass. Public
significance explains why it mattered before tonight without revealing the disputed entry.
Write gathering as a purpose beginning with a verb ('settle ...'), player_role as
a noun phrase beginning with an article, and player_stakes as an actionable consequence starting
with 'you' ('you must ...'). History is an attributed archive fact written as a complete clause.
Use at most one named historical person and describe that person's role as a noun phrase. The
disputed entry is a noun phrase that identifies what will be compared, such as a particular
ownership or credit entry. Decision is an action starting with a verb. Exposure describes what
the comparison would do to the culprit, starting with a verb ('expose ...', 'cost me ...'); write
in the culprit's own first-person perspective without naming who they are. Rival errand is a
first-person clause explaining the innocent parcel and why the rival kept it quiet.

For each guest, role_at_gathering starts with a verb in third person ('represents ...'). Write at
least two words each for gathering and role_at_gathering. Give each guest a concrete responsibility
that explains why they are attending and that they can describe openly. relationship and the
relationship in each other_relationships entry are first-person verb phrases that follow
'I' in the compiled sentence ('have worked with'); the compiler supplies each target's name.
Give a relationship or attributed opinion the speaker can acknowledge. Use another guest's ID for
relationship_to and give a first-person relationship_opinion about that guest. Private concern starts
with a verb and stays out of voice, relationships and public facts. Public fields cannot hint at
who actually took the exhibit, where it is, the result of the comparison, or what the unrelated
parcel contains. For every guest, write a short voice instruction that describes style only, plus
three distinct short first-person public_background facts about harmless personal history, work
or preferences. These facts become authorized canonical background. Keep private_concern, hidden
evidence, secret actions, the culprit's solution and the result of the archive comparison out of
them. other_relationships must cover each of the other two guests exactly once, with a first-person
verb phrase and attributed opinion. Leave factual observations about tonight's events to the
compiler, which derives them from the canonical ledger and gates them on evidence or recorded
statements.

Name the exhibit in the title using at least one word from object_name other than 'the', 'a' or 'an'.
identifying_detail is a unique visible inventory mark shared by the photograph and archive_record.
marked_owner is the owner named by that physical mark. recorded_owner is the different owner named
by archive_record. decision_consequence states what happens if that discrepancy is established.
culprit_benefit is granted only if the decision proceeds. exposure must explain in first person how
comparison costs the culprit that benefit and
must repeat the full culprit_benefit text verbatim as a contiguous substring. For example, use
culprit_benefit = "exclusive appraisal rights" and exposure = "cost me my exclusive appraisal rights".
The compiled photograph, archive record and transaction notice must independently support this chain;
never make an incriminating witness statement its only evidence. A revision must address the feedback
while retaining any parts that still work."""
