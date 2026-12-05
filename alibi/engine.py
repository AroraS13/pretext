"""Authoritative local session state. No model calls; all writes are guarded."""
from dataclasses import dataclass, field
from threading import RLock
from time import monotonic
from uuid import uuid4
from alibi.contracts import (CaseDefinition, GameView, PublicEvidence, PublicResult, PublicTestimony, PublicTrace, SuspectDecision, InterrogateRequest)
from alibi.cases import starter_case, validate_case

class GameError(ValueError):
    pass

@dataclass
class GameSession:
    case: CaseDefinition
    id: str = field(default_factory=lambda: str(uuid4()))
    current_room: str = "gallery"
    evidence_ids: set[str] = field(default_factory=set)
    safe_unlocked: bool = False
    testimony: list[PublicTestimony] = field(default_factory=list)
    trace: list[PublicTrace] = field(default_factory=list)
    result: PublicResult | None = None
    source: str = "starter"
    updated: float = field(default_factory=monotonic)
    revision: int = 0
    lock: RLock = field(default_factory=RLock, repr=False)

    def ensure_open(self):
        if self.result is not None:
            raise GameError("Case closed; start a new case.")

    def view(self) -> GameView:
        with self.lock:
            self.updated = monotonic()
            return GameView(session_id=self.id, case_id=self.case.id, title=self.case.title, briefing=self.case.briefing, rooms=self.case.rooms, characters=self.case.characters, current_room=self.current_room, evidence=[PublicEvidence(id=e.id, title=e.title, text=e.text, room_id=e.room_id) for e in self.case.evidence if e.id in self.evidence_ids], safe_unlocked=self.safe_unlocked, testimony=self.testimony[-40:], trace=self.trace[-30:], result=self.result, source=self.source)

    def move(self, room_id: str):
        with self.lock:
            self.ensure_open()
            if room_id not in {r.id for r in self.case.rooms}:
                raise GameError("Unknown room")
            self.current_room = room_id
            self.revision += 1
            return self.view()

    def inspect(self, object_id: str):
        with self.lock:
            self.ensure_open()
            room = next(r for r in self.case.rooms if r.id == self.current_room)
            if object_id not in room.objects:
                raise GameError("Object is not in this room")
            for e in self.case.evidence:
                if e.object_id == object_id and e.room_id == self.current_room:
                    if e.requires_unlock and not self.safe_unlocked:
                        raise GameError("The safe is locked")
                    self.evidence_ids.add(e.id)
            self.revision += 1
            return self.view()

    def unlock(self, code: str):
        with self.lock:
            self.ensure_open()
            if self.current_room != "study":
                raise GameError("Visit the study first")
            if code != self.case.safe_code:
                raise GameError("Incorrect combination")
            self.safe_unlocked = True
            self.revision += 1
            return self.view()

    def accuse(self, suspect_id: str, evidence_ids: list[str]):
        with self.lock:
            self.ensure_open()
            if not set(evidence_ids) <= self.evidence_ids:
                raise GameError("Cannot cite undiscovered evidence")
            if not set(self.case.required_evidence) <= set(evidence_ids):
                raise GameError("Gather and cite the crime-scene, access, and corridor reports first")
            self.result = PublicResult(correct=suspect_id == self.case.culprit_id, culprit_id=self.case.culprit_id, reconstruction=self.case.reconstruction)
            self.revision += 1
            return self.view()

    def suspect_context(self, request: InterrogateRequest):
        """Return only this suspect's allowed options and scoped history. No full case."""
        with self.lock:
            self.ensure_open()
            if len(self.testimony) >= 30:
                raise GameError("Interrogation limit reached; finish the case")
            if not set(request.presented_evidence_ids) <= self.evidence_ids:
                raise GameError("Cannot present undiscovered evidence")
            k = next(k for k in self.case.knowledge if k.suspect_id == request.suspect_id)
            history = [t for t in self.testimony if t.suspect_id == request.suspect_id]
            # Disclosure must be explicitly presented or previously recorded as admitted.
            admitted = {t.testimony_id for t in history}
            superseded = {old for o in k.options if o.id in admitted for old in o.supersedes}
            presented = set(request.presented_evidence_ids)
            allowed = [o for o in k.options if o.id not in superseded and (o.id in admitted or set(o.requires_evidence) <= presented)]
            return {"revision": self.revision, "character": next(c for c in self.case.characters if c.id == request.suspect_id), "objective": k.objective, "options": allowed, "history": history[-8:], "presented_evidence": [e for e in self.view().evidence if e.id in presented]}

    def apply_decision(self, request: InterrogateRequest, decision: SuspectDecision, revision: int):
        with self.lock:
            if revision != self.revision:
                raise GameError("Game changed; please retry interrogation")
            context = self.suspect_context(request)
            option = next((o for o in context["options"] if o.id == decision.testimony_id), None)
            if decision.testimony_id is not None and option is None:
                raise GameError("Unauthorized testimony blocked")
            text = option.text if option else "I have nothing further to say about that."
            response = PublicTestimony(suspect_id=request.suspect_id, testimony_id=decision.testimony_id, question=request.question, response=text, tone=decision.tone)
            self.testimony.append(response)
            self.revision += 1
            self.trace.append(PublicTrace(role="suspect", event="decision_validated", detail="Canonical testimony rendered"))
            return response, self.view()

class SessionStore:
    """Single-process, bounded, ephemeral; don't use for durable multi-instance storage."""
    def __init__(self, max_sessions=100, ttl=3600):
        self.sessions: dict[str, GameSession] = {}
        self.lock = RLock()
        self.max_sessions = max_sessions
        self.ttl = ttl

    def create(self, case=None, source="starter", trace=None):
        case = case or starter_case()
        validate_case(case)
        with self.lock:
            now = monotonic()
            self.sessions = {k: v for k, v in self.sessions.items() if now-v.updated < self.ttl}
            if len(self.sessions) >= self.max_sessions:
                raise GameError("Session limit reached; try again later")
            session = GameSession(case=case.model_copy(deep=True), source=source, trace=list(trace or []))
            self.sessions[session.id] = session
            return session

    def get(self, session_id):
        with self.lock:
            session = self.sessions.get(session_id)
            if session is None or monotonic()-session.updated >= self.ttl:
                self.sessions.pop(session_id, None)
                raise GameError("Session not found or expired; start a new case")
            session.updated = monotonic()
            return session

store = SessionStore()
