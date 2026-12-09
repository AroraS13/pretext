"""Course SDK adapter; imported by agent implementations, not by the offline engine.
No network request occurs during import. Configure actual model availability with ADC.
"""
import asyncio
import os
from typing import Any

from agents import Model, ModelSettings, set_tracing_disabled
from agents.exceptions import ModelTimeoutError
from httpx import TimeoutException
from openai import APITimeoutError

from pretext.config import getenv

set_tracing_disabled(True)  # Course examples use Vertex, not OpenAI trace upload.
MODEL_TIMEOUT_ERRORS = (TimeoutError, asyncio.TimeoutError, ModelTimeoutError, APITimeoutError, TimeoutException)
FLASH_MODEL = "vertex_ai/gemini-3.5-flash"
FLASH_LITE_MODEL = "vertex_ai/gemini-3.5-flash-lite"
VERTEX_GEMINI_35_MODELS = frozenset({FLASH_MODEL, FLASH_LITE_MODEL})
THINKING_LEVELS = frozenset({"MINIMAL", "LOW", "MEDIUM", "HIGH"})
MODEL_PROFILES = {
    "generator": ("GENERATOR", FLASH_MODEL, "MINIMAL", None),
    "writer": ("WRITER", FLASH_MODEL, "LOW", None),
    "factual_verifier": ("FACTUAL_VERIFIER", FLASH_MODEL, "LOW", "PRETEXT_V2_VERIFIER_MODEL"),
    "critic": ("CRITIC", FLASH_MODEL, "LOW", "PRETEXT_CRITIC_MODEL"),
    "v2_suspect": ("SUSPECT", FLASH_LITE_MODEL, "MINIMAL", "PRETEXT_MODEL"),
    "v2_verifier": ("INTERVIEW_VERIFIER", FLASH_LITE_MODEL, "MINIMAL", "PRETEXT_V2_VERIFIER_MODEL"),
    "director": ("DIRECTOR", FLASH_LITE_MODEL, "MINIMAL", "PRETEXT_MODEL"),
}


def model_for(role: str, *, model: Model | None = None, override: str | None = None) -> tuple[Model, ModelSettings]:
    env, default_model, default_thinking, legacy_env = MODEL_PROFILES[role]
    legacy_name = getenv(legacy_env) if legacy_env else None
    if role == "v2_verifier":
        legacy_name = legacy_name or getenv("PRETEXT_MODEL")
    injected_name = getattr(model, "model", None)
    name = (override or (injected_name if isinstance(injected_name, str) else None)
            or getenv(f"PRETEXT_V2_{env}_MODEL") or legacy_name or default_model)
    thinking_level = getenv(f"PRETEXT_V2_{env}_THINKING_LEVEL", default_thinking).strip().upper()
    if thinking_level not in THINKING_LEVELS:
        raise ValueError(f"PRETEXT_V2_{env}_THINKING_LEVEL must be MINIMAL, LOW, MEDIUM or HIGH")
    if model is None:
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm
        from agents.extensions.models.litellm_model import LitellmModel

        # LiteLLM prints provider lookup hints even for handled catalog misses.
        litellm.suppress_debug_info = True
        model = LitellmModel(model=name, api_key="unused")

    extra_args: dict[str, Any] = {
        "timeout": 12 if role in {"director", "v2_suspect", "v2_verifier"} else 25,
        "num_retries": 0,
        "max_retries": 0,
        "no-log": True,
        "caching": False,
    }
    if name.startswith("vertex_ai/"):
        extra_args["vertex_location"] = getenv("PRETEXT_VERTEX_LOCATION") or os.getenv("VERTEXAI_LOCATION") or "global"
        project = os.getenv("VERTEXAI_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT")
        if project:
            extra_args["vertex_project"] = project

    if name in VERTEX_GEMINI_35_MODELS:
        # LiteLLM 1.83.0 lacks these models in its bundled capability catalog.
        # The SDK forwards extra_args with tracing off, and LiteLLM merges the
        # native thinking config into its generated Vertex request body.
        extra_args["extra_body"] = {"generationConfig": {"thinkingConfig": {"thinkingLevel": thinking_level}}}
    else:
        extra_args["reasoning_effort"] = thinking_level.lower()
    from pretext_agents.v2_activity import observe_character_model

    return observe_character_model(model), ModelSettings(extra_args=extra_args)
