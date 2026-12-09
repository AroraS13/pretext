"""The activity transport uses the same capability access as the game routes."""

from time import monotonic

from fastapi import APIRouter, Header, HTTPException, Query, Response

from pretext.v2.agent_activity import Kind, Stage, Status, Usage, mark

LAUNCH_HEADER = "X-Alibi-Activity-Launch"
SESSION_HEADER = "X-Alibi-Activity-Session"
NO_STORE = {"Cache-Control": "no-store"}


def replay_activity(trace):
    outcomes = {"validated": Status.COMPLETED, "review_passed": Status.COMPLETED,
                "rejected": Status.REJECTED, "unavailable": Status.UNAVAILABLE, "timeout": Status.TIMEOUT}
    for entry in trace:
        historical_stage = Stage.CRITIC_REPLAY if entry.role == "critic" else Stage.GENERATION_REPLAY
        # Legacy artifacts collapse architect/writer/verifier into "generator" and
        # use zero for absent measurements. Preserve only provenance they record.
        mark(historical_stage, Status.REPLAY, Kind.REPLAY, historical_ms=entry.duration_ms or None,
             historical_status=outcomes[entry.event],
             usage=Usage(entry.requests or None, entry.input_tokens or None, entry.output_tokens or None))


def install_activity_routes(router: APIRouter, activity, games):
    @router.post("/activity/launches", status_code=201)
    def new_activity_launch(response: Response):
        response.headers.update(NO_STORE)
        launch_id = activity.create_launch()
        if launch_id is None:
            raise HTTPException(503, "Too many mystery launches. Please try again shortly.", headers=NO_STORE)
        return {"launch_id": launch_id}

    @router.get("/activity/launches")
    def launch_activity(response: Response, launch_id: str = Header("", alias=LAUNCH_HEADER),
                        after: int = Query(0, ge=0), stream: str | None = None):
        response.headers.update(NO_STORE)
        packet = activity.read(launch_id, after, stream, launch=True)
        if packet is None:
            raise HTTPException(404, "This mystery launch is unavailable.", headers=NO_STORE)
        return packet

    @router.get("/activity/session")
    def session_activity(response: Response, session_id: str = Header("", alias=SESSION_HEADER),
                         after: int = Query(0, ge=0), stream: str | None = None):
        response.headers.update(NO_STORE)
        # Unlike a gameplay action, polling must not extend the game lease.
        with games.lock:
            session = games.sessions.get(session_id)
            if session is None or monotonic() - session.updated >= games.ttl:
                raise HTTPException(404, "This investigation is unavailable.", headers=NO_STORE)
            activity.session_feed(session_id)
            return activity.read(session_id, after, stream)
