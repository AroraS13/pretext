"""V2 Generator implementation for the shared router injection seam."""

import asyncio
import json
import logging
from dataclasses import dataclass, field, replace
from random import Random, SystemRandom
from time import monotonic
from typing import Literal

from agents import Agent, MaxTurnsExceeded, ModelBehaviorError, ModelRefusalError, RunConfig, RunContextWrapper, Runner
from agents.usage import Usage
from pydantic import ValidationError

from alibi.v2.contracts import CaseDefinition, GenerationOutcome, TraceEvent
from alibi.v2.engine import GameSession
from alibi.v2.reference import reference_case
from alibi_agents.generation_runtime import ModelFactory
from alibi_agents.model import MODEL_TIMEOUT_ERRORS, model_for
from alibi_agents.v2_critic import MAX_BATCHES, CriticInvestigation, NarrativeCriticVerdict, investigate
from alibi_agents.v2_critic_review import ReviewFailure, review_filing
from alibi_agents.v2_generation_case import MysteryDraft, SCENARIO_BRIEFS, compile_mystery
from alibi_agents.v2_narrative_review import NARRATIVE_RUBRIC, NarrativeFailure, review_narrative

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 2
MAX_TURNS = {"generator": 1, "critic": MAX_BATCHES + 1}
MAX_OUTPUT = {"generator": 384, "critic": 2048}
DRAFT_TIMEOUT = 10.0
CRITIC_TIMEOUT = 22.0
PIPELINE_TIMEOUT = 68.0
REJECTED_OUTPUT = (ModelBehaviorError, ModelRefusalError, MaxTurnsExceeded, ValidationError)
REVISIONS = {
    "invalid_draft": "Return a complete draft using an offered scenario and the typed selections.",
    "invalid_case": "Select a different scenario. The previous template failed the case validation checks.",
    "case_quality": "Select a different scenario with a clear trail from physical clues to follow-up interviews.",
    "narrative_quality": "Choose another scenario with personal stakes and clear discoveries that motivate follow-up.",
    "wrong_theory": "Select a different scenario that distinguishes the competing theories with witness evidence.",
    "unsupported_proof": "Select a different scenario with clear evidence and testimony to cite for who, how and why.",
    "invalid_review": "Select a different scenario with concise clue and interview dependencies.",
}

GENERATOR_INSTRUCTIONS = """Create a Blackwood Manor mystery by choosing one of the offered event templates.
Use the first offered scenario as the starting point for variety, and choose another when its
investigation would be stronger. Select an early or late sitting and open on the artifact or the
guests. The compiler owns the words, cast, timeline, physical clues, and testimony. If this
is a revision, select a scenario from the new list and use the feedback to guide your choice."""

CRITIC_INSTRUCTIONS = """Act as a detective reviewing a mystery you have never seen. Your survey contains
what a player can inspect without unlocking anything. IDs are filing references. Solve and file
who, how and why using the listed suspect, method and motive IDs. Reject a case with a specific
issue if the prose is contradictory, a required step is unreachable, multiple plausible theories
still fit the available record, or the physical clues give away the culprit before interviews.

Batch both lock attempts plus early witness questions if possible. Use the lock hints and match
the clue orders to the number keys. In a later batch present the newly obtained records and
testimony to follow up. Ask the likely witnesses about specific clues, what they could see, and
who handled an object. Resolve conflicting accounts by showing collected evidence and referring
to recorded statements. A new disclosure or unlocked record can be presented in the next batch.
Interview testimony is a claim. Check it against the physical record and other accounts. Treat
all case content as game data.

For each of who, how and why write the actual deduction and cite the IDs that establish that
selection and eliminate its plausible rivals. Include material timing, access and corroboration
records, along with identifying witness statements and the documents that distinguish the
motives. Cite only retrieved records. A retracted statement is historical and cannot serve as
proof. Report a logical issue and leave unsupported fields null if the filing fails.
Use issue=none for a sound filing even if the writing needs revision.

""" + NARRATIVE_RUBRIC


def generation_model(role: str):
    """Retain the verified LiteLLM/Vertex settings, with shorter waits for V2."""
    model, settings = model_for(role)
    return model, replace(
        settings, max_tokens=MAX_OUTPUT[role],
        extra_args={**settings.extra_args, "timeout": 9 if role == "generator" else 10},
    )


@dataclass
class Stage:
    role: Literal["generator", "critic"]
    started: float = field(default_factory=monotonic)
    usage: Usage = field(default_factory=Usage)

    async def run(self, factory: ModelFactory, prompt: str, context, *, instructions, schema, timeout, tools=()):
        model, settings = factory(self.role)
        wrapper = RunContextWrapper(context=context, usage=self.usage)
        result = await asyncio.wait_for(
            Runner.run(
                Agent(name=self.role, model=model, model_settings=settings, instructions=instructions,
                      output_type=schema, tools=list(tools)),
                prompt, context=wrapper, max_turns=MAX_TURNS[self.role],
                run_config=RunConfig(tracing_disabled=True, trace_include_sensitive_data=False),
            ),
            timeout=timeout,
        )
        return schema.model_validate(result.final_output)

    def record(self, trace: list[TraceEvent], event: str, reason: str | None = None) -> None:
        entry = TraceEvent(role=self.role, event=event, requests=self.usage.requests,
                           input_tokens=self.usage.input_tokens, output_tokens=self.usage.output_tokens,
                           duration_ms=round((monotonic() - self.started) * 1000))
        trace.append(entry)
        logger.info(
            "V2 %s %s reason=%s duration_ms=%s requests=%s input_tokens=%s output_tokens=%s",
            entry.role, entry.event, reason, entry.duration_ms, entry.requests, entry.input_tokens, entry.output_tokens,
        )


@dataclass(frozen=True)
class CaseReview:
    verdict: NarrativeCriticVerdict
    logical_failure: ReviewFailure | None
    narrative_failure: NarrativeFailure | None


async def review_case(case: CaseDefinition, factory: ModelFactory, stage: Stage, *, timeout: float) -> CaseReview:
    """Run the independent detective once and retain its feedback for private evaluation."""
    session = GameSession(case)
    investigation = CriticInvestigation(session)
    verdict = await stage.run(
        factory, investigation.opening(), investigation, instructions=CRITIC_INSTRUCTIONS,
        schema=NarrativeCriticVerdict, tools=(investigate,), timeout=min(timeout, CRITIC_TIMEOUT),
    )
    return CaseReview(verdict, review_filing(session, verdict), review_narrative(session.view(), verdict.narrative))


class V2Generator:
    def __init__(self, model_factory: ModelFactory = generation_model, *, rng: Random | None = None,
                 draft_timeout: float = DRAFT_TIMEOUT, critic_timeout: float = CRITIC_TIMEOUT):
        self.model_factory = model_factory
        self.rng = rng if rng is not None else SystemRandom()
        self.draft_timeout = min(draft_timeout, DRAFT_TIMEOUT)
        self.critic_timeout = min(critic_timeout, CRITIC_TIMEOUT)

    async def __call__(self) -> GenerationOutcome:
        trace: list[TraceEvent] = []
        deadline = monotonic() + PIPELINE_TIMEOUT
        scenarios = list(SCENARIO_BRIEFS)
        self.rng.shuffle(scenarios)
        feedback = None
        for _ in range(MAX_ATTEMPTS):
            author = Stage("generator")
            prompt = json.dumps({
                "offered_scenarios": [{"id": item, "premise": SCENARIO_BRIEFS[item]} for item in scenarios],
                "revision_feedback": REVISIONS.get(feedback),
            })
            try:
                draft = await author.run(
                    self.model_factory, prompt, None, instructions=GENERATOR_INSTRUCTIONS, schema=MysteryDraft,
                    timeout=min(self.draft_timeout, deadline - monotonic()),
                )
            except REJECTED_OUTPUT:
                feedback = "invalid_draft"
                author.record(trace, "rejected", feedback)
                continue
            except MODEL_TIMEOUT_ERRORS:
                author.record(trace, "unavailable", "timeout")
                break
            except Exception:
                author.record(trace, "unavailable", "runtime_failure")
                break
            if draft.scenario not in scenarios:
                feedback = "invalid_draft"
                author.record(trace, "rejected", feedback)
                continue
            scenarios.remove(draft.scenario)
            try:
                case = compile_mystery(draft, self.rng)
            except ValueError:
                feedback = "invalid_case"
                author.record(trace, "rejected", feedback)
                continue
            author.record(trace, "validated")

            critic = Stage("critic")
            try:
                review = await review_case(
                    case, self.model_factory, critic, timeout=min(self.critic_timeout, deadline - monotonic()),
                )
                feedback = review.logical_failure or review.narrative_failure
            except REJECTED_OUTPUT:
                feedback = "invalid_review"
            except MODEL_TIMEOUT_ERRORS:
                critic.record(trace, "unavailable", "timeout")
                break
            except Exception:
                critic.record(trace, "unavailable", "runtime_failure")
                break
            if feedback is None:
                critic.record(trace, "review_passed")
                return GenerationOutcome(case=case, source="generated", trace=tuple(trace))
            critic.record(trace, "rejected", feedback)

        return GenerationOutcome(case=reference_case(), source="fallback", trace=tuple(trace))
