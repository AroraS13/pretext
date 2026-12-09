"""Opt-in private traces of proposed dialogue. They contain case text, so keep them off shared logs."""
import json
import logging

from pretext.config import getenv
from pretext.v2.interview_limits import active_interview

logger = logging.getLogger("pretext.v2.interview_diagnostics")


def diagnose(event: str, **fields) -> None:
    if getenv("PRETEXT_V2_INTERVIEW_DIAGNOSTICS") != "1":
        return
    attempt = active_interview.get()
    logger.info("v2_dialogue %s", json.dumps(
        {"event": event, "attempt": attempt.id if attempt else "-", **fields}, default=str, ensure_ascii=False,
    ))
