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

## Three V2 grader walkthroughs

Start each walkthrough from a fresh page at `/`. **The Widow’s Ruby** is the authored reference case. For the local rehearsal, start the server from the repository root with both live flags off.

```sh
ALIBI_V2_LIVE_CHARACTERS=0 ALIBI_V2_LIVE_GENERATION=0 uv run uvicorn app:app --port 8000
```

1. **Unlock the cabinet recorder.** Choose **Reference case**, then **Start investigation**. In the gallery, select **Lantern cue sheet** and **Examine object**. In the security office, examine **Recorder legend**, then select the locked **Playback compartment**. Translate Crown, Boat, Widow using the legend, enter `683` and select **Try combination**. Select **Examine object**. The **Cabinet recorder strip** appears as collected evidence. The walkthrough contains a puzzle answer.
2. **Ask a free-form question, unlock testimony, and inspect Agent view.** On the approved release with live characters enabled, start **Reference case**. In **Interview**, select Edward Crane, ask in your own words how he knows Mercer, and select **Ask question**. Ask who arranged for the copy before collecting the invoice. Check for a grounded opening reply with the gated claim withheld. In **Explore**, examine **Display cabinet**, **Lantern cue sheet**, **Opening photograph**, and **Jeweller’s invoice slip**. Return to **Interview**. If Evelyn Ashford raises an accusation, select **Defer**, open **Your personal alibi**, and select **Offer personal alibi** to resolve it. Select Crane, ask the copy question again in your own words, open **Present evidence**, select the invoice, and choose **Confront with selected references**. Confirm Crane describes ordering the copy and the casebook records that statement once. Open **Agent view** to inspect **Agent activity**. Check the **Character agent**, **Wording verifier**, and **Game state** stages that ran. Expand **Execution details** on the recording step to see **Player question** and **Recorded testimony**. Record any timeout, rejection, or deterministic recovery shown in activity.
3. **Check the case source and save a casebook note.** For the independent offline path, start **Offline sample · The Wren Clock** and confirm the title and **Offline sample** label. In **Explore**, select any unlocked gallery object and **Examine object**. Open **Casebook**, pin the collected record, write “Check how this record fits the opening,” and save the note. Switch to **Explore** and back to verify the pin and note persist. The sample compiles locally without model requests.

For an approved live generation check, select **AI mystery generation · experimental (live)** when available. A case that passes review shows **Live generation · experimental** in the source display. A failed attempt opens the playable reference case with **Handcrafted fallback** and an explanatory notice. Where a verified replay is configured, **Accepted generated case replay · no live generation** loads it and shows historical activity. Use the offline sample whenever the live option is disabled or outside the approved budget.

### Scripted rehearsal and timings

For task 2 with both live flags off, start a new **Reference case** and collect the four gallery records before opening **Interview**. Resolve Evelyn’s accusation, select Crane, enter “Who had access to the glass copy on this invoice?”, present the invoice, and choose **Confront with selected references**. Confirm Crane’s interview record has one entry and Wells’s is empty. In **Agent view**, verify **Scripted** activity and the recording step’s question and testimony.

At `fa63f98`, automated Chromium took **1.11 s** for the reference lock, **0.97 s** for the scripted confrontation and Agent view, and **0.38 s** for the offline sample and note on mobile. The offline generation route also returned the labeled reference fallback and a redacted unavailable event. Confirm grader access and record three human times on the deployed build before submission. A separate full human playtest took about an hour with notes, retries, and stress testing. [Final sprint observations](docs/V2_FINAL_SPRINT.md)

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

The integrated release at `fa63f98` passed **324 offline tests in 9.27 s**, **8/8** generation checks, and **16/16** scripted wording checks. The earlier reference integration at `c34a54d` recorded 23 successful scripted interviews with combined suspect and verifier timings of 3 ms p50 and 5 ms p95. [Character integration PR](https://github.com/AroraS13/alibi/pull/50)

### Live observations

- **V2 generation.** The first bounded run started one architect request and reached its deadline after 14.003 seconds. It returned the authored fallback without usage. The second run compiled and revised a case, then Vertex rejected a verifier request with HTTP 400. A later critic run reported invalid output. The reports do not provide a verified accepted live case or enough billing data to calculate cost. [First trial](https://github.com/AroraS13/alibi/pull/42) · [Second trial](https://github.com/AroraS13/alibi/pull/43) · [Critic follow-up](https://github.com/AroraS13/alibi/pull/47)
- **V2 characters.** A human completed the reference case with live characters and reported unsupported dialogue, slow requests and intermittent retry failures. Per-turn timings and usage were not captured. [Final sprint observations](docs/V2_FINAL_SPRINT.md)
- **V2 Ruby comparison, December 7.** The local V2 API compared Gemini 3.5 Flash-Lite and Flash with a fixed Flash verifier and scripted director. Three verified turns took **2.31–4.03 s**. One Flash timeout recovered with canonical testimony after **11.07 s**. The timed-out call returned no usage and retained its full input reservation. The initial run reached Crane and Wells.

  | Configured Vertex model | Reported input tokens | Reported output tokens | List-rate estimate |
  | --- | ---: | ---: | ---: |
  | Gemini 3.5 Flash-Lite | 3,433 | 128 | $0.00135 |
  | Gemini 3.5 Flash, including verifier calls | 4,923 | 140 | $0.00864 |
  | **Reported total (six of seven attempts)** | **8,356** | **268** | **$0.00999** |

  The estimate applies global standard uncached list rates to SDK-reported usage. Actual charges, cached token splits, and the timed-out call’s usage are unknown. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3) · [Character comparison PR](https://github.com/AroraS13/alibi/pull/56)

  The approved follow-up selected Mercer’s timeline, Ashford’s progression and Crane’s explicit confrontation. Both Mercer attempts stopped during Google credential refresh and produced recovery replies in **0.26–0.41 s** with no reported model usage. The two retained input reservations left insufficient room for another paired turn, so the evaluator skipped the remaining ten probes. Live quality for Mercer and Ashford and a model preference remain unverified. [Follow-up on issue #51](https://github.com/AroraS13/alibi/issues/51)

- **Historical V1.** One live generation evaluation succeeded, another playtest request timed out, and 5 of 6 suspect scenarios passed. Those results describe the archived V1 build. [V1 integration PR](https://github.com/AroraS13/alibi/pull/21) · [V1 archive](https://github.com/AroraS13/alibi/tree/archive/v1-verified)

For the release run, use the exact configured model ID and collect latency, outcomes, and actual usage for each role under an approved budget. Compute cost separately for uncached input, cached input and output where those counts are available. Report calls that returned no usage separately. [V2 generation evaluation runbook](evaluation/v2_generation_notes.md)

For the default global standard models, the published USD rates checked December 5, 2026, are below. Recheck the configured model, region, and billing tier at run time. Text output includes reasoning where billed. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3)

| Model | Uncached input / 1M | Cached input / 1M | Text output / 1M |
| --- | ---: | ---: | ---: |
| Gemini 3.5 Flash-Lite | $0.30 | $0.03 | $2.50 |
| Gemini 3.5 Flash | $1.50 | $0.15 | $9.00 |

The student-authored `DESIGN.md` and the real `submission.json` are separate submission requirements. The example JSON contains placeholders.
