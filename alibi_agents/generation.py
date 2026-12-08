"""Generate a structured draft using the fixed Lorn Estate world template."""

import json
from dataclasses import dataclass
from random import choice

from agents import Agent, RunContextWrapper, function_tool

from alibi.cases import CHARACTERS, MOTIVES, ROOMS, SECRETS, compile_case, validate_case
from alibi.contracts import CaseDefinition, CaseDraft, PublicTrace
from alibi_agents.generation_runtime import ModelFactory, RunUsage, run_agent

GENERATOR_MAX_TURNS = 3
INSTRUCTIONS = """Generate an artifact theft case at The Lorn Estate.
First call read_world_template. Then return only the structured CaseDraft.
Select two distinct candidate sets of two to three unique suspects apiece.
Their only shared suspect must be the culprit. The red herring must be innocent.
Use the template's vocabulary and a three-digit safe code, which may start with zero.
The compiler writes the clues, puzzle and reconstruction from your selections.
If asked to revise, address the feedback and change the draft's selections."""


class DraftRejected(ValueError):
    """A draft was missing the template read or failed deterministic validation."""


@dataclass
class GenerationContext:
    template_read: bool = False


@function_tool(failure_error_function=None)
async def read_world_template(ctx: RunContextWrapper[GenerationContext]) -> str:
    """Read the fixed world and the allowed case selections."""
    ctx.context.template_read = True
    return json.dumps({
        "premise": "One suspect stole an artifact at The Lorn Estate at 9:12 PM.",
        "suspects": [{"id": c.id, "name": c.name, "role": c.role} for c in CHARACTERS],
        "rooms": [{"name": r.name, "objects": r.objects} for r in ROOMS],
        "motives": MOTIVES,
        "red_herring_secrets": SECRETS,
        "access_candidates": "Suspects with active, non-transferable credentials.",
        "sighting_candidates": "Suspects consistent with the service corridor recording.",
        "safe": "The library catalog card gives the study safe code. The safe holds the corridor report.",
    })


async def generate_draft(
    model_factory: ModelFactory,
    usage: list[RunUsage],
    trace: list[PublicTrace],
    previous_draft: CaseDraft | None = None,
    feedback: dict[str, str] | None = None,
) -> tuple[CaseDraft, CaseDefinition]:
    model, settings = model_factory("generator")
    agent = Agent[GenerationContext](
        name="Mystery generator",
        instructions=INSTRUCTIONS,
        model=model,
        model_settings=settings,
        tools=[read_world_template],
        output_type=CaseDraft,
    )
    context = GenerationContext()
    prompt = (
        "Create a new mystery. For variety, consider using "
        f"{choice(CHARACTERS).id} and motive {choice(tuple(MOTIVES))}."
    )
    if feedback is not None:
        prompt = "Revise the mystery using this review data. " + json.dumps({
            "previous_draft": previous_draft.model_dump() if previous_draft else None,
            "feedback": feedback,
        })
    try:
        result = await run_agent(
            agent, prompt, context, role="generator", max_turns=GENERATOR_MAX_TURNS,
            usage=usage, trace=trace,
        )
    finally:
        if context.template_read:
            trace.append(PublicTrace(role="generator", event="template_read"))
    if not context.template_read:
        raise DraftRejected("Call read_world_template before submitting a draft.")

    draft = result.final_output_as(CaseDraft, raise_if_incorrect_type=True)
    try:
        case = compile_case(draft)
        validate_case(case)
    except ValueError:
        raise DraftRejected(
            "Use unique suspects within each clue. Make the intersection exactly the culprit "
            "and choose a different suspect as the red herring."
        ) from None
    return draft, case
