"""Shared API shell. Separate agent-owned routers avoid overlapping changes."""
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from alibi.contracts import GameView, MoveRequest, InspectRequest, UnlockRequest, AccusationRequest
from alibi.engine import store, GameError
from alibi_agents.generation_routes import router as generation_router
from alibi_agents.suspect_routes import router as suspect_router

app = FastAPI(title="Alibi", version="0.1.0")
ROOT = Path(__file__).parent
app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
app.include_router(generation_router)
app.include_router(suspect_router)

@app.exception_handler(GameError)
async def game_error(request: Request, exc: GameError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})

@app.get("/")
def index():
    return FileResponse(ROOT / "frontend" / "index.html")

@app.get("/healthz")
def health():
    return {"ok": True}

@app.post("/api/sessions", response_model=GameView)
def new_game():
    return store.create().view()

@app.get("/api/sessions/{session_id}", response_model=GameView)
def get_game(session_id: str):
    return store.get(session_id).view()

@app.post("/api/sessions/{session_id}/move", response_model=GameView)
def move(session_id: str, request: MoveRequest):
    return store.get(session_id).move(request.room_id)

@app.post("/api/sessions/{session_id}/inspect", response_model=GameView)
def inspect(session_id: str, request: InspectRequest):
    return store.get(session_id).inspect(request.object_id)

@app.post("/api/sessions/{session_id}/unlock", response_model=GameView)
def unlock(session_id: str, request: UnlockRequest):
    return store.get(session_id).unlock(request.code)

@app.post("/api/sessions/{session_id}/accuse", response_model=GameView)
def accuse(session_id: str, request: AccusationRequest):
    return store.get(session_id).accuse(request.suspect_id, request.evidence_ids)
