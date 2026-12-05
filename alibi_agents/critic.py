"""Independent detective with access to an isolated session's public actions."""

import json
from dataclasses import dataclass
from typing import Annotated, Callable

from agents import Agent, RunContextWrapper, function_tool
from pydantic import Field

from alibi.contracts import CriticVerdict, GameView, PublicTrace
from alibi.engine import GameError
from alibi_agents.generation_runtime import ModelFactory, RunUsage, run_agent

CRITIC_MAX_TURNS = 14
INSTRUCTIONS = """Play this mystery as a detective using the available tools.
Start with public_view. Wait for each move and unlock result before inspecting
the next object. Investigate the rooms and collect the exhibition report,
credential register and sealed corridor report. Find the safe combination by
inspecting clues, then open and inspect the safe in the study. Intersect the
suspects supported by the register and corridor report using the exhibition
report to connect them to the theft. Cite the IDs of the evidence you collected.
Set solvable to true only if one suspect is supported. Leave ambiguity empty
when the evidence is clear. If you cannot solve it, briefly explain the obstacle
and suggest a change to the puzzle or clues."""


@dataclass
class CriticContext:
    view: Callable[[], GameView]
    move: Callable[[str], GameView]
    inspect: Callable[[str], GameView]
    unlock: Callable[[str], GameView]


@function_tool(failure_error_function=None)
async def public_view(ctx: RunContextWrapper[CriticContext]) -> str:
    """Read the public briefing, room map, suspects and evidence collected so far."""
    return ctx.context.view().model_dump_json(include={
        "title", "briefing", "rooms", "characters", "current_room", "evidence", "safe_unlocked",
    })


@function_tool(failure_error_function=None)
async def move(ctx: RunContextWrapper[CriticContext], room_id: str) -> str:
    """Move to a room on the public map using its ID."""
    try:
        return json.dumps({"current_room": ctx.context.move(room_id).current_room})
    except GameError:
        return "Choose a room from the public map."


@function_tool(failure_error_function=None)
async def inspect(ctx: RunContextWrapper[CriticContext], object_id: str) -> str:
    """Inspect an object in the current room and read newly collected evidence."""
    before = {clue.id for clue in ctx.context.view().evidence}
    try:
        after = ctx.context.inspect(object_id)
    except GameError:
        return "Check that the object is in this room and unlocked if needed."
    return json.dumps([clue.model_dump() for clue in after.evidence if clue.id not in before])


@function_tool(failure_error_function=None)
async def unlock(
    ctx: RunContextWrapper[CriticContext],
    code: Annotated[str, Field(pattern=r"^[0-9]{3}$")],
) -> str:
    """Unlock the study safe using the three-digit combination from the catalog card."""
    if not any(clue.id == "safe_hint" for clue in ctx.context.view().evidence):
        return "Read the catalog card before trying the safe combination."
    try:
        ctx.context.unlock(code)
    except GameError:
        return "Visit the study and check the combination against the catalog card."
    return "The safe is unlocked. Inspect it to read the report."


async def investigate(
    context: CriticContext,
    model_factory: ModelFactory,
    usage: list[RunUsage],
    trace: list[PublicTrace],
) -> CriticVerdict:
    model, settings = model_factory("critic")
    agent = Agent[CriticContext](
        name="Independent detective",
        instructions=INSTRUCTIONS,
        model=model,
        model_settings=settings,
        tools=[public_view, move, inspect, unlock],
        output_type=CriticVerdict,
    )
    result = await run_agent(
        agent, "Investigate this case and submit your verdict.", context, role="critic",
        max_turns=CRITIC_MAX_TURNS, usage=usage, trace=trace,
    )
    return result.final_output_as(CriticVerdict, raise_if_incorrect_type=True)
