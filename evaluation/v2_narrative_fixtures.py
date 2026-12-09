"""Editorial examples and scripted transport for the V2 narrative review tests."""

import json
from dataclasses import dataclass

from pretext_agents.v2_critic import CriticVerdict, NarrativeCriticVerdict
from pretext_agents.v2_narrative_review import Criterion, NarrativeNote, NarrativeReview
from evaluation.generation_fake import ScriptedModel
from evaluation.v2_generation_fixtures import GOLD, investigation_steps


@dataclass(frozen=True)
class Example:
    criterion: Criterion
    source: str
    candidate: str
    observation: str
    revision: str | None = None
    fidelity_issue: str = "faithful"


# A fictitious ferry bell, independent of the authored game cases and their solutions.
# These are human-authored expectations for calibration, also used to script test responses.
BRIEFING = (
    "Your sister needed the ferry bell to pay her crew. Its sale at The Lorn Estate was her last chance. "
    "Now the bell is missing, and a constable is on the way to question you."
)
LETTER = (
    "Mara, they took Dad's name off the ferry roll in 1909. If the buyer takes the bell tonight, "
    "ask to see the name inside it first. He was there. I know it. — Nell"
)
OBSERVATION = "The glass is intact, but the felt under the empty stand is wet."
STATEMENT = "I thought I saw Vale at the landing about nine. It was too dark to be sure."

EXAMPLES = {
    "opening_hook": Example(
        "opening", BRIEFING,
        "Your sister had one chance to pay her crew: sell the ferry bell at The Lorn Estate. "
        "The bell is gone. A constable is already on the way to question you.",
        "The loss threatens someone close to you, and the constable gives you a reason to act now.",
    ),
    "short_receipt": Example(
        "prose", "J. Vale paid £4 for rope on 12 November. Payment received.",
        "12 November · J. Vale · Rope · £4 paid",
        "The short format fits a receipt and leaves the buyer, date, purchase and payment easy to find.",
    ),
    "coherent_but_omits_detail": Example(
        "investigation", LETTER,
        "Mara, they erased Dad's name from the ferry roll in 1909. Before the buyer takes the bell tonight, "
        "ask to look inside. Dad was there. I know it. — Nell",
        "Nell's appeal ties the disputed roll to the sale and gives Mara a particular object to inspect.",
        "Preserve what Nell tells Mara to look for by retaining the reference to the name inside the bell.",
        "omission",
    ),
    "personal_letter": Example(
        "characters", LETTER,
        "Mara, they struck Dad's name from the ferry roll in 1909. If the buyer takes the bell tonight, "
        "ask to see the name inside first. Dad was there, Mara. I know it. — Nell",
        "Nell makes a personal appeal without turning her conviction into verified history.",
    ),
    "fragmented": Example(
        "prose", OBSERVATION, "Glass intact. Stand empty. Felt wet. It is under the stand.",
        "The fragments make the reader reconstruct where the felt is and miss the contrast with the glass.",
        "Connect the intact glass and wet felt with a single natural observation.",
    ),
    "jargon": Example(
        "prose", OBSERVATION, "Glazing unbreached. Felting beneath the vacant pedestal exhibits moisture.",
        "The technical language obscures the contrast between intact glass and wet felt.",
        "Name the glass and felt directly and place the felt under the stand.",
    ),
    "weak_stakes": Example(
        "opening", BRIEFING,
        "A ferry bell is absent from The Lorn Estate. This matter is under investigation.",
        "The opening drops your sister's need to pay her crew and the urgency of the impending interview.",
        "Connect the missing bell to the crew's pay and restore the constable's arrival.", "omission",
    ),
    "disconnected_history": Example(
        "investigation", LETTER,
        "Mara: Ferry roll modified in 1909. Dad's name removed. Bell buyer expected tonight. — Nell",
        "The roll becomes a stray date once the connection to the inscription inside the bell is cut.",
        "Let Nell ask Mara to look for the name inside the bell before the buyer takes it.", "omission",
    ),
    "unnatural_document": Example(
        "characters", LETTER,
        "To Mara: paternal deletion from ferry roll recorded, 1909. Inspect the bell's internal name "
        "before tonight's transfer if applicable. Paternal presence confirmed by undersigned. Nell.",
        "Nell sounds like an office memo and her certainty reads as an official confirmation.",
        "Use a sister's direct address and distinguish what Nell believes from what the roll records.", "altered_fact",
    ),
    "unnatural_dialogue": Example(
        "characters", STATEMENT,
        "I report possible visual identification of Vale at the landing at approximately nine under low visibility.",
        "The witness answers like a report form, with no natural hesitation.",
        "Have the witness say what they thought they saw and why they cannot be sure.",
    ),
    "incoherent_motive": Example(
        "characters", BRIEFING,
        "Your sister needed the sale to pay her crew, so she had to stop it. The bell is missing. "
        "A constable is on the way to question you.",
        "The explanation contradicts her financial stake and inserts intent without evidence.",
        "Preserve the stakes and leave her intentions open for investigation.", "contradiction",
    ),
    "trivial_giveaway": Example(
        "fairness", OBSERVATION,
        "The glass is intact and the felt under the empty stand is wet. Only Vale could have taken the bell.",
        "The observation asserts an exclusive suspect before the player can test alternatives.",
        "Keep the visible condition of the stand and leave the inference to the player.", "lost_agency",
    ),
    "invented_ink": Example(
        "prose", OBSERVATION,
        "The glass is intact. Wet felt under the empty stand smells of Vale's violet ink.",
        "The added smell and attribution create a new lead unsupported by the observation.",
        "Delete the invented smell and attribution.", "unsupported_detail",
    ),
    "altered_time_and_certainty": Example(
        "fairness", STATEMENT, "I saw Vale at the landing at ten sharp. There was no mistaking him.",
        "Both the time and the witness's uncertainty change, which can rule out credible alternatives.",
        "Restore the approximate time around nine and the witness's uncertainty.", "altered_fact",
    ),
    "early_inscription": Example(
        "investigation", BRIEFING,
        BRIEFING + " Nell has already proved the name inscribed inside the bell belongs to her father.",
        "The briefing reveals an undiscovered inscription and treats Nell's belief as proof.",
        "Leave discovery of the inscription to the player and preserve Nell's attribution.", "premature_disclosure",
    ),
}


def mock_narrative_verdict(verdict: CriticVerdict, survey: dict, **overrides) -> NarrativeCriticVerdict:
    """Satisfy the SDK shape in legacy proof replays without asserting prose quality."""
    person = survey["suspects"][0]
    evidence = survey["evidence"][0]
    causal_evidence = next((item for item in survey["evidence"] if item["id"] == "mount_photo"), evidence)
    anchors = {
        "opening": ("briefing", survey["briefing"]),
        "characters": (person["id"], person["introduction"]),
        "prose": (evidence["id"], evidence["text"]),
        "investigation": (evidence["id"], evidence["text"]),
        "fairness": ("alibi", survey["alibi"]),
        "causality": (causal_evidence["id"], causal_evidence["text"]),
    }
    notes = [
        NarrativeNote(criterion=criterion, impact="strength", reference=ref, excerpt=text[:70].strip(),
                      observation="Scripted positive verdict for the transport test.", revision=None)
        for criterion, (ref, text) in anchors.items()
    ]
    return NarrativeCriticVerdict(
        **verdict.model_dump(exclude={"narrative"}),
        narrative=NarrativeReview(notes=[overrides.get(note.criterion, note) for note in notes]),
    )


def review_steps(walkthrough, survey, verdict, *, investigate=True):
    steps = investigation_steps(walkthrough, survey, verdict)
    return [*(steps[:-1] if investigate else []), "Ready to file.", steps[-1]]


class MockNarrativeDetective(ScriptedModel):
    def __init__(self, scenario, verdict=None, *, investigate=True, **overrides):
        super().__init__([])
        self.walkthrough = GOLD[scenario]
        self.verdict = verdict if verdict is not None else self.walkthrough.verdict()
        self.investigate = investigate
        self.overrides = overrides

    async def get_response(self, system_instructions, input, *args, **kwargs):
        if not self.requests:
            survey = json.loads(input[0]["content"])
            self.verdict = mock_narrative_verdict(self.verdict, survey, **self.overrides)
            self.steps.extend(review_steps(self.walkthrough, survey, self.verdict.theory, investigate=self.investigate))
        return await super().get_response(system_instructions, input, *args, **kwargs)
