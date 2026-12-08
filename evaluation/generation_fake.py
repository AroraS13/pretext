"""Offline scripts that replace only the SDK's model transport."""

import json
from collections import deque

from agents import Model
from agents.items import ModelResponse
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText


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
