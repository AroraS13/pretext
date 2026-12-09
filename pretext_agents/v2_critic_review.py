"""Score a detective's final filing in the private harness."""

from typing import Literal

from pretext.v2.engine import GameSession
from pretext.v2.validation import hypotheses
from pretext_agents.v2_critic import CriticVerdict
from pretext_agents.v2_generation_draft import DraftProblem

ReviewFailure = Literal["case_quality", "wrong_theory", "unsupported_proof"]


def review_filing(session: GameSession, verdict: CriticVerdict, *,
                  diagnostics: list[DraftProblem] | None = None) -> ReviewFailure | None:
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
    problems = []
    for axis, name in enumerate(("who", "how", "why")):
        finding = getattr(verdict, name)
        if finding is None:
            problems.append(DraftProblem("proof_constraint", name, "Supply this finding and its supporting citations"))
            continue
        cited = set(finding.citations)
        path = f"{name}.citations"
        if len(cited) != len(finding.citations):
            problems.append(DraftProblem("proof_constraint", path, "Use distinct citations within this finding"))
        if not cited <= admissible:
            problems.append(DraftProblem("proof_constraint", path, "Use only retrieved evidence and current admissible testimony"))
        elif {row[axis] for row in hypotheses(session.case, cited)} != {solution[axis]}:
            problems.append(DraftProblem("proof_constraint", path, "Citations must together uniquely establish this finding"))
        all_citations.update(cited)
    # Player filing may intentionally accept weak support. Independent acceptance still
    # requires a complete canonical proof path and a uniquely supported solution.
    if not problems and not all(any(set(path) <= all_citations for path in group.alternatives)
                                for group in session.case.proof):
        problems.append(DraftProblem("proof_constraint", "citations", "Cite a complete corroborating proof path across the three findings"))
    if diagnostics is not None:
        diagnostics.extend(problems)
    return "unsupported_proof" if problems else None
