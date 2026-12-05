"""HTTP entry point for the bounded generation and review pipeline."""

from fastapi import APIRouter

from alibi.contracts import GameView
from alibi.engine import store
from alibi_agents.generation_pipeline import generate_case

router = APIRouter()


@router.post("/api/sessions/generated", response_model=GameView)
async def generate_game() -> GameView:
    case, report = await generate_case()
    return store.create(case, source=report.source, trace=report.trace).view()
