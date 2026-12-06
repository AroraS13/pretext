"""Serve the real V2 app with scripted SDK responses for the browser replay."""

import json

from alibi.v2.contracts import SuspectContext
from alibi.v2.demo import scripted_suspect
from alibi_agents import v2_suspect_runtime
from alibi_agents.model import model_for
from app import V2_LIVE_CHARACTERS, V2_LIVE_GENERATION, app
from evaluation.v2_suspect_offline import OfflineModel

assert V2_LIVE_CHARACTERS and not V2_LIVE_GENERATION

UNSUPPORTED_QUESTION = "Did you steal the ruby?"
UNSUPPORTED_REPLY = "Yes, I stole the ruby."
TIMEOUT_QUESTION = "Could you tell me what you did for Blackwood?"
IDENTITY_REPLY = "I drove guests to the landing when Blackwood took in exiles."


class BrowserModel(OfflineModel):
    def __init__(self):
        super().__init__()
        self.timeout_on_next_identity_review = True

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema,
                           handoffs, tracing, **kwargs):
        payload = json.loads(input[-1]["content"])
        if output_schema.name() == "SuspectDecision":
            context = SuspectContext.model_validate(payload)
            decision = await scripted_suspect(context)
            lines = {line.id: line.text for line in (*context.allowed_claims, *context.phrases)}
            wording = " ".join(lines[segment.id] for segment in decision.segments)
            if context.question == UNSUPPORTED_QUESTION:
                wording = UNSUPPORTED_REPLY
            elif context.question == TIMEOUT_QUESTION:
                wording = IDENTITY_REPLY
            answer = decision.model_dump(mode="json") | {"wording": wording}
        elif output_schema.name() == "WordingVerdict":
            identity_review = payload["question"] == TIMEOUT_QUESTION
            timeout = identity_review and self.timeout_on_next_identity_review
            if identity_review:
                self.timeout_on_next_identity_review = not timeout
            if timeout:
                answer = TimeoutError()
            else:
                answer = {
                    "expressed_claim_ids": [line["id"] for line in payload["selected_claims"]],
                    "rejection": "false_admission" if payload["wording"] == UNSUPPORTED_REPLY else None,
                }
        else:
            assert output_schema.name() == "DirectorDecision"
            answer = {"option_id": payload["options"][0]["id"]}
        self.responses.append(answer)
        return await super().get_response(
            system_instructions, input, model_settings, tools, output_schema, handoffs, tracing, **kwargs,
        )


browser_model = BrowserModel()
v2_suspect_runtime.model_for = lambda role, **kwargs: model_for(role, model=browser_model)
