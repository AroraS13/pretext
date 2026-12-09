"""Shared V2 router and injection points for downstream runtimes."""
import asyncio
import logging
from collections.abc import Callable, Mapping
from time import monotonic
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException
from pydantic import ValidationError

from pretext.v2.activity_details import Details, Reason, safe_reason
from pretext.v2.activity_routes import LAUNCH_HEADER, install_activity_routes
from pretext.v2.agent_activity import ActivityStore, Kind, Stage, Status, mark, step
from pretext.v2.interview_budget import meter_characters
from pretext.v2.interview_limits import (
    DIRECTOR_STAGE_SECONDS, InterviewAttempt, InterviewDeadlines, active_interview, active_stage_deadline,
)
from pretext.v2.contracts import (
    Casebook, CaseDefinition, DirectorContext, DirectorDecision, DirectorRunner, EventResponseRequest,
    GameView, GenerationOutcome, Generator, HintRequest, HintResponse, InspectRequest, InterviewFailure,
    InterviewRuntimeError, InterrogateRequest, InterrogateResponse, MoveRequest, SuspectDecision,
    SuspectContext, SuspectRunner, TraceEvent, UnlockRequest, WordingReview, WordingVerdict, WordingVerifier,
)
from pretext.v2.demo import scripted_director, scripted_suspect, starter_fallback
from pretext.v2.engine import GameError, GameSession, ReplyRejected, SessionStore
from pretext.v2.filing import FilingRequest, FilingView
from pretext.v2.reference import reference_case
from pretext_agents.provider_errors import provider_failure
from pretext_agents.v2_activity import character_stage

logger = logging.getLogger(__name__)
GENERATOR_TIMEOUT = 142
RECOVERABLE_INTERVIEW_FAILURES = {"timeout", "unavailable", "invalid_output", "guardrail_rejected", "turn_limit",
                                  "selection", "contradiction", "claim_mismatch"}
STAGE_FAILURES = {"timeout", "unavailable", "invalid_output", "guardrail_rejected", "turn_limit"}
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
    except Exception as error:
        raise InterviewRuntimeError(InterviewFailure(code="unavailable", provider_category=provider_failure(error))) from None


async def observed_character(stage, runtime, context, output_type, *, seconds, scripted=False):
    if isinstance(context, DirectorContext):
        details = Details(evidence_supplied=len(context.evidence), statements_supplied=len(context.claims))
    else:
        details = Details(
            character=context.character.id, evidence_supplied=len(context.presented_evidence),
            statements_supplied=len(context.presented_claims),
            history_turns=len(context.history) if isinstance(context, SuspectContext) else None,
            prior_questions=len(context.prior_questions) if isinstance(context, WordingReview) else None,
        )
    if scripted:
        with step(stage, Kind.SCRIPTED, details=details):
            return await run_interview_stage(runtime, context, output_type)
    with character_stage(stage, details):
        token = active_stage_deadline.set(monotonic() + seconds)
        try:
            return await asyncio.wait_for(run_interview_stage(runtime, context, output_type), seconds)
        except (TimeoutError, asyncio.TimeoutError):
            raise InterviewRuntimeError(InterviewFailure(code="timeout", timeout_boundary="stage")) from None
        except InterviewRuntimeError as error:
            if error.failure.code in {"guardrail_rejected", "invalid_output", "turn_limit"}:
                mark(Stage.CHECK_CHARACTER_OUTPUT, Status.REJECTED,
                     details=Details(character=details.character,
                                     reason=safe_reason(error.failure.code, Reason.INVALID_OUTPUT)))
            raise
        finally:
            active_stage_deadline.reset(token)


def create_router(store: SessionStore, *, generator: Generator = starter_fallback,
                  suspect: SuspectRunner = scripted_suspect, director: DirectorRunner = scripted_director,
                  wording_verifier: WordingVerifier | None = None,

                  recover_failed_interviews: bool = False,
                  interview_deadlines: InterviewDeadlines | None = None,
                  offline_cases: Mapping[str, Callable[[], CaseDefinition]] | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/v2/sessions")
    activity = ActivityStore(session_limit=store.max_sessions, session_ttl=store.ttl)
    install_activity_routes(router, activity, store)
    limits = interview_deadlines or InterviewDeadlines.from_env()
    modes = {
        "interview_mode": "scripted" if suspect is scripted_suspect else "agent",
        "director_mode": "scripted" if director is scripted_director else "agent",
    }

    async def direct(session: GameSession, timeout: float | None = None) -> None:
        timeout = DIRECTOR_STAGE_SECONDS if timeout is None else timeout
        if timeout <= 0:
            return
        ticket = session.reserve_director()
        if ticket is None:
            return
        decision = DirectorDecision()
        failure = None
        try:
            with meter_characters(session.character_budget):
                decision = await observed_character(
                    Stage.DIRECTOR, director, ticket.context.model_copy(deep=True),
                    DirectorDecision, seconds=timeout, scripted=director is scripted_director,
                )
        except asyncio.CancelledError:
            failure = Details(reason=Reason.INTERRUPTED)
            raise
        except (TimeoutError, asyncio.TimeoutError):
            failure = Details(reason=Reason.TIMEOUT, timeout_at="route")
            logger.warning("V2 director timeout; checkpoint skipped")
        except InterviewRuntimeError as error:
            failure = Details(reason=safe_reason(error.failure.code, Reason.UNAVAILABLE),
                              timeout_at=error.failure.timeout_boundary)
            logger.warning("V2 director code=%s provider_category=%s timeout_boundary=%s; checkpoint skipped",
                           error.failure.code, error.failure.provider_category, error.failure.timeout_boundary)
        except Exception:
            failure = Details(reason=Reason.UNAVAILABLE)
            logger.warning("V2 director unavailable; checkpoint skipped")
        finally:
            with step(Stage.APPLY_DIRECTOR) as entry:
                if not session.finish_director(ticket, decision):
                    entry.finish(Status.REJECTED, details=Details(reason=Reason.DIRECTOR_OPTION_REJECTED))
                    logger.warning("V2 director option rejected")
                elif decision.option_id is None:
                    entry.finish(Status.SKIPPED, details=failure or Details(reason=Reason.NO_DIRECTOR_OPTION))
                else:
                    entry.finish(details=Details(added_challenges=1))

    @router.post("", response_model=GameView)
    def new_game():
        return store.create(**modes).view()

    @router.post("/offline/{scenario}", response_model=GameView)
    def start_offline_sample(scenario: str):
        if offline_cases is None or scenario not in offline_cases:
            raise HTTPException(404, "Choose an available offline sample.")
        return store.create(offline_cases[scenario](), **modes).view()

    @router.post("/generated", response_model=GameView)
    async def generate(launch_id: str | None = Header(None, alias=LAUNCH_HEADER)):
        if launch_id is None:
            launch_id = activity.create_launch()
            if launch_id is None:
                raise HTTPException(503, "Too many mystery launches. Please try again shortly.")
        launch = activity.claim_launch(launch_id)
        if launch is None:
            raise HTTPException(409, "This mystery launch has expired or was already used.")

        def publish(outcome):
            with step(Stage.PUBLISH_CASE):
                case = outcome.case if outcome.source == "generated" else reference_case()
                session = store.create(case, source=outcome.source, trace=outcome.trace, replayed=outcome.replayed, **modes)
                return session.view()

        with activity.bind(launch):
            try:
                outcome = GenerationOutcome.model_validate(await asyncio.wait_for(generator(), GENERATOR_TIMEOUT))
                view = publish(outcome)
            except GameError:
                raise
            except Exception as error:
                timed_out = isinstance(error, (TimeoutError, asyncio.TimeoutError))
                mark(Stage.GENERATION_CHECK, Status.TIMEOUT if timed_out else Status.REJECTED,
                     details=Details(reason=Reason.TIMEOUT if timed_out else Reason.INVALID_CASE,
                                     timeout_at="route" if timed_out else None))
                logger.warning("V2 generation unavailable or invalid; handcrafted case loaded")
                outcome = GenerationOutcome(case=reference_case(), source="fallback",
                                            trace=(TraceEvent(role="generator", event="rejected"),))
                view = publish(outcome)
            if outcome.source == "fallback":
                if generator is starter_fallback:
                    mark(Stage.GENERATION_FALLBACK, Status.SKIPPED, Kind.SCRIPTED,
                         details=Details(reason=Reason.GENERATION_DISABLED))
                else:
                    mark(Stage.GENERATION_FALLBACK, Status.RECOVERED, Kind.RECOVERY,
                         details=Details(reason=Reason.GENERATION_FALLBACK))
            activity.session_feed(view.session_id, launch)
            return view

    @router.get("/{session_id}", response_model=FilingView | GameView)
    def read(session_id: str):
        return store.get(session_id).view()

    @router.post("/{session_id}/move", response_model=GameView)
    def move(session_id: str, request: MoveRequest):
        session = store.get(session_id)
        with activity.for_session(session_id), step(Stage.MOVE):
            return session.move(request.room_id)

    @router.post("/{session_id}/inspect", response_model=GameView)
    async def inspect(session_id: str, request: InspectRequest):
        session = store.get(session_id)
        with activity.for_session(session_id):
            # Inspect and compare atomically so a concurrent request can't credit a repeat click.
            with step(Stage.INSPECT) as entry, session.lock:
                before = len(session.collected)
                view = session.inspect(request.object_id)
                discovered = view.progress.discoveries > before
                entry.finish(details=Details(added_evidence=view.progress.discoveries - before))
            if discovered:
                await direct(session)
            return session.view()

    @router.post("/{session_id}/hint", response_model=HintResponse)
    def hint(session_id: str, request: HintRequest):
        session = store.get(session_id)
        with activity.for_session(session_id), step(Stage.HINT):
            return session.hint(request.puzzle_id)

    @router.post("/{session_id}/unlock", response_model=GameView)
    def unlock(session_id: str, request: UnlockRequest):
        session = store.get(session_id)
        with activity.for_session(session_id), step(Stage.UNLOCK):
            return session.unlock(request)

    @router.post("/{session_id}/interrogate", response_model=InterrogateResponse)
    async def interrogate(session_id: str, request: InterrogateRequest,
                          activity_correlation: str = Header("", alias="X-Alibi-Activity-Correlation")):
        session = store.get(session_id)
        try:
            correlation = UUID(activity_correlation) if activity_correlation else None
        except ValueError:
            correlation = None
        attempt = InterviewAttempt(uuid4().hex, limits)
        admission = session.character_budget.begin_interview(metered=suspect is not scripted_suspect)
        if admission != "admitted":
            with activity.for_session(session_id, correlation=correlation):
                mark(Stage.INTERVIEW_FAILURE, Status.REJECTED,
                     details=Details(character=request.suspect_id,
                                     reason=Reason.BUSY if admission == "busy" else Reason.BUDGET_EXHAUSTED))
            logger.info("V2 interview failure stage=admission code=%s elapsed_ms=0 usage=None attempt=%s",
                        admission, attempt.id)
            if admission == "busy":
                raise HTTPException(409, "An interview is already in progress. Wait for it to finish before trying again.")
            raise HTTPException(429, CHARACTER_LIMIT_DETAIL)
        token = active_interview.set(attempt)
        try:
            with activity.for_session(session_id, correlation=correlation), meter_characters(session.character_budget):
                return await complete_interview(session, request, attempt)
        finally:
            active_interview.reset(token)
            session.character_budget.end_interview()

    async def complete_interview(session: GameSession, request: InterrogateRequest, attempt: InterviewAttempt):
        started = monotonic()
        with step(Stage.PREPARE_INTERVIEW, details=Details(character=request.suspect_id)) as entry, session.lock:
            revision, context = session.suspect_context(request)
            recorded_before = {key: item.superseded for key, item in session.recorded.items()}
            entry.finish(details=Details(casebook_evidence=len(session.collected),
                                         evidence_supplied=len(context.presented_evidence),
                                         statements_supplied=len(context.presented_claims),
                                         history_turns=len(context.history)))
        stage = "runner"
        rejection = None
        timeout_boundary = None
        proposal = None

        async def review_wording(review):
            nonlocal stage, rejection
            stage = "verifier"
            verdict = await observed_character(Stage.WORDING_VERIFIER, wording_verifier, review, WordingVerdict,
                                               seconds=limits.verifier)
            rejection = verdict.rejection
            if not verdict.answers_question:
                rejection = rejection or Reason.OFF_TOPIC.value
            mark(Stage.VERIFY_WORDING_RESULT, Status.REJECTED if rejection else Status.COMPLETED,
                 details=Details(character=request.suspect_id,
                                 reason=safe_reason(rejection, Reason.INVALID_OUTPUT) if rejection else None))
            return verdict

        async def interview():
            nonlocal stage, proposal
            decision = await observed_character(Stage.SUSPECT, suspect, context, SuspectDecision,
                                                seconds=limits.suspect, scripted=suspect is scripted_suspect)
            proposal = decision
            stage = "validation"
            with step(Stage.CHECK_REPLY, details=Details(character=request.suspect_id)) as entry:
                try:
                    result = await session.review_and_apply_decision(
                        request, decision, revision, review_wording if wording_verifier is not None else None,
                    )
                    if rejection is not None:
                        entry.finish(Status.REJECTED, details=Details(reason=safe_reason(rejection, Reason.INVALID_OUTPUT)))
                    return result
                except InterviewRuntimeError:
                    entry.finish(Status.SKIPPED)
                    raise

        try:
            turn, recorded = await asyncio.wait_for(interview(), max(0, limits.overall - (monotonic() - started)))
        except (InterviewRuntimeError, TimeoutError, asyncio.TimeoutError, ReplyRejected) as error:
            usage = None
            boundary = None
            provider_category = None
            if isinstance(error, InterviewRuntimeError):
                failure = error.failure
                code, usage = failure.code, failure.usage
                boundary = failure.timeout_boundary
                provider_category = failure.provider_category
            elif isinstance(error, ReplyRejected):
                code = error.code
            else:
                code = "timeout"
                boundary = "route"
            timeout_boundary = boundary
            failure_status = {"timeout": Status.TIMEOUT, "unavailable": Status.UNAVAILABLE}.get(code, Status.REJECTED)
            mark(Stage.INTERVIEW_FAILURE, failure_status,
                 details=Details(character=request.suspect_id, reason=safe_reason(code, Reason.INVALID_OUTPUT),
                                 timeout_at=boundary))
            logger.warning(
                "V2 interview failure stage=%s code=%s elapsed_ms=%d usage=%s attempt=%s timeout_boundary=%s provider_category=%s",
                stage, code, round((monotonic() - started) * 1000),
                usage.model_dump() if usage is not None else None, attempt.id, boundary, provider_category,
            )
            recovered = None
            if recover_failed_interviews and code in RECOVERABLE_INTERVIEW_FAILURES:
                # A verifier that failed to answer says nothing against the suspect's own proposal.
                proposed = proposal if stage == "verifier" and code in STAGE_FAILURES else None
                recovered = session.recover_interview(request, revision, proposed)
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
            mark(Stage.INTERVIEW_FAILURE, Status.REJECTED,
                 details=Details(character=request.suspect_id, reason=Reason.STALE))
            logger.info(
                "V2 interview failure stage=%s code=stale elapsed_ms=%d usage=None attempt=%s",
                stage, round((monotonic() - started) * 1000), attempt.id,
            )
            raise
        logger.info("V2 interview complete elapsed_ms=%d attempt=%s outcome=%s rejection=%s",
                    round((monotonic() - started) * 1000), attempt.id, turn.provenance, rejection)
        with session.lock:
            new_testimony = tuple(index for index, key in enumerate(session.recorded, 1)
                                  if key in turn.claim_ids and key not in recorded_before)
            retractions = sum(item.superseded and recorded_before.get(key) is False
                              for key, item in session.recorded.items())
        if turn.provenance == "deterministic_recovery":
            mark(Stage.RECOVER_REPLY, Status.RECOVERED, Kind.RECOVERY,
                 details=Details(character=request.suspect_id, turn=turn.sequence,
                                 new_testimony=new_testimony, retractions=retractions,
                                 reason=safe_reason(rejection, Reason.CANONICAL_ANSWER), timeout_at=timeout_boundary))
        else:
            mark(Stage.RECORD_INTERVIEW, Status.COMPLETED,
                 details=Details(character=request.suspect_id, turn=turn.sequence,
                                 new_testimony=new_testimony, retractions=retractions))
        if recorded:
            await direct(session, min(DIRECTOR_STAGE_SECONDS, limits.overall - (monotonic() - started)))
        return InterrogateResponse(turn=turn, view=session.view())

    @router.post("/{session_id}/events/respond", response_model=GameView)
    def respond(session_id: str, request: EventResponseRequest):
        session = store.get(session_id)
        with activity.for_session(session_id), step(Stage.RESPOND):
            return session.respond(request)

    @router.post("/{session_id}/casebook", response_model=GameView)
    def save_casebook(session_id: str, request: Casebook):
        session = store.get(session_id)
        with activity.for_session(session_id), step(Stage.CASEBOOK):
            return session.save_casebook(request)

    @router.post("/{session_id}/accuse", response_model=FilingView)
    def accuse(session_id: str, request: FilingRequest):
        session = store.get(session_id)
        with activity.for_session(session_id), step(Stage.FILE_CASE):
            return session.file_accusation(request)

    return router
