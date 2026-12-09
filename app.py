"""Pretext application and API."""
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pretext.config import getenv
from pretext.v2.engine import GameError as V2GameError, SessionStore as V2SessionStore
from pretext.v2.playtest import launcher_options, playtest_router

app = FastAPI(title="Pretext", version="2.0")
ROOT = Path(__file__).parent
app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
V2_LIVE_GENERATION = getenv("PRETEXT_V2_LIVE_GENERATION") == "1"
V2_LIVE_CHARACTERS = getenv("PRETEXT_V2_LIVE_CHARACTERS") == "1"
app.include_router(playtest_router(
    V2SessionStore(), live_generation=V2_LIVE_GENERATION, live_characters=V2_LIVE_CHARACTERS,
))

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


@app.get("/healthz")
def health():
    return {"ok": True}
