"""Shared V2 router and injection points for downstream runtimes."""
import asyncio
import logging

from fastapi import APIRouter, HTTPException

from alibi.v2.contracts import (
    AccusationRequest, Casebook, DirectorDecision, DirectorRunner, EventResponseRequest, GameView,
    GenerationOutcome, Generator, HintRequest, HintResponse, InspectRequest, InterrogateRequest,
    InterrogateResponse, MoveRequest, SuspectDecision, SuspectRunner, TraceEvent, UnlockRequest,
)
from alibi.v2.demo import scripted_director, scripted_suspect, starter_fallback
from alibi.v2.engine import GameError, GameSession, ReplyRejected, SessionStore
from alibi.v2.reference import reference_case

logger = logging.getLogger(__name__)
SUSPECT_TIMEOUT = 15
DIRECTOR_TIMEOUT = 10
GENERATOR_TIMEOUT = 75


def create_router(store: SessionStore, *, generator: Generator = starter_fallback,
                  suspect: SuspectRunner = scripted_suspect, director: DirectorRunner = scripted_director) -> APIRouter:
    router = APIRouter(prefix="/api/v2/sessions")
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
            decision = DirectorDecision.model_validate(
                await asyncio.wait_for(director(ticket.context.model_copy(deep=True)), DIRECTOR_TIMEOUT)
            )
        except Exception:
            logger.warning("V2 director unavailable; checkpoint skipped")
        finally:
            if not session.finish_director(ticket, decision):
                logger.warning("V2 director option rejected")

    @router.post("", response_model=GameView)
    def new_game():
        return store.create(**modes).view()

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

    @router.get("/{session_id}", response_model=GameView)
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
        revision, context = session.suspect_context(request)
        try:
            choice = SuspectDecision.model_validate(
                await asyncio.wait_for(suspect(context), SUSPECT_TIMEOUT)
            )
        except TimeoutError:
            logger.warning("V2 interview timed out")
            raise HTTPException(504, "The interview timed out. Please try again.") from None
        except Exception:
            logger.warning("V2 interview failed or reply was invalid")
            raise HTTPException(502, "The suspect’s reply could not be verified. Please try again.") from None
        with session.lock:
            before = len(session.recorded)
            try:
                turn = session.apply_decision(request, choice, revision)
            except ReplyRejected as error:
                logger.warning("V2 interview decision rejected")
                raise HTTPException(502, str(error)) from None
            recorded = len(session.recorded) > before
        if recorded:
            await direct(session)
        return InterrogateResponse(turn=turn, view=session.view())

    @router.post("/{session_id}/events/respond", response_model=GameView)
    def respond(session_id: str, request: EventResponseRequest):
        return store.get(session_id).respond(request)

    @router.post("/{session_id}/casebook", response_model=GameView)
    def save_casebook(session_id: str, request: Casebook):
        return store.get(session_id).save_casebook(request)

    @router.post("/{session_id}/accuse", response_model=GameView)
    def accuse(session_id: str, request: AccusationRequest):
        return store.get(session_id).accuse(request)

    return router
