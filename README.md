# Pretext

Pretext is a detective game set at the Lorn Estate. Collect physical evidence, test suspects' accounts against the records, and make an accusation supported by the clues.

## Setup

Install Python and uv. From the repository root, run:

```sh
uv sync --locked
uv run uvicorn app:app --port 8000
```

Open http://127.0.0.1:8000 for the reference investigation. The game defaults to scripted interviews and director reactions and runs without model credentials. See the [playtest setup](docs/V2_PLAYTEST.md) and [API contracts](docs/V2_CONTRACTS.md).

The Python packages are `pretext/` and `pretext_agents/`. New configurations use `PRETEXT_` environment variables. Existing `ALIBI_` settings are read when the corresponding `PRETEXT_` setting is absent. The examples and deployment guide use the new names.

**Grader URL** · Pending the verified Cloud Run deployment and authorized Columbia access. Follow [deployment issue #12](https://github.com/AroraS13/alibi/issues/12).

## Three V2 grader walkthroughs

Each walkthrough starts from a fresh page at `/` and can run independently. For local reproduction from the repository root, start the server with both live flags off.

```sh
PRETEXT_V2_LIVE_CHARACTERS=0 PRETEXT_V2_LIVE_GENERATION=0 uv run uvicorn app:app --port 8000
```

1. **Unlock the cabinet recorder.** Choose **The Queen's Fare · authored investigation**, then **Start investigation**. In the gallery, select **Lantern cue sheet** and **Examine object**. In the security office, examine **Recorder legend**, then select the locked **Playback compartment**. Translate Crown, Boat, Widow using the legend, enter `683` and select **Try combination**. Select **Examine object**. The **Cabinet recorder strip** appears as collected evidence. The walkthrough contains a puzzle answer.
2. **Answer an accusation and confront a witness.** Start a new reference investigation. In the gallery, examine **Display cabinet**, **Lantern cue sheet**, **Opening photograph**, and **Jeweller’s invoice slip**. Open **Interview**. In **Guest accusations**, Beatrice Vale's account is labeled unverified. Select **Defer**, open **Your personal alibi**, and select **Offer personal alibi**. The accusation moves to the resolved record. Select Edwin Saye and ask “Who had access to the glass copy?” using **Ask without references**. His account of ordering the copy stays out of the casebook. Enter the question again, open **Present evidence**, select the invoice, and choose **Confront with selected references**. In scripted mode, Saye records the account. His interview record has two entries, and the casebook has one new statement.
3. **Open an offline sample and keep a casebook note.** Start **Offline sample · The Wren Clock**. Confirm the title and the **Offline sample** label. In **Explore**, select any unlocked gallery object and **Examine object**. Open **Casebook**, pin the collected record, write “Check how this record fits the opening,” and save the note. Switch to **Explore** and back. The pin and note should persist. This sample is compiled locally from an existing template. It demonstrates the case loop without model requests.

The interview form sends selected evidence or testimony only through **Confront with selected references**. **Ask without references** supports ordinary conversation and follow-ups on testimony already recorded. Live character failures can produce a labeled **Scripted recovery** with the same disclosure rules and a question ready to retry.

With approved live generation enabled, the launcher offers **AI mystery generation · experimental (live)**. A case that passes deterministic validation and factual verification is labeled **Live generation · experimental**. The independent critic’s advisory result appears in Agent View. Saved cases carry a **Factually verified case replay** label, and an exhausted launch opens **Authored fallback · The Queen's Fare**. See the [deployment settings and bounded release checks](docs/V2_PLAYTEST.md#release-configuration).

The final desktop and mobile browser checks covered both locks, explicit confrontation, the guest challenge, casebook persistence, accusation, and starting a fresh sample. The Cloud Run grader URL and an authorized Columbia account check are pending.

## Course concepts in V2

| Concept | Implementation |
| --- | --- |
| Structured output | `pretext_agents/v2_generation_draft.py` defines the typed mystery draft. `pretext_agents/v2_generation.py` runs the architect, writer, verifier and critic stages with structured schemas. `pretext/v2/contracts.py` defines the suspect decision, wording verdict, and director decision. |
| Run context and state | `pretext_agents/v2_critic.py` gives the critic a fresh game's actions and public observations. `pretext/v2/engine.py` owns evidence, revisions, testimony, event checkpoints, and final filing. `pretext_agents/v2_suspect.py` works from one witness's scoped snapshot. |
| Guardrails | `pretext_agents/v2_suspect.py` checks allowed output and `pretext_agents/v2_suspect_verifier.py` reviews wording independently. `pretext/v2/engine.py` checks gates, exact claim agreement and current revisions before recording canonical claims. `pretext_agents/v2_narrative_fidelity.py` checks the scope and factual fidelity of proposed narration. |
| Generator and independent critic | `pretext_agents/v2_generation.py` compiles the draft, verifies player-facing wording, and runs a separately scoped detective whose solution is advisory. `pretext_agents/v2_critic_review.py` checks proof and citations in the offline evaluation. |
| Offline evaluation | `evaluation/v2_generation_eval.py` exercises creative cases, rejection and revision with scripted transport. `evaluation/v2_suspect_offline.py` replays verifier fixtures for grounded dialogue, retractions, and adversarial assertions. |

## Evaluation

Run from the repository root after syncing the locked environment:

```sh
uv run --offline --frozen pytest -q
uv run --offline --frozen python -m evaluation.v2_generation_eval
uv run --offline --frozen python -m evaluation.v2_suspect_offline
uv run --offline --frozen python -m evaluation.v2_suspect_release_eval
```

### Offline and scripted results

The release checkout passed **316 pytest tests** before the rename and **317** after adding a compatibility check for environment settings. The scripted generation evaluator passed **8/8** checks, the scripted suspect verifier passed **16/16**, and the scripted suspect release comparison passed **16/16** across two arms. Desktop and mobile Chromium walkthroughs passed against the local scripted routes and the SDK-mocked app. These checks exercise the game and SDK enforcement with preset responses.

### Live Vertex results

The bounded character comparison used eight provider calls and reported **12,249 input tokens** and **438 output tokens**. Production Gemini 3.5 Flash gave Edwin a first-person relationship reply and recorded his invoice testimony with verified provenance in **3.084 s** and **3.082 s** respectively. The Flash-Lite comparison arm gave one verified reply and one scripted recovery after a verifier guardrail rejection. The release scorer now accepts the eligible dossier fact that grounded the production Flash relationship reply.

On commit `36d9898`, **all three live generation samples passed compilation and factual verification**. All used the global Gemini 3.5 Flash endpoint with MINIMAL thinking for the architect and LOW for the writer, factual verifier, and critic.

| Mystery | Editorial result | Independent critic | Live calls | Input tokens | Output tokens | Latency | Estimated cost |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| The Golden Sextant Legacy | 13 edits reverted to the audited compiler text | Call cap blocked the verdict request | 10 | 34,638 | 8,479 | 43.900 s | $0.1283 |
| The Disputed Legacy of the Gilt Chronometer | 8 edits retained | Provider timeout during investigation | 6 | 12,184 | 3,452 | 45.161 s | $0.0493 |
| The Disputed Lorn Seal | Audited compiler text after writer timeout | Provider timeout on the first critic call | 5 | 4,790 | 1,528 | 82.256 s | $0.0209 |
| **Total** | | **0 final verdicts** | **21** | **51,612** | **13,459** | **45.161 s median** | **$0.1985** |

**Independent critic accuracy remains unmeasured.** The advisory critic produced zero final verdicts. All three private artifacts completed a separate offline proof walkthrough. Each run solved both puzzles from visible clues, collected all 14 records, obtained all four essential statements through explicit presentation, passed five gate checks, and filed a fully supported correct accusation scoring **3/3**. The artifacts contain spoilers and are kept privately.

The reported-token estimate averaged **$0.0662 per generation sample**. It uses global standard Vertex rates of **$1.50 per million uncached input tokens** and **$9.00 per million output tokens**, including reasoning. The SDK reported zero cached input tokens. Four timed-out calls returned no usage and are excluded from the estimate. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3)

The student-authored `DESIGN.md` and the real `submission.json` are separate submission requirements. The example JSON contains placeholders. [Submission issue #14](https://github.com/AroraS13/alibi/issues/14)
