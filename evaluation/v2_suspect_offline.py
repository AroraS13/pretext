"""Replay the labeled dialogue checks through the SDK without provider calls.

Run `python -m evaluation.v2_suspect_offline` to inspect the offline coverage
and manual playtest rubric. Replies and verdicts are scripted fixtures.
"""
import asyncio
import json
from collections import deque
from functools import partial

from agents import Model, ModelResponse
from agents.usage import Usage
from openai.types.responses import ResponseOutputMessage, ResponseOutputText

from pretext_agents.v2_suspect_verifier import verify_wording
from evaluation.v2_suspect_gold import GOLD_REVIEWS, score_verifier


class OfflineModel(Model):
    def __init__(self, *responses):
        self.responses = deque(responses)
        self.calls = []

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema,
                           handoffs, tracing, **kwargs):
        assert not tools and not handoffs and tracing.is_disabled()
        assert 0 < model_settings.extra_args["timeout"] <= 59
        assert model_settings.extra_args["num_retries"] == model_settings.extra_args["max_retries"] == 0
        assert model_settings.retry.max_retries == 0
        self.calls.append((json.loads(input[-1]["content"]), output_schema.name(), model_settings.max_tokens))
        assert self.responses, "Unexpected additional SDK request"
        answer = self.responses.popleft()
        if isinstance(answer, Exception):
            raise answer
        if callable(answer):
            answer = await answer()
        return ModelResponse(
            output=[ResponseOutputMessage(
                id=f"message_{len(self.calls)}", status="completed", role="assistant", type="message",
                content=[ResponseOutputText(type="output_text", annotations=[], text=json.dumps(answer))],
            )],
            usage=Usage(requests=1, input_tokens=30, output_tokens=10, total_tokens=40),
            response_id=None,
        )

    async def stream_response(self, *args, **kwargs):
        raise AssertionError("The adapter must use the bounded non-streaming path.")


HUMAN_RUBRIC = {
    "directness": "Does the reply answer the question or decline it clearly, without volunteering a clue?",
    "voice": "Do role, interests and pressure affect word choice and attitude across suspects?",
    "memory": "Does the reply pick up the relevant earlier exchange without borrowing another person's memory?",
    "confrontation": "Does the response react to the presented record and preserve the canonical claim's qualifiers?",
    "continuity": "Does a retraction remain historical, with later replies consistent with the updated account?",
}


async def offline_report() -> dict:
    model = OfflineModel(*(
        {
            "expressed_claim_ids": case.expressed,
            "rejection": case.acceptable_rejections[0] if case.acceptable_rejections else None,
        }
        for case in GOLD_REVIEWS
    ))
    scores = await score_verifier(partial(verify_wording, model=model))
    return {
        "mode": "scripted_sdk_replay",
        "model_quality_measured": False,
        "scripted_checks_passed": sum(status == "passed" for status in scores.values()),
        "total_checks": len(scores),
        "sdk_requests_simulated": len(model.calls),
        "fixture_results": scores,
        "human_rubric": {
            "scale": {"0": "missing or incorrect", "1": "partial", "2": "clear and consistent"},
            "dimensions": HUMAN_RUBRIC,
            "fixtures": {case.name: case.quality_target for case in GOLD_REVIEWS if case.quality_target},
        },
    }


def main() -> int:
    report = asyncio.run(offline_report())
    print(json.dumps(report, indent=2))
    return int(report["scripted_checks_passed"] != report["total_checks"])


if __name__ == "__main__":
    raise SystemExit(main())
