"""Shared type for injecting the generation SDK transport."""

from collections.abc import Callable

from agents import Model, ModelSettings

ModelFactory = Callable[[str], tuple[Model, ModelSettings]]


class GenerationBudgetExceeded(RuntimeError):
    """A metered generation run cannot dispatch or account for another provider call."""
