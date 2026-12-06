"""Offline scripts that replace only the SDK's model transport."""

import json
from collections import deque
from pathlib import Path

from agents import Model, ModelSettings
from agents.items import ModelResponse
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

FIXTURES = json.loads(Path(__file__).with_name("generation_fixtures.json").read_text())
REQUIRED = ["crime_scene", "access_log", "witness_report"]


class ScriptedModel(Model):
    def __init__(self, steps):
        self.steps = deque(steps)
        self.requests = []

    async def get_response(self, system_instructions, input, model_settings, tools,
                           output_schema, handoffs, tracing, **kwargs):
        self.requests.append((system_instructions, input, [t.name for t in tools], output_schema))
        step = self.steps.popleft()
        if isinstance(step, Exception):
            raise step
        index = len(self.requests)
        if isinstance(step, tuple):
            name, arguments = step
            item = ResponseFunctionToolCall(
                type="function_call", name=name, arguments=json.dumps(arguments),
                call_id=f"call_{index}",
            )
        else:
            item = ResponseOutputMessage(
                type="message", id=f"message_{index}", role="assistant", status="completed",
                content=[ResponseOutputText(type="output_text", text=step, annotations=[])],
            )
        return ModelResponse(
            output=[item], usage=Usage(requests=1, input_tokens=10, output_tokens=5, total_tokens=15),
            response_id=None,
        )

    def stream_response(self, *args, **kwargs):
        raise AssertionError("The generation pipeline runs without streaming")


class ScriptedRuns:
    def __init__(self, *, generator=(), critic=()):
        self.models = {
            "generator": [ScriptedModel(steps) for steps in generator],
            "critic": [ScriptedModel(steps) for steps in critic],
        }
        self.started = []

    def __call__(self, role):
        number = self.started.count(role)
        self.started.append(role)
        return self.models[role][number], ModelSettings()


def draft_script(draft):
    output = draft if isinstance(draft, str) else json.dumps(draft)
    return [("read_world_template", {}), output]


def verdict(culprit, citations=REQUIRED, **updates):
    return json.dumps({
        "culprit_id": culprit,
        "supporting_evidence_ids": citations,
        "solvable": True,
        "ambiguity": "",
        "suggested_revision": "",
        **updates,
    })


def investigation(code, decision):
    return [
        ("public_view", {}),
        ("inspect", {"object_id": "display_case"}),
        ("move", {"room_id": "library"}),
        ("inspect", {"object_id": "catalog_card"}),
        ("move", {"room_id": "security"}),
        ("inspect", {"object_id": "access_register"}),
        ("move", {"room_id": "study"}),
        ("unlock", {"code": code}),
        ("inspect", {"object_id": "safe"}),
        decision,
    ]
