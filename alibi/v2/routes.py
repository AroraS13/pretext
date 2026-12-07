"""Shared V2 router and injection points for downstream runtimes."""
import asyncio
import logging
from collections.abc import Callable, Mapping
from time import monotonic

from fastapi import APIRouter, Header, HTTPException
from pydantic import ValidationError

from alibi.v2.activity_routes import LAUNCH_HEADER, install_activity_routes
from alibi.v2.agent_activity import ActivityStore, Kind, Stage, Status, mark, step
from alibi.v2.interview_budget import meter_characters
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
from alibi_agents.v2_activity import character_stage

logger = logging.getLogger(__name__)
SUSPECT_TIMEOUT = 15
DIRECTOR_TIMEOUT = 10
GENERATOR_TIMEOUT = 75
CHARACTER_LIMIT_DETAIL = "This case has reached its live character limit. Keep investigating or start a new case."


async def run_interview_stage(runtime, context, output_type):
    try:
        return output_type.model_validate(await runtime(context))
    except InterviewRuntimeError:
        raise
    except TimeoutError:
        raise InterviewRuntimeError(InterviewFailure(code="timeout")) from None
    except ValidationError:
        raise InterviewRuntimeError(InterviewFailure(code="invalid_output")) from None
    except Exception:
        raise InterviewRuntimeError(InterviewFailure(code="unavailable")) from None


async def observed_character(stage, runtime, context, output_type, *, scripted=False):
    if scripted:
        with step(stage, Kind.SCRIPTED):
            return await run_interview_stage(runtime, context, output_type)
    with character_stage(stage):
        try:
            return await run_interview_stage(runtime, context, output_type)
        except InterviewRuntimeError as error:
            if error.failure.code in {"guardrail_rejected", "invalid_output", "turn_limit"}:
                mark(Stage.CHECK_CHARACTER_OUTPUT, Status.REJECTED)
            raise


def create_router(store: SessionStore, *, generator: Generator = starter_fallback,
                  suspect: SuspectRunner = scripted_suspect, director: DirectorRunner = scripted_director,
                  wording_verifier: WordingVerifier | None = None,
                  auto_confrontation: bool = False,
                  offline_cases: Mapping[str, Callable[[], CaseDefinition]] | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/v2/sessions")
    activity = ActivityStore(session_limit=store.max_sessions, session_ttl=store.ttl)
    install_activity_routes(router, activity, store)
    modes = {
        "interview_mode": "scripted" if suspect is scripted_suspect else "agent",
        "director_mode": "scripted" if director is scripted_director else "agent",
    }

    async def direct(session: GameSession) -> None:
        ticket = session.reserve_director()
        if ticket is None:
            return
        decision = DirectorDecision()
        try:
            with meter_characters(session.character_budget):
                decision = await asyncio.wait_for(
                    observed_character(Stage.DIRECTOR, director, ticket.context.model_copy(deep=True),
                                       DirectorDecision, scripted=director is scripted_director),
                    DIRECTOR_TIMEOUT,
                )
        except Exception:
            logger.warning("V2 director unavailable; checkpoint skipped")
        finally:
            with step(Stage.APPLY_DIRECTOR) as entry:
                if not session.finish_director(ticket, decision):
                    entry.finish(Status.REJECTED)
                    logger.warning("V2 director option rejected")
                elif decision.option_id is None:
                    entry.finish(Status.SKIPPED)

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
                session = store.create(case, source=outcome.source, trace=outcome.trace, **modes)
                return session.view()

        with activity.bind(launch):
            try:
                outcome = GenerationOutcome.model_validate(await asyncio.wait_for(generator(), GENERATOR_TIMEOUT))
                view = publish(outcome)
            except GameError:
                raise
            except Exception as error:
                mark(Stage.GENERATION_CHECK, Status.TIMEOUT if isinstance(error, TimeoutError) else Status.REJECTED)
                logger.warning("V2 generation unavailable or invalid; handcrafted case loaded")
                outcome = GenerationOutcome(case=reference_case(), source="fallback",
                                            trace=(TraceEvent(role="generator", event="rejected"),))
                view = publish(outcome)
            if outcome.source == "fallback":
                if generator is starter_fallback:
                    mark(Stage.GENERATION_FALLBACK, Status.SKIPPED, Kind.SCRIPTED)
                else:
                    mark(Stage.GENERATION_FALLBACK, Status.RECOVERED, Kind.RECOVERY)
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
            with step(Stage.INSPECT), session.lock:
                before = len(session.collected)
                view = session.inspect(request.object_id)
                discovered = view.progress.discoveries > before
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
    async def interrogate(session_id: str, request: InterrogateRequest):
        session = store.get(session_id)
        admission = session.character_budget.begin_interview(metered=suspect is not scripted_suspect)
        if admission != "admitted":
            logger.info("V2 interview failure stage=admission code=%s elapsed_ms=0 usage=None", admission)
            if admission == "busy":
                raise HTTPException(409, "An interview is already in progress. Wait for it to finish before trying again.")
            raise HTTPException(429, CHARACTER_LIMIT_DETAIL)
        try:
            with activity.for_session(session_id), meter_characters(session.character_budget):
                return await complete_interview(session, request)
        finally:
            session.character_budget.end_interview()

    async def complete_interview(session: GameSession, request: InterrogateRequest) -> InterrogateResponse:
        revision, context = session.suspect_context(request, auto_confrontation=auto_confrontation)
        started = monotonic()
        stage = "runner"

        async def review_wording(review):
            nonlocal stage
            stage = "verifier"
            return await observed_character(Stage.WORDING_VERIFIER, wording_verifier, review, WordingVerdict)

        async def interview():
            nonlocal stage
            decision = await observed_character(Stage.SUSPECT, suspect, context, SuspectDecision,
                                                scripted=suspect is scripted_suspect)
            stage = "validation"
            with step(Stage.CHECK_REPLY) as entry:
                try:
                    return await session.review_and_apply_decision(
                        request, decision, revision, review_wording if wording_verifier is not None else None,
                        auto_confrontation=auto_confrontation,
                    )
                except InterviewRuntimeError:
                    entry.finish(Status.SKIPPED)
                    raise

        try:
            turn, recorded = await asyncio.wait_for(interview(), SUSPECT_TIMEOUT)
        except (InterviewRuntimeError, TimeoutError, ReplyRejected) as error:
            usage = None
            if isinstance(error, InterviewRuntimeError):
                failure = error.failure
                code, usage = failure.code, failure.usage
            elif isinstance(error, ReplyRejected):
                code = error.code
            else:
                code = "timeout"
            logger.warning(
                "V2 interview failure stage=%s code=%s elapsed_ms=%d usage=%s",
                stage, code, round((monotonic() - started) * 1000),
                usage.model_dump() if usage is not None else None,
            )
            if code == "timeout":
                message = "The reply check timed out." if stage == "verifier" else "The suspect took too long to answer."
                raise HTTPException(504, message + " Please try again.") from None
            if code == "budget_exhausted":
                raise HTTPException(429, CHARACTER_LIMIT_DETAIL) from None
            if code == "unavailable":
                message = "The reply check is unavailable." if stage == "verifier" else "The suspect service is unavailable."
                raise HTTPException(503, message + " Please try again.") from None
            raise HTTPException(502, "The suspect’s reply could not be verified. Please try again.") from None
        except GameError:
            logger.info(
                "V2 interview failure stage=%s code=stale elapsed_ms=%d usage=None",
                stage, round((monotonic() - started) * 1000),
            )
            raise
        logger.info("V2 interview complete elapsed_ms=%d", round((monotonic() - started) * 1000))
        if recorded:
            await direct(session)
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
