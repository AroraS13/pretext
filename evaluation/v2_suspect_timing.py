"""Summarize redacted V2 character log events from standard input.

Record the run conditions separately. This tool cannot distinguish live
provider timings from scripted or intercepted transport timings.
"""

from collections import Counter, defaultdict
import json
from math import ceil
import re
import sys
from typing import Iterable

_STAGE = re.compile(
    r"\bv2_agent stage=(suspect|verifier|director) (?:status=(completed)|code=([a-z_]+)) elapsed_ms=(\d+)\b"
)
_ROUTE = re.compile(
    r"\bV2 interview (?:complete elapsed_ms=(\d+)|failure stage=(runner|verifier|validation|admission) "
    r"code=([a-z_]+) elapsed_ms=(\d+))\b"
)
_CODES = frozenset({
    "completed", "timeout", "unavailable", "invalid_output", "guardrail_rejected", "turn_limit", "budget_exhausted",
    "cancelled",
    "busy", "stale", "selection", "contradiction", "verification_required", "claim_mismatch", "uncertain",
    "unsupported_assertion", "unauthorized_disclosure", "false_admission",
})
_BOUNDARY = re.compile(r"\btimeout_boundary=(stage|provider|route)\b")
_RECOVERY = re.compile(r"\brecovery=(authored_deflection)\b")
_OUTCOME = re.compile(r"\boutcome=(verified|scripted|deterministic_recovery)\b")


def summarize(lines: Iterable[str]) -> dict:
    durations: dict[str, list[int]] = defaultdict(list)
    outcomes: dict[str, Counter] = defaultdict(Counter)
    boundaries: dict[str, Counter] = defaultdict(Counter)
    recoveries: dict[str, Counter] = defaultdict(Counter)
    for line in lines:
        stage = _STAGE.search(line)
        route = _ROUTE.search(line)
        if stage:
            group, success, failure, elapsed = stage.groups()
        elif route:
            success, failed_stage, failure, elapsed = route.groups()
            group = "interview" if failed_stage is None else f"interview_{failed_stage}"
            elapsed = success if failure is None else elapsed
        else:
            continue
        code = failure or "completed"
        outcome = _OUTCOME.search(line) if route and not failure else None
        outcomes[group][outcome[1] if outcome else (code if code in _CODES else "other")] += 1
        durations[group].append(int(elapsed))
        if code == "timeout" and (boundary := _BOUNDARY.search(line)):
            boundaries[group][boundary[1]] += 1
        if route and (recovery := _RECOVERY.search(line)):
            recoveries[group][recovery[1]] += 1

    result = {}
    for stage, values in sorted(durations.items()):
        values.sort()
        count = len(values)
        result[stage] = {
            "samples": count,
            "p50_ms": values[ceil(count * 0.50) - 1],
            "p95_ms": values[ceil(count * 0.95) - 1],
            "outcomes": dict(outcomes[stage]),
        }
        if boundaries[stage]:
            result[stage]["timeout_boundaries"] = dict(boundaries[stage])
        if recoveries[stage]:
            result[stage]["recoveries"] = dict(recoveries[stage])
    return result


if __name__ == "__main__":
    print(json.dumps(summarize(sys.stdin), indent=2))
