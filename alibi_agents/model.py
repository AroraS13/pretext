"""Course SDK adapter; imported by agent implementations, not by the offline engine.
No network request occurs during import. Configure actual model availability with ADC.
"""
import asyncio
import os
from typing import Any

from agents import Model, ModelSettings, set_tracing_disabled
from agents.exceptions import ModelTimeoutError
from openai import APITimeoutError

set_tracing_disabled(True)  # Course examples use Vertex, not OpenAI trace upload.
MODEL_TIMEOUT_ERRORS = (TimeoutError, asyncio.TimeoutError, ModelTimeoutError, APITimeoutError)
FLASH_MODEL = "vertex_ai/gemini-3.5-flash"
FLASH_LITE_MODEL = "vertex_ai/gemini-3.5-flash-lite"
VERTEX_GEMINI_35_MODELS = frozenset({FLASH_MODEL, FLASH_LITE_MODEL})


def model_for(role: str, *, model: Model | None = None) -> tuple[Model, ModelSettings]:
    if role == "critic":
        name = os.getenv("ALIBI_CRITIC_MODEL", FLASH_MODEL)
    else:
        name = os.getenv("ALIBI_MODEL", FLASH_LITE_MODEL)
    if role in {"v2_suspect", "v2_verifier"}:
        env = "ALIBI_V2_SUSPECT_MODEL" if role == "v2_suspect" else "ALIBI_V2_VERIFIER_MODEL"
        injected_name = getattr(model, "model", None)
        name = injected_name if isinstance(injected_name, str) and injected_name else os.getenv(env) or name
    if model is None:
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm
        from agents.extensions.models.litellm_model import LitellmModel

        # LiteLLM prints provider lookup hints even for handled catalog misses.
        litellm.suppress_debug_info = True
        model = LitellmModel(model=name, api_key="unused")

    extra_args: dict[str, Any] = {
        "vertex_location": os.getenv("ALIBI_VERTEX_LOCATION") or os.getenv("VERTEXAI_LOCATION") or "global",
        "timeout": 12 if role in {"suspect", "v2_suspect", "v2_verifier"} else 25,
        "num_retries": 0,
        "max_retries": 0,
        "no-log": True,
        "caching": False,
    }
    if name.startswith("vertex_ai/"):
        project = os.getenv("VERTEXAI_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT")
        if project:
            extra_args["vertex_project"] = project

    thinking_level = "LOW" if role == "critic" else "MINIMAL"
    if name in VERTEX_GEMINI_35_MODELS:
        # LiteLLM 1.83.0 lacks these models in its bundled capability catalog.
        # The SDK forwards extra_args with tracing off, and LiteLLM merges the
        # native thinking config into its generated Vertex request body.
        extra_args["extra_body"] = {"generationConfig": {"thinkingConfig": {"thinkingLevel": thinking_level}}}
    else:
        extra_args["reasoning_effort"] = thinking_level.lower()
    from alibi_agents.v2_activity import observe_character_model

    return observe_character_model(model), ModelSettings(extra_args=extra_args)
