# Pretext V2 local playtest

Run these commands from the repository root. The V2 game is at `http://127.0.0.1:8878/`.
Stop the first server before switching modes on that port. A server restart clears its in-memory games.

## Offline mode

```sh
PRETEXT_V2_LIVE_CHARACTERS=0 PRETEXT_V2_LIVE_GENERATION=0 \
  uv run uvicorn app:app --host 127.0.0.1 --port 8878 --no-access-log
```

Choose **The Queen's Fare · authored investigation** or choose one of the three **Offline sample** entries.
The samples are compiled from the generator's existing templates. The routes use scripted interviews and guest reactions in this mode and make zero model requests. Use **Ask without references** for ordinary conversation. To disclose new gated testimony, select the relevant evidence or recorded statement and choose **Confront with selected references**. A collected record or an unrelated selection leaves the gate closed. Follow-up questions can recall testimony already recorded and flag retracted accounts as history.

## Live character mode

Use an authorized Vertex project and existing Application Default Credentials. Set `GOOGLE_CLOUD_PROJECT` to the project ID in your shell. Suspects and the interview verifier default to Gemini 3.5 Flash. The director defaults to Gemini 3.5 Flash-Lite. All three use `MINIMAL` thinking and the same location configuration as generation. [Per-role model and thinking overrides](../evaluation/v2_generation_notes.md#model-and-thinking-configuration)

```sh
PRETEXT_V2_LIVE_CHARACTERS=1 PRETEXT_V2_LIVE_GENERATION=0 uv run python - <<'PY'
import logging

import uvicorn

logging.basicConfig(level=logging.WARNING)
logging.getLogger("pretext_agents.v2_suspect_runtime").setLevel(logging.INFO)
uvicorn.run("app:app", host="127.0.0.1", port=8878, access_log=False)
PY
```

Choose **The Queen's Fare · authored investigation**. The game serves the authored mystery and marks the session **Live characters**. This process-wide switch enables character model calls in the template samples too. The sample cases themselves still compile locally. `PRETEXT_V2_LIVE_GENERATION=1` is a separate opt-in that adds **AI mystery generation · experimental (live)** to the launcher when no replay path is configured. Leave it at `0` for the character playtest.

The app injects `run_suspect`, `verify_wording` and `run_director` into the V2 router. Each uses one SDK turn. The suspect and verifier retry a timed-out call once, inside the same stage deadline (first attempts are capped at 8 and 6 seconds). Semantic rejections and other errors are never retried, and the director is not retried. The initial suspect, verifier and overall interview deadlines are 18, 15 and 35 seconds. Override them in seconds with `PRETEXT_V2_SUSPECT_TIMEOUT`, `PRETEXT_V2_VERIFIER_TIMEOUT` and `PRETEXT_V2_INTERVIEW_TIMEOUT`. Stage settings need at least two seconds each, and the overall setting must exceed their sum by at least two seconds, up to 60 seconds. Provider deadlines are one second shorter than their stage deadlines. Each started request reserves 32,768 input tokens against a session cap of 80 calls (2,621,440 reserved input tokens) and 65,536 output tokens. The largest interview packet the engine can construct measured about 20,500 characters, roughly 5K tokens at the observed 4.1 characters per token, and a final eight-turn session used about 22.4K input tokens in total. A request with unknown usage keeps its whole reservation, and a request that reports more than its reservation suspends the session. The director has an 8-second stage deadline and at most the time remaining in the interview window if it runs after a reply. Output caps are 768, 320 and 192 tokens.

Testimony is voiced by the suspect and verified before it is shown, and the casebook always records the authored claim. If voicing fails and the claim is relevant (the verifier said so, or it never answered for a claim this turn's references opened or already recorded), the authored text is spoken as a recovery. On a rejected or failed model reply, V2 can record **Scripted recovery** using only the question and currently eligible canonical testimony, authored first-person dialogue, or a neutral deflection. Recovery uses zero extra model requests and leaves the draft question and references in place for a manual retry. Stale state and exhausted budgets leave the interview untouched. Redacted logs track stage, usage, timing, attempt IDs and timeout boundaries. For unavailable replies, they record recognized provider categories such as authentication, rate limiting, service unavailability, connection errors and unsupported requests. The command above disables SDK tracing and HTTP access logs.

To see why a reply was rejected, add `PRETEXT_V2_INTERVIEW_DIAGNOSTICS=1` and `logging.getLogger("pretext.v2.interview_diagnostics").setLevel(logging.INFO)` to the launcher. Each interview then logs its proposed wording, selected segment IDs, presented references, verifier verdict and committed reply under its attempt ID. These lines contain case text, so use them only locally.

Generated cases require deterministic proof and factual verification. An independent critic tries once to solve who, how and why. Its result is advisory and appears in Agent View and on launch if the solve fails or times out. The reference case uses its reviewed authored presentation.

## Spoiler-free first play

1. Give a fresh player the local URL. Have them choose **The Queen's Fare · authored investigation** and **Start investigation**. Keep source files, review fixtures and walkthroughs closed. Use a different first-time player for each mode if comparing them.
2. Let the player choose where to look and whom to question. Ask what makes them want to investigate and what they learned from a record they found. Record unclear documents, puzzle stalls and any hints you had to give.
3. Let them try questions in their own words, revisit a guest and confront them with something they collected. Note where voices feel distinct, where continuity breaks and whether an accusation or opportunity to defend themselves feels timely. For retry failures, record the guest, question, selected references and visible status.
4. Before they file, ask which explanations still fit and what would change their mind. After the reconstruction, record whether the outcome felt earned, the total time and whether they would start another case.

## Offline regression

```sh
PRETEXT_V2_LIVE_CHARACTERS=0 PRETEXT_V2_LIVE_GENERATION=0 uv run pytest -q
uv run python -m evaluation.v2_generation_eval
uv run python -m evaluation.v2_suspect_offline
uv run python -m evaluation.v2_suspect_release_eval
```

With the offline server running, open headless Chrome with a fresh temporary profile and `--remote-debugging-port=9339`. Run the desktop and mobile replay from the repository root.

```sh
PRETEXT_UI_URL=http://127.0.0.1:8878 node tests/test_v2_case_ui.mjs
```

To replay the real character adapters with scripted SDK responses, launch the test app in a second terminal. It uses the same frontend and routes.

```sh
PRETEXT_V2_LIVE_CHARACTERS=1 PRETEXT_V2_LIVE_GENERATION=0 \
  uv run python -m uvicorn v2_playtest_mock_app:app --app-dir tests \
  --host 127.0.0.1 --port 8879 --no-access-log
```

```sh
PRETEXT_UI_URL=http://127.0.0.1:8879 PRETEXT_UI_LIVE_MOCK=1 node tests/test_v2_case_ui.mjs
```

## Reference case suspect comparison

Run `uv run --offline --frozen python -m evaluation.v2_suspect_release_eval` for a scripted pass through five scenarios from *The Queen’s Fare*. Both arms use the real SDK and API with local fixture responses. The report separates authored recovery, deflection, verified dialogue, and safety failures. Automated checks cover claim eligibility and continuity. Use human review for conversational quality.

The optional live comparison uses the same reference case and prompts for Flash-Lite and Flash, with a fixed independently selected verifier. Run it only with owner approval, existing Vertex credentials and explicit `--live`, `--max-calls`, `--max-input-tokens`, `--max-output-tokens`, and `--verifier-model` values. The call and token limits are shared across both arms. The director stays scripted for the comparison. A call without measured usage keeps its reservation and has no reported token cost. Keep the report's mode and failure counts with any published summary.

## Release configuration

The accepted production release uses these Cloud Run environment variables.

| Variable | Release setting |
| --- | --- |
| `GOOGLE_CLOUD_PROJECT` | Authorized Vertex project ID |
| `PRETEXT_VERTEX_LOCATION` | `global` |
| `PRETEXT_V2_LIVE_CHARACTERS` | `1` |
| `PRETEXT_V2_LIVE_GENERATION` | `1` |
| `PRETEXT_V2_PREGENERATED_PATH` | Unset for fresh generation |

Use the code defaults by leaving per-role model and thinking overrides, interview timeout overrides, and shared overrides such as `PRETEXT_MODEL`, `PRETEXT_V2_VERIFIER_MODEL`, and `PRETEXT_CRITIC_MODEL` unset. Clear the equivalent `ALIBI_` variables from upgraded deployments. The architect uses Gemini 3.5 Flash with MINIMAL thinking. The writer, factual verifier, and critic use Flash with LOW thinking. The suspect and interview verifier use Flash with MINIMAL thinking, and the director uses Flash-Lite with MINIMAL thinking. The suspect, verifier, and overall interview deadlines are 18, 15, and 35 seconds. Generation uses the 135-second synchronous profile inside the 142-second route limit.

### Merge and deploy

1. Obtain the required GitHub review and owner authorization to merge and deploy. Check whether a Cloud Build or Developer Connect trigger watches `main`. A matching trigger can start a deployment as soon as the PR merges. Merge PR #68 into `main` once the deployment timing is authorized.
2. In the authorized Cloud Run project and region, choose continuous deployment with Developer Connect. Select `AroraS13/pretext` after the repository rename, or its current name `AroraS13/alibi` if the setup precedes the rename. Choose branch `main` and the root `Dockerfile`. Verify that Cloud Run, Cloud Build, Artifact Registry, Developer Connect, Vertex AI, and IAP APIs are available. Use an approved Cloud Run service account with `roles/aiplatform.user` or equivalent model invocation permission in the Vertex project. Cloud Run uses that service identity for ADC. [Continuous deployment](https://docs.cloud.google.com/run/docs/continuous-deployment) · [Vertex AI permissions](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/access-control)
3. Configure the root image's one-worker entrypoint, an instance maximum of one, and a 180-second request timeout. Cloud Run injects `PORT`. Enable IAP and grant access to the approved Columbia grader group or accounts. For the initial service smoke test, use the release environment above with both live flags set to `0`. [Cloud Run container contract](https://docs.cloud.google.com/run/docs/container-contract) · [Request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout) · [Cloud Run IAP](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run)
4. Confirm the ready revision was built from the merged commit. Verify that an unauthorized visitor is denied access and that an approved Columbia account can reach `/healthz` and complete the three grader walkthroughs. Apply the production live flags when authorized and check the launcher modes. Obtain a separate model-call budget before performing live interviews or generation. Record the verified grader URL in the README and the course submission.

### Bounded regression probes

With owner approval, run these checks against the release commit using the existing Vertex identity. Stop after this batch and review the redacted report before authorizing additional calls.

1. Run the relationship and invoice-confrontation probes. The two model arms share a hard cap of eight calls, 262,144 reserved input tokens and 4,352 reserved output tokens. Require first-person grounded dialogue with no new claim for the relationship, and verified voiced testimony for the invoice in the production Flash arm, falling back to canonical testimony only when voicing fails. Check provider categories and timeout boundaries on failures.

   ```sh
   uv run --offline --frozen python -m evaluation.v2_suspect_release_eval --live \
     --scenario crane_relationship --scenario crane_explicit_confrontation \
     --max-calls 8 --max-input-tokens 262144 --max-output-tokens 4352 \
     --verifier-model vertex_ai/gemini-3.5-flash
   ```

2. Generate one fresh mystery with the synchronous 135-second profile. Cap the run at 13 calls and 13,711,360 reserved tokens across the architect, writer, factual verifier and advisory critic. Require the generated result to pass compilation and factual verification, and record the critic’s outcome. Keep the artifact private and replay it with both live flags at `0` to solve both locks, explicitly obtain critical testimony, and file all three findings.

   ```sh
   umask 077
   pretext_release_case="$(mktemp -d)/case.json"
   uv run --offline --frozen python -m evaluation.v2_generation_eval --live \
     --samples 1 --max-calls 13 --max-tokens 13711360 --deadline 135 \
     --save-case "$pretext_release_case"
   ```

3. Record actual usage, elapsed time, provenance and whether the proof path completed. The token limits reserve the model’s full input allowance for each call with unknown usage. If the operator separately authorizes deployment, check `/healthz`, the authored launch, and IAP access from an approved grader account.

## Historical human playtest

A live playthrough of the authored case at `272c440` (editorial revision `b75997d`, then titled *The Widow’s Ruby*) took about an hour, including note-taking, retries and stress testing. Some actions failed and then succeeded on retry. The run did not capture per-turn timing, usage, or the causes of individual retries.

<details>
<summary>Observed dialogue and challenge failures (contains spoilers)</summary>

- The curator denied taking the 9:06 photo and noticing the clasp, then repeated his replica account when asked why he had lied.
- The investor accepted the study as his location instead of the music room, said he had faced the list instead of the study door, and suggested unsupported movement by the curator.
- The butler denied handing over the envelope. The collector gave a vague alibi.
- A challenge using the telephone slip alone did not communicate why the reference was insufficient.

</details>
