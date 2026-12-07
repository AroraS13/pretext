# Agent activity integration

The activity feed accepts fixed stages and statuses plus timing, a configured model ID, and numeric usage. Import `Stage`, `Kind`, `Status`, `step`, and `mark` from `alibi.v2.agent_activity`. The HTTP adapter binds the feed and a new correlation ID for each request. Hooks outside a bound request do nothing.

- Use `with step(Stage.COMPILE_CASE):` around the actual deterministic compiler call. The context manager records elapsed time and closes on success or exception.
- After a successful canonical interview recovery, call `mark(Stage.RECOVER_REPLY, Status.RECOVERED)`. Mark unavailable or skipped work only when the runtime reaches that decision. Use `step` when measuring a real interval.
- Wrap the configured SDK model via `alibi_agents.v2_activity.observe_model(model, Stage.SUSPECT)` (or the applicable stage) if the runtime bypasses the shared model adapter. The wrapper observes each actual non-streamed SDK request. Keep the existing disabled SDK tracing and request bounds. Mark validation outcomes independently of the model response.
- A replay uses recorded historical provenance with kind `replay`. Use null for missing timings and usage. No model call is emitted for loading a saved case.

Never send inputs, outputs, prompts, errors, tool names or arguments, character or evidence IDs, provider bodies, or model-generated labels to the activity API. The browser resolves action descriptions from the stage allowlist. Model IDs come only from server-configured SDK models.

The client can mint a one-use launch capability with `POST /api/v2/sessions/activity/launches`. It sends the capability in the `X-Alibi-Activity-Launch` header of the generation POST and each `GET /api/v2/sessions/activity/launches?after=0` poll. Once the game exists, the client polls `GET /api/v2/sessions/activity/session?after=0` with the game capability in `X-Alibi-Activity-Session`. The request headers keep the capabilities out of activity URLs and ordinary access logs. Generation history is copied into the new session feed. The launch feed remains briefly available and cannot see subsequent gameplay. The existing generation response and trace still serve their original callers.

Each feed holds 200 updates. The launcher holds up to 100 capabilities with a five-minute idle lifetime. The session feed uses the game store's capacity and lifetime, and polling preserves the game's own expiry. The client sends back the cursor and stream identifier. It pauses while collapsed and re-reads the retained history when the cursor is older than the ring.

The current adapters observe the actual SDK calls for gameplay and generation. They also measure character reply and director state checks, deterministic game actions, and case publication. The model completion row records the transport result. Game rules can still reject the output. Older accepted artifacts identify the generation phase and independent critic and may lack model IDs or some token counts.

The character refactor (#51) owns the canonical recovery hook. The generation refactor (#52) owns hooks for the compiler and per-attempt semantic acceptance. The methods above let those boundaries emit into the existing request feed.
