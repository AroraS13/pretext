"""Temporary V2 playtest wiring for the shared application."""

from functools import partial
from html import escape
from random import SystemRandom

from alibi.v2.contracts import CaseDefinition, DirectorRunner, SuspectRunner, WordingVerifier
from alibi.v2.demo import scripted_director, scripted_suspect, starter_fallback
from alibi.v2.engine import SessionStore
from alibi.v2.routes import create_router
from alibi_agents.v2_generation import V2Generator
from alibi_agents.v2_generation_case import MysteryDraft, compile_mystery
from alibi_agents.v2_generation_templates import Scenario

SAMPLE_NAMES: dict[Scenario, str] = {
    "wren_clock": "The Wren Clock",
    "greyhaven_seal": "The Greyhaven Dispatch",
    "winter_prism": "The False Light of Winter",
}


def offline_sample(scenario: Scenario) -> CaseDefinition:
    return compile_mystery(
        MysteryDraft(scenario=scenario, sitting="early", opening_lead="artifact"), SystemRandom(),
    )


def playtest_router(
    store: SessionStore, *, live_generation: bool,
    suspect: SuspectRunner = scripted_suspect, director: DirectorRunner = scripted_director,
    wording_verifier: WordingVerifier | None = None,
):
    return create_router(
        store,
        generator=V2Generator() if live_generation else starter_fallback,
        suspect=suspect, director=director, wording_verifier=wording_verifier,
        offline_cases={scenario: partial(offline_sample, scenario) for scenario in SAMPLE_NAMES},
    )


def launcher_options(*, live_generation: bool) -> str:
    options = [
        f'<option value="offline/{scenario}">Offline sample · {escape(name)}</option>'
        for scenario, name in SAMPLE_NAMES.items()
    ]
    if live_generation:
        options.append('<option value="generated">AI-generated mystery</option>')
    return "\n".join(options)
