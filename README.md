# Alibi

Alibi is a detective game set at Blackwood Manor. Collect physical evidence, test suspects' accounts against the records, and make an accusation supported by the clues.

## Setup

Install Python and uv. From the repository root, run:

```sh
uv sync --locked
uv run uvicorn app:app --port 8000
```

Open http://127.0.0.1:8000 for the V2 reference investigation. Open http://127.0.0.1:8000/v1 for the earlier game. Both handcrafted cases run without model credentials. V2 defaults to scripted interviews and director reactions; opt-in live character mode is available. See [V2 playtest setup](docs/V2_PLAYTEST.md). See [the handoff](docs/HANDOFF.md) and [the API contracts](docs/CONTRACTS.md) for the development and testing setup.

**Grader URL** · Pending the verified Cloud Run deployment and authorized Columbia access. Follow [deployment issue #12](https://github.com/AroraS13/alibi/issues/12).

## V2 grader walkthroughs

Start each task from a fresh page at `/`. **The Widow’s Ruby** is the authored reference case and the focus of the release. Task 1 and the scripted rehearsal for Task 2 work on the published baseline. Verify the live conversation, Agent view, and optional generation on the deployed release before using them for grading.

1. **Unlock the cabinet recorder.** Choose **Reference case**, then **Start investigation**. In the gallery, select **Lantern cue sheet** and **Examine object**. In the security office, examine **Recorder legend**, then select the locked **Playback compartment**. Translate Crown, Boat, Widow using the legend, enter `683`, and choose **Try combination**. Examine the compartment. The **Cabinet recorder strip** appears as collected evidence. This walkthrough includes a puzzle answer.
2. **Ask a witness a free-form question and test disclosure.** Start **The Widow’s Ruby** with live characters enabled on the authorized release. Open **Interview**, choose Edward Crane, and ask in your own words what work brought him to Blackwood. Ask how the replica was prepared. Return to the gallery and examine **Jeweller’s invoice slip**, then ask again or present the invoice explicitly. Expect an in-character reply and, once its gate is met, a grounded account of ordering the copy. Confirm the claim is recorded once and visible in Crane’s own history. With the release’s **Agent view** enabled, check that it shows the stages that actually ran. A labeled recovery or retry is a separate outcome; record it as such. The local Ruby comparison exercised two of four characters. Final controls and human elapsed time still require release verification.
3. **Check the source of an optional generation run.** On an authorized release with **AI-generated mystery** enabled, start a fresh attempt. If it passes review, the game identifies the accepted generated case and provides a redacted trace. If the attempt fails, it opens the playable **Handcrafted fallback** and identifies it as such. An accepted stored replay must show historical provenance. An **Offline sample** compiles locally and involves no generation request. If live generation is disabled or not within the approved time or budget, use an offline sample for the rehearsal. That rehearses the playable case and source label.

### Scripted rehearsal and timings

Start from the repository root with both live flags off:

```sh
ALIBI_V2_LIVE_CHARACTERS=0 ALIBI_V2_LIVE_GENERATION=0 uv run uvicorn app:app --port 8000
```

- **Reference lock:** follow task 1.
- **Scripted interview:** start a new reference case. Examine **Display cabinet**, **Lantern cue sheet**, **Opening photograph** and **Jeweller’s invoice slip**. In **Interview**, defer Evelyn’s accusation, then respond with **Offer personal alibi** under **Your personal alibi**. Select Crane, present the invoice, ask “Who had access to the glass copy on this invoice?” and choose **Confront with selected references**. Crane gives the authored account, and Wells’s history stays empty.
- **Offline sample:** choose **Offline sample · The Wren Clock** and check the source and title. Examine an unlocked gallery item. In **Casebook**, pin the record, save a short note, then leave and return to verify persistence.

All three rehearsals passed through real local routes in automated Chromium at `c34a54d`. The lock took **0.98 s**, the scripted interview and accusation **0.82 s**, and the offline sample and casebook **0.38 s**. The offline generation endpoint also returned the authored reference case with `source: fallback` and a redacted unavailable event. These measurements describe automation with both live flags off. Record three separate human walkthrough times on the authorized deployed build. The full human playtest took about an hour with notes, retries and stress testing. [Final sprint observations](docs/V2_FINAL_SPRINT.md)

## Course concepts in V2

| Concept | Implementation |
| --- | --- |
| Structured output | `alibi_agents/v2_generation_draft.py` defines the typed mystery draft. `alibi_agents/v2_generation.py` runs the architect, writer, verifier and critic stages with structured schemas. `alibi/v2/contracts.py` defines the suspect decision, wording verdict, and director decision. |
| Run context and state | `alibi_agents/v2_critic.py` gives the critic a fresh game's actions and public observations. `alibi/v2/engine.py` owns evidence, revisions, testimony, event checkpoints, and final filing. `alibi_agents/v2_suspect.py` works from one witness's scoped snapshot. |
| Guardrails | `alibi_agents/v2_suspect.py` checks allowed output and `alibi_agents/v2_suspect_verifier.py` reviews wording independently. `alibi/v2/engine.py` checks gates, exact claim agreement and current revisions before recording canonical claims. `alibi_agents/v2_narrative_fidelity.py` checks the scope and factual fidelity of proposed narration. |
| Generator and independent critic | `alibi_agents/v2_generation.py` compiles the draft, verifies player-facing wording, and runs a separately scoped detective. `alibi_agents/v2_critic_review.py` checks the actual filing and acquired proof against the private case before accepting a candidate. |
| Offline evaluation | `evaluation/v2_generation_eval.py` exercises creative cases, rejection and revision with scripted transport. `evaluation/v2_suspect_offline.py` replays verifier fixtures for grounded dialogue, retractions, and adversarial assertions. |

## Evaluation

Run from the repository root after syncing the locked environment:

```sh
uv run --offline --frozen pytest -q
uv run --offline --frozen python -m evaluation.v2_generation_eval
uv run --offline --frozen python -m evaluation.v2_suspect_offline
```

### Offline results

At `4bb784b`, all **256 tests** passed in **6.63 s**. The V2 generation evaluation passed **8/8** scripted checks, including two creative premises, fidelity revision, contradictory evidence, and unearned proof followed by timeout. The V2 suspect verifier passed **16/16** scripted checks covering ordinary conversation, false admissions, retractions, and injection. These tests exercise the SDK and enforcement paths with predetermined model replies. They do not measure live model quality or billed tokens.

The published release baseline `c34a54d` passed **271 offline tests in 7.05 s**, all **8/8** V2 generation checks, and **16/16** scripted wording checks. Desktop and mobile real-route regressions are recorded in the character integration PR. The 23 successful scripted interviews had combined suspect/verifier latency of 3 ms p50 and 5 ms p95; these are local mock timings, not live model latency. [Character integration PR](https://github.com/AroraS13/alibi/pull/50). Re-run the consolidated checkout before release.

### Live observations

- **V2 generation.** The first bounded run started one architect request and reached its deadline after 14.003 seconds. It returned the authored fallback without usage. The second run compiled and revised a case, then Vertex rejected a verifier request with HTTP 400. A later critic run reported invalid output. The Glassmaker’s Ledger passed factual review and failed independent detective acceptance. The release plan makes generation experimental and prioritizes the authored reference. No accepted live creative release case or enough billable usage to calculate cost is recorded. [First trial](https://github.com/AroraS13/alibi/pull/42) · [Second trial](https://github.com/AroraS13/alibi/pull/43) · [Critic follow-up](https://github.com/AroraS13/alibi/pull/47) · [Release decision](docs/V2_RELEASE_REFACTOR.md)
- **V2 characters.** A human completed the reference case with live characters and reported unsupported dialogue, slow requests and intermittent retry failures. Per-turn timings and usage were not captured. [Final sprint observations](docs/V2_FINAL_SPRINT.md)
- **V2 Ruby comparison, December 7.** An approved run compared Gemini 3.5 Flash-Lite and Flash with a fixed Flash verifier through the local V2 API. The director was scripted. Three verified turns took **2.31–4.03 s**. One Flash suspect request timed out and returned a labeled canonical response after **11.07 s**, with no usage for the timed-out request. Its retained reservation caused the remaining 12 probes to stop at the approved input budget. Only Crane and Wells were reached. This small run does not validate all four live dossiers or establish a model preference.

  Six of the seven requests reported usage:

  | Configured Vertex model | Reported input tokens | Reported output tokens | List-rate estimate |
  | --- | ---: | ---: | ---: |
  | Gemini 3.5 Flash-Lite | 3,433 | 128 | $0.00135 |
  | Gemini 3.5 Flash, including verifier calls | 4,923 | 140 | $0.00864 |
  | **Reported total** | **8,356** | **268** | **$0.00999** |

  Estimates use the global standard uncached list rates for SDK-reported usage. Actual charges, cached token splits, and the timed-out request’s usage are unknown. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3) · [Character comparison PR](https://github.com/AroraS13/alibi/pull/56)

- **Historical V1.** One live generation evaluation succeeded, another playtest request timed out, and 5 of 6 suspect scenarios passed. Those results describe the archived V1 build. [V1 integration PR](https://github.com/AroraS13/alibi/pull/21) · [V1 archive](https://github.com/AroraS13/alibi/tree/archive/v1-verified)

For the release run, use the exact configured model ID and collect latency, outcomes, and actual usage for each role under an approved budget. Compute cost separately for uncached input, cached input and output where those counts are available. Report calls that returned no usage separately. [V2 generation evaluation runbook](evaluation/v2_generation_notes.md)

For the default global standard models, the published USD rates checked December 5, 2026, are below. Recheck the configured model, region, and billing tier at run time. Text output includes reasoning where billed. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3)

| Model | Uncached input / 1M | Cached input / 1M | Text output / 1M |
| --- | ---: | ---: | ---: |
| Gemini 3.5 Flash-Lite | $0.30 | $0.03 | $2.50 |
| Gemini 3.5 Flash | $1.50 | $0.15 | $9.00 |

The student-authored `DESIGN.md` and the real `submission.json` are separate submission requirements. The example JSON contains placeholders.
