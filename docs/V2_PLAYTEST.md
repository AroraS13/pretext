# Pretext V2 local playtest

Run these commands from the repository root. The V2 game is at `http://127.0.0.1:8878/`.
Stop the first server before switching modes on that port. A server restart clears its in-memory games.

## Offline mode

```sh
ALIBI_V2_LIVE_CHARACTERS=0 ALIBI_V2_LIVE_GENERATION=0 \
  uv run uvicorn app:app --host 127.0.0.1 --port 8878 --no-access-log
```

Choose **The Queen's Fare · authored investigation** or choose one of the three **Offline sample** entries.
The samples are compiled from the generator's existing templates. The routes use scripted interviews and guest reactions in this mode and make zero model requests. Try questions about specific people, events or records, and present collected references when you have them.

## Live character mode

Use an authorized Vertex project and existing Application Default Credentials. Set `GOOGLE_CLOUD_PROJECT` to the project ID in your shell. Suspects and the interview verifier default to Gemini 3.5 Flash. The director defaults to Gemini 3.5 Flash-Lite. All three use `MINIMAL` thinking and the same location configuration as generation. [Per-role model and thinking overrides](../evaluation/v2_generation_notes.md#model-and-thinking-configuration)

```sh
ALIBI_V2_LIVE_CHARACTERS=1 ALIBI_V2_LIVE_GENERATION=0 uv run python - <<'PY'
import logging

import uvicorn

logging.basicConfig(level=logging.WARNING)
logging.getLogger("alibi_agents.v2_suspect_runtime").setLevel(logging.INFO)
uvicorn.run("app:app", host="127.0.0.1", port=8878, access_log=False)
PY
```

Choose **The Queen's Fare · authored investigation**. The game serves the authored mystery and marks the session **Live characters**. This process-wide switch enables character model calls in the template samples too. The sample cases themselves still compile locally. `ALIBI_V2_LIVE_GENERATION=1` is a separate opt-in that adds **AI mystery generation · experimental (live)** to the launcher when no replay path is configured. Leave it at `0` for the character playtest.

The app injects `run_suspect`, `verify_wording` and `run_director` into the V2 router. Each uses one SDK turn and zero automatic retries. The initial suspect, verifier and overall interview deadlines are 12, 8 and 22 seconds. Override them in seconds with `ALIBI_V2_SUSPECT_TIMEOUT`, `ALIBI_V2_VERIFIER_TIMEOUT` and `ALIBI_V2_INTERVIEW_TIMEOUT`. Stage settings need at least two seconds each, and the overall setting must exceed their sum by at least two seconds, up to 60 seconds. Provider deadlines are one second shorter than their stage deadlines. The director has an 8-second stage deadline and at most the time remaining in the interview window if it runs after a reply. Output caps are 768, 320 and 192 tokens.

On a rejected or failed model reply, the live V2 route can record a labeled canonical response drawn from the question and currently eligible sources, or use the suspect’s authored deflection. The rejected wording and its selected IDs do not supply the recovery source. There is no second model request for recovery. Stale state, a spent budget and cases with no safe recovery leave the interview untouched and display a retry or limit message. Redacted logs distinguish verified wording from deterministic recovery and track stage usage, timing, attempt IDs, and provider, stage and route timeout boundaries. The command above disables SDK tracing and HTTP access logs.

Generated cases require deterministic proof and factual verification. An independent critic tries once to solve who, how and why. Its result is advisory and appears in Agent View and on launch if the solve fails or times out. The reference case uses its reviewed authored presentation.

## Spoiler-free first play

1. Give a fresh player the local URL. Have them choose **The Queen's Fare · authored investigation** and **Start investigation**. Keep source files, review fixtures and walkthroughs closed. Use a different first-time player for each mode if comparing them.
2. Let the player choose where to look and whom to question. Ask what makes them want to investigate and what they learned from a record they found. Record unclear documents, puzzle stalls and any hints you had to give.
3. Let them try questions in their own words, revisit a guest and confront them with something they collected. Note where voices feel distinct, where continuity breaks and whether an accusation or opportunity to defend themselves feels timely. For retry failures, record the guest, question, selected references and visible status.
4. Before they file, ask which explanations still fit and what would change their mind. After the reconstruction, record whether the outcome felt earned, the total time and whether they would start another case.

## Offline regression

```sh
ALIBI_V2_LIVE_CHARACTERS=0 ALIBI_V2_LIVE_GENERATION=0 uv run pytest -q
uv run python -m evaluation.v2_generation_eval
uv run python -m evaluation.v2_suspect_offline
```

With the offline server running, open headless Chrome with a fresh temporary profile and `--remote-debugging-port=9339`. Run the desktop and mobile replay from the repository root.

```sh
ALIBI_UI_URL=http://127.0.0.1:8878 node tests/test_v2_case_ui.mjs
```

To replay the real character adapters with scripted SDK responses, launch the test app in a second terminal. It uses the same frontend and routes.

```sh
ALIBI_V2_LIVE_CHARACTERS=1 ALIBI_V2_LIVE_GENERATION=0 \
  uv run python -m uvicorn v2_playtest_mock_app:app --app-dir tests \
  --host 127.0.0.1 --port 8879 --no-access-log
```

```sh
ALIBI_UI_URL=http://127.0.0.1:8879 ALIBI_UI_LIVE_MOCK=1 node tests/test_v2_case_ui.mjs
```

## Reference case suspect comparison

Run `uv run --offline --frozen python -m evaluation.v2_suspect_release_eval` for a scripted pass through five scenarios from *The Queen’s Fare*. Both arms use the real SDK and API with local fixture responses. The report separates authored recovery, deflection, verified dialogue, and safety failures. Automated checks cover claim eligibility and continuity. Use human review for conversational quality.

The optional live comparison uses the same reference case and prompts for Flash-Lite and Flash, with a fixed independently selected verifier. Run it only with owner approval, existing Vertex credentials and explicit `--live`, `--max-calls`, `--max-input-tokens`, `--max-output-tokens`, and `--verifier-model` values. The call and token limits are shared across both arms. The director stays scripted for the comparison. A call without measured usage keeps its reservation and has no reported token cost. Keep the report's mode and failure counts with any published summary.

## Historical human playtest

A live playthrough of the authored case at `272c440` (editorial revision `b75997d`, then titled *The Widow’s Ruby*) took about an hour, including note-taking, retries and stress testing. Some actions failed and then succeeded on retry. The run did not capture per-turn timing, usage, or the causes of individual retries.

<details>
<summary>Observed dialogue and challenge failures (contains spoilers)</summary>

- The curator denied taking the 9:06 photo and noticing the clasp, then repeated his replica account when asked why he had lied.
- The investor accepted the study as his location instead of the music room, said he had faced the list instead of the study door, and suggested unsupported movement by the curator.
- The butler denied handing over the envelope. The collector gave a vague alibi.
- A challenge using the telephone slip alone did not communicate why the reference was insufficient.

</details>
