"""Reviewer-only gold filings and scripted player investigations."""

import json
import re
from dataclasses import dataclass

from agents import ModelSettings

from alibi_agents.v2_critic import CriticVerdict, Finding
from alibi_agents.v2_generation_case import MysteryDraft
from evaluation.generation_fake import ScriptedModel


@dataclass(frozen=True)
class Walkthrough:
    theory: tuple[str, str, str]
    keys: tuple[tuple[str, str, str], ...]
    first: tuple[tuple[str, str, tuple[str, ...]], ...]
    followup: tuple[tuple[str, str, tuple[str, ...]], ...]
    proof: tuple[tuple[str, tuple[str, ...]], ...]

    def verdict(self) -> CriticVerdict:
        who, how, why = (Finding(citations=list(ids), deduction=text) for text, ids in self.proof)
        fields = ("suspect_id", "method_id", "motive_id")
        return CriticVerdict(issue="none", theory=dict(zip(fields, self.theory)), who=who, how=how, why=why)


GOLD = {
    "wren_clock": Walkthrough(
        ("curator", "scenery_lift", "hide_casting"),
        (("lift_playback", "cue_dials", "bell wing curtain"), ("lab_box", "sample_key", "tin silver brass")),
        (
            ("collector", "Where were you during the rehearsal?", ()),
            ("collector", "Why did you copy the pledge totals?", ("pledge_blotter",)),
        ),
        (
            ("collector", "Whose foot held the lamp pedal?", ("pedal_trace",)),
            ("butler", "Who did you see in the mirror?", ("mirror_diagram", "copy_account")),
            ("investor", "Who sent the instruction on the casting invoice?", ("restoration_order",)),
        ),
        (
            ("Wells reads the roll and sees Ashford writing. She sees Mercer at the pedal. "
             "Only Crane could turn the crank.",
             ("rehearsal_roll", "rigging_plan", "reflected_account", "mirror_diagram", "lamp_account", "pedal_trace")),
            ("The plate places the clock on the dais. The lift carried it without disturbing the floor.",
             ("press_plate", "lift_strip", "empty_dais")),
            ("The deed stands and the bid was for the centerpiece. Mercer saw Crane sign the false "
             "repair instruction. The missing clock postpones the audit.",
             ("transfer_deed", "offer_card", "restoration_order", "sender_account")),
        ),
    ),
    "greyhaven_seal": Walkthrough(
        ("collector", "divert_track", "bury_affidavit"),
        (("routing_spool", "stop_legend", "intake junction receiving"),
         ("charter_safe", "archive_key", "parish borough assize")),
        (
            ("butler", "Explain the lavender coat delivery.", ("coat_tag",)),
            ("investor", "What was in the red bag for the cashier?", ("red_receipt",)),
        ),
        (
            ("butler", "Who was fitted with the red cuff?", ("cuff_test",)),
            ("investor", "Whose cuff had the ivory peg?", ("cuff_test",)),
            ("butler", "Why did Ashford want the affidavit from the handle?", ("affidavit_copy",)),
        ),
        (
            ("Crane was on the phone. The red and ivory pegs were captive on Mercer and Wells. "
             "Only Ashford could use the blue peg.",
             ("call_cylinder", "route_plate", "cuff_test", "fitting_account", "ivory_account")),
            ("The original was in the copper basket that diverted east. The empty iron basket followed intact.",
             ("dispatch_card", "return_basket", "rail_record")),
            ("The payment was for plaster and the handover stands. Wells heard Ashford ask to destroy "
             "the signed affidavit before it could be read.",
             ("reissue_notice", "casting_offer", "affidavit_copy", "burn_account")),
        ),
    ),
    "winter_prism": Walkthrough(
        ("butler", "lantern_decoy", "prevent_evictions"),
        (("projection_box", "lens_key", "iris slide screen"), ("parcel_safe", "parcel_key", "orchard bridge mill")),
        (("collector", "Did you make the wax rubbing on the balcony?", ("wax_cuff",)),),
        (
            ("curator", "Who learned the rear release sequence?", ("bay_gauge", "rubbing_account")),
            ("collector", "Who held the upper spring shutter?", ("spring_strip",)),
            ("investor", "Whose appointment was with the parish clerk?", ("parish_letter",)),
        ),
        (
            ("Mercer was at the microphone. Ashford rubbed the front and watched Crane hold the shutter. "
             "Wells was the only other person taught the rear release.",
             ("mic_record", "bay_gauge", "cutaway", "aperture_photo", "release_account",
              "shutter_account", "spring_strip")),
            ("The authentic cradle was present at sealing. The trace records its drop and the slide entering.",
             ("pin_register", "frosted_pane", "lens_trace")),
            ("The print was paid for and the reserve needs visible damage. Mercer heard Wells pledge "
             "to bring the original mount, which the clerk needed to stay evictions.",
             ("sale_terms", "frame_order", "parish_letter", "appointment_account")),
        ),
    ),
}


def inquiries(rows):
    return [
        {"suspect_id": suspect, "question": question, "presented_ids": list(references)}
        for suspect, question, references in rows
    ]


def investigation_steps(walkthrough, survey, verdict):
    """Use the supplied public evidence to translate the lock legends."""
    clues = {item["id"]: item["text"] for item in survey["evidence"]}
    locks = []
    for lock, legend, order in walkthrough.keys:
        digits = dict(re.findall(r"([A-Za-z]+) = ([0-9])", clues[legend].lower()))
        locks.append({"puzzle_id": lock, "code": "".join(digits[key] for key in order.split())})
    return [
        ("investigate", {"locks": locks, "interviews": inquiries(walkthrough.first)}),
        ("investigate", {"locks": [], "interviews": inquiries(walkthrough.followup)}),
        verdict.model_dump_json(),
    ]


class GoldDetective(ScriptedModel):
    def __init__(self, scenario, verdict=None):
        super().__init__([])
        self.walkthrough = GOLD[scenario]
        self.verdict = verdict if verdict is not None else self.walkthrough.verdict()
        self.survey = None

    async def get_response(self, system_instructions, input, *args, **kwargs):
        if not self.requests:
            self.survey = json.loads(input[0]["content"])
            self.steps.extend(investigation_steps(self.walkthrough, self.survey, self.verdict))
        return await super().get_response(system_instructions, input, *args, **kwargs)


def draft(scenario, sitting="early", opening_lead="artifact"):
    return MysteryDraft(scenario=scenario, sitting=sitting, opening_lead=opening_lead)


class OfflineModels:
    def __init__(self, *, drafts, critics=()):
        self.queue = {
            "generator": iter(ScriptedModel([output]) for output in drafts),
            "critic": iter(critics),
        }
        self.calls = []

    def __call__(self, role):
        self.calls.append(role)
        return next(self.queue[role]), ModelSettings()
