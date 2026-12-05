"""Shared API and agent data contracts. Change only with both owners' agreement."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

SuspectID = Literal["curator", "collector", "butler", "investor"]
Motive = Literal["debt", "revenge", "private_collection", "career"]
Secret = Literal["replica_purchase", "unpaid_debt", "secret_letter", "forged_receipt"]

class CaseDraft(StrictModel):
    """Generator selects a constrained mystery; compile_case builds canonical facts."""
    culprit_id: SuspectID
    access_candidates: list[SuspectID] = Field(min_length=2, max_length=3)
    sighting_candidates: list[SuspectID] = Field(min_length=2, max_length=3)
    red_herring_id: SuspectID
    motive: Motive
    red_herring_secret: Secret
    safe_code: str = Field(pattern=r"^[0-9]{3}$")

class Room(StrictModel):
    id: str
    name: str
    description: str
    objects: list[str]

class Character(StrictModel):
    id: SuspectID
    name: str
    role: str
    personality: str

class Evidence(StrictModel):
    id: str
    title: str
    text: str
    object_id: str
    room_id: str
    requires_unlock: bool = False
    # Internal formal constraint; never emitted directly in player API.
    candidates: list[SuspectID] | None = None

class TestimonyOption(StrictModel):
    id: str
    text: str
    # Empty requirements means available initially. This is not a prompt-only rule.
    requires_evidence: list[str] = Field(default_factory=list)
    supersedes: list[str] = Field(default_factory=list)

class CharacterKnowledge(StrictModel):
    suspect_id: SuspectID
    objective: str
    options: list[TestimonyOption]

class CaseDefinition(StrictModel):
    id: str
    title: str
    briefing: str
    rooms: list[Room]
    characters: list[Character]
    evidence: list[Evidence]
    knowledge: list[CharacterKnowledge]
    culprit_id: SuspectID
    motive: Motive
    safe_code: str
    required_evidence: list[str]
    reconstruction: str

class CriticVerdict(StrictModel):
    # Only the harness compares guessed culprit with the private answer.
    culprit_id: SuspectID | None = None
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    ambiguity: str = ""
    suggested_revision: str = ""
    solvable: bool

class SuspectDecision(StrictModel):
    # No arbitrary factual prose goes directly to player. Render canonical option text.
    testimony_id: str | None = None
    tone: Literal["neutral", "guarded", "defensive", "cooperative"] = "neutral"

class PublicEvidence(StrictModel):
    id: str
    title: str
    text: str
    room_id: str

class PublicTestimony(StrictModel):
    suspect_id: SuspectID
    testimony_id: str | None = None
    question: str
    response: str
    tone: str

class PublicTrace(StrictModel):
    role: str
    event: str
    # Never put raw prompts, private tool args, or secret facts here.
    detail: str = ""

class PublicResult(StrictModel):
    correct: bool
    culprit_id: SuspectID
    reconstruction: str

class GameView(StrictModel):
    session_id: str
    case_id: str
    title: str
    briefing: str
    rooms: list[Room]
    characters: list[Character]
    current_room: str
    evidence: list[PublicEvidence]
    safe_unlocked: bool
    testimony: list[PublicTestimony]
    trace: list[PublicTrace]
    result: PublicResult | None = None
    source: Literal["starter", "generated", "fallback"]

class InspectRequest(StrictModel):
    object_id: str

class MoveRequest(StrictModel):
    room_id: str

class UnlockRequest(StrictModel):
    code: str = Field(pattern=r"^[0-9]{3}$")

class AccusationRequest(StrictModel):
    suspect_id: SuspectID
    evidence_ids: list[str]

class InterrogateRequest(StrictModel):
    suspect_id: SuspectID
    question: str = Field(min_length=1, max_length=500)
    presented_evidence_ids: list[str] = Field(default_factory=list, max_length=8)

class InterrogateResponse(StrictModel):
    testimony: PublicTestimony
    view: GameView
