# Pretext architecture and contracts

## Game and state

[FastAPI](../app.py) serves the game at `/` and the request schemas at `/docs`. [Playtest wiring](../pretext/v2/playtest.py) independently selects scripted or live characters and fresh or replayed generation. The [engine](../pretext/v2/engine.py) owns evidence, testimony, revisions, events, casebook and filing. Sessions are process-local capabilities with one-hour idle expiry. Restarting the process clears them.

| Area | Source |
| --- | --- |
| HTTP routes, schema and filing | [Routes](../pretext/v2/routes.py), [contracts](../pretext/v2/contracts.py), [filing](../pretext/v2/filing.py) |
| Public views and serialized writes | [Shell](../frontend/v2-main.js), [case view](../frontend/v2-case.js), [interview view](../frontend/v2-interview.js) |
| Case authoring and proof | [Authoring schema](../pretext/v2/contracts.py), [deterministic validation](../pretext/v2/validation.py) |
| Models and request bounds | [Model defaults](../pretext_agents/model.py), [character runtime](../pretext_agents/v2_suspect_runtime.py), [interview budget](../pretext/v2/interview_budget.py) |

- V2 endpoints live under `/api/v2/sessions`. `GameView` supplies valid rooms, objects and theory options. Inspect with an object ID and cite with the resulting evidence ID. A saved generated case retains its provenance and has `replayed: true`.
- The casebook keeps canonical claims after their interview turns age out. Retractions keep their original ID and text with `superseded: true`. Filing previews check proof for who, how and why without scoring a theory. Final filing requires confirmation and explicit acceptance of weak proof where applicable.
- The director gets only eligible checkpoint options and their public support. Checkpoints count distinct discoveries and recorded claims. The engine validates the reserved response before applying pressure. An unsuccessful director run adds no event.
- The browser receives public projections and renders text as text. Keep the private ledger, solution, undiscovered clues, lock codes, and raw model inputs and outputs server-side.

## Interviews

The [suspect](../pretext_agents/v2_suspect.py) receives one character’s scoped profile, up to six recent turns, current authorized claims, own casebook statements and explicitly presented references. A new gated claim requires all presentation references and all recorded prerequisites in a qualifying gate. The engine checks ownership, supersession and the current revision before recording anything. Collecting a clue alone leaves its presentation gate closed.

Ordinary generated dialogue appears as **Unverified dialogue** and stays in the transcript. Selected disclosures and recalls go to the [wording verifier](../pretext_agents/v2_suspect_verifier.py). Approval requires relevance and full agreement on the set of selected claim IDs. The casebook records authored text. When explicit references point to exactly one eligible, unrecorded claim, a failed or incomplete generated reply can recover that testimony as **Scripted recovery**. This recovery uses the validated references independently of the question’s phrasing.

The suspect, verifier and overall interview deadlines default to 18, 15 and 35 seconds. The director has up to 8 seconds, bounded by the time remaining after an interview. The suspect and verifier can each retry one timeout within their stage deadlines. See the [playtest guide](V2_PLAYTEST.md) for local diagnostics.

## Mystery generation

The [generation pipeline](../pretext_agents/v2_generation.py) compiles a structured draft into a private case. It checks ledger consistency, reachability and proof, then audits the presentation for factual fidelity. Writer edits are optional and independently audited. Generation allows an initial attempt and one revision, with a 135-second profile inside a 142-second HTTP deadline.

The [critic](../pretext_agents/v2_critic.py) plays an isolated session through bounded investigation actions and returns a culprit, method and motive. Its result is advisory. If publication checks fail, the game visibly opens the authored fallback. Accepted replays, fresh runs and offline samples retain distinct provenance.

## Agent View and compatibility

The [activity feed](../pretext/v2/agent_activity.py) reports actual stage outcomes, elapsed time and measured usage. It emits fixed metadata and safe counters. The browser resolves names and committed statements from the public view. Private prompts, raw arguments, private IDs and provider errors stay out of the feed. Replays report historical provenance. Existing `X-Alibi-Activity-*` headers, V2 transport and saved formats remain supported. Legacy `ALIBI_` environment settings are fallback aliases for `PRETEXT_`.

## Course attribution

Local examples stay in the gitignored `course-reference/` directory. Pretext applies the course’s SDK and LiteLLM setup from `agents-sdk-web`, separate scoped runs from `wikipedia-deck-critic`, typed output guardrails from `guardrails-password-challenge-web`, deterministic checks from `nyc-311-agent-improved`, and the tool-call loop and FastAPI hosting pattern from `gemini-web-tool-calling`. The course examples are references rather than runtime dependencies. [Class deployment guide](https://docs.google.com/document/d/1GZHWyRmOGXGJqsiIPMypKUZFRVTReCDJgC_8AdekaXk/edit)
