# Agent activity integration

The activity feed accepts fixed stages and statuses plus timing, a configured model ID, numeric usage, and optional structured `Details`. Import `Stage`, `Kind`, `Status`, `step`, and `mark` from `pretext.v2.agent_activity`. The HTTP adapter binds the feed and a correlation ID for each request. Hooks outside a bound request do nothing.

The existing `X-Alibi-Activity-*` headers are part of the V2 HTTP contract and remain the headers used by Pretext.

- Use `with step(Stage.COMPILE_CASE):` around the actual deterministic compiler call. The context manager records elapsed time and closes on success or exception.
- After a successful canonical interview recovery, call `mark(Stage.RECOVER_REPLY, Status.RECOVERED)`. Mark unavailable or skipped work only when the runtime reaches that decision. Use `step` when measuring a real interval.
- Wrap the configured SDK model via `pretext_agents.v2_activity.observe_model(model, Stage.SUSPECT)` (or the applicable stage) if the runtime bypasses the shared model adapter. The wrapper observes each actual non-streamed SDK request. Keep the existing disabled SDK tracing and request bounds. Mark validation outcomes independently of the model response.
- A replay uses recorded historical provenance with kind `replay`. Use null for missing timings and usage. No model call is emitted for loading a saved case.

Only pass explicitly selected counters, public cast selectors, committed turn numbers and casebook positions, and fixed reason categories. Never send model inputs, outputs, prompts, errors, tool names or arguments, private fact IDs, evidence IDs, provider bodies, or model-generated labels to the activity API. The browser resolves action descriptions from the stage allowlist. Model IDs come only from server-configured SDK models.

The tab remembers the question it submitted and joins it to its own interview using an opaque UUID in the `X-Alibi-Activity-Correlation` header. Character names, committed question history, and the text of newly recorded testimony are resolved from the current public `GameView`. The activity response contains none of that text. Testimony positions are one-based indexes into the game's append-only public claims list, captured after a successful commit.

The client can mint a one-use launch capability with `POST /api/v2/sessions/activity/launches`. It sends the capability in the `X-Alibi-Activity-Launch` header of the generation POST and each `GET /api/v2/sessions/activity/launches?after=0` poll. Once the game exists, the client polls `GET /api/v2/sessions/activity/session?after=0` with the game capability in `X-Alibi-Activity-Session`. The request headers keep the capabilities out of activity URLs and ordinary access logs. Generation history is copied into the new session feed. The launch feed remains briefly available and cannot see subsequent gameplay. The existing generation response and trace still serve their original callers.

Each feed holds 200 updates. The launcher holds up to 100 capabilities with a five-minute idle lifetime. The session feed uses the game store's capacity and lifetime, and polling preserves the game's own expiry. The client sends back the cursor and stream identifier. It pauses while collapsed and re-reads the retained history when the cursor is older than the ring.

The current adapters observe the actual SDK calls for gameplay and generation. They also measure character reply and director state checks, deterministic game actions, and case publication. The model completion row records the transport result. Game rules can still reject the output. Older accepted artifacts identify the generation phase and independent critic and may lack model IDs or some token counts.

Character recovery emits at the route boundary after a canonical reply commits. The generation pipeline calls `pretext_agents/v2_generation_activity.py` when an attempt starts, the compiler runs, a check records an outcome, or the SDK runs the investigation tool. Tool details expose requested action counts and counts of records returned to the critic. They omit the names, IDs, contents and arguments from that isolated investigation. Accepted replay shows the provenance present in its stored artifact.
