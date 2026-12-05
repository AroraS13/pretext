"""Lane A owns this router. Replace placeholder with bounded live generation."""
from fastapi import APIRouter, HTTPException
from alibi.contracts import GameView
router = APIRouter()

@router.post("/api/sessions/generated", response_model=GameView)
async def generate_game():
    raise HTTPException(501, "Generator/Critic not implemented yet")
