"""Run or resume bounded V2 evaluation stages in a private local directory."""

import argparse
import asyncio
import json
import os
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path
from random import Random, SystemRandom
from stat import S_ISREG
from tempfile import NamedTemporaryFile
from time import monotonic
from typing import Literal
from uuid import uuid4

from pydantic import Field

from alibi.v2.contracts import CaseDefinition, GenerationOutcome, Model, TraceEvent
from alibi_agents.model import FLASH_LITE_MODEL, FLASH_MODEL, MODEL_TIMEOUT_ERRORS
from alibi_agents.v2_critic import MAX_BATCHES, CriticVerdict, InvestigationBatch, InvestigationSnapshot, NarrativeCriticVerdict
from alibi_agents.v2_generation import (
    EXTENDED_TIMEOUTS, MAX_TURNS, REJECTED_OUTPUT, Attempt, GenerationMetric, GenerationRun, V2Generator,
    generation_model, load_pregenerated, outcome_digest, replay_review, review_case, save_pregenerated, verify_presentation,
)
from alibi_agents.v2_generation_creative import compile_creative
from alibi_agents.v2_generation_draft import DraftProblem, MysteryDraft
from alibi_agents.v2_generation_templates import CURRENT_SETTING, LEGACY_SETTING, GenerationSetting
from alibi_agents.v2_generation_vertex import provider_failure
from alibi_agents.v2_generation_writer import (
    WRITER_INSTRUCTIONS, GenerationFidelityVerdict, OverlayError, PresentationEdit, PresentationOverlay, apply_overlay, fact_packets,
)
from alibi_agents.v2_narrative_fidelity import FidelityFinding, FidelityVerdict, assess_fidelity
from evaluation.live_budget import BudgetedModel, LiveBudget, require_budgeted_model

Phase = Literal["architect", "compile", "writer", "verifier", "critic"]
PHASES = ("architect", "compile", "writer", "verifier", "critic")
ROLES = {"architect": "generator", "writer": "writer", "verifier": "verifier", "critic": "critic"}
CHECKPOINT_FILE = "checkpoint.json"
ARTIFACT_FILE = "accepted-case.json"
MAX_BYTES = 1_000_000
PROJECT_ROOT = Path(__file__).resolve().parents[1]


class CheckpointError(ValueError):
    """Safe, fixed explanations for failures at the CLI boundary."""


class CriticResult(Model):
    verdict: NarrativeCriticVerdict | CriticVerdict
    batches: tuple[InvestigationBatch, ...] = Field(max_length=MAX_BATCHES)


class ModelConfig(Model):
    name: str
    vertex_location: str
    thinking_level: str | None
    max_output_tokens: int
    max_turns: int


class PhaseRun(Model):
    phase: Phase
    at: datetime
    status: Literal["passed", "rejected", "unavailable"]
    reason: str | None = None
    superseded: bool = False
    fidelity_findings: tuple[FidelityFinding, ...] = ()
    model: ModelConfig | None = None
    metric: GenerationMetric | None = None
    calls_started: int = Field(default=0, ge=0)
    input_reserved_or_spent: int = Field(default=0, ge=0)
    output_reserved_or_spent: int = Field(default=0, ge=0)


class Checkpoint(Model):
    version: Literal[1, 2] = 2
    run_id: str
    seed: int
    draft: MysteryDraft | None = None
    canonical: CaseDefinition | None = None
    overlay: PresentationOverlay | None = None
    candidate: CaseDefinition | None = None
    verification: GenerationFidelityVerdict | None = None
    critic: CriticResult | None = None
    runs: tuple[PhaseRun, ...] = ()
    fidelity_repair_used: bool = False
    critic_investigation: InvestigationSnapshot | None = None
    critic_verdict_retry_used: bool = False
    critic_contract_version: Literal[1, 2] = 1

    @property
    def can_refresh_critic(self) -> bool:
        return (self.verification is not None and self.critic_contract_version == 1
                and self.critic_investigation is not None and self.critic_verdict_retry_used)

    @property
    def setting(self) -> GenerationSetting:
        return LEGACY_SETTING if self.version == 1 else CURRENT_SETTING

    def completed(self) -> tuple[str, ...]:
        return tuple(phase for phase, value in zip(
            PHASES, (self.draft, self.canonical, self.overlay, self.verification, self.critic),
        ) if value is not None)

    def usage(self) -> dict:
        return {
            "calls_started": sum(run.calls_started for run in self.runs),
            "requests_with_reported_usage": sum(run.metric.requests for run in self.runs if run.metric),
            "input_tokens": sum(run.metric.input_tokens for run in self.runs if run.metric),
            "output_tokens": sum(run.metric.output_tokens for run in self.runs if run.metric),
            "input_reserved_or_spent": sum(run.input_reserved_or_spent for run in self.runs),
            "output_reserved_or_spent": sum(run.output_reserved_or_spent for run in self.runs),
        }


def private_directory(path: Path) -> Path:
    resolved = path.resolve(strict=True)
    git_markers = (parent / ".git" for parent in (resolved, *resolved.parents))
    # The workspace sandbox can mount empty .git directories outside checkouts.
    in_git = any(marker.is_symlink() or (marker.exists() and (not marker.is_dir() or any(marker.iterdir())))
                 for marker in git_markers)
    if (not resolved.is_dir() or resolved.is_relative_to(PROJECT_ROOT)
            or in_git
            or resolved.stat().st_uid != os.getuid() or resolved.stat().st_mode & 0o077):
        raise CheckpointError("Use an owner-only checkpoint directory outside Git and frontend assets.")
    return resolved


@contextmanager
def locked_directory(path: Path):
    directory = private_directory(path)
    descriptor = os.open(directory / ".lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            flock(descriptor, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            raise CheckpointError("This checkpoint is already running.") from None
        yield directory
    finally:
        os.close(descriptor)


def read_checkpoint(directory: Path, *, seed: int | None = None) -> Checkpoint:
    try:
        descriptor = os.open(directory / CHECKPOINT_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return Checkpoint(run_id=uuid4().hex, seed=seed if seed is not None else SystemRandom().getrandbits(64))
    with os.fdopen(descriptor, "rb") as file:
        info = os.fstat(file.fileno())
        if not S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise CheckpointError("The checkpoint file must be owner-only.")
        raw = file.read(MAX_BYTES + 1)
    try:
        data = json.loads(raw) if len(raw) <= MAX_BYTES else None
        if not isinstance(data, dict) or not isinstance(data.get("checkpoint"), dict):
            raise ValueError
        payload = data["checkpoint"]
        if outcome_digest(payload) != data.get("sha256"):
            raise ValueError
        version = payload.get("version", 1)
        setting = LEGACY_SETTING if version == 1 else CURRENT_SETTING
        state = Checkpoint.model_validate(payload | {"version": version}, context={"generation_setting": setting})
    except ValueError:
        raise CheckpointError("Checkpoint integrity or format verification failed.") from None
    return state


def write_checkpoint(directory: Path, state: Checkpoint) -> None:
    payload = state.model_dump(mode="json")
    text = json.dumps({"checkpoint": payload, "sha256": outcome_digest(payload)}, ensure_ascii=False)
    if len(text.encode()) > MAX_BYTES:
        raise CheckpointError("Checkpoint is too large to store.")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(text)
            file.close()
            os.replace(temporary, directory / CHECKPOINT_FILE)
        finally:
            if temporary.exists():
                temporary.unlink()


async def check_checkpoint(state: Checkpoint) -> None:
    """Rebuild deterministic artifacts and recheck saved reviews before continuing or exporting."""
    completed = state.completed()
    passed = tuple(run.phase for run in state.runs if run.status == "passed" and not run.superseded)
    if (completed != PHASES[:len(completed)] or completed != passed
            or (state.candidate is None) != (state.overlay is None)):
        raise CheckpointError("Checkpoint stages or provenance are inconsistent.")
    for run in state.runs:
        if run.status == "passed" and run.phase in ROLES and (
            run.model is None or run.metric is None or run.calls_started < 1 or run.metric.stage != ROLES[run.phase]
        ):
            raise CheckpointError("A saved model stage is missing its execution provenance.")
    if state.canonical:
        # Early checkpoints predate generated background facts. Reproduce their
        # original compiler output exactly before replaying the stored reviews.
        legacy_grounding = not any(profile.speakable_facts for profile in state.canonical.knowledge)
        legacy_checkpoint = state.draft.marked_owner is None
        reproduction = compile_creative(
            state.draft, Random(state.seed), legacy_grounding=legacy_grounding, legacy_checkpoint=legacy_checkpoint,
            setting=state.setting,
        )
        if (not state.canonical.id.startswith("case_")
                or reproduction.model_copy(update={"id": state.canonical.id}) != state.canonical):
            raise CheckpointError("Saved case no longer matches the compiled draft.")
    if state.overlay:
        writer = next(run for run in state.runs if run.phase == "writer" and run.status == "passed" and not run.superseded)
        # Version 1 checkpoints saved before edit filtering can contain previously approved quoted slots.
        applied = apply_overlay(state.canonical, state.overlay, legacy=writer.metric.writer_edits is None)
        if applied.case != state.candidate:
            raise CheckpointError("Saved candidate no longer matches its writer overlay.")
    if state.verification:
        async def replay_verifier(_passages):
            return FidelityVerdict(findings=state.verification.findings)

        assessment = await assess_fidelity(state.canonical, state.candidate, replay_verifier, verify_unchanged=True)
        if state.verification.draft_issue or assessment.status != "pass":
            raise CheckpointError("Saved factual verification did not pass.")
    if state.critic_investigation is not None and not state.verification:
        raise CheckpointError("A saved critic investigation requires a factually verified candidate.")
    if state.critic:
        review = replay_review(state.candidate, state.critic.verdict, state.critic.batches)
        if review.logical_failure:
            raise CheckpointError("Saved detective review did not establish proof.")


async def export_case(directory: Path, state: Checkpoint) -> Path:
    await check_checkpoint(state)
    if state.completed() != PHASES:
        raise CheckpointError("Replay requires a passing checkpoint for every stage.")
    run = GenerationRun()
    models = {}
    model_settings = {}
    for entry in state.runs:
        if entry.metric is None:
            continue
        metric = entry.metric
        event = ("review_passed" if entry.phase == "critic" else "validated") if entry.status == "passed" else entry.status
        run.metrics.append(metric)
        run.trace.append(TraceEvent(role="critic" if entry.phase == "critic" else "generator", event=event,
                                    requests=metric.requests, input_tokens=metric.input_tokens,
                                    output_tokens=metric.output_tokens, duration_ms=metric.duration_ms))
        if entry.status == "passed" and not entry.superseded:
            role = ROLES[entry.phase]
            models[role] = entry.model.name
            model_settings[role] = entry.model.model_dump(mode="json")
    run.attempts.append(Attempt(compilation="pass", fidelity="pass", logic="pass"))
    outcome = GenerationOutcome(case=state.candidate, source="generated", trace=tuple(run.trace))
    path = directory / ARTIFACT_FILE
    try:
        save_pregenerated(path, outcome, run, models=models, model_settings=model_settings)
    except FileExistsError:
        if path.is_symlink() or path.stat().st_mode & 0o077 or load_pregenerated(path) != outcome:
            raise CheckpointError("The existing replay file differs from this accepted checkpoint.") from None
    return path


class RejectedStage(ValueError):
    def __init__(self, reason: str, findings: tuple[FidelityFinding, ...] = ()):
        super().__init__(reason)
        self.findings = findings


def rejected_fidelity(state: Checkpoint) -> PhaseRun | None:
    for run in reversed(state.runs):
        if run.superseded:
            continue
        if run.phase == "writer" and run.status == "passed":
            break
        if run.phase == "verifier":
            if run.reason == "semantic_rejection":
                return run
            if run.status == "passed" or run.reason == "draft_rejected":
                break
    return None


def repair_overlay(state: Checkpoint, briefing: PresentationEdit | None = None) -> dict:
    rejection = rejected_fidelity(state)
    rejected_keys = {finding.key for finding in rejection.fidelity_findings}
    if not rejected_keys <= {edit.key for edit in state.overlay.edits}:
        raise CheckpointError("The saved fidelity findings do not match the current presentation.")
    edits = [edit for edit in state.overlay.edits if edit.key not in rejected_keys]
    if briefing:
        edits.append(briefing)
    writer = next(run for run in state.runs if run.phase == "writer" and run.status == "passed" and not run.superseded)
    applied = apply_overlay(state.canonical, PresentationOverlay(edits=edits), legacy=writer.metric.writer_edits is None)
    if len(applied.overlay.edits) != len(edits):
        raise RejectedStage("repair_would_discard_unaffected_edit")
    return {"overlay": applied.overlay, "candidate": applied.case, "fidelity_repair_used": True,
            "runs": tuple(run.model_copy(update={"superseded": True})
                          if (run.phase == "verifier" and run.reason == "semantic_rejection")
                          or (briefing and run.phase == "writer" and run.status == "passed")
                          else run for run in state.runs)}


async def model_phase(phase: Phase, state: Checkpoint, generator: V2Generator, stage, *,
                      briefing_finding: FidelityFinding | None = None) -> dict:
    if phase == "architect":
        previous = next((run for run in reversed(state.runs) if run.phase == "architect"), None)
        feedback = None if not previous or not previous.metric or not previous.metric.validation_issues else {
            "corrections": [asdict(issue) for issue in previous.metric.validation_issues],
        }
        return {"draft": await generator.architect(stage, feedback=feedback)}
    if phase == "writer":
        packets = fact_packets(state.canonical)
        previous = next((run for run in reversed(state.runs) if run.phase in {"writer", "verifier", "critic"}
                         and run.reason), None)
        former_policy = {"overlay_missing_evidence", "overlay_missing_statement", "overlay_quotes_changed",
                         "overlay_missing_evidence_statement"}
        feedback = {"issue": previous.reason} if previous and previous.reason not in former_policy else None
        if briefing_finding:
            packets = tuple(packet for packet in packets if packet.key == "briefing")
            feedback = {"finding": briefing_finding.model_dump(), "rejected_briefing": state.candidate.briefing}
        overlay = await stage.run(
            generator.model_factory, json.dumps({
                "packets": [packet.model_dump() for packet in packets], "revision_feedback": feedback,
            }, ensure_ascii=False),
            None, instructions=WRITER_INSTRUCTIONS, schema=PresentationOverlay,
        )
        if briefing_finding and [edit.key for edit in overlay.edits] != ["briefing"]:
            raise RejectedStage("repair_requires_briefing_only")
        applied = apply_overlay(state.canonical, overlay)
        if briefing_finding:
            if not applied.overlay.edits or applied.case.briefing == state.candidate.briefing:
                raise RejectedStage("repair_repeated_rejected_briefing")
            old_writer = next(run for run in state.runs
                              if run.phase == "writer" and run.status == "passed" and not run.superseded)
            if old_writer.metric.writer_edits is not None:
                stage.writer_edits = applied.report
            return repair_overlay(state, applied.overlay.edits[0])
        stage.writer_edits = applied.report
        return {"overlay": applied.overlay, "candidate": applied.case}
    if phase == "verifier":
        verdict = None
        failure = None

        async def verify(passages):
            nonlocal verdict, failure
            try:
                verdict = await verify_presentation(
                    generator.model_factory, stage, passages, state.draft.model_dump(exclude={"culprit"}),
                )
            except REJECTED_OUTPUT:
                raise ValueError("Invalid factual verdict") from None
            except Exception as error:
                failure = error
                raise
            return FidelityVerdict(findings=verdict.findings)

        assessment = await assess_fidelity(state.canonical, state.candidate, verify, timeout=None, verify_unchanged=True)
        if failure:
            raise failure
        if verdict and verdict.draft_issue:
            raise RejectedStage("draft_rejected")
        if assessment.status != "pass" or verdict is None:
            raise RejectedStage(assessment.status if verdict or assessment.status != "pass" else "invalid_review",
                                tuple(item for item in assessment.findings if item.issue != "faithful"))
        return {"verification": verdict}

    corrections = ()
    if state.critic_investigation:
        previous = next((run for run in reversed(state.runs)
                         if run.phase in {"critic", "verifier"} and run.calls_started), None)
        if previous and previous.reason == "critic_invalid_verdict":
            corrections = (previous.metric.validation_issues if previous.metric else ()) or (DraftProblem(
                "invalid_output", "verdict", "Return issue, theory, who, how and why using the saved investigation",
            ),)
    review = await review_case(state.candidate, generator.model_factory, stage, prior=state.critic_investigation,
                               corrections=corrections)
    if failure := review.logical_failure:
        raise RejectedStage(failure)
    return {"critic": CriticResult(verdict=review.verdict, batches=review.batches)}


async def execute_phase(
    phase: Phase, state: Checkpoint, budget: LiveBudget, deadline: float, *, architect_model: str | None = None,
    briefing_finding: FidelityFinding | None = None,
) -> Checkpoint:
    refresh = phase == "critic" and state.can_refresh_critic
    model_state = state.model_copy(update={"critic_investigation": None}) if refresh else state
    stage = configuration = None
    additions = {}
    fidelity_findings = ()
    reason = None
    event = "passed"
    started = datetime.now(timezone.utc)
    before_calls, before_input, before_output = (
        budget.calls_started, budget.input_tokens_reserved_or_spent, budget.output_tokens_reserved_or_spent,
    )
    try:
        if monotonic() >= deadline:
            raise TimeoutError
        if phase == "compile":
            additions = {"canonical": compile_creative(
                state.draft, Random(state.seed), legacy_checkpoint=state.version == 1, setting=state.setting,
            )}
        else:
            role = ROLES[phase]
            model, settings = generation_model(role, override=architect_model if phase == "architect" else None)
            require_budgeted_model(model)
            extra = settings.extra_args or {}
            configuration = ModelConfig(
                name=model.model, vertex_location=extra.get("vertex_location", "global"),
                thinking_level=extra.get("extra_body", {}).get("generationConfig", {}).get("thinkingConfig", {}).get("thinkingLevel"),
                max_output_tokens=settings.max_tokens,
                max_turns=1 if phase == "critic" and model_state.critic_investigation is not None else MAX_TURNS[role],
            )
            wrapped = BudgetedModel(model, budget)
            generator = V2Generator(lambda _: (wrapped, settings))
            stage = generator.start_stage(role, EXTENDED_TIMEOUTS, deadline)
            additions = await model_phase(phase, model_state, generator, stage, briefing_finding=briefing_finding)
            if phase == "architect":
                additions["version"] = 2
        if monotonic() >= deadline:
            raise TimeoutError
    except OverlayError as error:
        event, reason = "rejected", error.code
    except RejectedStage as error:
        event, reason = "rejected", str(error)
        fidelity_findings = error.findings
    except REJECTED_OUTPUT:
        event = "rejected"
        reason = stage.critic_failure if stage and stage.critic_failure else (
            stage.validation_issues[0].category if stage and stage.validation_issues else "invalid_output"
        )
    except MODEL_TIMEOUT_ERRORS:
        event, reason = "unavailable", "timeout"
    except Exception as error:
        if phase == "compile" and isinstance(error, ValueError):
            event, reason = "rejected", "invalid_case"
        else:
            event = "unavailable"
            reason = ("budget_exhausted" if budget.denied else "budget_accounting_failed" if budget.accounting_failed
                      else provider_failure(error))

    run = GenerationRun()
    if stage:
        metric_event = ("review_passed" if phase == "critic" else "validated") if event == "passed" else event
        run.record(stage, metric_event, reason)
    entry = PhaseRun(
        phase=phase, at=started, status=event, reason=reason, model=configuration, metric=run.metrics[0] if stage else None,
        fidelity_findings=fidelity_findings,
        calls_started=budget.calls_started - before_calls,
        input_reserved_or_spent=budget.input_tokens_reserved_or_spent - before_input,
        output_reserved_or_spent=budget.output_tokens_reserved_or_spent - before_output,
    )
    changes = additions if event == "passed" else {}
    if briefing_finding and entry.calls_started:
        changes["fidelity_repair_used"] = True
    if phase == "critic" and entry.calls_started:
        changes["critic_contract_version"] = 2
        snapshot = stage.critic_snapshot if stage else None
        retryable = snapshot is not None and (reason == "critic_invalid_verdict" or event == "unavailable")
        if refresh or model_state.critic_investigation is None:
            changes["critic_investigation"] = snapshot if retryable else None
        changes["critic_verdict_retry_used"] = (
            model_state.critic_investigation is not None or (event != "passed" and not retryable)
        )
    runs = changes.pop("runs", state.runs)
    return state.model_copy(update={**changes, "runs": (*runs, entry)})


def revise_writer(state: Checkpoint) -> Checkpoint:
    """Reopen a rejected presentation while retaining the canonical case and spent usage."""
    if not state.overlay or state.critic or any(run.phase == "writer" and run.superseded for run in state.runs):
        raise CheckpointError("Writer revision requires an unfinished written case and is allowed once.")
    latest = state.runs[-1]
    if latest.reason != "narrative_quality":
        raise CheckpointError("Use --repair-fidelity for a semantic rejection. Full writer revision requires a narrative rejection.")
    runs = tuple(run.model_copy(update={"superseded": True})
                 if run.status == "passed" and run.phase in {"writer", "verifier"} else run for run in state.runs)
    return state.model_copy(update={"runs": runs, "overlay": None, "candidate": None, "verification": None,
                                    "critic_investigation": None, "critic_verdict_retry_used": False})


async def advance(directory: Path, target: str, budget: LiveBudget, deadline: float, *,
                  live: bool, export: bool = False, seed: int | None = None, architect_model: str | None = None,
                  single_sample: bool = False, revise: bool = False, repair: bool = False) -> dict:
    with locked_directory(directory) as private:
        state = read_checkpoint(private, seed=seed)
        await check_checkpoint(state)
        if revise:
            state = revise_writer(state)
        pending = PHASES[len(state.completed()):]
        if target == "export":
            selected = ()
        elif target == "resume":
            selected = pending
        elif target in state.completed():
            selected = ()
        elif pending and target == pending[0]:
            selected = (target,)
        else:
            raise CheckpointError(f"Complete the next pending stage ({pending[0]}) first.")
        if (export or target == "export") and pending and "critic" not in selected:
            raise CheckpointError("Replay requires a passing checkpoint for every stage.")
        if single_sample and state.runs:
            first = state.runs[0]
            if selected or state.seed != seed or first.model is None or first.model.name != architect_model:
                raise CheckpointError("This comparison arm already ran. Use a fresh directory for a new pair.")
        if "critic" in selected and state.critic_verdict_retry_used and not state.can_refresh_critic:
            if state.critic_investigation is None:
                raise CheckpointError("The bounded critic review ended without an accepted filing.")
            raise CheckpointError("The saved investigation has used its verdict retry.")
        if not live and any(phase in ROLES for phase in selected):
            raise CheckpointError("Model stages require --live and explicit call and token limits.")

        results = []

        async def run_phase(phase: Phase, *, briefing_finding: FidelityFinding | None = None) -> PhaseRun:
            nonlocal state
            state = await execute_phase(phase, state, budget, deadline, architect_model=architect_model,
                                        briefing_finding=briefing_finding)
            write_checkpoint(private, state)
            entry = state.runs[-1]
            results.append(entry.model_dump(mode="json", exclude={"fidelity_findings"}))
            return entry

        rejection = rejected_fidelity(state)
        if "verifier" in selected and rejection:
            if state.fidelity_repair_used:
                raise CheckpointError("The semantic repair limit was reached. This checkpoint has no accepted candidate.")
            if not repair:
                raise CheckpointError("Use --stage verifier --repair-fidelity to repair the rejected presentation.")
        if repair:
            if selected != ("verifier",) or not rejection:
                raise CheckpointError("Semantic repair requires a rejected verifier checkpoint.")
            if not rejection.fidelity_findings:
                # Older checkpoints recorded the category only. Recover the actual findings once.
                rejection = await run_phase("verifier")
                if rejection.reason != "semantic_rejection":
                    selected = ()
            if selected:
                briefing = next((item for item in rejection.fidelity_findings if item.key == "briefing"), None)
                if briefing:
                    if (await run_phase("writer", briefing_finding=briefing)).status != "passed":
                        selected = ()
                else:
                    state = state.model_copy(update=repair_overlay(state))
                    write_checkpoint(private, state)
        for phase in selected:
            if (await run_phase(phase)).status != "passed":
                break
        passed = state.verification is not None if repair else all(result["status"] == "passed" for result in results)
        exported = False
        if (export or target == "export") and passed:
            await export_case(private, state)
            exported = True
        return {"passed": passed, "completed": state.completed(), "exported": exported,
                "results": results, "cumulative_usage": state.usage()}


async def compare_architects(directory: Path, budget: LiveBudget, deadline: float) -> dict:
    comparisons = {}
    with locked_directory(directory) as private:
        for arm, model in (("flash-lite", FLASH_LITE_MODEL), ("flash", FLASH_MODEL)):
            arm_dir = private / arm
            arm_dir.mkdir(mode=0o700, exist_ok=True)
            report = await advance(arm_dir, "architect", budget, deadline, live=True, seed=36,
                                   architect_model=model, single_sample=True)
            if report["passed"]:
                report["compilation"] = (await advance(arm_dir, "compile", budget, deadline, live=False))["passed"]
            comparisons[arm] = report | {"model": model}
    return {"passed": all(report["passed"] and report["compilation"] for report in comparisons.values()),
            "arms": comparisons}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--stage", choices=(*PHASES, "resume", "compare-architects", "export"), required=True)
    parser.add_argument("--live", action="store_true", help="Allow billable Vertex calls after owner approval.")
    parser.add_argument("--deadline", type=float, required=True)
    parser.add_argument("--max-calls", type=int, required=True)
    parser.add_argument("--max-tokens", type=int, required=True)
    parser.add_argument("--export", action="store_true", help=f"Save the accepted case as {ARTIFACT_FILE}.")
    parser.add_argument("--repair-fidelity", action="store_true", help="Repair rejected passages and verify the resulting presentation.")
    parser.add_argument("--revise-writer", action="store_true", help="Rewrite rejected presentation while retaining the draft.")
    args = parser.parse_args()
    if not 0 < args.deadline <= EXTENDED_TIMEOUTS.deadline:
        parser.error(f"Supply a positive deadline of at most {EXTENDED_TIMEOUTS.deadline:g} seconds.")
    if args.live:
        if args.max_calls < 1 or args.max_tokens < 1:
            parser.error("Live evaluation requires positive call and token limits.")
    elif args.max_calls != 0 or args.max_tokens != 0:
        parser.error("Offline compile or export uses zero calls and zero tokens.")
    if args.repair_fidelity and (args.stage != "verifier" or not args.live or args.export):
        parser.error("--repair-fidelity requires a live verifier-only stage.")
    if args.revise_writer and (args.stage != "writer" or not args.live or args.export):
        parser.error("--revise-writer requires a live writer-only stage.")
    if args.stage == "architect" and (not args.live or args.max_calls != 1):
        parser.error("An architect-only evaluation requires --live and --max-calls 1.")
    if args.stage == "compare-architects" and (not args.live or args.max_calls != 2 or args.export):
        parser.error("Architect comparison requires --live and --max-calls 2. Export is unavailable for a comparison.")
    budget = LiveBudget(args.max_calls, args.max_tokens)
    deadline = monotonic() + args.deadline
    try:
        if args.stage == "compare-architects":
            report = asyncio.run(compare_architects(args.checkpoint_dir, budget, deadline))
        else:
            report = asyncio.run(advance(args.checkpoint_dir, args.stage, budget, deadline,
                                         live=args.live, export=args.export, revise=args.revise_writer, repair=args.repair_fidelity))
    except CheckpointError as error:
        print(json.dumps({"passed": False, "error": str(error), "budget": asdict(budget)}, indent=2))
        return 1
    except (ValueError, OSError):
        print(json.dumps({"passed": False, "error": "Unable to validate or store the private checkpoint.",
                          "budget": asdict(budget)}, indent=2))
        return 1
    print(json.dumps(report | {"budget": asdict(budget)}, indent=2))
    return int(not report["passed"] or budget.denied > 0 or budget.accounting_failed)


if __name__ == "__main__":
    raise SystemExit(main())
