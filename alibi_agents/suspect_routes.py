"""Lane B owns this router. Replace placeholder with real suspect agent."""
from fastapi import APIRouter, HTTPException
from alibi.contracts import InterrogateRequest, InterrogateResponse
router = APIRouter()

@router.post("/api/sessions/{session_id}/interrogate", response_model=InterrogateResponse)
async def interrogate(session_id: str, request: InterrogateRequest):
    raise HTTPException(501, "Suspect agent not implemented yet")
