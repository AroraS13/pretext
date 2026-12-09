"""Read project settings with a fallback for existing deployments."""

from os import environ


def getenv(name: str, default: str | None = None) -> str | None:
    return environ.get(name, environ.get(f"ALIBI_{name.removeprefix('PRETEXT_')}", default))
