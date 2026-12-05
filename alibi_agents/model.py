"""Course SDK adapter; imported by agent implementations, not by the offline engine.
No network request occurs during import. Configure actual model availability with ADC.
"""
import os
from agents import ModelSettings, set_tracing_disabled
from agents.extensions.models.litellm_model import LitellmModel

set_tracing_disabled(True)  # Course examples use Vertex, not OpenAI trace upload.

def model_for(role: str):
    name = os.getenv("ALIBI_CRITIC_MODEL", "vertex_ai/gemini-3.5-flash") if role == "critic" else os.getenv("ALIBI_MODEL", "vertex_ai/gemini-3.5-flash-lite")
    model = LitellmModel(model=name, api_key="unused")
    settings = ModelSettings(extra_args={"vertex_location": os.getenv("ALIBI_VERTEX_LOCATION", "global"), "timeout": 25, "num_retries": 0})
    return model, settings
