# Pretext

Pretext is a detective game set at the Lorn Estate. Collect physical evidence, test suspects' accounts against the records, and make an accusation supported by the clues.

## Setup

Install Python and uv. From the repository root, run:

```sh
uv sync --locked
uv run uvicorn app:app --port 8000
```

Open http://127.0.0.1:8000 for the reference investigation. The game defaults to scripted interviews and director reactions and runs without model credentials. See the [playtest setup](docs/V2_PLAYTEST.md) and [API contracts](docs/V2_CONTRACTS.md).

**Grader URL** · Pending the verified Cloud Run deployment and authorized Columbia access. Follow [deployment issue #12](https://github.com/AroraS13/alibi/issues/12).

## Three V2 grader walkthroughs

Each walkthrough starts from a fresh page at `/` and can run independently. For local reproduction from the repository root, start the server with both live flags off.

```sh
ALIBI_V2_LIVE_CHARACTERS=0 ALIBI_V2_LIVE_GENERATION=0 uv run uvicorn app:app --port 8000
```

1. **Unlock the cabinet recorder.** Choose **The Queen's Fare · authored investigation**, then **Start investigation**. In the gallery, select **Lantern cue sheet** and **Examine object**. In the security office, examine **Recorder legend**, then select the locked **Playback compartment**. Translate Crown, Boat, Widow using the legend, enter `683` and select **Try combination**. Select **Examine object**. The **Cabinet recorder strip** appears as collected evidence. The walkthrough contains a puzzle answer.
2. **Answer an accusation and confront a witness.** Start a new reference investigation. In the gallery, examine **Display cabinet**, **Lantern cue sheet**, **Opening photograph**, and **Jeweller’s invoice slip**. Open **Interview**. In **Guest accusations**, Beatrice Vale's account is labeled unverified. Select **Defer**, open **Your personal alibi**, and select **Offer personal alibi**. The accusation moves to the resolved record. Select Edwin Saye, enter “Who had access to the glass copy on this invoice?”, open **Present evidence**, select the invoice, and choose **Confront with selected references**. In scripted mode, Saye records an account of ordering the copy. Check that his interview record has one entry and that Fenn's record is empty.
3. **Open an offline sample and keep a casebook note.** Start **Offline sample · The Wren Clock**. Confirm the title and the **Offline sample** label. In **Explore**, select any unlocked gallery object and **Examine object**. Open **Casebook**, pin the collected record, write “Check how this record fits the opening,” and save the note. Switch to **Explore** and back. The pin and note should persist. This sample is compiled locally from an existing template. It demonstrates the case loop without model requests.

The interview form sends selected evidence or testimony only through **Confront with selected references**. **Ask without references** supports ordinary conversation and follow-ups on testimony already recorded. Live character failures can produce a labeled **Scripted recovery** with the same disclosure rules and a question ready to retry.

With approved live generation enabled, the launcher offers **AI mystery generation · experimental (live)**. A case that passes deterministic validation and factual verification is labeled **Live generation · experimental**. The independent critic’s advisory result appears in Agent View. Saved cases carry a **Factually verified case replay** label, and an exhausted launch opens **Authored fallback · The Queen's Fare**. See the [deployment settings and bounded release checks](docs/V2_PLAYTEST.md#release-configuration).

All three walkthroughs passed in local Chromium against the real routes at `4bb784b`, with the reference director and interviews scripted. Automated times were **1.03 s**, **0.81 s**, and **0.40 s** respectively. The offline generation endpoint also returned the labeled reference fallback. Confirm grader access and time three human walkthroughs on the deployed build before submission. A separate full human playtest took about an hour with notes, retries, and stress testing. [Historical observations](docs/V2_PLAYTEST.md#historical-human-playtest)

## Course concepts in V2

| Concept | Implementation |
| --- | --- |
| Structured output | `alibi_agents/v2_generation_draft.py` defines the typed mystery draft. `alibi_agents/v2_generation.py` runs the architect, writer, verifier and critic stages with structured schemas. `alibi/v2/contracts.py` defines the suspect decision, wording verdict, and director decision. |
| Run context and state | `alibi_agents/v2_critic.py` gives the critic a fresh game's actions and public observations. `alibi/v2/engine.py` owns evidence, revisions, testimony, event checkpoints, and final filing. `alibi_agents/v2_suspect.py` works from one witness's scoped snapshot. |
| Guardrails | `alibi_agents/v2_suspect.py` checks allowed output and `alibi_agents/v2_suspect_verifier.py` reviews wording independently. `alibi/v2/engine.py` checks gates, exact claim agreement and current revisions before recording canonical claims. `alibi_agents/v2_narrative_fidelity.py` checks the scope and factual fidelity of proposed narration. |
| Generator and independent critic | `alibi_agents/v2_generation.py` compiles the draft, verifies player-facing wording, and runs a separately scoped detective whose solution is advisory. `alibi_agents/v2_critic_review.py` checks proof and citations in the offline evaluation. |
| Offline evaluation | `evaluation/v2_generation_eval.py` exercises creative cases, rejection and revision with scripted transport. `evaluation/v2_suspect_offline.py` replays verifier fixtures for grounded dialogue, retractions, and adversarial assertions. |

## Evaluation

Run from the repository root after syncing the locked environment:

```sh
uv run --offline --frozen pytest -q
uv run --offline --frozen python -m evaluation.v2_generation_eval
uv run --offline --frozen python -m evaluation.v2_suspect_offline
uv run --offline --frozen python -m evaluation.v2_suspect_release_eval
```

### Offline results

At `4bb784b`, all **256 tests** passed in **6.63 s**. The V2 generation evaluation passed **8/8** scripted checks, including two creative premises, fidelity revision, contradictory evidence, and unearned proof followed by timeout. The V2 suspect verifier passed **16/16** scripted checks covering ordinary conversation, false admissions, retractions, and injection. These tests exercise the SDK and enforcement paths with predetermined model replies. They do not measure live model quality or billed tokens.

On the combined gameplay, generation, interview and character implementation, PR #50 reports **271 passing offline tests** and desktop/mobile real-route Chromium regressions. The 23 successful scripted interviews had combined suspect/verifier latency of 3 ms p50 and 5 ms p95; these are local mock timings, not live model latency. [Character integration PR](https://github.com/AroraS13/alibi/pull/50). Re-run the consolidated checkout before release.

### Live observations

- **V2 generation.** The first bounded run started one architect request and reached its deadline after 14.003 seconds. It returned the authored fallback without usage. The second run compiled and revised a case, then Vertex rejected a verifier request with HTTP 400. A later critic run reported invalid output. The reports do not provide a verified accepted live case or enough billing data to calculate cost. [First trial](https://github.com/AroraS13/alibi/pull/42) · [Second trial](https://github.com/AroraS13/alibi/pull/43) · [Critic follow-up](https://github.com/AroraS13/alibi/pull/47)
- **V2 characters.** A human completed the reference case with live characters and reported unsupported dialogue, slow requests and intermittent retry failures. Per-turn timings and usage were not captured. [Historical observations](docs/V2_PLAYTEST.md#historical-human-playtest)
- **Historical V1.** The first live generation probe stopped during local parameter validation. One later live generation evaluation succeeded, another playtest request timed out, and 5 of 6 suspect scenarios passed. Those results describe the archived V1 build. [V1 integration PR](https://github.com/AroraS13/alibi/pull/21) · [V1 archive](https://github.com/AroraS13/alibi/tree/archive/v1-verified)

For the release run, use the exact configured model ID and collect latency, outcomes, and actual usage for each role under an approved budget. Compute cost separately for uncached input, cached input and output where those counts are available. Report calls that returned no usage separately. [V2 generation evaluation runbook](evaluation/v2_generation_notes.md)

For the default global standard models, the published USD rates checked December 5, 2026, are below. Recheck the configured model, region, and billing tier at run time. Text output includes reasoning where billed. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3)

| Model | Uncached input / 1M | Cached input / 1M | Text output / 1M |
| --- | ---: | ---: | ---: |
| Gemini 3.5 Flash-Lite | $0.30 | $0.03 | $2.50 |
| Gemini 3.5 Flash | $1.50 | $0.15 | $9.00 |

The student-authored `DESIGN.md` and the real `submission.json` are separate submission requirements. The example JSON contains placeholders. [Submission issue #14](https://github.com/AroraS13/alibi/issues/14)
