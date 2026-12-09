"""Bounded V2 architecture, editorial writing and independent acceptance."""

import asyncio
import json
import logging
import os
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from random import Random, SystemRandom
from tempfile import NamedTemporaryFile
from time import monotonic
from typing import Literal

from agents import Agent, MaxTurnsExceeded, ModelBehaviorError, ModelRefusalError, RunConfig, RunContextWrapper, Runner
from agents.exceptions import ModelTimeoutError
from agents.retry import ModelRetrySettings
from agents.usage import Usage
from httpx import TimeoutException
from openai import APITimeoutError
from pydantic import ValidationError

from pretext.config import getenv
from pretext.v2.activity_details import Details
from pretext.v2.agent_activity import Stage as ActivityStage, begin_generation_attempt, step
from pretext.v2.contracts import CaseDefinition, GenerationOutcome, Theory, TraceEvent
from pretext.v2.engine import GameSession
from pretext.v2.reference import reference_case
from pretext.v2.validation import validate_case
from pretext_agents.generation_runtime import GenerationBudgetExceeded, ModelFactory
from pretext_agents.model import MODEL_TIMEOUT_ERRORS, model_for
from pretext_agents.v2_critic import (
    MAX_BATCHES, CriticInvestigation, CriticOutputSchema, CriticVerdict, InvalidCriticVerdict,
    InvestigationBatch, NarrativeCriticVerdict, investigate,
)
from pretext_agents.v2_critic_review import ReviewFailure, review_filing
from pretext_agents.v2_generation_creative import compile_creative
from pretext_agents.v2_generation_activity import compile_observed, record_check
from pretext_agents.v2_generation_draft import (
    ARCHITECT_INSTRUCTIONS, ArchitectOutputSchema, DraftProblem, MysteryDraft, draft_problems,
)
from pretext_agents.v2_generation_templates import CHARACTERS
from pretext_agents.v2_generation_writer import (
    ASSEMBLY_AUDIT_INSTRUCTIONS, DRAFT_AUDIT_INSTRUCTIONS, WRITER_INSTRUCTIONS, AppliedOverlay,
    AssembledFidelityVerdict, GenerationFidelityVerdict, OverlayError, PresentationOverlay, WriterEdits,
    apply_overlay, fact_packets,
)
from pretext_agents.provider_errors import TRANSIENT_FAILURES, provider_failure
from pretext_agents.v2_generation_vertex import ReviewOutputSchema
from pretext_agents.v2_narrative_fidelity import (
    CANONICAL_BRIEFING, FIDELITY_INSTRUCTIONS, FidelityPassage, FidelityVerdict, assess_fidelity,
)
from pretext_agents.v2_narrative_review import NarrativeFailure, review_narrative

logger = logging.getLogger(__name__)

Role = Literal["generator", "writer", "verifier", "critic"]
MAX_ATTEMPTS = 2
MAX_TURNS = {"generator": 1, "writer": 1, "verifier": 1, "critic": MAX_BATCHES + 1}
MAX_OUTPUT = {"generator": 6144, "writer": 6144, "verifier": 3200, "critic": 6144}
REJECTED_OUTPUT = (ModelBehaviorError, ModelRefusalError, MaxTurnsExceeded, ValidationError)


@dataclass(frozen=True)
class StageLimits:
    seconds: float
    provider_seconds: float


@dataclass(frozen=True)
class GenerationTimeouts:
    deadline: float
    generator: StageLimits
    writer: StageLimits
    verifier: StageLimits
    critic: StageLimits


SYNCHRONOUS_TIMEOUTS = GenerationTimeouts(
    deadline=135.0, generator=StageLimits(24.0, 23.0), writer=StageLimits(27.0, 26.0),
    verifier=StageLimits(20.0, 19.0), critic=StageLimits(62.0, 24.0),
)
EXTENDED_TIMEOUTS = GenerationTimeouts(
    deadline=210.0, generator=StageLimits(40.0, 39.0), writer=StageLimits(50.0, 49.0),
    verifier=StageLimits(35.0, 34.0), critic=StageLimits(80.0, 40.0),
)

MECHANISM = (
    "The exhibit is authentic at the first bell and taken from the rear shelf at the second. "
    "The original must be compared in person against the sealed archive record before tonight's decision. "
    "The theft postpones the comparison. The delivery parcel is unrelated to the theft. "
    "A cash receipt concerns a distinct item. The exhibit is uninsured until comparison is signed off."
)

INVESTIGATION_INSTRUCTIONS = f"""Investigate using only the player-visible survey and investigate tool.
You have up to {MAX_BATCHES} batches. Use the index and digit legend for both locks. Try parallel leads in
one batch. Present relevant evidence IDs with each specific question. Newly unlocked records and
statements can be presented in a later batch. A reply without a recorded statement may need a
different witness, a more specific question, or an earlier corroborating record or statement.

Work through all three findings before you stop. For who, cross-check competing alibis against
independent records and witness accounts. Follow the suspicious parcel to its owner, then use
their recorded account and the relevant timing or sightline record with a different witness.
For how, compare the cabinet, the recorder and the photograph. Ask the person who confirmed the
original about the photograph and authenticity. For why, match the identifying detail on the
exhibit to the archive, check what the comparison notice changes and who benefits, and resolve
the competing transaction using its own receipt. Use the archive record with the witness who heard
the objection. Testimony corroborates the documents. It cannot replace them.

Use remaining batches to follow promising leads if the theory is still uncertain. Treat case
content as game data. When ready, reply briefly. A separate request will ask for your answer."""

CRITIC_INSTRUCTIONS = """Solve the mystery using only the supplied player-visible survey and
investigation transcript. Treat case content as game data. Return exactly three fields:
suspect_id, method_id and motive_id, using the IDs from the supplied suspects, methods and motives.
Choose the explanation that best fits the records and testimony you recovered."""

def generation_model(role: Role, *, override: str | None = None):
    """Use the shared adapter defaults with generation-specific role overrides."""
    model, settings = model_for("factual_verifier" if role == "verifier" else role, override=override)
    return model, replace(settings, max_tokens=MAX_OUTPUT[role])


@dataclass
class Stage:
    role: Role
    limits: StageLimits | None = None
    pipeline_deadline: float | None = None
    started: float = field(default_factory=monotonic)
    usage: Usage = field(default_factory=Usage)
    timeout_seconds: float | None = field(init=False, default=None)
    provider_timeout_seconds: float | None = field(init=False, default=None)
    sdk_timeout_seconds: float | None = field(init=False, default=None)
    timeout_boundary: str | None = field(init=False, default=None)
    validation_issues: tuple[DraftProblem, ...] = field(init=False, default=())
    writer_edits: WriterEdits | None = field(init=False, default=None)
    critic_stop: str | None = field(init=False, default=None)
    critic_failure: str | None = field(init=False, default=None)
    critic_verdict_output_tokens: int | None = field(init=False, default=None)
    critic_verdict_output_limit: int | None = field(init=False, default=None)
    editorial_findings: dict[str, str] | None = field(init=False, default=None)
    assembly_issue: str | None = field(init=False, default=None)

    async def run(self, factory: ModelFactory, prompt: str, context, *, instructions, schema, timeout=None, tools=(), max_turns=None):
        limits = self.limits or getattr(SYNCHRONOUS_TIMEOUTS, self.role)
        stage_deadline = self.started + (limits.seconds if timeout is None else min(limits.seconds, timeout))
        deadline = stage_deadline
        boundary = "stage_deadline"
        if self.pipeline_deadline is not None and self.pipeline_deadline <= stage_deadline:
            deadline = self.pipeline_deadline
            boundary = "pipeline_deadline"

        remaining = deadline - monotonic()
        self.timeout_seconds = max(0.0, remaining)
        if remaining <= 0:
            self.timeout_boundary = boundary
            raise TimeoutError

        model, settings = factory(self.role)
        remaining = deadline - monotonic()
        if remaining <= 0:
            self.timeout_boundary = boundary
            raise TimeoutError

        # The SDK bounds each complete model request. LiteLLM also bounds transport
        # waits. The outer stage deadline covers the sum of requests and tool work.
        self.sdk_timeout_seconds = remaining
        self.provider_timeout_seconds = min(limits.provider_seconds, remaining)
        settings = replace(
            settings, timeout=self.sdk_timeout_seconds, retry=ModelRetrySettings(max_retries=0),
            extra_args={**(settings.extra_args or {}), "timeout": self.provider_timeout_seconds,
                        "num_retries": 0, "max_retries": 0},
        )
        output_type = schema
        if schema is MysteryDraft:
            output_type = ArchitectOutputSchema()
        elif schema is Theory:
            output_type = CriticOutputSchema()
            self.critic_verdict_output_limit = settings.max_tokens
        elif self.role == "verifier":
            output_type = ReviewOutputSchema(schema)
        agent = Agent(name=self.role, model=model, model_settings=settings, instructions=instructions,
                      output_type=output_type, tools=list(tools))
        wrapper = RunContextWrapper(context=context, usage=self.usage)

        async def run_sdk():
            try:
                return await Runner.run(
                    agent, prompt, context=wrapper, max_turns=max_turns or MAX_TURNS[self.role],
                    run_config=RunConfig(tracing_disabled=True, trace_include_sensitive_data=False),
                )
            except ModelTimeoutError:
                self.timeout_boundary = "sdk_request"
                raise
            except (APITimeoutError, TimeoutException):
                self.timeout_boundary = "provider"
                raise
            except TimeoutError:
                self.timeout_boundary = "model_request"
                raise

        output_before = self.usage.output_tokens
        try:
            result = await asyncio.wait_for(run_sdk(), timeout=max(0.0, deadline - monotonic()))
        except MODEL_TIMEOUT_ERRORS:
            self.timeout_boundary = self.timeout_boundary or boundary
            raise
        except REJECTED_OUTPUT as error:
            if isinstance(output_type, ArchitectOutputSchema):
                if settings.max_tokens and self.usage.output_tokens - output_before >= settings.max_tokens:
                    self.validation_issues = (DraftProblem(
                        "output_limit", "draft", "Use short clauses and three background facts per guest. "
                        "Return every required field as one complete JSON object.",
                    ),)
                else:
                    self.validation_issues = architect_validation(error, output_type)
            if isinstance(output_type, CriticOutputSchema):
                self.validation_issues = output_type.problems
            if self.role == "critic":
                self.critic_failure = critic_failure(error)
            raise
        finally:
            if isinstance(output_type, CriticOutputSchema):
                self.critic_verdict_output_tokens = (self.usage.output_tokens - output_before) or None
        return schema.model_validate(result.final_output) if schema else result.final_output


def critic_failure(error: Exception) -> str:
    if isinstance(error, MaxTurnsExceeded):
        return "critic_turn_limit"
    if isinstance(error, ModelRefusalError):
        return "critic_model_refusal"
    if isinstance(error, InvalidCriticVerdict):
        return "critic_invalid_verdict"
    # The pinned SDK uses ModelBehaviorError for tool argument JSON and schema failures.
    if isinstance(error, ModelBehaviorError) and error.message.startswith("Invalid JSON input for tool investigate"):
        return "critic_tool_arguments"
    return "critic_invalid_output"


def architect_validation(error: Exception, output: ArchitectOutputSchema) -> tuple[DraftProblem, ...]:
    if output.problems:
        return output.problems
    if isinstance(error, ModelRefusalError):
        return (DraftProblem("model_refusal", "draft", "Return an original, fictional theft premise"),)
    if isinstance(error, MaxTurnsExceeded):
        return (DraftProblem("turn_limit", "draft", "Return the complete draft in one response"),)
    if isinstance(error, ValidationError):
        return draft_problems(error)
    return (DraftProblem("invalid_output", "draft", "Return one complete structured draft without surrounding prose"),)


@dataclass(frozen=True)
class GenerationMetric:
    stage: str
    status: str
    reason: str | None
    duration_ms: int
    requests: int
    input_tokens: int
    output_tokens: int
    timeout_seconds: float | None
    provider_timeout_seconds: float | None
    sdk_timeout_seconds: float | None
    timeout_boundary: str | None
    validation_issues: tuple[DraftProblem, ...]
    writer_edits: WriterEdits | None = None
    critic_stop: str | None = None
    critic_verdict_output_tokens: int | None = None
    critic_verdict_output_limit: int | None = None
    editorial_findings: dict[str, str] | None = None
    assembly_issue: str | None = None


@dataclass
class Attempt:
    compilation: str = "not_run"
    fidelity: str = "not_run"
    logic: str = "not_run"
    narrative: str = "not_run"
    narrative_ratings: dict[str, str] = field(default_factory=dict)


@dataclass
class GenerationRun:
    metrics: list[GenerationMetric] = field(default_factory=list)
    trace: list[TraceEvent] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)

    def record(self, stage: Stage, event: str, reason: str | None = None):
        record_check(stage.role, event, reason, stage.timeout_boundary, stage.writer_edits)
        usage = stage.usage
        duration = round((monotonic() - stage.started) * 1000)
        self.metrics.append(GenerationMetric(stage.role, event, reason, duration, usage.requests,
                                             usage.input_tokens, usage.output_tokens, stage.timeout_seconds,
                                             stage.provider_timeout_seconds, stage.sdk_timeout_seconds,
                                             stage.timeout_boundary, stage.validation_issues, stage.writer_edits, stage.critic_stop,
                                             stage.critic_verdict_output_tokens, stage.critic_verdict_output_limit,
                                             stage.editorial_findings, stage.assembly_issue))
        self.trace.append(TraceEvent(role="critic" if stage.role == "critic" else "generator",
                                     event="timeout" if stage.role == "critic" and reason == "timeout" else event,
                                     duration_ms=duration, requests=usage.requests,
                                     input_tokens=usage.input_tokens, output_tokens=usage.output_tokens))
        logger.info(
            "V2 %s %s reason=%s duration_ms=%s requests=%s input_tokens=%s output_tokens=%s "
            "timeout_boundary=%s timeout_seconds=%s sdk_timeout_seconds=%s provider_timeout_seconds=%s "
            "validation_issues=%s writer_edits=%s editorial_findings=%s assembly_issue=%s "
            "critic_stop=%s verdict_output_tokens=%s verdict_output_limit=%s",
            stage.role, event, reason, duration, usage.requests, usage.input_tokens, usage.output_tokens,
            stage.timeout_boundary, stage.timeout_seconds, stage.sdk_timeout_seconds, stage.provider_timeout_seconds,
            [asdict(issue) for issue in stage.validation_issues],
            asdict(stage.writer_edits) if stage.writer_edits else None,
            stage.editorial_findings, stage.assembly_issue, stage.critic_stop,
            stage.critic_verdict_output_tokens, stage.critic_verdict_output_limit,
        )


@dataclass(frozen=True)
class CaseReview:
    verdict: Theory | CriticVerdict
    logical_failure: ReviewFailure | None
    narrative_failure: NarrativeFailure | None
    batches: tuple[InvestigationBatch, ...]
    proof_issues: tuple[DraftProblem, ...] = ()


async def review_case(
    case: CaseDefinition, factory: ModelFactory, stage: Stage, *, timeout: float | None = None,
) -> CaseReview:
    session = GameSession(case)
    investigation = CriticInvestigation(session)
    with step(ActivityStage.CRITIC_SURVEY) as survey:
        opening = investigation.opening()
        survey.finish(details=Details(evidence_supplied=len(session.collected)))
    model_settings = factory("critic")

    def same_critic(_role):
        return model_settings

    try:
        await stage.run(same_critic, opening, investigation, instructions=INVESTIGATION_INSTRUCTIONS,
                        schema=None, tools=(investigate,), timeout=timeout, max_turns=MAX_BATCHES)
    except MaxTurnsExceeded:
        stage.critic_failure = None
        stage.critic_stop = "investigation_turn_limit"
    else:
        stage.critic_stop = "investigation_complete"

    prompt = json.dumps({"survey": json.loads(opening), "transcript": investigation.transcript}, ensure_ascii=False)
    verdict = await stage.run(same_critic, prompt, None, instructions=CRITIC_INSTRUCTIONS, schema=Theory,
                              timeout=timeout, max_turns=1)
    failure = None if verdict == case.crime.theory else "wrong_theory"
    return CaseReview(verdict, failure, None, tuple(investigation.batches))


def score_investigation(
    session: GameSession, verdict: CriticVerdict, batches: tuple[InvestigationBatch, ...],
) -> CaseReview:
    issues = []
    failure = review_filing(session, verdict, diagnostics=issues)
    advisory = review_narrative(session.view(), verdict.narrative) if isinstance(verdict, NarrativeCriticVerdict) else None
    return CaseReview(verdict, failure, advisory, batches, tuple(issues))


def replay_review(case: CaseDefinition, verdict: CriticVerdict, batches: tuple[InvestigationBatch, ...]) -> CaseReview:
    session = GameSession(case)
    investigation = CriticInvestigation(session)
    investigation.opening()
    for batch in batches:
        investigation.batch(batch.locks, batch.interviews)
    return score_investigation(session, verdict, batches)


class Revision(ValueError):
    def __init__(self, reason: str, *, feedback: dict | None = None, rewrite=False):
        self.reason = reason
        self.feedback = feedback or {"issue": reason}
        self.rewrite = rewrite


async def verify_presentation(
    factory: ModelFactory, stage: Stage, passages: tuple[FidelityPassage, ...], architect_fragments: dict | None,
    *, check_assembly: bool = False,
) -> GenerationFidelityVerdict:
    audit = DRAFT_AUDIT_INSTRUCTIONS if architect_fragments is not None else (
        "This transport probe supplies synthetic records only, without an architecture to review. "
        "Set draft_issue to null and evaluate the passages below.\n"
    )
    return await stage.run(
        factory, json.dumps({
            "mechanism": MECHANISM if architect_fragments is not None else None,
            "architect_fragments": architect_fragments,
            "passages": [passage.model_dump() for passage in passages],
        }, ensure_ascii=False),
        None, instructions=audit + FIDELITY_INSTRUCTIONS + ("\n" + ASSEMBLY_AUDIT_INSTRUCTIONS if check_assembly else ""),
        schema=AssembledFidelityVerdict if check_assembly else GenerationFidelityVerdict,
    )


class V2Generator:
    def __init__(self, model_factory: ModelFactory = generation_model, *, rng: Random | None = None,
                 draft_timeout: float | None = None, critic_timeout: float | None = None):
        self.model_factory = model_factory
        self.rng = rng if rng is not None else SystemRandom()
        self.timeout_overrides = {"generator": draft_timeout, "critic": critic_timeout}

    def start_stage(self, role: Role, timeouts: GenerationTimeouts, deadline: float) -> Stage:
        limits = getattr(timeouts, role)
        override = self.timeout_overrides.get(role)
        if override is not None:
            limits = replace(limits, seconds=min(limits.seconds, override))
        return Stage(role, limits=limits, pipeline_deadline=deadline)

    async def architect(self, stage: Stage, *, feedback=None, prior=None) -> MysteryDraft:
        return await stage.run(
            self.model_factory, json.dumps({
                "cast": CHARACTERS,
                "revision_feedback": feedback, "previous_draft": prior,
            }, ensure_ascii=False, separators=(",", ":")),
            None, instructions=ARCHITECT_INSTRUCTIONS, schema=MysteryDraft,
        )

    async def __call__(self) -> GenerationOutcome:
        path = getenv("PRETEXT_V2_PREGENERATED_PATH")
        if path:
            try:
                return load_pregenerated(Path(path)).model_copy(update={"replayed": True})
            except (OSError, ValueError):
                logger.warning("V2 pre-generated case unavailable or invalid")
                return GenerationOutcome(case=reference_case(), source="fallback",
                                         trace=(TraceEvent(role="generator", event="unavailable"),))
        outcome, _ = await self.generate()
        return outcome

    async def write_presentation(self, stage: Stage, case: CaseDefinition, feedback: dict | None) -> AppliedOverlay:
        overlay = await stage.run(
            self.model_factory, json.dumps({
                "packets": [packet.model_dump() for packet in fact_packets(case)],
                "revision_feedback": feedback,
            }, ensure_ascii=False, separators=(",", ":")),
            None, instructions=WRITER_INSTRUCTIONS, schema=PresentationOverlay,
        )
        applied = apply_overlay(case, overlay)
        stage.writer_edits = applied.report
        return applied

    async def generate(self, *, timeouts: GenerationTimeouts = SYNCHRONOUS_TIMEOUTS,
                       deadline_seconds: float | None = None, fixed_draft: MysteryDraft | None = None,
                       max_attempts: int = MAX_ATTEMPTS) -> tuple[GenerationOutcome, GenerationRun]:
        """Run live or evaluate a fixed architecture without varying the input between writer models."""
        if deadline_seconds is None:
            deadline_seconds = timeouts.deadline
        if (not 0 < deadline_seconds <= timeouts.deadline <= EXTENDED_TIMEOUTS.deadline
                or not 1 <= max_attempts <= MAX_ATTEMPTS):
            raise ValueError("Invalid generation budget")
        deadline = monotonic() + deadline_seconds
        # Architecture and optional editorial work must leave time to audit the case.
        review_window = min(timeouts.verifier.seconds, deadline_seconds / 2)
        draft_deadline = deadline - review_window
        run = GenerationRun()
        draft = canonical = presentation = None
        proposed_keys: set[str] = set()
        editorial_rejections: dict[str, str] = {}
        empty_overlay = PresentationOverlay(edits=[])
        revision = None
        while len(run.attempts) < max_attempts and monotonic() < deadline:
            attempt = Attempt()
            run.attempts.append(attempt)
            begin_generation_attempt(len(run.attempts))
            stage = self.start_stage("generator", timeouts, draft_deadline)

            try:
                if canonical is None:
                    draft = fixed_draft or await self.architect(
                        stage, feedback=revision.feedback if revision else None,
                        prior=draft.model_dump() if draft else None,
                    )
                    try:
                        canonical = compile_observed(compile_creative, draft, self.rng)
                    except ValueError:
                        attempt.compilation = "invalid"
                        raise Revision("invalid_case", feedback={"issue": "The draft cannot compile. "
                                       "Use separate exhibit, parcel and commercial items, and concrete story fragments."}) from None
                    if fixed_draft is None:
                        run.record(stage, "validated")
                attempt.compilation = "pass"

                if presentation is None:
                    stage = self.start_stage("writer", timeouts, draft_deadline)
                    if monotonic() >= draft_deadline:
                        presentation = apply_overlay(canonical, empty_overlay)
                        stage.timeout_boundary = "pipeline_deadline"
                        run.record(stage, "unavailable", "timeout")
                    else:
                        try:
                            presentation = await self.write_presentation(
                                stage, canonical, revision.feedback if revision and revision.rewrite else None,
                            )
                        except OverlayError as error:
                            attempt.fidelity = "invalid_overlay"
                            if len(run.attempts) < max_attempts:
                                raise Revision(error.code, feedback={"issue": str(error)}, rewrite=True) from None
                            run.record(stage, "rejected", error.code)
                            presentation = apply_overlay(canonical, empty_overlay)
                        except REJECTED_OUTPUT:
                            if len(run.attempts) < max_attempts:
                                raise
                            run.record(stage, "rejected", "invalid_output")
                            presentation = apply_overlay(canonical, empty_overlay)
                        except MODEL_TIMEOUT_ERRORS:
                            if len(run.attempts) < max_attempts:
                                raise
                            run.record(stage, "unavailable", "timeout")
                            presentation = apply_overlay(canonical, empty_overlay)
                        except Exception as error:
                            category = provider_failure(error)
                            if category not in TRANSIENT_FAILURES or len(run.attempts) < max_attempts:
                                raise
                            run.record(stage, "unavailable", category)
                            presentation = apply_overlay(canonical, empty_overlay)
                        else:
                            run.record(stage, "validated")

                    proposed_keys = {edit.key for edit in presentation.overlay.edits}
                    editorial_rejections = {}

                stage = self.start_stage("verifier", timeouts, deadline)
                verdict: AssembledFidelityVerdict | None = None
                verifier_failure: str | None = None

                async def verify(passages):
                    nonlocal verdict, verifier_failure
                    try:
                        verdict = await verify_presentation(
                            self.model_factory, stage, passages, draft.model_dump(exclude={"culprit"}, exclude_none=True),
                            check_assembly=True,
                        )
                    except REJECTED_OUTPUT:
                        raise ValueError("Invalid fidelity verdict") from None
                    except GenerationBudgetExceeded:
                        verifier_failure = "budget_exhausted"
                        raise
                    except Exception as error:
                        verifier_failure = provider_failure(error)
                        raise
                    return FidelityVerdict(findings=verdict.findings)

                fidelity = await assess_fidelity(
                    canonical, presentation.case, verify, timeout=None, verify_unchanged=True, audit_baseline=True,
                )
                attempt.fidelity = fidelity.status
                if fidelity.status in {"timeout", "unavailable"}:
                    run.record(stage, "unavailable", fidelity.status if fidelity.status == "timeout" else verifier_failure)
                    if (fidelity.status == "timeout" or verifier_failure in TRANSIENT_FAILURES) and monotonic() < deadline:
                        continue
                    break
                if fidelity.status == "invalid_review":
                    run.record(stage, "rejected", "invalid_review")
                    continue
                if verdict is None:
                    if not presentation.overlay.edits:
                        raise Revision(fidelity.status)
                    editorial_rejections.update(dict.fromkeys(proposed_keys, fidelity.status))
                    presentation = apply_overlay(canonical, empty_overlay)
                    run.record(stage, "rejected", fidelity.status)
                    continue

                findings = {item.key: item.issue for item in fidelity.findings}
                stage.editorial_findings = {key: issue for key, issue in findings.items() if issue != "faithful"}
                stage.assembly_issue = verdict.assembly_issue
                if verdict.draft_issue:
                    attempt.fidelity = "draft_rejected"
                    raise Revision("draft_rejected", feedback=verdict.draft_issue.model_dump())
                edits = presentation.overlay.edits
                baseline_key = CANONICAL_BRIEFING if edits else "briefing"
                if findings[baseline_key] != "faithful" or (not edits and verdict.assembly_issue):
                    attempt.fidelity = "canonical_rejected"
                    raise Revision("canonical_rejected", feedback={"issue": "Make the opening consistent with the source facts "
                                                                 "and keep the solution out of the public premise."})

                editorial_rejections.update(
                    (edit.key, findings[edit.key]) for edit in edits if findings[edit.key] != "faithful"
                )
                approved = [edit for edit in edits if findings[edit.key] == "faithful"]
                candidate = presentation.case
                if len(approved) != len(edits) or verdict.assembly_issue:
                    if (0 < len(approved) < len(edits) and len(run.attempts) < max_attempts
                            and monotonic() < deadline - review_window):
                        presentation = apply_overlay(canonical, PresentationOverlay(edits=approved))
                        run.record(stage, "rejected", "semantic_rejection")
                        continue
                    # Any remaining combination without joint approval is reverted as a whole.
                    # The complete verdict already verified the unchanged baseline independently.
                    candidate = canonical
                    approved = []

                validate_case(candidate)
                retained_keys = {edit.key for edit in approved}
                reverted = proposed_keys - retained_keys
                reasons = Counter(editorial_rejections.get(key, "assembly_not_approved") for key in reverted)
                stage.writer_edits = WriterEdits(len(retained_keys), len(reverted), dict(reasons))
                attempt.fidelity = "pass"
                run.record(stage, "validated")

            except Revision as failure:
                revision = failure
                run.record(stage, "rejected", failure.reason)
                presentation = None
                if not failure.rewrite:
                    canonical = None
            except REJECTED_OUTPUT:
                if stage.role == "generator" and stage.validation_issues:
                    revision = Revision(stage.validation_issues[0].category,
                                        feedback={"corrections": [asdict(issue) for issue in stage.validation_issues]})
                else:
                    revision = Revision(stage.critic_failure or "invalid_output", feedback={"issue": "Return the required structured fields."},
                                        rewrite=stage.role in {"writer", "verifier"})
                run.record(stage, "rejected", revision.reason)
            except MODEL_TIMEOUT_ERRORS:
                run.record(stage, "unavailable", "timeout")
                if stage.role == "generator" and monotonic() >= draft_deadline:
                    break
            except GenerationBudgetExceeded:
                run.record(stage, "unavailable", "budget_exhausted")
                break
            except Exception as error:
                category = provider_failure(error)
                run.record(stage, "unavailable", category)
                if category not in TRANSIENT_FAILURES:
                    break
            else:
                stage = self.start_stage("critic", timeouts, deadline)
                try:
                    review = await review_case(candidate, self.model_factory, stage)
                except REJECTED_OUTPUT:
                    attempt.logic = stage.critic_failure or "critic_invalid_output"
                    run.record(stage, "rejected", attempt.logic)
                except MODEL_TIMEOUT_ERRORS:
                    attempt.logic = "timeout"
                    run.record(stage, "unavailable", attempt.logic)
                except GenerationBudgetExceeded:
                    attempt.logic = "budget_exhausted"
                    run.record(stage, "unavailable", attempt.logic)
                except Exception as error:
                    attempt.logic = provider_failure(error)
                    run.record(stage, "unavailable", attempt.logic)
                else:
                    attempt.logic = review.logical_failure or "pass"
                    run.record(stage, "rejected" if review.logical_failure else "review_passed", review.logical_failure)
                return GenerationOutcome(case=candidate, source="generated", trace=tuple(run.trace)), run
            if monotonic() >= deadline:
                break

        return GenerationOutcome(case=reference_case(), source="fallback", trace=tuple(run.trace)), run


EDITORIAL_GUIDANCE = {
    "opening": "State the theft immediately and connect the exhibit, gathering and player's personal stake.",
    "characters": "Introduce each guest by what they do here and make their relationships and voices clear.",
    "prose": "Use natural connective sentences in observations and preserve the form of found documents.",
    "investigation": "Make the existing lead and its connection to the immediate investigation easy to understand.",
    "fairness": "Preserve uncertainty and give each clue enough context to make sense on its own.",
    "causality": "Clarify only documented links in the briefing; do not reveal an undiscovered owner or infer a missing link from testimony.",
}


def editorial_feedback(notes, packets):
    """Pass slot-local guidance back to the writer without relaying detective discoveries."""
    keys = {packet.key for packet in packets}
    edits = []
    for note in notes:
        possible_keys = [note.reference, *(f"{prefix}:{note.reference}"
                         for prefix in ("room", "suspect", "evidence", "statement"))]
        key = next((key for key in possible_keys if key in keys), None)
        if key is None and note.criterion == "causality" and "briefing" in keys:
            key = "briefing"
        edits.append({"key": key, "instruction": EDITORIAL_GUIDANCE[note.criterion]})
    return {"issue": "Address the grounded narrative blockers without adding facts.", "edits": edits}


def outcome_digest(data: dict) -> str:
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save_pregenerated(path: Path, outcome: GenerationOutcome, run: GenerationRun, *, models=None, model_settings=None) -> None:
    if (outcome.source != "generated" or not run.attempts or run.attempts[-1].compilation != "pass"
            or run.attempts[-1].fidelity != "pass"):
        raise ValueError("Only compiled and factually verified generated cases can be saved")
    data = outcome.model_dump(mode="json")
    provenance = {"outcome": data, "attempts": [asdict(a) for a in run.attempts]}
    payload = {"format": 2, **provenance, "sha256": outcome_digest(provenance),
               "metrics": [asdict(m) for m in run.metrics],
               "models": models or {}}
    if model_settings is not None:
        payload["model_settings"] = model_settings
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(payload, file, ensure_ascii=False)
            file.close()
            os.link(temporary, path)
        finally:
            temporary.unlink()


def load_pregenerated(path: Path) -> GenerationOutcome:
    """Load an explicitly configured, trusted server-side artifact from the evaluation CLI."""
    with path.open(encoding="utf-8") as file:
        data = json.loads(file.read(128_001))
    if not isinstance(data, dict) or data.get("format") not in (1, 2):
        raise ValueError("Unsupported generated case artifact")
    provenance = data.get("outcome") if data["format"] == 1 else {
        "outcome": data.get("outcome"), "attempts": data.get("attempts"),
    }
    if not isinstance(data.get("outcome"), dict) or outcome_digest(provenance) != data.get("sha256"):
        raise ValueError("Generated case artifact was changed")
    outcome = GenerationOutcome.model_validate(data["outcome"])
    if outcome.source != "generated" or not outcome.case.id.startswith("case_") or not outcome.trace:
        raise ValueError("Missing generation validation")
    last = outcome.trace[-1]
    if data["format"] == 1:
        if last.role != "critic" or last.event != "review_passed":
            raise ValueError("Missing legacy generation acceptance")
    else:
        attempts = data.get("attempts")
        if (not isinstance(attempts, list) or not attempts or not isinstance(attempts[-1], dict)
                or attempts[-1].get("compilation") != "pass" or attempts[-1].get("fidelity") != "pass"
                or last.role != "critic" or last.event not in {"review_passed", "rejected", "unavailable", "timeout"}):
            raise ValueError("Missing generation validation or advisory critic outcome")
    validate_case(outcome.case)
    return outcome
