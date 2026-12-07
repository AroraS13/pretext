"""Shared V2 router and injection points for downstream runtimes."""
import asyncio
import logging
from collections.abc import Callable, Mapping
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from alibi.v2.interview_budget import meter_characters
from alibi.v2.interview_limits import InterviewAttempt, InterviewDeadlines, active_interview
from alibi.v2.contracts import (
    Casebook, CaseDefinition, DirectorDecision, DirectorRunner, EventResponseRequest,
    GameView, GenerationOutcome, Generator, HintRequest, HintResponse, InspectRequest, InterviewFailure,
    InterviewRuntimeError, InterrogateRequest, InterrogateResponse, MoveRequest, SuspectDecision,
    SuspectRunner, TraceEvent, UnlockRequest, WordingVerdict, WordingVerifier,
)
from alibi.v2.demo import scripted_director, scripted_suspect, starter_fallback
from alibi.v2.engine import GameError, GameSession, ReplyRejected, SessionStore
from alibi.v2.filing import FilingRequest, FilingView
from alibi.v2.reference import reference_case

logger = logging.getLogger(__name__)
DIRECTOR_TIMEOUT = 10
GENERATOR_TIMEOUT = 75
RECOVERABLE_INTERVIEW_FAILURES = {"timeout", "unavailable", "invalid_output", "guardrail_rejected", "turn_limit",
                                  "selection", "contradiction", "claim_mismatch"}
CHARACTER_LIMIT_DETAIL = "This case has reached its live character limit. Keep investigating or start a new case."


async def run_interview_stage(runtime, context, output_type):
    try:
        return output_type.model_validate(await runtime(context))
    except InterviewRuntimeError:
        raise
    except (TimeoutError, asyncio.TimeoutError):
        raise InterviewRuntimeError(InterviewFailure(code="timeout", timeout_boundary="provider")) from None
    except ValidationError:
        raise InterviewRuntimeError(InterviewFailure(code="invalid_output")) from None
    except Exception:
        raise InterviewRuntimeError(InterviewFailure(code="unavailable")) from None


def create_router(store: SessionStore, *, generator: Generator = starter_fallback,
                  suspect: SuspectRunner = scripted_suspect, director: DirectorRunner = scripted_director,
                  wording_verifier: WordingVerifier | None = None,
                  auto_confrontation: bool = False,
                  recover_failed_interviews: bool = False,
                  interview_deadlines: InterviewDeadlines | None = None,
                  offline_cases: Mapping[str, Callable[[], CaseDefinition]] | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/v2/sessions")
    limits = interview_deadlines or InterviewDeadlines.from_env()
    modes = {
        "interview_mode": "scripted" if suspect is scripted_suspect else "agent",
        "director_mode": "scripted" if director is scripted_director else "agent",
    }

    async def direct(session: GameSession, timeout: float | None = None) -> None:
        timeout = DIRECTOR_TIMEOUT if timeout is None else timeout
        if timeout <= 0:
            return
        ticket = session.reserve_director()
        if ticket is None:
            return
        decision = DirectorDecision()
        try:
            with meter_characters(session.character_budget):
                decision = DirectorDecision.model_validate(
                    await asyncio.wait_for(director(ticket.context.model_copy(deep=True)), timeout)
                )
        except Exception:
            logger.warning("V2 director unavailable; checkpoint skipped")
        finally:
            if not session.finish_director(ticket, decision):
                logger.warning("V2 director option rejected")

    @router.post("", response_model=GameView)
    def new_game():
        return store.create(**modes).view()

    @router.post("/offline/{scenario}", response_model=GameView)
    def start_offline_sample(scenario: str):
        if offline_cases is None or scenario not in offline_cases:
            raise HTTPException(404, "Choose an available offline sample.")
        return store.create(offline_cases[scenario](), **modes).view()

    @router.post("/generated", response_model=GameView)
    async def generate():
        try:
            outcome = GenerationOutcome.model_validate(await asyncio.wait_for(generator(), GENERATOR_TIMEOUT))
            case = outcome.case if outcome.source == "generated" else reference_case()
            return store.create(case, source=outcome.source, trace=outcome.trace, **modes).view()
        except GameError:
            raise
        except Exception:
            logger.warning("V2 generation unavailable or invalid; handcrafted case loaded")
            return store.create(reference_case(), source="fallback", **modes,
                                trace=(TraceEvent(role="generator", event="rejected"),)).view()

    @router.get("/{session_id}", response_model=FilingView | GameView)
    def read(session_id: str):
        return store.get(session_id).view()

    @router.post("/{session_id}/move", response_model=GameView)
    def move(session_id: str, request: MoveRequest):
        return store.get(session_id).move(request.room_id)

    @router.post("/{session_id}/inspect", response_model=GameView)
    async def inspect(session_id: str, request: InspectRequest):
        session = store.get(session_id)
        # Inspect and compare atomically so a concurrent request can't credit a repeat click.
        with session.lock:
            before = len(session.collected)
            view = session.inspect(request.object_id)
            discovered = view.progress.discoveries > before
        if discovered:
            await direct(session)
        return session.view()

    @router.post("/{session_id}/hint", response_model=HintResponse)
    def hint(session_id: str, request: HintRequest):
        return store.get(session_id).hint(request.puzzle_id)

    @router.post("/{session_id}/unlock", response_model=GameView)
    def unlock(session_id: str, request: UnlockRequest):
        return store.get(session_id).unlock(request)

    @router.post("/{session_id}/interrogate", response_model=InterrogateResponse)
    async def interrogate(session_id: str, request: InterrogateRequest):
        session = store.get(session_id)
        attempt = InterviewAttempt(uuid4().hex, limits)
        admission = session.character_budget.begin_interview(metered=suspect is not scripted_suspect)
        if admission != "admitted":
            logger.info("V2 interview failure stage=admission code=%s elapsed_ms=0 usage=None attempt=%s",
                        admission, attempt.id)
            if admission == "busy":
                raise HTTPException(409, "An interview is already in progress. Wait for it to finish before trying again.")
            raise HTTPException(429, CHARACTER_LIMIT_DETAIL)
        token = active_interview.set(attempt)
        try:
            with meter_characters(session.character_budget):
                return await complete_interview(session, request, attempt)
        finally:
            active_interview.reset(token)
            session.character_budget.end_interview()

    async def complete_interview(session: GameSession, request: InterrogateRequest, attempt: InterviewAttempt):
        started = monotonic()
        revision, context = session.suspect_context(request, auto_confrontation=auto_confrontation)
        stage = "runner"
        rejection = None

        async def review_wording(review):
            nonlocal stage, rejection
            stage = "verifier"
            verdict = await run_interview_stage(wording_verifier, review, WordingVerdict)
            rejection = verdict.rejection
            return verdict

        async def interview():
            nonlocal stage
            decision = await run_interview_stage(suspect, context, SuspectDecision)
            stage = "validation"
            return await session.review_and_apply_decision(
                request, decision, revision, review_wording if wording_verifier is not None else None,
                auto_confrontation=auto_confrontation,
            )

        try:
            turn, recorded = await asyncio.wait_for(interview(), max(0, limits.overall - (monotonic() - started)))
        except (InterviewRuntimeError, TimeoutError, asyncio.TimeoutError, ReplyRejected) as error:
            usage = None
            boundary = None
            if isinstance(error, InterviewRuntimeError):
                failure = error.failure
                code, usage = failure.code, failure.usage
                boundary = failure.timeout_boundary
            elif isinstance(error, ReplyRejected):
                code = error.code
            else:
                code = "timeout"
                boundary = "route"
            logger.warning(
                "V2 interview failure stage=%s code=%s elapsed_ms=%d usage=%s attempt=%s timeout_boundary=%s",
                stage, code, round((monotonic() - started) * 1000),
                usage.model_dump() if usage is not None else None, attempt.id, boundary,
            )
            recovered = None
            if recover_failed_interviews and code in RECOVERABLE_INTERVIEW_FAILURES:
                recovered = session.recover_interview(request, revision, auto_confrontation=auto_confrontation)
            if recovered is None:
                if code == "timeout":
                    message = "The reply check timed out." if stage == "verifier" else "The suspect took too long to answer."
                    raise HTTPException(504, message + " Please try again.") from None
                if code == "budget_exhausted":
                    raise HTTPException(429, CHARACTER_LIMIT_DETAIL) from None
                if code == "unavailable":
                    message = "The reply check is unavailable." if stage == "verifier" else "The suspect service is unavailable."
                    raise HTTPException(503, message + " Please try again.") from None
                raise HTTPException(502, "The suspect’s reply could not be verified. Please try again.") from None
            turn, recorded = recovered
            rejection = code
        except GameError:
            logger.info(
                "V2 interview failure stage=%s code=stale elapsed_ms=%d usage=None attempt=%s",
                stage, round((monotonic() - started) * 1000), attempt.id,
            )
            raise
        logger.info("V2 interview complete elapsed_ms=%d attempt=%s outcome=%s rejection=%s",
                    round((monotonic() - started) * 1000), attempt.id, turn.provenance, rejection)
        if recorded:
            await direct(session, min(DIRECTOR_TIMEOUT, limits.overall - (monotonic() - started)))
        return InterrogateResponse(turn=turn, view=session.view())

    @router.post("/{session_id}/events/respond", response_model=GameView)
    def respond(session_id: str, request: EventResponseRequest):
        return store.get(session_id).respond(request)

    @router.post("/{session_id}/casebook", response_model=GameView)
    def save_casebook(session_id: str, request: Casebook):
        return store.get(session_id).save_casebook(request)

    @router.post("/{session_id}/accuse", response_model=FilingView)
    def accuse(session_id: str, request: FilingRequest):
        return store.get(session_id).file_accusation(request)

    return router
