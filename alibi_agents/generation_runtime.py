"""Shared type for injecting the generation SDK transport."""

from collections.abc import Callable

from agents import Model, ModelSettings

ModelFactory = Callable[[str], tuple[Model, ModelSettings]]
