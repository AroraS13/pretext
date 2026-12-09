"""V2 wire types and server-side authoring and runtime interfaces."""
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Version = Literal["2.0"]
SuspectID = Literal["curator", "collector", "butler", "investor"]
ParticipantID = Literal["curator", "collector", "butler", "investor", "player"]
Source = Literal["handcrafted", "generated", "fallback"]
Attitude = Literal["neutral", "guarded", "defensive", "cooperative"]
ID = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
DialogueText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
References = Annotated[list[ID], Field(max_length=8)]
Citations = Annotated[list[ID], Field(max_length=48)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Room(Model):
    id: ID
    name: str
    description: str


class Character(Model):
    id: SuspectID
    name: str
    role: str
    introduction: str


class Choice(Model):
    id: ID
    label: str


class Theory(Model):
    suspect_id: SuspectID
    method_id: ID
    motive_id: ID


class Puzzle(Model):
    id: ID
    hint: str
    requires: tuple[ID, ...]
    # Each digit is derived from a different or shared clue via a named mark.
    digits: tuple[tuple[ID, ID], tuple[ID, ID], tuple[ID, ID]]


class Evidence(Model):
    id: ID
    room_id: ID
    object_id: ID
    object_name: str
    title: str
    text: str
    puzzle_id: ID | None = None
    marks: dict[ID, int] = Field(default_factory=dict)
    ledger_ids: tuple[ID, ...]


class LedgerEvent(Model):
    id: ID
    minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(ge=0, lt=1440)
    room_id: ID
    actors: tuple[ParticipantID, ...]
    fact: str


class Crime(Model):
    theory: Theory
    event_id: ID
    reconstruction: str


class Gate(Model):
    # OR between gates on a claim, AND within each gate.
    present: tuple[ID, ...] = ()
    recorded: tuple[ID, ...] = ()

    @property
    def presentation(self) -> tuple[str, ...]:
        return self.present or self.recorded


class Claim(Model):
    id: ID
    topic: ID
    text: str
    kind: Literal["observation", "cover_story", "admission", "belief"]
    ledger_ids: tuple[ID, ...] = ()
    gates: tuple[Gate, ...] = (Gate(),)
    supersedes: tuple[ID, ...] = ()


class Phrase(Model):
    id: ID
    text: str


class BackgroundFact(Model):
    """Speakable own history, without a claim ID or any effect on proof."""

    text: DialogueText
    requires: tuple[ID, ...] = ()


class Knowledge(Model):
    suspect_id: SuspectID
    objective: str
    relationships: dict[ParticipantID, str]
    concern: str
    phrases: tuple[Phrase, ...] = Field(max_length=12)
    claims: tuple[Claim, ...] = Field(max_length=12)
    speakable_facts: tuple[BackgroundFact, ...] = Field(default=(), max_length=12)


class Rule(Model):
    # A rule is usable only if every cited item has been obtained.
    requires: tuple[ID, ...]
    suspects: tuple[SuspectID, ...] | None = None
    methods: tuple[ID, ...] | None = None
    motives: tuple[ID, ...] | None = None


class ProofGroup(Model):
    alternatives: tuple[tuple[ID, ...], ...]


class EventOption(Model):
    id: ID
    actor_id: SuspectID
    target_id: ParticipantID
    claim: str
    requires: tuple[ID, ...]
    counterproof: tuple[tuple[ID, ...], ...] = ()
    allows_personal_alibi: bool = False


class Checkpoint(Model):
    at: int = Field(gt=0)
    options: tuple[EventOption, ...]


class CaseDefinition(Model):
    version: Version = "2.0"
    id: ID
    title: str
    briefing: str
    player_alibi: str
    start_room_id: ID
    rooms: tuple[Room, ...]
    characters: tuple[Character, ...]
    methods: tuple[Choice, ...]
    motives: tuple[Choice, ...]
    evidence: tuple[Evidence, ...]
    puzzles: tuple[Puzzle, ...]
    ledger: tuple[LedgerEvent, ...]
    crime: Crime
    knowledge: tuple[Knowledge, ...]
    rules: tuple[Rule, ...]
    proof: tuple[ProofGroup, ...]
    checkpoints: tuple[Checkpoint, ...] = Field(max_length=3)


class PublicEvidence(Model):
    id: ID
    room_id: ID
    object_id: ID
    title: str
    text: str


class PublicObject(Model):
    id: ID
    room_id: ID
    name: str
    puzzle_id: ID | None
    unlocked: bool
    collected: bool


class PublicClaim(Model):
    id: ID
    suspect_id: SuspectID
    text: str
    superseded: bool


InterviewProvenance = Literal["scripted", "generated_unverified", "verified", "deterministic_recovery"]


class InterviewTurn(Model):
    sequence: int
    suspect_id: SuspectID
    question: str
    reply: str
    attitude: Attitude
    claim_ids: tuple[ID, ...]
    provenance: InterviewProvenance = "scripted"


class PublicEvent(Model):
    id: ID
    actor_id: SuspectID
    target_id: ParticipantID
    claim: str
    status: Literal["pending", "deferred", "answered", "dismissed"]
    response: str | None = None


class Casebook(Model):
    pinned_ids: tuple[ID, ...] = ()
    notes: dict[ID, Annotated[str, StringConstraints(max_length=500)]] = Field(default_factory=dict, max_length=48)
    links: tuple[tuple[ID, ID], ...] = Field(default=(), max_length=48)


class Progress(Model):
    actions: int
    discoveries: int
    recorded_claims: int
    interview_turns: int


class PublicResult(Model):
    correct: bool
    score: int
    submitted: Theory
    solution: Theory
    reconstruction: str


class TraceEvent(Model):
    role: Literal["generator", "critic"]
    event: Literal["validated", "review_passed", "unavailable", "rejected", "timeout"]
    requests: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    duration_ms: int = Field(default=0, ge=0)


class GameView(Model):
    version: Version = "2.0"
    session_id: str
    case_id: ID
    source: Source
    replayed: bool = False
    interview_mode: Literal["scripted", "agent"]
    director_mode: Literal["scripted", "agent"]
    title: str
    briefing: str
    player_alibi: str
    current_room_id: ID
    rooms: tuple[Room, ...]
    objects: tuple[PublicObject, ...]
    characters: tuple[Character, ...]
    methods: tuple[Choice, ...]
    motives: tuple[Choice, ...]
    evidence: tuple[PublicEvidence, ...]
    claims: tuple[PublicClaim, ...]
    history: tuple[InterviewTurn, ...]
    events: tuple[PublicEvent, ...]
    suspicion: dict[ParticipantID, int]
    progress: Progress
    casebook: Casebook
    trace: tuple[TraceEvent, ...] = ()
    result: PublicResult | None = None


class MoveRequest(Model):
    room_id: ID


class InspectRequest(Model):
    object_id: ID


class HintRequest(Model):
    puzzle_id: ID


class UnlockRequest(HintRequest):
    code: Annotated[str, StringConstraints(pattern=r"^[0-9]{3}$")]


class HintResponse(Model):
    hint: str
    view: GameView


class InterrogateRequest(Model):
    suspect_id: SuspectID
    question: Question
    presented_evidence_ids: References = Field(default_factory=list)
    presented_claim_ids: References = Field(default_factory=list)


class InterrogateResponse(Model):
    turn: InterviewTurn
    view: GameView


class EventResponseRequest(Model):
    event_id: ID
    action: Literal["defend", "challenge", "defer", "dismiss"]
    use_personal_alibi: bool = False
    cited_ids: References = Field(default_factory=list)


class AccusationRequest(Theory):
    evidence_ids: Citations
    claim_ids: Citations
    confirmed: bool = False


class ClaimLine(Model):
    confronted: bool
    id: ID
    topic: ID
    text: str
    kind: Literal["observation", "cover_story", "admission", "belief"]


class ConversationFact(Model):
    id: ID
    text: str


class DialogueSegment(Model):
    model_config = ConfigDict(revalidate_instances="always")

    kind: Literal["claim", "fact", "phrase"]
    id: ID


class SuspectContext(Model):
    character: Character
    acquaintances: tuple[Character, ...] = ()
    objective: str
    relationships: dict[ParticipantID, str]
    question: Question
    presented_evidence: tuple[PublicEvidence, ...]
    presented_claims: tuple[PublicClaim, ...]
    allowed_claims: tuple[ClaimLine, ...]
    phrases: tuple[Phrase, ...]
    own_claims: tuple[PublicClaim, ...]
    history: tuple[InterviewTurn, ...]
    background: tuple[DialogueText, ...] = ()
    conversation_facts: tuple[ConversationFact, ...] = ()
    scripted_facts: tuple[ConversationFact, ...] = Field(default=(), exclude=True)
    suggested_source: DialogueSegment | None = None


class SuspectDecision(Model):
    model_config = ConfigDict(revalidate_instances="always")

    segments: Annotated[tuple[DialogueSegment, ...], Field(max_length=4)] = ()
    attitude: Attitude = "neutral"
    wording: DialogueText | None = None

    @model_validator(mode="after")
    def require_reply(self):
        if not self.segments and self.wording is None:
            raise ValueError("A reply needs segments or wording.")
        return self


class WordingReview(Model):
    """Scoped sources for reviewing the proposed wording. Questions are untrusted dialogue."""

    wording: DialogueText
    character: Character
    acquaintances: tuple[Character, ...]
    relationships: dict[ParticipantID, str]
    question: Question
    prior_questions: tuple[Question, ...]
    prior_replies: tuple[DialogueText, ...] = ()
    selected_claims: tuple[ClaimLine, ...]
    own_claims: tuple[PublicClaim, ...]
    presented_evidence: tuple[PublicEvidence, ...]
    presented_claims: tuple[PublicClaim, ...]
    background: tuple[DialogueText, ...] = ()
    selected_facts: tuple[ConversationFact, ...] = ()


WordingRejection = Literal[
    "unsupported_assertion", "unauthorized_disclosure", "contradiction", "false_admission", "uncertain",
]


class WordingVerdict(Model):
    model_config = ConfigDict(revalidate_instances="always")

    rejection: WordingRejection | None
    expressed_claim_ids: tuple[ID, ...] = Field(max_length=4)
    # False when a selected claim does not answer the current question.
    answers_question: bool = True


class WordingVerifier(Protocol):
    async def __call__(self, review: WordingReview) -> WordingVerdict: ...


class InterviewUsage(Model):
    model_config = ConfigDict(revalidate_instances="always", strict=True)

    requests: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class InterviewFailure(Model):
    model_config = ConfigDict(revalidate_instances="always")

    code: Literal[
        "timeout", "unavailable", "invalid_output", "guardrail_rejected", "turn_limit", "budget_exhausted",
    ]
    usage: InterviewUsage | None = None
    timeout_boundary: Literal["stage", "provider"] | None = None
    provider_category: Literal[
        "provider_authentication", "provider_permission", "provider_model_or_endpoint", "provider_rate_limit",
        "provider_service_unavailable", "provider_server_error", "provider_connection",
        "provider_unsupported_configuration", "provider_schema_rejected", "provider_invalid_parameters",
        "provider_bad_request", "provider_status_error", "runtime_failure",
    ] | None = None


class InterviewRuntimeError(RuntimeError):
    """Carry only allowlisted diagnostic fields across the SDK integration boundary."""

    def __init__(self, failure: InterviewFailure):
        self.failure = InterviewFailure.model_validate(failure)
        super().__init__("Interview runtime failed.")


class DirectorOption(Model):
    id: ID
    actor_id: SuspectID
    target_id: ParticipantID
    claim: str
    supporting_ids: tuple[ID, ...]


class DirectorContext(Model):
    options: tuple[DirectorOption, ...]
    evidence: tuple[PublicEvidence, ...]
    claims: tuple[PublicClaim, ...]
    suspicion: dict[ParticipantID, int]


class DirectorDecision(Model):
    option_id: ID | None = None


class GenerationOutcome(Model):
    case: CaseDefinition
    source: Literal["generated", "fallback"]
    replayed: bool = Field(default=False, exclude=True)
    trace: tuple[TraceEvent, ...] = Field(default=(), max_length=24)


class SuspectRunner(Protocol):
    async def __call__(self, context: SuspectContext) -> SuspectDecision: ...


class DirectorRunner(Protocol):
    async def __call__(self, context: DirectorContext) -> DirectorDecision: ...


class Generator(Protocol):
    async def __call__(self) -> GenerationOutcome: ...
