"""Bounded, capability-scoped activity. This feed never receives game or model content."""

import asyncio
import re
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import Enum
from secrets import token_urlsafe
from threading import RLock
from time import monotonic, time
from typing import NamedTuple


class Stage(str, Enum):
    SUSPECT = "suspect"
    WORDING_VERIFIER = "wording_verifier"
    DIRECTOR = "director"
    ARCHITECT = "architect"
    WRITER = "writer"
    FACTUAL_VERIFIER = "factual_verifier"
    CRITIC = "critic"
    COMPILE_CASE = "compile_case"
    PUBLISH_CASE = "publish_case"
    GENERATION_REPLAY = "generation_replay"
    CRITIC_REPLAY = "critic_replay"
    GENERATION_CHECK = "generation_check"
    GENERATION_FALLBACK = "generation_fallback"
    CHECK_REPLY = "check_reply"
    CHECK_CHARACTER_OUTPUT = "check_character_output"
    RECOVER_REPLY = "recover_reply"
    APPLY_DIRECTOR = "apply_director"
    MOVE = "move"
    INSPECT = "inspect"
    HINT = "hint"
    UNLOCK = "unlock"
    RESPOND = "respond"
    CASEBOOK = "casebook"
    FILE_CASE = "file_case"


class Kind(str, Enum):
    LIVE = "live"
    MOCK = "mock"
    SCRIPTED = "scripted"
    DETERMINISTIC = "deterministic"
    RECOVERY = "recovery"
    REPLAY = "replay"


class Status(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    REJECTED = "rejected"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    INTERRUPTED = "interrupted"
    RECOVERED = "recovered"
    SKIPPED = "skipped"
    REPLAY = "replay"


class Usage(NamedTuple):
    requests: int | None
    input_tokens: int | None
    output_tokens: int | None


def _usage(usage):
    if not isinstance(usage, Usage):
        return None
    return Usage(*(value if type(value) is int and 0 <= value <= 2**31 - 1 else None
                   for value in usage))._asdict()


# Accept a short server-configured model identifier, never a URL or provider payload.
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)?")


@dataclass
class _Feed:
    rows: deque
    stream: str = field(default_factory=lambda: token_urlsafe(16))
    cursor: int = 0
    updated: float = field(default_factory=monotonic)
    active: int = 0
    claimed: bool = False


class ActivityStore:
    def __init__(self, *, limit=200, session_limit=100, launch_limit=100, session_ttl=3600, launch_ttl=300):
        self.limit = limit
        self.session_limit = session_limit
        self.launch_limit = launch_limit
        self.session_ttl = session_ttl
        self.launch_ttl = launch_ttl
        self.launches: dict[str, _Feed] = {}
        self.sessions: dict[str, _Feed] = {}
        self.lock = RLock()

    def _prune(self):
        now = monotonic()
        for feeds, ttl in ((self.launches, self.launch_ttl), (self.sessions, self.session_ttl)):
            for key, feed in tuple(feeds.items()):
                if not feed.active and now - feed.updated >= ttl:
                    del feeds[key]

    def create_launch(self):
        with self.lock:
            self._prune()
            if len(self.launches) >= self.launch_limit:
                return None
            key = token_urlsafe(24)
            self.launches[key] = _Feed(deque(maxlen=self.limit))
            return key

    def claim_launch(self, key):
        with self.lock:
            self._prune()
            feed = self.launches.get(key)
            if feed is None or feed.claimed:
                return None
            feed.claimed = True
            feed.active += 1
            return feed

    def session_feed(self, key, launch=None, *, activate=False):
        with self.lock:
            self._prune()
            feed = self.sessions.get(key)
            if feed is None:
                if len(self.sessions) >= self.session_limit:
                    inactive = (item for item in self.sessions.items() if not item[1].active)
                    oldest = min(inactive, key=lambda item: item[1].updated, default=None)
                    if oldest is None:
                        return None
                    del self.sessions[oldest[0]]
                feed = _Feed(deque(launch.rows if launch else (), maxlen=self.limit),
                             cursor=launch.cursor if launch else 0)
                self.sessions[key] = feed
            if activate:
                feed.active += 1
            return feed

    def emit(self, feed, event):
        with self.lock:
            feed.cursor += 1
            feed.updated = monotonic()
            feed.rows.append({**event, "seq": feed.cursor})

    def read(self, key, after, stream, *, launch=False):
        with self.lock:
            self._prune()
            feed = (self.launches if launch else self.sessions).get(key)
            if feed is None:
                return None
            oldest = feed.rows[0]["seq"] if feed.rows else feed.cursor + 1
            reset = (stream is not None and feed.stream != stream) or after > feed.cursor or after < oldest - 1
            return {
                "stream": feed.stream, "cursor": feed.cursor, "reset": reset,
                "events": [event for event in feed.rows if reset or event["seq"] > after],
            }

    @contextmanager
    def bind(self, feed):
        token = _scope.set((self, feed, token_urlsafe(12)) if feed is not None else None)
        try:
            yield
        finally:
            _scope.reset(token)
            if feed is not None:
                with self.lock:
                    feed.active -= 1
                    feed.updated = monotonic()

    @contextmanager
    def for_session(self, key):
        with self.bind(self.session_feed(key, activate=True)):
            yield


_scope = ContextVar("v2_activity_scope", default=None)


class _Entry:
    def __init__(self, stage, kind, model=None):
        self.scope = _scope.get()
        self.started = monotonic()
        self.started_at = round(time() * 1000)
        self.finished = False
        self.fields = None
        if self.scope is not None and isinstance(stage, Stage) and isinstance(kind, Kind):
            self.fields = {
                "id": token_urlsafe(12), "request_id": self.scope[2],
                "stage": stage.value, "kind": kind.value,
                "model": model if type(model) is str and len(model) <= 100 and MODEL_ID.fullmatch(model) else None,
            }

    def write(self, status, *, usage=None, timed=False, historical_ms=None, historical_status=None):
        if self.fields is None or self.finished or not isinstance(status, Status):
            return
        self.finished = status is not Status.RUNNING
        ended = self.finished and timed
        self.scope[0].emit(self.scope[1], {
            **self.fields, "status": status.value,
            "started_at_ms": self.started_at if timed else None,
            "ended_at_ms": max(self.started_at, round(time() * 1000)) if ended else None,
            "elapsed_ms": round((monotonic() - self.started) * 1000) if ended else historical_ms,
            "historical_status": historical_status,
            "usage": _usage(usage),
        })

    def finish(self, status=Status.COMPLETED, *, usage=None):
        self.write(status, usage=usage, timed=True)


@contextmanager
def step(stage: Stage, kind: Kind = Kind.DETERMINISTIC, *, model: str | None = None):
    """Record a measured operation, or explicitly finish with a fixed outcome and usage."""
    entry = _Entry(stage, kind, model)
    entry.write(Status.RUNNING, timed=True)
    try:
        yield entry
    except (TimeoutError, asyncio.TimeoutError):
        entry.finish(Status.TIMEOUT)
        raise
    except asyncio.CancelledError:
        entry.finish(Status.INTERRUPTED)
        raise
    except Exception:
        entry.finish(Status.REJECTED)
        raise
    else:
        entry.finish()


def mark(stage: Stage, status: Status, kind: Kind = Kind.DETERMINISTIC, *,
         historical_ms: int | None = None, historical_status: Status | None = None, usage: Usage | None = None):
    """Record a real point-in-time outcome or already recorded replay provenance."""
    if status is Status.RUNNING:
        return
    elapsed = historical_ms if kind is Kind.REPLAY and type(historical_ms) is int and 0 <= historical_ms <= 2**31 - 1 else None
    previous = historical_status.value if kind is Kind.REPLAY and isinstance(historical_status, Status) else None
    _Entry(stage, kind).write(status, historical_ms=elapsed, historical_status=previous, usage=usage)


def is_bound():
    return _scope.get() is not None
