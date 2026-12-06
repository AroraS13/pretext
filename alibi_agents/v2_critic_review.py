"""Score a detective's final filing in the private harness."""

from typing import Literal

from alibi.v2.engine import GameSession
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
    # Player filing may intentionally accept weak support. Independent acceptance still
    # requires a complete canonical proof path and a uniquely supported solution.
    if not all(any(set(path) <= all_citations for path in group.alternatives)
               for group in session.case.proof):
        return "unsupported_proof"
    return None
