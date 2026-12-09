"""Private authoring primitives. Model output selects templates and never supplies factual prose."""

from dataclasses import dataclass
from itertools import permutations
from random import Random
from typing import Literal
from uuid import uuid4

from pretext.v2.contracts import (
    CaseDefinition, Character, Checkpoint, Choice, Claim, Crime, Evidence, Knowledge, LedgerEvent,
    ParticipantID, Phrase, ProofGroup, Puzzle, Room, Rule, SuspectID, Theory,
)

Scenario = Literal["wren_clock", "greyhaven_seal", "winter_prism"]
Sitting = Literal["early", "late"]
Lead = Literal["artifact", "guests"]


@dataclass(frozen=True)
class GenerationSetting:
    venue: str
    document_heading: str
    reference_title: str
    characters: tuple[tuple[SuspectID, str, str], ...]


CURRENT_SETTING = GenerationSetting(
    venue="The Lorn Estate",
    document_heading="THE LORN ESTATE",
    reference_title="The Queen's Fare",
    characters=(
        ("curator", "Edwin Saye", "Curator"),
        ("collector", "Beatrice Vale", "Collector"),
        ("butler", "Martin Fenn", "Butler"),
        ("investor", "Hugh Kersey", "Investor"),
    ),
)
# Version 1 checkpoints must reproduce the story that their reviews signed off on.
LEGACY_SETTING = GenerationSetting(
    venue="Blackwood Manor",
    document_heading="BLACKWOOD",
    reference_title="The Widow's Ruby",
    characters=(
        ("curator", "Edward Crane", "Curator"),
        ("collector", "Evelyn Ashford", "Collector"),
        ("butler", "Thomas Wells", "Butler"),
        ("investor", "Julian Mercer", "Investor"),
    ),
)
CHARACTERS = CURRENT_SETTING.characters
DEFLECTIONS = (
    "Ask me about something I can put on the record.",
    "What is it you think I was doing?",
    "I’ll answer for what I saw, if you can tell me which part concerns you.",
    "I’d rather discuss something you can substantiate.",
)


def profile(suspect: SuspectID, objective: str, concern: str, *claims: Claim,
            relationships: dict[ParticipantID, str] | None = None) -> Knowledge:
    index = next(i for i, (ident, _, _) in enumerate(CHARACTERS) if ident == suspect)
    return Knowledge(
        suspect_id=suspect, objective=objective, concern=concern, claims=claims,
        relationships=relationships or {}, phrases=(Phrase(id="deflect", text=DEFLECTIONS[index]),),
    )


def proof(*alternatives: tuple[str, ...]) -> ProofGroup:
    return ProofGroup(alternatives=alternatives)


@dataclass(frozen=True)
class Story:
    title: str
    opening: str
    leads: tuple[str, str]
    alibi: str
    rooms: tuple[tuple[str, str, str], ...]
    introductions: tuple[str, str, str, str]
    methods: tuple[tuple[str, str], ...]
    motives: tuple[tuple[str, str], ...]
    crime: Crime
    knowledge: tuple[Knowledge, ...]
    rules: tuple[Rule, ...]
    proof: tuple[ProofGroup, ...]
    checkpoints: tuple[Checkpoint, ...]


class Ledger:
    def __init__(self, minute: int, rng: Random, *, avoid_codes: frozenset[str] = frozenset()):
        self.minute = minute
        for _ in range(32):
            digits = rng.sample(range(10), 6)
            # Ledger.lock draws digits in alphabetical label order. Avoid all permutations
            # of either triplet so a number already printed in the story cannot become a code.
            if not any("".join(map(str, order)) in avoid_codes
                       for triplet in (digits[:3], digits[3:]) for order in permutations(triplet)):
                self.digits = iter(digits)
                break
        else:
            raise ValueError("Could not assign lock codes distinct from authored numbers")
        self.events: list[LedgerEvent] = []
        self.evidence: list[Evidence] = []
        self.puzzles: list[Puzzle] = []

    def clock(self, offset=0) -> str:
        hour, minute = divmod(self.minute + offset, 60)
        return f"{hour % 12 or 12}:{minute:02d} p.m."

    def event(self, ident: str, room: str, start: int, end: int, actors: tuple[ParticipantID, ...],
              fact: str) -> str:
        self.events.append(LedgerEvent(id=ident, minute=self.minute + start, end_minute=self.minute + end,
                                      room_id=room, actors=actors, fact=fact))
        return ident

    def record(self, ident: str, room: str, label: str, fact: str, *sources: str, at=3,
               lock: str | None = None, marks: dict[str, int] | None = None) -> str:
        """Render an inspectable record from the ledger's public observation."""
        if marks:
            fact += " " + ", ".join(f"{key.title()} = {digit}" for key, digit in marks.items()) + "."
        observation = self.event(f"record_{ident}", room, at, at, (), fact)
        self.evidence.append(Evidence(id=ident, room_id=room, object_id=f"prop_{ident}", object_name=label,
                                      title=label, text=fact, puzzle_id=lock, marks=marks or {},
                                      ledger_ids=(observation, *sources)))
        return ident

    def lock(self, ident: str, *, index_id: str, legend_id: str, room: str,
             legend_label: str, legend: str, order: tuple[str, str, str], hint: str) -> None:
        # The index is authored as a visible record. Only the wheel values vary between drafts.
        marks = {name: next(self.digits) for name in sorted(order)}
        self.record(legend_id, room, legend_label, legend, at=-15, marks=marks)
        self.puzzles.append(Puzzle(id=ident, hint=hint, requires=(index_id, legend_id),
                                   digits=tuple((legend_id, name) for name in order)))

    def compile(self, story: Story, lead: Lead, rng: Random, *, setting: GenerationSetting = CURRENT_SETTING) -> CaseDefinition:
        methods = [Choice(id=ident, label=label) for ident, label in story.methods]
        motives = [Choice(id=ident, label=label) for ident, label in story.motives]
        rng.shuffle(methods)
        rng.shuffle(motives)
        return CaseDefinition(
            id=f"case_{uuid4().hex}", title=story.title,
            briefing=f"{story.opening} {story.leads[lead == 'guests']}", player_alibi=story.alibi,
            start_room_id="gallery", rooms=tuple(Room(id=i, name=n, description=d) for i, n, d in story.rooms),
            characters=tuple(Character(id=i, name=n, role=r, introduction=description)
                             for (i, n, r), description in zip(setting.characters, story.introductions)),
            methods=tuple(methods), motives=tuple(motives), evidence=tuple(self.evidence),
            puzzles=tuple(self.puzzles), ledger=tuple(sorted(self.events, key=lambda event: event.minute)),
            crime=story.crime, knowledge=story.knowledge, rules=story.rules, proof=story.proof,
            checkpoints=story.checkpoints,
        )
