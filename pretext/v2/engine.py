"""V2 session authority. Agent execution stays outside the session lock."""
from collections import deque
from dataclasses import dataclass
from threading import RLock
from time import monotonic
from typing import Literal
from uuid import uuid4

from pretext.v2.interview_budget import CharacterBudget
from pretext.v2.interview_diagnostics import diagnose
from pretext.v2.contracts import (
    AccusationRequest, Casebook, CaseDefinition, ClaimLine, DialogueSegment, DirectorContext, DirectorDecision,
    DirectorOption, EventResponseRequest, GameView, HintResponse, InterrogateRequest, InterviewProvenance, InterviewTurn,
    Progress, PublicClaim, PublicEvent, PublicEvidence, PublicObject, PublicResult, SuspectContext,
    SuspectDecision, Theory, UnlockRequest, WordingRejection, WordingReview, WordingVerdict, WordingVerifier,
)
from pretext.v2.dialogue import (
    confrontation_source, conversational_facts, dialogue_phrases, repeats_profile_text, scripted_facts, suggested_source,
)
from pretext.v2.filing import (
    FilingCitations, FilingReferences, FilingRequest, FilingResult, FilingReview, FilingSupport, FilingView,
)
from pretext.v2.reference import REFERENCE_CASE_ID, REFERENCE_FILING_RULE, reference_case
from pretext.v2.validation import combination, hypotheses, indexed, validate_case

HISTORY_LIMIT = 12
CONTEXT_HISTORY_LIMIT = 6
SUSPICION_LIMIT = 5
FILING_AXES = ("who", "how", "why")


class GameError(ValueError):
    """Safe, player-facing state rejection."""


class ReplyRejected(GameError):
    """A proposed interview turn failed a deterministic check or wording review."""

    def __init__(self, code: WordingRejection | Literal["selection", "verification_required", "claim_mismatch"]):
        self.code = code
        super().__init__("The suspect’s reply could not be verified. Please try again.")


@dataclass(frozen=True)
class DirectorTicket:
    checkpoint: int
    context: DirectorContext


class GameSession:
    def __init__(self, case: CaseDefinition, *, source="handcrafted", trace=(), replayed=False,
                 interview_mode="scripted", director_mode="scripted"):
        validate_case(case)
        self.case = case.model_copy(deep=True)
        self.id = str(uuid4())
        self.updated = monotonic()
        self.lock = RLock()
        self.revision = 0
        self.actions = 0
        self.interviews = 0
        self.character_budget = CharacterBudget()
        self.source = source
        self.replayed = replayed and source == "generated"
        self.trace = tuple(trace)
        self.interview_mode = interview_mode
        self.director_mode = director_mode
        self.room_id = case.start_room_id
        self.rooms = indexed(self.case.rooms)
        self.objects = indexed(self.case.evidence, "object_id")
        self.evidence = indexed(self.case.evidence)
        self.puzzles = indexed(self.case.puzzles)
        self.puzzle_objects = {clue.puzzle_id: clue for clue in self.evidence.values() if clue.puzzle_id}
        self.characters = indexed(self.case.characters)
        self.profiles = indexed(self.case.knowledge, "suspect_id")
        self.event_options = indexed(tuple(o for c in self.case.checkpoints for o in c.options))
        self.collected: dict[str, PublicEvidence] = {}
        self.unlocked: set[str] = set()
        self.recorded: dict[str, PublicClaim] = {}
        self.history: dict[str, deque[InterviewTurn]] = {
            who: deque(maxlen=HISTORY_LIMIT) for who in self.characters
        }
        self.suspicion = dict.fromkeys((*self.characters, "player"), 0)
        self.suspicion["player"] = 1
        self.events: dict[str, PublicEvent] = {}
        self.spent_checkpoints: set[int] = set()
        self.director_ticket: DirectorTicket | None = None
        self.casebook = Casebook()
        self.result: PublicResult | None = None
        self.filed_accusation: FilingRequest | None = None

    def _open(self):
        if self.result is not None:
            raise GameError("This case is closed.")

    def _changed(self, *, player=True):
        self.revision += 1
        self.actions += int(player)

    def _citations(self, evidence_ids, claim_ids):
        evidence, claims = set(evidence_ids), set(claim_ids)
        if len(evidence) != len(evidence_ids) or len(claims) != len(claim_ids):
            raise GameError("List each reference once.")
        if not evidence <= self.collected.keys() or not claims <= self.recorded.keys():
            raise GameError("Use evidence and statements already in your casebook.")
        return evidence | claims

    def view(self) -> GameView:
        with self.lock:
            self.updated = monotonic()
            history = sorted((turn for turns in self.history.values() for turn in turns),
                             key=lambda turn: turn.sequence)
            view_type = FilingView if isinstance(self.result, FilingResult) else GameView
            return view_type(
                session_id=self.id, case_id=self.case.id, source=self.source, replayed=self.replayed,
                interview_mode=self.interview_mode, director_mode=self.director_mode,
                title=self.case.title, briefing=self.case.briefing, player_alibi=self.case.player_alibi,
                current_room_id=self.room_id, rooms=self.case.rooms, characters=self.case.characters,
                methods=self.case.methods, motives=self.case.motives,
                objects=tuple(PublicObject(
                    id=clue.object_id, room_id=clue.room_id, name=clue.object_name, puzzle_id=clue.puzzle_id,
                    unlocked=clue.puzzle_id is None or clue.puzzle_id in self.unlocked,
                    collected=clue.id in self.collected,
                ) for clue in self.case.evidence),
                evidence=tuple(self.collected.values()), claims=tuple(self.recorded.values()),
                history=tuple(history), events=tuple(self.events.values()), suspicion=self.suspicion,
                progress=Progress(actions=self.actions, discoveries=len(self.collected),
                                  recorded_claims=len(self.recorded), interview_turns=self.interviews),
                casebook=self.casebook.model_copy(deep=True), trace=self.trace, result=self.result,
            )

    def move(self, room_id: str) -> GameView:
        with self.lock:
            self._open()
            if room_id not in self.rooms:
                raise GameError("Choose a room on the manor map.")
            if room_id != self.room_id:
                self.room_id = room_id
                self._changed()
            return self.view()

    def inspect(self, object_id: str) -> GameView:
        with self.lock:
            self._open()
            clue = self.objects.get(object_id)
            if clue is None or clue.room_id != self.room_id:
                raise GameError("That object is outside this room.")
            if clue.puzzle_id is not None and clue.puzzle_id not in self.unlocked:
                raise GameError("The compartment is locked.")
            if clue.id not in self.collected:
                self.collected[clue.id] = PublicEvidence(
                    id=clue.id, room_id=clue.room_id, object_id=object_id, title=clue.title, text=clue.text,
                )
                self._changed()
            return self.view()

    def _local_puzzle(self, puzzle_id):
        clue = self.puzzle_objects.get(puzzle_id)
        if clue is None or clue.room_id != self.room_id:
            raise GameError("That lock is outside this room.")
        return self.puzzles[puzzle_id]

    def hint(self, puzzle_id: str) -> HintResponse:
        with self.lock:
            self._open()
            return HintResponse(hint=self._local_puzzle(puzzle_id).hint, view=self.view())

    def unlock(self, request: UnlockRequest) -> GameView:
        with self.lock:
            self._open()
            puzzle = self._local_puzzle(request.puzzle_id)
            if puzzle.id in self.unlocked:
                return self.view()
            if not set(puzzle.requires) <= self.collected.keys():
                raise GameError("Inspect the clues for this lock first. You can ask for a hint.")
            if request.code != combination(puzzle, self.evidence):
                raise GameError("The combination does not fit.")
            self.unlocked.add(puzzle.id)
            self._changed()
            return self.view()

    def suspect_context(self, request: InterrogateRequest) -> tuple[int, SuspectContext]:
        with self.lock:
            self._open()
            presented = self._citations(request.presented_evidence_ids, request.presented_claim_ids)
            profile = self.profiles[request.suspect_id]
            current_claims = {id for id, claim in self.recorded.items() if not claim.superseded}
            known = self.collected.keys() | current_claims
            current_presented = presented & known
            allowed = []
            for claim in profile.claims:
                old = self.recorded.get(claim.id)
                if old and old.superseded:
                    continue
                # Do not reintroduce a cover story already retracted before it was recorded.
                if any(claim.id in other.supersedes and other.id in self.recorded for other in profile.claims):
                    continue
                matching = [gate for gate in claim.gates if set(gate.presentation) <= current_presented
                            and set(gate.recorded) <= current_claims]
                if old or matching:
                    allowed.append(ClaimLine(id=claim.id, topic=claim.topic, text=claim.text, kind=claim.kind,
                                             confronted=any(gate.presentation for gate in matching)))
            history = self.history[request.suspect_id]
            character = self.characters[request.suspect_id]
            background = tuple(fact.text for fact in profile.speakable_facts if set(fact.requires) <= known)
            context = SuspectContext(
                character=character, objective=profile.objective,
                acquaintances=tuple(person for id, person in self.characters.items() if id in profile.relationships),
                relationships=profile.relationships, question=request.question, phrases=dialogue_phrases(profile.phrases),
                presented_evidence=tuple(self.collected[id] for id in request.presented_evidence_ids),
                presented_claims=tuple(self.recorded[id] for id in request.presented_claim_ids),
                allowed_claims=tuple(allowed),
                own_claims=tuple(c for c in self.recorded.values() if c.suspect_id == request.suspect_id),
                history=tuple(history)[-CONTEXT_HISTORY_LIMIT:],
                background=background,
                conversation_facts=conversational_facts(character, self.characters, profile.relationships, background),
                scripted_facts=scripted_facts(character, self.characters, profile.relationships, background,
                                              reference=self.case.id == REFERENCE_CASE_ID),
            )
            return self.revision, context.model_copy(update={"suggested_source": suggested_source(context, self.characters)})

    @staticmethod
    def validate_decision(context: SuspectContext, decision: SuspectDecision) -> None:
        allowed = {
            "claim": {line.id for line in context.allowed_claims},
            "fact": {fact.id for fact in context.conversation_facts},
            "phrase": {phrase.id for phrase in context.phrases},
        }
        selected = {(segment.kind, segment.id) for segment in decision.segments}
        if len(selected) != len(decision.segments) or any(id not in allowed[kind] for kind, id in selected):
            raise ReplyRejected("selection")

    def apply_decision(self, request: InterrogateRequest, decision: SuspectDecision,
                       revision: int) -> InterviewTurn:
        """Apply an authored, segment-only reply, including the offline reference script."""
        decision = SuspectDecision.model_validate(decision)
        if decision.wording is not None:
            raise ReplyRejected("verification_required")
        turn, _ = self._commit_interview(request, decision, revision)
        return turn

    async def review_and_apply_decision(
        self, request: InterrogateRequest, decision: SuspectDecision, revision: int,
        verifier: WordingVerifier | None = None,
    ) -> tuple[InterviewTurn, bool]:
        """Authorize each reply and review selected testimony outside the lock before committing it."""
        decision = SuspectDecision.model_validate(decision)
        diagnose("proposal", question=request.question,
                 presented=[*request.presented_evidence_ids, *request.presented_claim_ids],
                 segments=[f"{s.kind}:{s.id}" for s in decision.segments], wording=decision.wording)
        if decision.wording is None:
            return self._commit_interview(request, decision, revision)
        with self.lock:
            context, claim_ids, _ = self._check_interview(request, decision, revision)
            if repeats_profile_text(context, decision.wording):
                raise ReplyRejected("selection")
            confrontation = confrontation_source(context)
            if confrontation and confrontation.id not in claim_ids:
                diagnose("confrontation_unanswered", claim=confrontation.id)
                return self._recover_interview(request, revision, (confrontation,))
            if not claim_ids:
                return self._commit_interview(request, decision, revision, provenance="generated_unverified")
            if verifier is None:
                raise ReplyRejected("verification_required")
            fact_ids = {segment.id for segment in decision.segments if segment.kind == "fact"}
            review = WordingReview(
                wording=decision.wording, character=context.character, acquaintances=context.acquaintances,
                relationships=context.relationships, question=context.question,
                prior_questions=tuple(turn.question for turn in context.history),
                prior_replies=tuple(turn.reply for turn in context.history),
                selected_claims=tuple(line for line in context.allowed_claims if line.id in claim_ids),
                own_claims=context.own_claims, presented_evidence=context.presented_evidence,
                presented_claims=context.presented_claims,
                background=context.background,
                selected_facts=tuple(fact for fact in context.conversation_facts if fact.id in fact_ids),
            )
        verdict = WordingVerdict.model_validate(await verifier(review))
        diagnose("verdict", rejection=verdict.rejection, expressed=verdict.expressed_claim_ids,
                 selected=claim_ids, answers_question=verdict.answers_question)
        expressed, selected = set(verdict.expressed_claim_ids), set(claim_ids)
        if not expressed <= selected:
            raise ReplyRejected("claim_mismatch")
        if not verdict.answers_question:
            return self.recover_interview(request, revision, off_topic=True)
        if verdict.rejection is not None:
            # The verifier found the authorized claim relevant, so use its authored text.
            return self.recover_interview(request, revision, decision, relevant=True)
        if expressed != selected:
            raise ReplyRejected("claim_mismatch")
        return self._commit_interview(request, decision, revision, provenance="verified")

    def recover_interview(
        self, request: InterrogateRequest, revision: int, proposed: SuspectDecision | None = None, *,
        relevant: bool = False, off_topic: bool = False,
    ) -> tuple[InterviewTurn, bool]:
        """Recover from the presented references, the question or eligible proposed testimony.

        Proposed claims are spoken from their authored text, never the unverified wording. Without a
        verifier's relevance finding, only a claim opened by this turn's references or already recorded is used.
        """
        with self.lock:
            self._open()
            if revision != self.revision:
                raise GameError("The case changed during this interview. Please try again.")
            _, context = self.suspect_context(request)
            if confrontation := confrontation_source(context):
                return self._recover_interview(request, revision, (confrontation,))
            segments = ()
            if proposed is not None:
                usable = {line.id for line in context.allowed_claims
                          if relevant or line.confronted or line.id in self.recorded}
                segments = tuple(s for s in proposed.segments if s.kind == "claim" and s.id in usable)
                if segments:
                    try:
                        self._check_interview(request, SuspectDecision(segments=segments), revision)
                    except ReplyRejected:
                        segments = ()
            suggestion = context.suggested_source
            if not segments and suggestion and (not off_topic or suggestion.kind != "claim"):
                segments = (suggestion,)
            if not segments:
                phrase = "clarify" if context.presented_evidence or context.presented_claims else "deflect"
                segments = (DialogueSegment(kind="phrase", id=phrase),)
            return self._recover_interview(request, revision, segments)

    def _recover_interview(self, request: InterrogateRequest, revision: int,
                           segments: tuple[DialogueSegment, ...]) -> tuple[InterviewTurn, bool]:
        decision = SuspectDecision(segments=segments,
                                   attitude="guarded" if segments[0].kind == "phrase" else "neutral")
        return self._commit_interview(request, decision, revision, provenance="deterministic_recovery")

    def _check_interview(
        self, request: InterrogateRequest, decision: SuspectDecision, revision: int,
    ) -> tuple[SuspectContext, tuple[str, ...], set[str]]:
        self._open()
        if revision != self.revision:
            raise GameError("The case changed during this interview. Please try again.")
        _, context = self.suspect_context(request)
        self.validate_decision(context, decision)
        profile = self.profiles[request.suspect_id]
        claim_ids = tuple(segment.id for segment in decision.segments if segment.kind == "claim")
        superseded = {old for claim in profile.claims if claim.id in claim_ids for old in claim.supersedes}
        if superseded.intersection(claim_ids):
            raise ReplyRejected("contradiction")
        return context, claim_ids, superseded

    def _commit_interview(
        self, request: InterrogateRequest, decision: SuspectDecision, revision: int, *,
        provenance: InterviewProvenance = "scripted",
    ) -> tuple[InterviewTurn, bool]:
        with self.lock:
            context, claim_ids, superseded = self._check_interview(
                request, decision, revision,
            )
            profile = self.profiles[request.suspect_id]
            claims = indexed(profile.claims)
            reply = decision.wording
            if reply is None:
                lines = {"claim": claims, "phrase": indexed(context.phrases), "fact": indexed(context.scripted_facts)}
                if any(segment.id not in lines[segment.kind] for segment in decision.segments):
                    raise ReplyRejected("selection")
                reply = " ".join(lines[s.kind][s.id].text for s in decision.segments)
            new_claim = not set(claim_ids) <= self.recorded.keys()
            self.interviews += 1
            turn = InterviewTurn(sequence=self.interviews, suspect_id=request.suspect_id, question=request.question,
                                 reply=reply, attitude=decision.attitude, claim_ids=claim_ids, provenance=provenance)
            for id in claim_ids:
                if id not in self.recorded:
                    self.recorded[id] = PublicClaim(id=id, suspect_id=request.suspect_id,
                                                    text=claims[id].text, superseded=False)
            for old in superseded & self.recorded.keys():
                self.recorded[old] = self.recorded[old].model_copy(update={"superseded": True})
            self.history[request.suspect_id].append(turn)
            diagnose("reply", provenance=turn.provenance, claims=claim_ids, reply=reply)
            self._changed()
            return turn, new_claim

    def reserve_director(self) -> DirectorTicket | None:
        with self.lock:
            if self.result is not None or self.director_ticket is not None:
                return None
            known = self.collected.keys() | self.recorded.keys()
            for checkpoint in self.case.checkpoints:
                if checkpoint.at in self.spent_checkpoints or len(known) < checkpoint.at:
                    continue
                options = tuple(DirectorOption(id=o.id, actor_id=o.actor_id, target_id=o.target_id,
                                               claim=o.claim, supporting_ids=o.requires)
                                for o in checkpoint.options if set(o.requires) <= known
                                and not any(self.recorded[item].superseded
                                            for item in set(o.requires) & self.recorded.keys()))
                if options:
                    context = DirectorContext(options=options, evidence=tuple(self.collected.values()),
                                              claims=tuple(self.recorded.values()), suspicion=self.suspicion)
                    self.spent_checkpoints.add(checkpoint.at)
                    self.director_ticket = DirectorTicket(checkpoint.at, context)
                    return self.director_ticket
            return None

    def _pressure(self, id, delta):
        self.suspicion[id] = max(0, min(SUSPICION_LIMIT, self.suspicion[id] + delta))

    def finish_director(self, ticket: DirectorTicket, decision: DirectorDecision) -> bool:
        with self.lock:
            if self.director_ticket is not ticket:
                return False
            self.director_ticket = None
            if decision.option_id is None:
                return True
            option = next((o for o in ticket.context.options if o.id == decision.option_id), None)
            if option is None or self.result or any(
                self.recorded[item].superseded for item in set(option.supporting_ids) & self.recorded.keys()
            ):
                return False
            self.events[option.id] = PublicEvent(id=option.id, actor_id=option.actor_id,
                                                target_id=option.target_id, claim=option.claim, status="pending")
            self._pressure(option.target_id, 1)
            self._changed(player=False)
            return True

    def respond(self, request: EventResponseRequest) -> GameView:
        with self.lock:
            self._open()
            event = self.events.get(request.event_id)
            if event is None or event.status in {"answered", "dismissed"}:
                raise GameError("This challenge is no longer open.")
            if len(set(request.cited_ids)) != len(request.cited_ids) or not (
                set(request.cited_ids) <= self.collected.keys() | self.recorded.keys()
            ):
                raise GameError("Use evidence and statements already in your casebook.")
            option = self.event_options[event.id]
            response = None
            status = event.status
            adjustment = 0
            if request.action == "defer":
                status = "deferred"
            elif request.action == "dismiss":
                status = "dismissed"
            elif request.action == "defend" and request.use_personal_alibi:
                if not option.allows_personal_alibi:
                    raise GameError("Your personal alibi does not answer this claim.")
                status, response, adjustment = "answered", self.case.player_alibi, -1
            else:
                if request.action == "defend" and event.target_id != "player":
                    raise GameError("Challenge the claim if it concerns another guest.")
                if request.use_personal_alibi or not any(set(path) <= set(request.cited_ids)
                                                         for path in option.counterproof):
                    raise GameError("Those references don’t answer this claim. Try another response or defer.")
                status, response, adjustment = "answered", "Supporting references entered in the record.", -2
            if status != event.status:
                self.events[event.id] = event.model_copy(update={"status": status, "response": response})
                self._pressure(event.target_id, adjustment)
                self._changed()
            return self.view()

    def save_casebook(self, book: Casebook) -> GameView:
        with self.lock:
            self._open()
            known = self.collected.keys() | self.recorded.keys()
            refs = set(book.pinned_ids) | book.notes.keys() | {id for pair in book.links for id in pair}
            links = tuple(sorted({tuple(sorted(pair)) for pair in book.links}))
            if not refs <= known or any(a == b for a, b in links) or len(book.pinned_ids) > 48:
                raise GameError("Use collected items and link two different references.")
            clean = book.model_copy(deep=True, update={"links": links, "pinned_ids": tuple(dict.fromkeys(book.pinned_ids))})
            if self.casebook != clean:
                self.casebook = clean
                self._changed()
            return self.view()

    def _check_filing_choices(self, request: Theory) -> None:
        if (request.suspect_id not in self.characters
                or request.method_id not in {m.id for m in self.case.methods}
                or request.motive_id not in {m.id for m in self.case.motives}):
            raise GameError("Choose a person, a method and a motive from the filing form.")

    def _close_accusation(self, request: Theory, review: FilingReview | None = None) -> None:
        submitted = Theory(suspect_id=request.suspect_id, method_id=request.method_id, motive_id=request.motive_id)
        solution = self.case.crime.theory
        score = sum(value == getattr(solution, field) for field, value in submitted)
        result = dict(correct=score == 3, score=score, submitted=submitted, solution=solution,
                      reconstruction=self.case.crime.reconstruction)
        self.result = PublicResult(**result) if review is None else FilingResult(**result, filing_review=review)
        self._changed()

    def accuse(self, request: AccusationRequest) -> GameView:
        """Strict proof check retained for independent critic and existing engine callers."""
        with self.lock:
            self._open()
            self._check_filing_choices(request)
            refs = self._citations(request.evidence_ids, request.claim_ids)
            if not all(any(set(path) <= refs for path in group.alternatives) for group in self.case.proof):
                raise GameError("The filing needs more support. Cite physical evidence and witness statements "
                                "that establish who acted, how, and why.")
            if request.confirmed:
                self._close_accusation(request)
            return self.view()

    def _review_filing(self, citations: FilingReferences) -> FilingReview:
        case = self.case
        if case.id == REFERENCE_CASE_ID and self.source in {"handcrafted", "fallback"}:
            case = case.model_copy(update={"rules": (*case.rules, REFERENCE_FILING_RULE)})
        admissible = self.collected.keys() | {
            claim.id for profile in self.profiles.values() for claim in profile.claims
            if claim.kind in {"admission", "observation"} and claim.id in self.recorded
            and not self.recorded[claim.id].superseded
        }
        excluded = set()
        support = {}
        totals = (len(self.characters), len(self.case.methods), len(self.case.motives))
        for index, axis in enumerate(FILING_AXES):
            group = getattr(citations, axis)
            refs = self._citations(group.evidence_ids, group.claim_ids)
            excluded.update(refs - admissible)
            # Only return a strength band. Candidate values and applied rules stay private.
            remaining = {row[index] for row in hypotheses(case, refs & admissible)}
            support[axis] = ("supported" if len(remaining) == 1 else
                             "partial" if 1 < len(remaining) < totals[index] else "insufficient")
        return FilingReview(citations=citations, support=FilingSupport(**support),
                            excluded_claim_ids=sorted(excluded))

    def file_accusation(self, request: FilingRequest) -> GameView:
        """Review collected proof, then grade the theory only on confirmed closure."""
        with self.lock:
            if request.confirmed and self.result is not None and request == self.filed_accusation:
                return self.view()
            self._open()
            self._check_filing_choices(request)
            citations = request.citations
            if citations is None:
                shared = FilingCitations(evidence_ids=request.evidence_ids, claim_ids=request.claim_ids)
                citations = FilingReferences(who=shared, how=shared, why=shared)
            elif request.evidence_ids or request.claim_ids:
                raise GameError("Use either grouped citations or one shared list of references.")
            review = self._review_filing(citations)
            if not request.confirmed:
                return FilingView(**self.view().model_dump(), filing_review=review)
            if not request.accept_weak_proof and any(level != "supported" for _, level in review.support):
                raise GameError("Review the evidence for each finding, then choose “File with weak proof” to proceed.")
            self._close_accusation(request, review)
            self.filed_accusation = request.model_copy(deep=True)
            return self.view()


class SessionStore:
    def __init__(self, max_sessions=100, ttl=3600):
        self.sessions: dict[str, GameSession] = {}
        self.lock = RLock()
        self.max_sessions = max_sessions
        self.ttl = ttl

    def create(self, case=None, **options) -> GameSession:
        session = GameSession(case or reference_case(), **options)
        with self.lock:
            now = monotonic()
            self.sessions = {id: s for id, s in self.sessions.items() if now - s.updated < self.ttl}
            if len(self.sessions) >= self.max_sessions:
                raise GameError("Too many open cases. Please try again later.")
            self.sessions[session.id] = session
        return session

    def get(self, session_id: str) -> GameSession:
        with self.lock:
            session = self.sessions.get(session_id)
            if session is None or monotonic() - session.updated >= self.ttl:
                self.sessions.pop(session_id, None)
                raise GameError("This case has expired. Start a new investigation.")
            session.updated = monotonic()
            return session
