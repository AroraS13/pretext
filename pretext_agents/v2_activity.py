"""Observe SDK dispatch through the V2 model injection points."""

from contextlib import contextmanager
from contextvars import ContextVar
import sys

from agents import Model
from agents.exceptions import ModelTimeoutError
from openai import APITimeoutError

from pretext.v2.activity_details import Details, Reason
from pretext.v2.agent_activity import Kind, Stage, Status, Usage, is_bound, step

_character_stage = ContextVar("v2_activity_character_stage", default=(None, None))
GENERATION_STAGES = {
    "generator": Stage.ARCHITECT,
    "writer": Stage.WRITER,
    "verifier": Stage.FACTUAL_VERIFIER,
    "critic": Stage.CRITIC,
}


class _ObservedModel(Model):
    def __init__(self, model, stage, details):
        self.inner = model
        self.stage = stage
        self.details = details
        # LiteLLM may initialize a remote catalog on import. In scripted mode
        # leave it unloaded. A configured LiteLLM model already loaded the module.
        litellm = sys.modules.get("agents.extensions.models.litellm_model")
        self.kind = Kind.LIVE if litellm and isinstance(model, litellm.LitellmModel) else Kind.MOCK
        self.model = model.model if self.kind is Kind.LIVE else None

    async def get_response(self, *args, **kwargs):
        with step(self.stage, self.kind, model=self.model, details=self.details) as call:
            try:
                response = await self.inner.get_response(*args, **kwargs)
            except (ModelTimeoutError, APITimeoutError, TimeoutError):
                call.finish(Status.TIMEOUT, details=Details(reason=Reason.TIMEOUT, timeout_at="provider"))
                raise
            except Exception:
                call.finish(Status.UNAVAILABLE, details=Details(reason=Reason.UNAVAILABLE))
                raise
            measured = response.usage
            usage = (Usage(measured.requests or None, measured.input_tokens or None, measured.output_tokens or None)
                     if measured is not None else None)
            call.finish(usage=usage)
            return response

    def stream_response(self, *args, **kwargs):
        return self.inner.stream_response(*args, **kwargs)

    def get_retry_advice(self, request):
        return self.inner.get_retry_advice(request)

    async def _cleanup_on_run_end(self, owner):
        await self.inner._cleanup_on_run_end(owner)

    async def close(self):
        await self.inner.close()


def observe_model(model, stage, details=None):
    if not is_bound() or stage is None or isinstance(model, _ObservedModel):
        return model
    return _ObservedModel(model, stage, details)


def observe_character_model(model):
    return observe_model(model, *_character_stage.get())


@contextmanager
def character_stage(stage, details=None):
    token = _character_stage.set((stage, details))
    try:
        yield
    finally:
        _character_stage.reset(token)


def observe_generation_models(factory):
    def observed(role):
        model, settings = factory(role)
        return observe_model(model, GENERATION_STAGES[role]), settings
    return observed
