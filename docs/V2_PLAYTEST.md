# Pretext deployment and playtest guide

## Local smoke test

Install the locked dependencies with `uv sync --locked`. Use the authored game or an offline sample at `http://127.0.0.1:8878/` and follow the [grader walkthroughs](../README.md).

```sh
PRETEXT_V2_LIVE_CHARACTERS=0 PRETEXT_V2_LIVE_GENERATION=0 \
  uv run uvicorn app:app --host 127.0.0.1 --port 8878 --no-access-log
```

For the desktop and mobile replay, run Chrome headless with a fresh temporary profile and `--remote-debugging-port=9339`.

```sh
PRETEXT_UI_URL=http://127.0.0.1:8878 node tests/test_v2_case_ui.mjs
```

To exercise the real character adapters with mocked SDK responses, start the test app in another terminal.

```sh
PRETEXT_V2_LIVE_CHARACTERS=1 PRETEXT_V2_LIVE_GENERATION=0 \
  uv run python -m uvicorn v2_playtest_mock_app:app --app-dir tests \
  --host 127.0.0.1 --port 8879 --no-access-log
```

```sh
PRETEXT_UI_URL=http://127.0.0.1:8879 PRETEXT_UI_LIVE_MOCK=1 node tests/test_v2_case_ui.mjs
```

See the [evaluation commands and results](../evaluation/README.md) for test coverage. For a human playtest, use a fresh player and keep private fixtures closed. Record unclear next steps, interview failures, evidence presentation, and whether the final accusation felt supported.

## Cloud Run setup

After review and owner authorization, confirm whether a trigger watches `main`, since merging can start a deployment. Configure Developer Connect for `AroraS13/alibi`, branch `main`, and the root [Dockerfile](../Dockerfile). Enable the required Cloud Run, Cloud Build, Artifact Registry, Developer Connect, Vertex AI and IAP services in the authorized project. Use a service account with the approved Vertex invocation permission, such as `roles/aiplatform.user`. Cloud Run supplies credentials through service identity. [Continuous deployment](https://docs.cloud.google.com/run/docs/continuous-deployment) · [Vertex permissions](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/access-control)

Cloud Run injects `PORT`. Keep the image’s one-worker entrypoint, set the service to at most one instance, and allow a 180-second request timeout. Enable IAP and grant access to the approved Columbia grader identities. [Container contract](https://docs.cloud.google.com/run/docs/container-contract) · [Request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout) · [Cloud Run IAP](https://docs.cloud.google.com/run/docs/configuring/identity-aware-proxy-cloud-run)

| Setting | Value |
| --- | --- |
| `GOOGLE_CLOUD_PROJECT` | Authorized Vertex project ID |
| `PRETEXT_VERTEX_LOCATION` | `global` |
| `PRETEXT_V2_LIVE_CHARACTERS` | `0` for smoke testing, `1` for approved release |
| `PRETEXT_V2_LIVE_GENERATION` | `0` for smoke testing, `1` for approved release |
| `PRETEXT_V2_PREGENERATED_PATH` | Unset for fresh generation |

Use [code model defaults](../pretext_agents/model.py) by leaving model, thinking and timeout overrides unset, including legacy aliases. The architect uses Flash with MINIMAL thinking. The writer, factual verifier and critic use Flash with LOW thinking. Character roles use Flash-Lite with MINIMAL thinking.

Confirm the ready revision matches the authorized commit. Check that an unauthorized visitor is denied access and that an approved grader can reach `/healthz` and complete all three walkthroughs with live flags off. Apply approved release settings and confirm launcher modes. Update the README placeholder and the submission URL only after verifying grader access. [Submission template](../submission.example.json)

## Private diagnostics and live checks

Use existing local Application Default Credentials for any authorized live probe. Obtain a separate call and token budget before paid requests. Keep access logs off for gameplay, use the redacted stage logger `pretext_agents.v2_suspect_runtime`, and use `PRETEXT_V2_INTERVIEW_DIAGNOSTICS=1` with the `pretext.v2.interview_diagnostics` logger only for private local traces. The opt-in logs contain case text. The [evaluation guide](../evaluation/README.md) lists the bounded tools.
