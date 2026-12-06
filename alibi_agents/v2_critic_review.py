"""Score a detective's final filing in the private harness."""

from typing import Literal

from alibi.v2.contracts import AccusationRequest
from alibi.v2.engine import GameError, GameSession
from alibi.v2.validation import hypotheses
from alibi_agents.v2_critic import CriticVerdict

ReviewFailure = Literal["case_quality", "wrong_theory", "unsupported_proof"]


def review_filing(session: GameSession, verdict: CriticVerdict) -> ReviewFailure | None:
    if verdict.issue != "none":
        return "case_quality"
    expected = session.case.crime.theory
    if verdict.theory != expected:
        return "wrong_theory"
    solution = (expected.suspect_id, expected.method_id, expected.motive_id)
    view = session.view()
    evidence = {item.id for item in view.evidence}
    claims = {item.id for item in view.claims if not item.superseded}
    admissible = evidence | {
        item.id for profile in session.case.knowledge for item in profile.claims
        if item.id in claims and item.kind in {"observation", "admission"}
    }
    all_citations: set[str] = set()
    for axis, finding in enumerate((verdict.who, verdict.how, verdict.why)):
        if finding is None:
            return "unsupported_proof"
        cited = set(finding.citations)
        if len(cited) != len(finding.citations) or not cited <= admissible:
            return "unsupported_proof"
        supported = {row[axis] for row in hypotheses(session.case, cited)}
        if supported != {solution[axis]}:
            return "unsupported_proof"
        all_citations.update(cited)
    try:
        session.accuse(AccusationRequest(
            **expected.model_dump(), evidence_ids=sorted(evidence & all_citations),
            claim_ids=sorted(claims & all_citations), confirmed=False,
        ))
    except GameError:
        return "unsupported_proof"
    return None
