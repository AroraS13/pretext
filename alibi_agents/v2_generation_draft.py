"""Creative decisions for the live architect. No field can set a mechanical fact."""

import re
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from alibi.v2.contracts import Model, SuspectID
from alibi_agents.v2_generation_templates import CHARACTERS

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=45)]
Fragment = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=120)]


class GuestDraft(Model):
    id: SuspectID
    role_at_gathering: Fragment
    relationship_to: SuspectID
    relationship: Fragment
    private_concern: Fragment


class HistoricalPerson(Model):
    name: Label
    role: Fragment


class MysteryDraft(Model):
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
    decision: Fragment
    culprit: SuspectID
    exposure: Fragment
    rival_parcel: Label
    rival_errand: Fragment
    commercial_lead: Literal["sale", "pledge"]
    commercial_item: Label
    guests: Annotated[list[GuestDraft], Field(min_length=4, max_length=4)]

    @model_validator(mode="after")
    def check_fragments(self):
        if len({guest.id for guest in self.guests}) != 4:
            raise ValueError("Supply each of the four guest IDs once")
        if any(guest.id == guest.relationship_to for guest in self.guests):
            raise ValueError("Each relationship needs another guest")
        names = {self.object_name.casefold(), self.rival_parcel.casefold(), self.commercial_item.casefold()}
        if len(names) != 3:
            raise ValueError("The exhibit, parcel and commercial item must be distinct")
        if self.title.casefold() in {"the widow’s ruby", "the widow's ruby"}:
            raise ValueError("Use an original title")
        cast_words = {word.casefold() for _, name, _ in CHARACTERS for word in name.split()}
        for key, value in self.model_dump().items():
            fragments = [value] if isinstance(value, str) else []
            if key == "historical_person" and value:
                fragments = list(value.values())
            if key == "guests":
                fragments = [guest[field] for guest in value
                             for field in ("role_at_gathering", "relationship", "private_concern")]
            for passage in fragments:
                if (re.search(r"[^\w ,’'–-]|[\d_\n\r]", passage)
                        or cast_words & set(re.findall(r"[^\W\d_]+", passage.casefold()))):
                    raise ValueError("Use a single plain fragment with no dates or cast names")
        return self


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

Supply short fragments without terminal punctuation, dates, quotes or guest names. Use present
tense and no leading articles on object, parcel and commercial item labels. The exhibit should be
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

For each guest, role_at_gathering starts with a verb in third person ('represents ...').
Relationship starts with a verb in third person ('trained', 'owes an apology to') and will be
followed by the named guest. Private concern starts with a verb and should guide the actor's
behavior without containing speakable evidence. Public fields cannot hint at who actually took
the exhibit, where it is, the result of the comparison, or what the unrelated parcel contains.
A revision must address the feedback while retaining any parts that still work."""
