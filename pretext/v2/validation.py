"""Deterministic validation of authored ledger structure, reachability and proof."""
from dataclasses import dataclass
from itertools import combinations, product

from pretext.v2.contracts import CaseDefinition, Evidence, Puzzle

SUSPECTS = {"curator", "collector", "butler", "investor"}


def indexed(items, attribute="id"):
    index = {getattr(item, attribute): item for item in items}
    if len(index) != len(items):
        raise ValueError(f"Duplicate {attribute}")
    return index


def require(condition, message):
    if not condition:
        raise ValueError(message)


def combination(puzzle: Puzzle, evidence: dict[str, Evidence]) -> str:
    return "".join(str(evidence[clue_id].marks[mark]) for clue_id, mark in puzzle.digits)


def hypotheses(case: CaseDefinition, known: set[str]) -> set[tuple[str, str, str]]:
    suspects = {person.id for person in case.characters}
    methods = {choice.id for choice in case.methods}
    motives = {choice.id for choice in case.motives}
    for rule in case.rules:
        if set(rule.requires) <= known:
            suspects.intersection_update(rule.suspects if rule.suspects is not None else suspects)
            methods.intersection_update(rule.methods if rule.methods is not None else methods)
            motives.intersection_update(rule.motives if rule.motives is not None else motives)
    return set(product(suspects, methods, motives))


@dataclass(frozen=True)
class Reachable:
    evidence: set[str]
    puzzles: set[str]
    claims: set[str]


def reachable(case: CaseDefinition, *, blocked: frozenset[str] = frozenset()) -> Reachable:
    """Closure of valid actions with known puzzle answers and cooperative mock turns."""
    evidence: set[str] = set()
    puzzles: set[str] = set()
    claims: set[str] = set()
    while True:
        count = len(evidence) + len(puzzles) + len(claims)
        evidence.update(e.id for e in case.evidence if e.id not in blocked
                        and (e.puzzle_id is None or e.puzzle_id in puzzles))
        puzzles.update(p.id for p in case.puzzles if p.id not in blocked and set(p.requires) <= evidence)
        known = evidence | claims
        claims.update(c.id for k in case.knowledge for c in k.claims if c.id not in blocked
                      and any(set(gate.presentation) <= known and set(gate.recorded) <= claims for gate in c.gates))
        if count == len(evidence) + len(puzzles) + len(claims):
            return Reachable(evidence, puzzles, claims)


def validate_case(case: CaseDefinition) -> None:
    rooms = indexed(case.rooms)
    people = indexed(case.characters)
    methods = indexed(case.methods)
    motives = indexed(case.motives)
    evidence = indexed(case.evidence)
    objects = indexed(case.evidence, "object_id")
    puzzles = indexed(case.puzzles)
    ledger = indexed(case.ledger)
    knowledge = indexed(case.knowledge, "suspect_id")
    claims = indexed(tuple(claim for k in case.knowledge for claim in k.claims))
    require(set(people) == set(knowledge) == SUSPECTS, "Expected one profile per canonical suspect")
    require(case.start_room_id in rooms and 4 <= len(rooms) <= 6, "Invalid room map")
    require(12 <= len(objects) <= 18 and len(puzzles) == 2, "Expected 12–18 clues and two puzzles")
    require(len(methods) >= 2 and len(motives) >= 2, "Method and motive need alternatives")
    require(0 < len(case.proof) <= 6 and all(0 < len(g.alternatives) <= 4 for g in case.proof),
            "Proof groups must have bounded, nonempty alternatives")
    require(not (evidence.keys() & claims.keys() or puzzles.keys() & (evidence.keys() | claims.keys())),
            "Evidence, puzzle and claim IDs must be distinct")
    refs = evidence.keys() | claims.keys()
    truth = (case.crime.theory.suspect_id, case.crime.theory.method_id, case.crime.theory.motive_id)
    require(truth[0] in people and truth[1] in methods and truth[2] in motives, "Unknown solution field")
    require(case.crime.event_id in ledger and ledger[case.crime.event_id].actors == (truth[0],),
            "Link the crime to the culprit’s ledger event")
    for item in ledger.values():
        require(item.room_id in rooms and item.minute <= item.end_minute, "Invalid ledger time or location")
    for a, b in combinations(ledger.values(), 2):
        require(a.room_id == b.room_id or not set(a.actors).intersection(b.actors)
                or a.end_minute <= b.minute or b.end_minute <= a.minute,
                "Ledger actor overlaps in different rooms")
    for clue in evidence.values():
        require(clue.room_id in rooms and (clue.puzzle_id is None or clue.puzzle_id in puzzles),
                "Unknown evidence room or puzzle")
        require(clue.ledger_ids and set(clue.ledger_ids) <= ledger.keys(), "Missing physical source in ledger")
        require(all(0 <= digit <= 9 for digit in clue.marks.values()), "Puzzle marks must be single digits")
    for puzzle in puzzles.values():
        require(len(set(puzzle.requires)) >= 2 and set(puzzle.requires) <= evidence.keys(),
                "Each puzzle needs at least two distinct physical clues")
        require(sum(clue.puzzle_id == puzzle.id for clue in evidence.values()) == 1,
                "Each puzzle must protect one prop")
        require(all(clue_id in puzzle.requires and mark in evidence[clue_id].marks
                    for clue_id, mark in puzzle.digits), "Unknown puzzle digit source")
        code = combination(puzzle, evidence)
        require(all(code not in clue.text for clue in evidence.values()) and code not in puzzle.hint,
                "Puzzle solution appears verbatim in a clue or hint")
    for profile in knowledge.values():
        require(all(set(fact.requires) <= refs for fact in profile.speakable_facts),
                "Unknown background fact prerequisites")
        phrases = indexed(profile.phrases)
        require("deflect" in phrases and profile.claims, "Each suspect needs a safe deflection and claims")
        own_cover = {claim.id for claim in profile.claims if claim.kind == "cover_story"}
        for claim in profile.claims:
            require(claim.gates and all(set(gate.present) <= refs and set(gate.recorded) <= claims.keys()
                                        for gate in claim.gates), "Unknown or empty claim prerequisites")
            require(all(len(set(gate.presentation)) <= 8 for gate in claim.gates), "Claim exceeds presentation limit")
            require(set(claim.ledger_ids) <= ledger.keys() and (claim.ledger_ids or claim.kind == "belief"),
                    "Missing claim provenance")
            require(not claim.supersedes or (set(claim.supersedes) <= own_cover and claim.kind == "admission"),
                    "Only an admission can supersede its own cover story")
            for old_id in claim.supersedes:
                for dependent in claims.values():
                    if any(old_id in gate.present or old_id in gate.recorded for gate in dependent.gates):
                        require(all(old_id in gate.present or old_id in gate.recorded for gate in claim.gates),
                                "Supersession could prevent a required claim from being recorded")
    admissible = evidence.keys() | {c.id for c in claims.values() if c.kind in {"observation", "admission"}}
    for rule in case.rules:
        require(rule.requires and set(rule.requires) <= admissible, "Unsupported reasoning rule")
        for allowed, choices, answer in zip((rule.suspects, rule.methods, rule.motives),
                                            (people, methods, motives), truth):
            require(allowed is None or (set(allowed) <= choices.keys() and answer in allowed),
                    "A rule contradicts the ledger solution")
    for group in case.proof:
        require(all(path and set(path) <= admissible for path in group.alternatives), "Unknown proof citation")

    reached = reachable(case)
    require(reached.evidence == evidence.keys() and reached.claims == claims.keys()
            and reached.puzzles == puzzles.keys(), "Unreachable clue, claim or lock")
    require(len({row[0] for row in hypotheses(case, reached.evidence)}) >= 2,
            "Physical evidence alone identifies the culprit")
    require(hypotheses(case, reached.evidence | reached.claims) == {truth}, "Full case does not resolve all axes")
    for paths in product(*(group.alternatives for group in case.proof)):
        citations = set().union(*paths)
        require(citations & claims.keys() and citations & evidence.keys()
                and hypotheses(case, citations) == {truth}, "A proof path does not uniquely support the solution")
    require(any(len({row[0] for row in hypotheses(case, reached.evidence | reachable(
        case, blocked=frozenset({claim_id})).claims)}) >= 2 for claim_id in reached.claims),
        "Removing a critical confrontation must preserve a competing suspect")

    milestones = [c.at for c in case.checkpoints]
    require(milestones == sorted(set(milestones)), "Checkpoints must be distinct and ordered")
    options = indexed(tuple(option for c in case.checkpoints for option in c.options))
    pairs = {(o.actor_id, o.target_id) for o in options.values()}
    require(len(pairs) == len(options), "Duplicate event actor/target pair")
    for checkpoint in case.checkpoints:
        require(checkpoint.options and checkpoint.at <= len(refs), "Unreachable event checkpoint")
    for option in options.values():
        require(option.actor_id != option.target_id and option.requires and set(option.requires) <= refs,
                "Unfounded NPC event")
        require(all(path and set(path) <= admissible for path in option.counterproof), "Invalid event counterproof")
        require(not option.allows_personal_alibi or option.target_id == "player", "Invalid personal alibi response")
