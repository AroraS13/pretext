"""Serve an unvalidated, factually verified checkpoint on loopback for a developer playtest."""

import argparse
import asyncio
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from alibi.v2.engine import GameError, SessionStore
from alibi.v2.routes import create_router
from evaluation.v2_generation_checkpoint import PROJECT_ROOT, CheckpointError, check_checkpoint, locked_directory, read_checkpoint


async def preview_app(checkpoint_dir: Path) -> FastAPI:
    with locked_directory(checkpoint_dir) as directory:
        state = read_checkpoint(directory)
        await check_checkpoint(state)
        if not state.verification or state.critic:
            raise CheckpointError("Preview requires a factually verified checkpoint awaiting detective acceptance.")

    # Use the offline route contract. The preview ID also fails the accepted replay loader's case ID check.
    case = state.candidate.model_copy(update={
        "id": f"preview_{state.run_id}",
        "title": f"UNVALIDATED · {state.candidate.title}",
    })
    frontend = PROJECT_ROOT / "frontend"
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/static", StaticFiles(directory=frontend), name="static")
    app.include_router(create_router(SessionStore(), offline_cases={"developer-preview": lambda: case}))

    @app.exception_handler(GameError)
    async def game_error(request: Request, exc: GameError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/", response_class=HTMLResponse)
    def index():
        page = (frontend / "v2.html").read_text(encoding="utf-8")
        return page.replace("<h1>Alibi</h1>", "<h1>Alibi · Unvalidated developer playtest</h1>").replace(
            '<option value="reference">Reference case</option>',
            '<option value="offline/developer-preview">Unvalidated candidate · Scripted witnesses</option>',
        )

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8878)
    args = parser.parse_args()
    try:
        app = asyncio.run(preview_app(args.checkpoint_dir))
    except CheckpointError as error:
        parser.error(str(error))
    except (ValueError, OSError):
        parser.error("Unable to load the private checkpoint.")
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
