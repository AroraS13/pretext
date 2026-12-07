"""Wire the V2 playtest launcher and its independently enabled runtimes."""

from functools import partial
from html import escape
from random import SystemRandom

from alibi.v2.contracts import CaseDefinition
from alibi.v2.demo import starter_fallback
from alibi.v2.engine import SessionStore
from alibi.v2.routes import create_router
from alibi_agents.v2_director import run_director
from alibi_agents.v2_generation import V2Generator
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
    return create_router(
        store,
        generator=V2Generator() if live_generation else starter_fallback,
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
    if live_generation:
        options.append('<option value="generated">AI-generated mystery</option>')
    return "\n".join(options)
