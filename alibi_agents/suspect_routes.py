"""Interrogate a suspect, then let the session validate and commit the answer."""
from fastapi import APIRouter, HTTPException

from alibi.contracts import InterrogateRequest, InterrogateResponse
from alibi.engine import store
from alibi_agents.suspect import SuspectRunError, run_interrogation

router = APIRouter()
_FAILURE_RESPONSES = {
    "timeout": (504, "The interrogation timed out. Please try again."),
    "rejected": (502, "The suspect's reply could not be verified. Please try again."),
    "unavailable": (503, "The suspect is unavailable. Please try again."),
}


@router.post("/api/sessions/{session_id}/interrogate", response_model=InterrogateResponse)
async def interrogate(session_id: str, request: InterrogateRequest) -> InterrogateResponse:
    session = store.get(session_id)
    try:
        response, _ = await run_interrogation(session, request)
    except SuspectRunError as error:
        status, message = _FAILURE_RESPONSES[error.code]
        raise HTTPException(status, message) from None
    return response
