"""Player filing wire types. The critic uses the strict AccusationRequest contract."""
from typing import Literal

from pydantic import Field

from pretext.v2.contracts import Citations, GameView, Model, PublicResult, Theory


class FilingCitations(Model):
    evidence_ids: Citations = Field(default_factory=list)
    claim_ids: Citations = Field(default_factory=list)


class FilingReferences(Model):
    who: FilingCitations = Field(default_factory=FilingCitations)
    how: FilingCitations = Field(default_factory=FilingCitations)
    why: FilingCitations = Field(default_factory=FilingCitations)


SupportLevel = Literal["supported", "partial", "insufficient"]


class FilingSupport(Model):
    who: SupportLevel
    how: SupportLevel
    why: SupportLevel


class FilingReview(Model):
    citations: FilingReferences
    support: FilingSupport
    excluded_claim_ids: Citations


class FilingResult(PublicResult):
    filing_review: FilingReview


class FilingView(GameView):
    result: FilingResult | None = None
    filing_review: FilingReview | None = None


class FilingRequest(Theory, FilingCitations):
    citations: FilingReferences | None = None
    confirmed: bool = False
    accept_weak_proof: bool = False
