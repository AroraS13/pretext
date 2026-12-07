"""Creative decisions for the live architect. No field can set a mechanical fact."""

import re
from dataclasses import dataclass
from unicodedata import category, normalize
from typing import Annotated, Literal

from agents import AgentOutputSchema, ModelBehaviorError
from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from alibi.v2.contracts import Model, SuspectID
from alibi_agents.v2_generation_templates import CHARACTERS

LABEL_MAX = 70
FRAGMENT_MAX = 180
CAST_NAMES = tuple(name for _, name, _ in CHARACTERS)
CAST_ALIASES = re.compile(r"\b(?:" + "|".join(re.escape(word) for name in CAST_NAMES for word in name.split()) + r")\b")
CLOCK = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b|\b\d{1,2}\s*[ap]\.?m\.?\b", re.I)


def normalize_fragment(value):
    if not isinstance(value, str):
        return value
    if any(category(char) in {"Cc", "Cf"} and not char.isspace() for char in value):
        raise PydanticCustomError("invisible_character", "Remove invisible control or formatting characters")
    return " ".join(normalize("NFC", value).split()).rstrip(".!?").rstrip()


def check_fragment(value: str) -> str:
    if CLOCK.search(value):
        raise PydanticCustomError("clock_time", "Leave clock times to the compiler")
    if CAST_ALIASES.search(value) or any(name.casefold() in value.casefold() for name in CAST_NAMES):
        raise PydanticCustomError("cast_name", "Use the assigned guest IDs for identities and omit cast names from fragments")
    return value


Label = Annotated[str, StringConstraints(min_length=3, max_length=LABEL_MAX, strict=True),
                  BeforeValidator(normalize_fragment), AfterValidator(check_fragment)]
Fragment = Annotated[str, StringConstraints(min_length=3, max_length=FRAGMENT_MAX, strict=True),
                     BeforeValidator(normalize_fragment), AfterValidator(check_fragment)]


class GuestResponse(Model):
    id: SuspectID
    role_at_gathering: str
    relationship_to: SuspectID
    relationship: str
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
    def check_consistency(self):
        if len({guest.id for guest in self.guests}) != 4:
            raise PydanticCustomError("duplicate_guest", "Use each of the four guest IDs once", {"field": "guests"})
        for index, guest in enumerate(self.guests):
            if guest.id == guest.relationship_to:
                raise PydanticCustomError("self_relationship", "Choose a different guest ID for the relationship",
                                          {"field": f"guests[{index}].relationship_to"})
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
        if self.title.casefold().replace("’", "'") == "the widow's ruby":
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
    "missing_causal_fields": "Supply the complete ownership, archive and consequence fields",
    "title_unrelated": "Name the exhibit in the title",
    "owner_conflict": "Give the artifact mark and archive record different owners",
    "benefit_not_exposed": "Connect the culprit's named benefit to the exposure caused by the comparison",
    "reference_title": "Choose an original title",
}
_FIELD_CONSTRAINTS = {
    "missing": "Supply this required field",
    "extra_forbidden": "Remove the unrecognized field from this object",
    "string_type": "Supply a JSON string",
    "model_type": "Supply a JSON object with the required fields",
    "list_type": "Supply a JSON array",
    "literal_error": "Use a value listed for this field in the schema",
    "too_short": "Supply exactly four guest records",
    "too_long": "Supply exactly four guest records",
    "string_too_short": "Supply a meaningful fragment of at least three characters",
    "string_too_long": f"Keep labels within {LABEL_MAX} characters and other fragments within {FRAGMENT_MAX}",
    "invisible_character": "Remove invisible control or formatting characters",
    "clock_time": "Leave clock times to the compiler",
    "cast_name": "Reference guests through their typed IDs and omit their names from prose fragments",
}
_FIELDS = set(ArchitectResponse.model_fields) | set(GuestResponse.model_fields) | set(HistoricalResponse.model_fields)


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
            return draft
        except ValidationError as error:
            self.problems = draft_problems(error)
        raise ModelBehaviorError("Architect output failed local validation") from None

def cast(draft: MysteryDraft):
    """Assign the consistent alibi, witness and false lead positions around the chosen culprit."""
    ids = [ident for ident, _, _ in CHARACTERS]
    index = ids.index(draft.culprit)
    return tuple(ids[index:] + ids[:index])


ARCHITECT_INSTRUCTIONS = """Invent a new, compact theft mystery set at Blackwood Manor. Create
the reason this particular object matters, why four guests have been drawn together, what the
player stands to lose and why a past decision has come back to trouble the house. Use concrete
human consequences, in everyday words. The Widow's Ruby is an editorial standard for stakes
and clarity. Invent an unrelated plot. The four role IDs match existing character art.

The Python mechanism is fixed: an exhibit authentic at first bell is stolen at second bell
through a display's rear sliding shelf. Before the end of the evening the assembled guests must
compare an identifying entry on the original exhibit with a sealed archive record before they
can make a decision. Without the original the decision is postponed. The culprit takes it to
prevent that comparison. A suspicious parcel carried by the rival is unrelated, as is a cash
transaction tied to a third object. Insurance has not begun. Do not put times, rooms, alibis,
the theft mechanics or disclosures into any prose field.

Use compact labels and short fragments. Ordinary punctuation, dates in the historical background,
and descriptive quantities are fine. Leave clock times and combination codes to the compiler.
Omit guest names from fragments and use no leading articles on object, parcel and commercial item labels. The exhibit should be
portable and its identifying detail (a noun phrase such as 'a recessed copper tally') visible
through glass. Public significance explains why it mattered before tonight without revealing the
disputed entry. Write gathering as a purpose beginning with a verb ('settle ...'), player_role as
a noun phrase beginning with an article, and player_stakes as an actionable consequence starting
with 'you' ('you must ...'). History is an attributed archive fact written as a complete clause.
Use at most one named historical person and describe that person's role as a noun phrase. The
disputed entry is a noun phrase that identifies what will be compared, such as a particular
ownership or credit entry. Decision is an action starting with a verb. Exposure describes what
the comparison would do to the culprit, starting with a verb ('expose ...', 'cost me ...'); write
in the culprit's own first-person perspective without naming who they are. Rival errand is a
first-person clause explaining the innocent parcel and why the rival kept it quiet.

For each guest, role_at_gathering starts with a verb in third person ('represents ...'). Give
each guest a concrete responsibility that explains why they are attending and that they can
describe openly. Relationship starts with a verb in third person ('trained', 'owes an apology to')
and will be followed by the named guest. Give a relationship or opinion that the speaker can
acknowledge. Private concern starts with a verb and is private authoring context. Public fields cannot hint at who actually took
the exhibit, where it is, the result of the comparison, or what the unrelated parcel contains.
For this schema, the title must name the exhibit. identifying_detail is a unique visible inventory
mark shared by the photograph and archive_record. marked_owner is the owner named by that physical
mark; recorded_owner is the different owner named by archive_record. decision_consequence states
what happens if that discrepancy is established. culprit_benefit is granted only if the decision
proceeds, and exposure must explain in first person how comparison costs the culprit that benefit.
The compiled photograph, archive record and transaction notice must independently support this chain;
never make an incriminating witness statement its only evidence. A revision must address the feedback
while retaining any parts that still work."""
