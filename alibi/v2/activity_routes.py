"""The activity transport uses the same capability access as the game routes."""

from time import monotonic

from fastapi import APIRouter, HTTPException, Query, Response

from alibi.v2.agent_activity import Kind, Stage, Status, Usage, mark

LAUNCH_HEADER = "X-Alibi-Activity-Launch"


def replay_activity(trace):
    outcomes = {"validated": Status.COMPLETED, "review_passed": Status.COMPLETED,
                "rejected": Status.REJECTED, "unavailable": Status.UNAVAILABLE}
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
        response.headers["Cache-Control"] = "no-store"
        launch_id = activity.create_launch()
        if launch_id is None:
            raise HTTPException(503, "Too many mystery launches. Please try again shortly.")
        return {"launch_id": launch_id}

    @router.get("/activity/launches/{launch_id}")
    def launch_activity(launch_id: str, response: Response, after: int = Query(0, ge=0), stream: str | None = None):
        response.headers["Cache-Control"] = "no-store"
        packet = activity.read(launch_id, after, stream, launch=True)
        if packet is None:
            raise HTTPException(404, "This mystery launch is unavailable.")
        return packet

    @router.get("/{session_id}/activity")
    def session_activity(session_id: str, response: Response, after: int = Query(0, ge=0), stream: str | None = None):
        response.headers["Cache-Control"] = "no-store"
        # Unlike a gameplay action, polling must not extend the game lease.
        with games.lock:
            session = games.sessions.get(session_id)
            if session is None or monotonic() - session.updated >= games.ttl:
                raise HTTPException(404, "This investigation is unavailable.")
            activity.session_feed(session_id)
            return activity.read(session_id, after, stream)
