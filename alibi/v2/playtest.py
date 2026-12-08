"""Wire the V2 playtest launcher and its independently enabled runtimes."""

import os
from functools import partial
from html import escape
from pathlib import Path
from random import SystemRandom

from alibi.v2.activity_routes import replay_activity
from alibi.v2.contracts import CaseDefinition
from alibi.v2.demo import starter_fallback
from alibi.v2.engine import SessionStore
from alibi.v2.routes import create_router
from alibi_agents.v2_activity import observe_generation_models
from alibi_agents.v2_director import run_director
from alibi_agents.v2_generation import V2Generator, load_pregenerated
from alibi_agents.v2_generation_case import MysteryDraft, compile_mystery
from alibi_agents.v2_generation_templates import Scenario
from alibi_agents.v2_suspect import run_suspect
from alibi_agents.v2_suspect_verifier import verify_wording

SAMPLE_NAMES: dict[Scenario, str] = {
    "wren_clock": "The Wren Clock",
    "greyhaven_seal": "The Greyhaven Dispatch",
    "winter_prism": "The False Light of Winter",
}


def offline_sample(scenario: Scenario) -> CaseDefinition:
    return compile_mystery(
        MysteryDraft(scenario=scenario, sitting="early", opening_lead="artifact"), SystemRandom(),
    )


def playtest_router(store: SessionStore, *, live_generation: bool, live_characters: bool = False):
    characters = {}
    if live_characters:
        characters = {"suspect": run_suspect, "wording_verifier": verify_wording, "director": run_director}
    generator = starter_fallback
    replay_configured = bool(os.getenv("ALIBI_V2_PREGENERATED_PATH"))
    if live_generation or replay_configured:
        pipeline = V2Generator()
        pipeline.model_factory = observe_generation_models(pipeline.model_factory)

        async def generator():
            replay = bool(os.getenv("ALIBI_V2_PREGENERATED_PATH"))
            outcome = await pipeline()
            if replay and outcome.source == "generated":
                replay_activity(outcome.trace)
            return outcome

    return create_router(
        store,
        generator=generator,
        offline_cases={scenario: partial(offline_sample, scenario) for scenario in SAMPLE_NAMES},
        auto_confrontation=live_characters,
        recover_failed_interviews=live_characters,
        **characters,
    )


def launcher_options(*, live_generation: bool) -> str:
    options = [
        f'<option value="offline/{scenario}">Offline sample · {escape(name)}</option>'
        for scenario, name in SAMPLE_NAMES.items()
    ]
    replay_path = os.getenv("ALIBI_V2_PREGENERATED_PATH")
    replay_configured = bool(replay_path)
    replay_available = accepted_replay_available(replay_path)
    if replay_configured:
        if replay_available:
            options.append('<option value="replay">Factually verified case replay · no live generation</option>')
        else:
            options.append('<option value="replay" disabled>Factually verified case replay unavailable</option>')
    elif live_generation:
        options.append('<option value="generated">AI mystery generation · experimental (live)</option>')
    return "\n".join(options)


def accepted_replay_available(path: str | None) -> bool:
    if not path:
        return False
    try:
        load_pregenerated(Path(path))
    except (OSError, ValueError):
        return False
    return True
