"""Translate generation and critic checkpoints into public activity metadata."""

from pretext.v2.activity_details import Details, Reason, safe_reason
from pretext.v2.agent_activity import Stage, Status, is_bound, mark, step

_CHECKS = {
    "generator": (Stage.GENERATION_CHECK, Reason.DRAFT_REJECTED),
    "writer": (Stage.OVERLAY_VALIDATION, Reason.PRESENTATION_REJECTED),
    "verifier": (Stage.FIDELITY_VALIDATION, Reason.FACTUAL_REVIEW),
    "critic": (Stage.CRITIC_VALIDATION, Reason.INVALID_OUTPUT),
}
_PROVIDER_REASONS = {
    "provider_rate_limit": Reason.PROVIDER_RATE_LIMIT,
    "budget_exhausted": Reason.BUDGET_EXHAUSTED,
    "critic_turn_limit": Reason.TURN_LIMIT,
    "critic_invalid_output": Reason.INVALID_OUTPUT,
    "critic_invalid_verdict": Reason.INVALID_OUTPUT,
    "critic_tool_arguments": Reason.INVALID_OUTPUT,
    "invalid_review": Reason.INVALID_OUTPUT,
    "wrong_theory": Reason.CRITIC_MISMATCH,
}


def compile_observed(compiler, draft, rng):
    with step(Stage.COMPILE_CASE) as operation:
        try:
            return compiler(draft, rng)
        except ValueError:
            operation.finish(Status.REJECTED, details=Details(reason=Reason.INVALID_CASE))
            raise


def record_check(role, event, reason, timeout_at, writer_edits=None):
    if not is_bound() or (role == "generator" and (event == "validated" or reason == "invalid_case")):
        return  # The compiler has its own measured entry.
    stage, default = _CHECKS[role]
    if event in {"validated", "review_passed"}:
        details = Details(edits_accepted=writer_edits.accepted, edits_discarded=writer_edits.discarded) if writer_edits else None
        mark(stage, Status.COMPLETED, details=details)
        return
    if reason == "timeout":
        status, category = Status.TIMEOUT, Reason.TIMEOUT
    elif event == "unavailable":
        status, category = Status.UNAVAILABLE, _PROVIDER_REASONS.get(reason, Reason.UNAVAILABLE)
    else:
        status, category = Status.REJECTED, _PROVIDER_REASONS.get(reason) or safe_reason(reason, default)
    mark(stage, status, details=Details(reason=category, timeout_at=timeout_at))


def investigate_observed(investigation, locks, interviews):
    if not is_bound():
        return investigation.batch(locks, interviews)
    before = len(investigation.transcript)
    with step(Stage.CRITIC_TOOL, details=Details(batch=before + 1, locks_requested=len(locks),
                                                interviews_requested=len(interviews))) as operation:
        result = investigation.batch(locks, interviews)
        if len(investigation.transcript) == before:
            operation.finish(Status.SKIPPED, details=Details(reason=Reason.BATCH_LIMIT))
        else:
            observations = investigation.transcript[-1]["observations"]
            operation.finish(details=Details(evidence_returned=len(observations["evidence"]),
                                             statements_updated=len(observations["claims"])))
        return result
