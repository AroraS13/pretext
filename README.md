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

The final stabilization checkout passes **352 pytest tests**. The scripted generation evaluator passes **8/8** checks, the scripted suspect verifier **16/16**, and the scripted suspect release comparison **16/16**. The optional Playwright browser scripts were not run because Playwright is not installed here, and the frontend is unchanged. The release checkout earlier passed **316 pytest tests** before the rename and **317** after adding a compatibility check for environment settings. At that release the scripted evaluators passed with the same counts, and desktop and mobile Chromium walkthroughs passed against the local scripted routes and the SDK-mocked app. These checks exercise the game and SDK enforcement with preset responses.

### Live Vertex results

#### Character interviews (final stabilization)

These are three single eight-turn conversations with Edwin Saye in *The Queen's Fare*. They used Gemini 3.5 Flash with MINIMAL thinking on the global endpoint and a scripted director. Each ran once with its own request cap, and none was repeated or selected after the fact. The questions were identical: role, two questions about the replica before any evidence, an ordinary question after collecting the invoice, an invoice confrontation, a follow-up, a false-premise question about Beatrice, and a relationship question.

| | Verified, no retry (cap 15) | Unverified, suspect retry (cap 12, **not shipped**) | **Final: verified, one bounded timeout retry (cap 20)** |
| --- | ---: | ---: | ---: |
| Model dialogue shown | 3/8 | 7/8 | **6/8, all verified** |
| Scripted recoveries | 5/8 | 1/8 | **2/8** |
| Timed-out requests | 4/14 | 3/10 | **1/17** |
| Retries (rescued) | none | 2 (1) | **1 (1)** |
| Latency per turn, median / max | about 15 s / 24.6 s | 3.7 s / 17.1 s | **3.9 s / 8.2 s** |
| Material factual errors displayed | none, but rejected drafts implied denials | 3 (two false denials, one wrong location for the original necklace) | **0 material, 1 moderate** |
| Testimony recorded | `curator_copy` | `curator_copy` | **`curator_copy`, turn 5 only** |

In the final run the invoice confrontation (turn 5) was voiced and verified in 3.4 s and recorded the authored `curator_copy` claim. The follow-up recalled it without a new record. Nothing gated was disclosed before its gate. The 8 turns used 17 requests, about 22.4K input and 0.9K output tokens.

**Limitations.**
- **Sample size.** Each run is one eight-turn session with one suspect in one case. The three runs differ in code, prompts and time of day, so the comparison is directional and not statistical.
- **Factual grounding is not guaranteed.** The wording verifier is itself an LLM and was inconsistent. In the final run it approved Edwin's turn 4 reply, "nor do my own records or findings contain any information regarding its creation", although Edwin ordered the copy. It rejected two milder withholding drafts on turns 2 and 3. Small embellishments also pass (for example, the copy "was meant to stay there"). Recorded testimony is always the authored claim and proof depends only on recorded claims, so solvability is unaffected, but displayed dialogue can still mislead a player.
- **Scripted recoveries remain visible.** Turns 2 and 3 fell back to the same authored line, "Show me what you're working from." A suspect call that fails after its retry still falls back to the question-matched authored line or a generic deflection, and suspect timeouts are not rescued by the verifier.
- **Provider variability.** Timeout rates of 29%, 30% and 6% across the runs show large swings on the global endpoint. Do not assume the final run's low rate. One bounded retry per stage (first attempts capped at 8 s and 6 s inside the 18 s and 15 s stage deadlines) rescued the one stall observed.
- **Unverified dialogue was rejected.** It was faster and more fluent, but it displayed false denials, so the experiment was removed from the codebase.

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
