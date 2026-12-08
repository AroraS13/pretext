"""Serve an unvalidated, factually verified checkpoint on loopback for a developer playtest."""

import argparse
import asyncio
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from alibi.v2.engine import GameError, SessionStore
from alibi.v2.routes import create_router
from alibi_agents.v2_director import run_director
from alibi_agents.v2_generation_creative import with_creative_grounding
from alibi_agents.v2_generation_templates import CURRENT_SETTING
from alibi_agents.v2_suspect import run_suspect
from alibi_agents.v2_suspect_verifier import verify_wording
from evaluation.v2_generation_checkpoint import (
    PROJECT_ROOT, CheckpointError, check_checkpoint, private_directory, read_checkpoint,
)


async def preview_app(checkpoint_dir: Path, *, live_characters: bool = False) -> FastAPI:
    # Checkpoint writers replace the file atomically, so the preview can read one
    # complete snapshot without creating a lock file in the private directory.
    state = read_checkpoint(private_directory(checkpoint_dir))
    await check_checkpoint(state)
    if not state.verification or state.critic:
        raise CheckpointError("Preview requires a factually verified checkpoint awaiting detective acceptance.")

    # The preview ID fails the accepted replay loader's case ID check.
    case = state.candidate
    if live_characters and not any(profile.speakable_facts for profile in case.knowledge):
        # The reviewed checkpoint stays identical. Live dialogue can use the
        # same public role facts and gated projections as new creative cases.
        case = with_creative_grounding(case, state.draft)
    case = case.model_copy(update={
        "id": f"preview_{state.run_id}",
        "title": f"UNVALIDATED · {state.candidate.title}",
    })
    frontend = PROJECT_ROOT / "frontend"
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/static", StaticFiles(directory=frontend), name="static")
    characters = {}
    if live_characters:
        characters = {"suspect": run_suspect, "wording_verifier": verify_wording, "director": run_director}
    app.include_router(create_router(
        SessionStore(), offline_cases={"developer-preview": lambda: case},
        auto_confrontation=live_characters, **characters,
    ))
    witness_label = "Live characters" if live_characters else "Scripted witnesses"

    @app.exception_handler(GameError)
    async def game_error(request: Request, exc: GameError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/", response_class=HTMLResponse)
    def index():
        page = (frontend / "v2.html").read_text(encoding="utf-8")
        return page.replace("<h1>Pretext</h1>", "<h1>Pretext · Unvalidated developer playtest</h1>").replace(
            f'<option value="reference" selected>{CURRENT_SETTING.reference_title} · authored investigation</option>',
            f'<option value="offline/developer-preview">Unvalidated candidate · {witness_label}</option>',
        )

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8878)
    parser.add_argument("--live-characters", action="store_true",
                        help="Use the production Vertex character agents and save a private redacted stage log.")
    args = parser.parse_args()
    try:
        app = asyncio.run(preview_app(args.checkpoint_dir, live_characters=args.live_characters))
    except CheckpointError as error:
        parser.error(str(error))
    except (ValueError, OSError):
        parser.error("Unable to load the private checkpoint.")
    if args.live_characters:
        with NamedTemporaryFile(mode="w", encoding="utf-8", prefix="alibi-preview-", suffix=".log",
                                delete=False) as log:
            handler = logging.StreamHandler(log)
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            for name in ("alibi_agents.v2_suspect_runtime", "alibi.v2.routes"):
                logger = logging.getLogger(name)
                logger.setLevel(logging.INFO)
                logger.addHandler(handler)
                logger.propagate = False
            print(f"Redacted character log: {log.name}", flush=True)
            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    else:
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
