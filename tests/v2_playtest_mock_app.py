"""Serve the real V2 app with scripted SDK responses for the browser replay."""

import json

from pretext.v2.contracts import SuspectContext
from pretext.v2.demo import scripted_suspect
from pretext.v2.dialogue import dialogue_phrases
from pretext.v2.reference import reference_case
from pretext.v2.reference_presentation import INTERVIEW_REPLIES
from pretext_agents import v2_suspect_runtime
from pretext_agents.model import model_for
from app import V2_LIVE_CHARACTERS, V2_LIVE_GENERATION, app
from evaluation.v2_suspect_offline import OfflineModel

assert V2_LIVE_CHARACTERS and not V2_LIVE_GENERATION

UNSUPPORTED_QUESTION = "Did you steal the ruby?"
UNSUPPORTED_REPLY = "Yes, I stole the ruby."
TIMEOUT_QUESTION = "Could you tell me what you did for the Lorn Estate?"
IDENTITY_REPLY = "I drove guests to the landing when the Lorn Estate took in exiles."


PHRASES = {profile.suspect_id: dialogue_phrases(profile.phrases) for profile in reference_case().knowledge}


class BrowserModel(OfflineModel):
    async def get_response(self, system_instructions, input, model_settings, tools, output_schema,
                           handoffs, tracing, **kwargs):
        payload = json.loads(input[-1]["content"])
        if output_schema.name() == "SuspectDecision":
            context = SuspectContext.model_validate(payload)
            # The model never sees the authored phrases, but the scripted reference run uses them.
            context = context.model_copy(update={"phrases": PHRASES[context.character.id]})
            decision = await scripted_suspect(context)
            lines = {line.id: line.text for line in (*context.allowed_claims, *context.phrases, *context.conversation_facts)}
            lines.update(INTERVIEW_REPLIES[context.character.id])
            wording = " ".join(lines[segment.id] for segment in decision.segments)
            if context.question == UNSUPPORTED_QUESTION:
                wording = UNSUPPORTED_REPLY
            elif context.question == TIMEOUT_QUESTION:
                wording = IDENTITY_REPLY
            decision = decision.model_copy(update={"segments": tuple(s for s in decision.segments if s.kind != "phrase")})
            answer = decision.model_dump(mode="json") | {"wording": wording}
            if context.question == UNSUPPORTED_QUESTION:
                answer["segments"] = [{"kind": "claim", "id": "invented"}]
            elif context.question == TIMEOUT_QUESTION and not any(turn.question == TIMEOUT_QUESTION for turn in context.history):
                answer = TimeoutError()
        elif output_schema.name() == "WordingVerdict":
            assert payload["selected_claims"]
            answer = {"expressed_claim_ids": [line["id"] for line in payload["selected_claims"]], "rejection": None}
        else:
            assert output_schema.name() == "DirectorDecision"
            answer = {"option_id": payload["options"][0]["id"]}
        self.responses.append(answer)
        return await super().get_response(
            system_instructions, input, model_settings, tools, output_schema, handoffs, tracing, **kwargs,
        )


browser_model = BrowserModel()
v2_suspect_runtime.model_for = lambda role, **kwargs: model_for(role, model=browser_model)
