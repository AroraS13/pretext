"""Private creative scenarios and deterministic model doubles for offline replay."""

import json

from agents import ModelSettings

from pretext.v2.contracts import Theory
from pretext_agents.v2_generation_creative import HOW, WHO, WHY
from pretext_agents.v2_generation_draft import MysteryDraft, cast
from evaluation.generation_fake import ScriptedModel
from evaluation.v2_generation_fixtures import Walkthrough
from evaluation.v2_narrative_fixtures import mock_narrative_verdict, review_steps

GUESTS = [
    {"id": "curator", "role_at_gathering": "keeps the records for the committee", "relationship_to": "investor",
     "relationship": "used to keep accounts for", "relationship_opinion": "I still trust his judgment, though lately I think he expects too much.",
     "other_relationships": [
         {"target_id": "collector", "relationship": "have borrowed pieces from", "opinion": "I admire her patience with family inventories."},
         {"target_id": "butler", "relationship": "rely on", "opinion": "I trust his memory, but do not assume he agrees with me."},
     ], "voice": "Speak with careful precision and a trace of dry humor.",
     "public_background": [
         "I began in a municipal archive before joining the manor committee.",
         "I like a catalogue entry to have a named source.",
         "I have spent years learning how to care for objects without hiding their history.",
     ], "private_concern": "keep the meeting from turning into a public quarrel"},
    {"id": "collector", "role_at_gathering": "represents the proposed donors", "relationship_to": "curator",
    "relationship": "share responsibility for the inventory with", "relationship_opinion": "I remember how eager he was to earn his post, and I think that pressure still shows.",
     "other_relationships": [
         {"target_id": "butler", "relationship": "has trusted with family errands", "opinion": "I trust him to keep a confidence."},
         {"target_id": "investor", "relationship": "knows through our parents", "opinion": "I think he is too eager to settle old business."},
     ], "voice": "Speak quietly and directly, with dry reserve.",
     "public_background": [
         "I grew up around private collections and careful inventories.",
         "I have helped settle family property questions before.",
         "I collect objects for their local history, not just their price.",
     ], "private_concern": "avoid speaking for the donors on your own"},
    {"id": "butler", "role_at_gathering": "arranged for the records to be brought out", "relationship_to": "collector",
     "relationship": "have promised a favor to", "relationship_opinion": "I have long respected how she keeps faith with her family.",
     "other_relationships": [
         {"target_id": "curator", "relationship": "have watched", "opinion": "I think it is hard for him to refuse his employer."},
         {"target_id": "investor", "relationship": "have worked with", "opinion": "I keep my dealings with him proper and brief."},
     ], "voice": "Speak plainly, patiently, and with practical precision.",
     "public_background": [
         "I have worked at The Lorn Estate long enough to remember how the rooms are used.",
         "I keep practical notes so anyone can find what the household needs.",
         "I have looked after the guest book through several changes of staff.",
     ], "private_concern": "leave your own affairs out of the meeting"},
    {"id": "investor", "role_at_gathering": "speaks for the committee that must sign the agreement", "relationship_to": "butler",
     "relationship": "asks for advice from", "relationship_opinion": "I trust his account of the house, though I seldom ask what he keeps to himself.",
     "other_relationships": [
         {"target_id": "curator", "relationship": "have recommended", "opinion": "I still expect him to give me an honest opinion."},
         {"target_id": "collector", "relationship": "knows through our parents", "opinion": "I think she is careful with her family business."},
     ], "voice": "Speak with courteous briskness; distinguish firsthand knowledge from family hearsay.",
     "public_background": [
         "I was raised around the agreements my family signed.",
         "I prefer written terms to recollections.",
         "I have spent years arranging purchases and keeping their records.",
     ], "private_concern": "keep everyone focused on the agreement"},
]

DRAFTS = (
    MysteryDraft(
        title="The Names on the Shuttle", object_name="weavers’ shuttle",
        identifying_detail="inventory mark W-17",
        public_significance="Generations of apprentices carried the shuttle on their first day at the mill",
        gathering="decide who will run the new weaving school", player_role="a representative of the apprentices",
        player_stakes="you need the school to honor the wages it promised your sister",
        history="the mill workers paid for the school from their own wages and reserved seats for their children",
        historical_person={"name": "Mabel Frost", "role": "the first elected steward of the mill workers"},
        disputed_entry="the ownership entry indexed by W-17",
        marked_owner="Mabel Frost", recorded_owner="the mill workers’ school",
        archive_record="Founders’ Trust ledger", decision="choose the trustees of the weaving school",
        decision_consequence="the school agreement is void and the school loses its land grant",
        culprit_benefit="the chief trustee appointment", culprit="curator",
        exposure="cost me the chief trustee appointment", rival_parcel="tin of embroidery needles",
        rival_errand="I was sending the needles to my daughter without telling her employer",
        commercial_lead="pledge", commercial_item="silver knitting gauge", guests=GUESTS,
    ),
    MysteryDraft(
        title="A Bell for the Wellspring", object_name="fountain bell",
        identifying_detail="inventory mark FW-4",
        public_significance="The bell called the village to the public well whenever the river flooded",
        gathering="decide whether to hand over the public well to a bottling company",
        player_role="a delegate for the village", player_stakes="you must keep water free for the families you represent",
        history="the builder gave the village water rights on condition that nobody charged for drawing it",
        historical_person=None, disputed_entry="the title entry indexed by FW-4",
        marked_owner="the bottling company", recorded_owner="the village water trust",
        archive_record="Wellspring transfer deed", decision="sign the contract for the well",
        decision_consequence="the bottling contract is withdrawn and the trust keeps the well",
        culprit_benefit="a seat on the bottling company board", culprit="collector",
        exposure="cost me a seat on the bottling company board",
        rival_parcel="bundle of old survey maps",
        rival_errand="I was returning the maps before anyone learned I borrowed them without permission",
        commercial_lead="sale", commercial_item="ceramic water pitcher", guests=[
            {**GUESTS[0], "role_at_gathering": "acts as the village clerk"},
            {**GUESTS[1], "role_at_gathering": "brought the bell back from storage"},
            {**GUESTS[2], "role_at_gathering": "opened the house for the village meeting"},
            {**GUESTS[3], "role_at_gathering": "received the company’s proposal for the well"},
        ],
    ),
)


def walkthrough(draft):
    culprit, rival, observer, partner = cast(draft)
    return Walkthrough(
        (culprit, "rear_shelf", "prevent_comparison"),
        (("playback_drawer", "office_legend", "bell shelf glass"), ("study_safe", "inventory_card", "ink press file")),
        (
            (rival, "What did you bring to the delivery hatch?", ("parcel_receipt",)),
            (partner, "How did you know the original was in this photograph?", ("mount_photo",)),
        ),
        (
            (observer, "Who did you see by the delivery hatch at the second bell?", ("desk_record", "parcel_account")),
            (partner, "Did anyone object to making the comparison in the archive letter?", ("archive_letter",)),
        ),
        (
            ("The register and switchboard slip place two people away. The receipt and both parcel accounts put "
             "the remaining rival at the hatch, too far from the rear passage.", WHO),
            ("The witness authenticated the item at the first bell. The trace and empty sealed case show that "
             "the shelf moved at the second bell without lifting the glass.", HOW),
            ("The decision depended on the archive comparison and the culprit asked to prevent it. "
             "The cash was for another piece, and insurance had not commenced.", WHY),
        ),
    )


class MockWriter(ScriptedModel):
    def __init__(self, change=None):
        super().__init__([])
        self.change = change

    async def get_response(self, system_instructions, input, *args, **kwargs):
        prompt = json.loads(input[0]["content"])
        edits = mock_writer_edits(prompt["packets"])
        if self.change:
            self.change(edits)
        self.steps.append(json.dumps({"edits": edits}))
        return await super().get_response(system_instructions, input, *args, **kwargs)


def mock_writer_edits(packets):
    data = {packet["key"]: packet["source"] for packet in packets}
    return [
        {"key": "briefing", "text": data["briefing"].replace(" The guests had gathered", "\n\nEveryone had come")},
        {"key": "evidence:empty_display", "text": data["evidence:empty_display"].replace("still has", "still bears")},
        {"key": "statement:parcel_account", "text": data["statement:parcel_account"].replace("couldn't", "could not")},
    ]


class MockVerifier(ScriptedModel):
    def __init__(self, issue=None, draft_issue=None, *, issues=None, assembly_issue=None):
        super().__init__([])
        self.issue = issue
        self.draft_issue = draft_issue
        self.issues = issues or {}
        self.assembly_issue = assembly_issue

    async def get_response(self, system_instructions, input, *args, **kwargs):
        data = json.loads(input[0]["content"])
        verdict = mock_fidelity(data["passages"], draft_issue=self.draft_issue)
        unchanged = {pair["key"] for pair in data["passages"] if pair["source"] == pair["candidate"]}
        for finding in verdict["findings"]:
            issue = self.issues.get(finding["key"], None if finding["key"] in unchanged else self.issue)
            finding.update(issue=issue or "faithful", reason="This passage failed the factual audit." if issue else None)
        verdict["assembly_issue"] = self.assembly_issue
        self.steps.append(json.dumps(verdict))
        return await super().get_response(system_instructions, input, *args, **kwargs)



def mock_fidelity(passages, issue=None, draft_issue=None):
    return {
        "draft_issue": draft_issue,
        "findings": [{"key": pair["key"], "issue": issue or "faithful",
                      "reason": "This passage added a material assertion." if issue else None}
                     for pair in passages],
    }


class MockDetective(ScriptedModel):
    def __init__(self, draft, *, investigate=True, theory: Theory | None = None, opening=None):
        super().__init__([])
        self.walkthrough = walkthrough(draft)
        self.investigate = investigate
        self.theory = theory
        self.opening = opening

    async def get_response(self, system_instructions, input, *args, **kwargs):
        if not self.requests:
            survey = json.loads(input[0]["content"])
            filing = self.walkthrough.verdict()
            if self.theory:
                filing = filing.model_copy(update={"theory": self.theory})
            verdict = mock_narrative_verdict(filing, survey, opening=self.opening) if self.opening else filing.theory
            self.steps.extend(review_steps(self.walkthrough, survey, verdict, investigate=self.investigate))
        return await super().get_response(system_instructions, input, *args, **kwargs)


class CreativeModels:
    def __init__(self, *, drafts=(), critics=(), writers=None, verifiers=None):
        self.queue = {
            "generator": iter(ScriptedModel([draft.model_dump_json() if isinstance(draft, MysteryDraft) else draft])
                              for draft in drafts),
            "writer": iter(writers if writers is not None else (MockWriter(), MockWriter())),
            "verifier": iter(verifiers if verifiers is not None else (MockVerifier(), MockVerifier())),
            "critic": iter(critics),
        }
        self.calls = []

    def __call__(self, role):
        self.calls.append(role)
        return next(self.queue[role]), ModelSettings()
