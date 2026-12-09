"""Compatibility compiler for the three handcrafted offline samples."""

from random import Random

from pretext.v2.contracts import CaseDefinition, Model
from pretext.v2.validation import validate_case
from pretext_agents.v2_generation_greyhaven import greyhaven_seal
from pretext_agents.v2_generation_prism import winter_prism
from pretext_agents.v2_generation_templates import Lead, Ledger, Scenario, Sitting
from pretext_agents.v2_generation_wren import wren_clock


class OfflineSampleDraft(Model):
    scenario: Scenario
    sitting: Sitting
    opening_lead: Lead


# The shared playtest launcher still imports this name for offline samples.
MysteryDraft = OfflineSampleDraft

TEMPLATES = {
    "wren_clock": wren_clock,
    "greyhaven_seal": greyhaven_seal,
    "winter_prism": winter_prism,
}
SCENARIO_BRIEFS = {
    "wren_clock": "A clock vanishes during rehearsal. Stage machinery and restoration documents drive the inquiry.",
    "greyhaven_seal": "A seal fails to arrive at the receiving table. Dispatch custody and family records drive the inquiry.",
    "winter_prism": "A light remains after its prism vanishes. Optics and estate records drive the inquiry.",
}


def compile_mystery(draft: OfflineSampleDraft, rng: Random) -> CaseDefinition:
    log = Ledger(1240 if draft.sitting == "early" else 1290, rng)
    case = log.compile(TEMPLATES[draft.scenario](log), draft.opening_lead, rng)
    validate_case(case)
    return case
