"""Bounded generation, independent investigation, and final acceptance."""

import asyncio
from dataclasses import dataclass, field
from typing import Callable, Literal

from agents import MaxTurnsExceeded, ModelBehaviorError, ModelRefusalError

from alibi.cases import starter_case, validate_case
from alibi.contracts import CaseDefinition, CaseDraft, CriticVerdict, PublicTrace
from alibi.engine import GameSession
from alibi_agents.critic import CriticContext, investigate
from alibi_agents.generation import DraftRejected, generate_draft
from alibi_agents.generation_runtime import ModelFactory, RunUsage, generation_model
from alibi_agents.model import MODEL_TIMEOUT_ERRORS

MAX_ATTEMPTS = 2
GENERATION_TIMEOUT = 75


@dataclass
class Attempt:
    formal_valid: bool = False
    critic_started: bool = False
    critic_correct: bool | None = None
    accepted: bool = False


@dataclass
class GenerationReport:
    source: Literal["generated", "fallback"] = "fallback"
    attempts: list[Attempt] = field(default_factory=list)
    usage: list[RunUsage] = field(default_factory=list)
    trace: list[PublicTrace] = field(default_factory=list)

    def record(self, role: str, event: str, detail: str = "") -> None:
        self.trace.append(PublicTrace(role=role, event=event, detail=detail))


def review_rejection(case: CaseDefinition, verdict: CriticVerdict, found: set[str]) -> str | None:
    """Check the answer and require collected citations for every required clue."""
    cited = set(verdict.supporting_evidence_ids)
    if not verdict.solvable or verdict.ambiguity.strip():
        return "The detective reported uncertainty."
    if verdict.culprit_id != case.culprit_id:
        return "The detective did not identify the unique supported suspect."
    if not cited <= found or len(cited) != len(verdict.supporting_evidence_ids):
        return "The detective cited undiscovered or duplicate evidence."
    if not set(case.required_evidence) <= cited:
        return "The detective did not find and cite all required evidence."
    return None


def draft_selections(draft: CaseDraft) -> dict:
    selections = draft.model_dump()
    selections["access_candidates"] = sorted(draft.access_candidates)
    selections["sighting_candidates"] = sorted(draft.sighting_candidates)
    return selections


async def reviewed_case(model_factory: ModelFactory, report: GenerationReport) -> CaseDefinition | None:
    previous_draft = None
    feedback = None
    for _ in range(MAX_ATTEMPTS):
        attempt = Attempt()
        report.attempts.append(attempt)
        if feedback is not None:
            report.record("generator", "revision_requested")
        try:
            draft, case = await generate_draft(
                model_factory, report.usage, report.trace, previous_draft, feedback,
            )
        except DraftRejected as exc:
            report.record("generator", "draft_rejected", "Draft failed the template or case checks.")
            feedback = {"issue": str(exc)}
            continue
        except (ModelBehaviorError, ModelRefusalError, MaxTurnsExceeded):
            report.record("generator", "draft_rejected", "The run did not return a valid draft.")
            feedback = {"issue": "Read the template and return a valid CaseDraft in the turn limit."}
            continue

        attempt.formal_valid = True
        report.record("generator", "draft_validated")
        if previous_draft is not None and draft_selections(previous_draft) == draft_selections(draft):
            report.record("generator", "revision_rejected", "Draft selections were repeated.")
            break
        previous_draft = draft

        session = GameSession(case)
        context = CriticContext(session.view, session.move, session.inspect, session.unlock)
        attempt.critic_started = True
        try:
            verdict = await investigate(context, model_factory, report.usage, report.trace)
        except (ModelBehaviorError, ModelRefusalError, MaxTurnsExceeded):
            report.record("critic", "review_rejected", "The run did not return a valid investigation.")
            feedback = {"issue": "Make both candidate sets easy to distinguish in the available clues."}
            continue

        attempt.critic_correct = verdict.culprit_id == case.culprit_id
        rejection = review_rejection(case, verdict, session.evidence_ids)
        if rejection is None:
            attempt.accepted = True
            report.record("critic", "review_passed", "Detective solved the case with collected evidence.")
            return case

        report.record("critic", "review_rejected", rejection)
        feedback = {
            "issue": rejection,
            "detective_observation": verdict.ambiguity[:320],
            "detective_suggestion": verdict.suggested_revision[:320],
        }
    return None


async def generate_case(
    model_factory: ModelFactory = generation_model,
    *,
    timeout: float = GENERATION_TIMEOUT,
    on_failure: Callable[[str, Exception], None] | None = None,
) -> tuple[CaseDefinition, GenerationReport]:
    report = GenerationReport()
    try:
        result = await asyncio.wait_for(reviewed_case(model_factory, report), timeout=timeout)
        if result is not None:
            report.source = "generated"
            return result, report
    except Exception as error:
        if on_failure is not None:
            role = "critic" if report.attempts and report.attempts[-1].critic_started else "generator"
            on_failure(role, error)
        if isinstance(error, MODEL_TIMEOUT_ERRORS):
            report.record("generation", "timed_out", "The investigation reached its time limit.")
        else:
            # Provider and SDK errors can contain request or response content.
            report.record("generation", "run_failed", "An agent run could not complete.")

    case = starter_case()
    validate_case(case)
    report.record("generation", "fallback", "Starter case loaded. Generate again to retry.")
    return case, report
