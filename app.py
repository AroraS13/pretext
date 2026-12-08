"""Shared API shell. Separate agent-owned routers avoid overlapping changes."""
import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from alibi.contracts import GameView, MoveRequest, InspectRequest, UnlockRequest, AccusationRequest
from alibi.engine import store, GameError
from alibi_agents.generation_routes import router as generation_router
from alibi_agents.suspect_routes import router as suspect_router

from alibi.v2.engine import GameError as V2GameError, SessionStore as V2SessionStore
from alibi.v2.playtest import launcher_options, playtest_router

app = FastAPI(title="Pretext", version="2.0")
ROOT = Path(__file__).parent
app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
app.include_router(generation_router)
app.include_router(suspect_router)
V2_LIVE_GENERATION = os.getenv("ALIBI_V2_LIVE_GENERATION") == "1"
V2_LIVE_CHARACTERS = os.getenv("ALIBI_V2_LIVE_CHARACTERS") == "1"
app.include_router(playtest_router(
    V2SessionStore(), live_generation=V2_LIVE_GENERATION, live_characters=V2_LIVE_CHARACTERS,
))

@app.exception_handler(GameError)
async def game_error(request: Request, exc: GameError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})

@app.exception_handler(V2GameError)
async def v2_game_error(request: Request, exc: V2GameError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def request_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/v2/"):
        return JSONResponse(status_code=422, content={"detail": "Check the fields and try again."})
    return await request_validation_exception_handler(request, exc)


@app.get("/", response_class=HTMLResponse)
def v2_index():
    page = (ROOT / "frontend" / "v2.html").read_text(encoding="utf-8")
    return page.replace("<!-- playtest options -->", launcher_options(live_generation=V2_LIVE_GENERATION))


@app.get("/v1")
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
