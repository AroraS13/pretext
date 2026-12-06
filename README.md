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

## Three provisional grader walkthroughs

Use `/v1` for these walkthroughs. They exercise the verified V1 engine and UI. Each starts from a fresh page. Task 1 contains the starter solution.

1. **Solve the starter case.** Select **Start investigation** and inspect **Display case** in the **Exhibition Gallery**. Inspect **Catalog card** in the **Library** and **Register** in the **Security Office**. In the **Private Study**, open the **Safe** dial, enter `731` and select **Try combination**, then inspect the unlocked safe. Open **Make an accusation**, select Edward Crane and cite the Exhibition report, Credential register and Sealed corridor report. Select **File accusation**. The case should close as solved and explain why both lists point to Crane.
2. **Confront a suspect and check memory.** Start a fresh investigation and inspect the **Register** in the **Security Office**. In **Interrogation**, select Edward Crane, check **Credential register**, enter “Was your credential active at 9:12 PM?” and select **Confront with evidence**. The expected statement is “The register is accurate. My credential was active at that time.” Ask “Do you stand by your previous admission?” using **Ask question** without evidence. Confirm both turns stay in Crane's own history when you switch to Evelyn Ashford and back. Live model choices can vary, and an error leaves the interview retryable.
3. **Generate a case and check its source.** Select **Generate new case**. The V1 button still includes “not connected,” but it calls the generation route. A reviewed case displays **Generated case**. Open **Generation trace (redacted)** to see the critic’s review pass. A failed run displays **Starter fallback** and opens the playable starter. Solve the returned case as in task 1 using its own catalog number and the suspect named in both reports. Cite the three collected reports when filing.

On December 6, the automated local Chromium preview completed the starter solve in 1.88 s, the interrogation check in 0.42 s and the generated solve in 0.95 s. A simulated provider failure displayed the starter fallback in 0.09 s. These timings use scripted model responses. Verify the walkthroughs and human timing against the final deployed build. The V2 flagship is integrated; these V1 walkthroughs are historical provisional examples, not final grader instructions. Issue #13 remains open for V2 tasks and deployment verification.

## Course concepts in V1

| Concept | Implementation |
| --- | --- |
| Structured output | `alibi/contracts.py` defines `CaseDraft`, `CriticVerdict`, and `SuspectDecision`. `alibi_agents/generation.py`, `alibi_agents/critic.py`, and `alibi_agents/suspect.py` set them as SDK output types. |
| Run context and state | `alibi_agents/critic.py` runs investigation tools on an isolated game session. `alibi_agents/suspect.py` exposes eligible statements, the selected suspect's history, and presented evidence through a scoped SDK tool. `alibi/engine.py` owns session state and commits admissions. |
| Guardrails | `alibi_agents/suspect.py` checks output eligibility with an SDK guardrail. `alibi/engine.py` independently authorizes canonical testimony and checks the session revision. |
| Generator and independent critic | `alibi_agents/generation_pipeline.py` compiles the draft and runs a separate detective. Acceptance requires the correct culprit and citations for clues the detective actually collected. The pipeline allows one revision and returns a labeled fallback on failure. |
| Offline evaluation | `evaluation/generation_eval.py` compares formal generator-only validity with reviewed outcomes. `evaluation/suspect_gold.py` and `tests/test_suspect.py` check canonical disclosures, scoped memory, and rejected decisions using a scripted model. |

## Evaluation

Run from the repository root after syncing the locked environment:

```sh
uv run --offline --frozen pytest -q
uv run --offline --frozen python -m evaluation.generation_eval
uv run --offline --frozen pytest -q tests/test_suspect.py::test_gold_interrogations_use_tools_and_scoped_history
```

### Offline results

The V2 foundation snapshot `0853ba5` passed **105 tests in 3.62 s** with the locked dependencies, including the V1 evaluation and V2 gameplay regressions. In the V1 gold evaluations below, model responses were scripted, while the SDK runner, tools, validation, engine, and routes were exercised.

| Evaluation | Result | Local time |
| --- | --- | --- |
| Generation gold | 7/7 expected outcomes. Initial drafts passed formal checks in 6/7 cases. The reviewed pipeline accepted 5/7 and returned the labeled starter fallback twice. Three cases requested revision. The critic guessed correctly on 7/8 runs, and 5/8 met the evidence and acceptance checks. | 0.73 s for the command |
| Suspect gold | 6/6 scenarios passed, covering a register admission, recall, irrelevant evidence, cross-suspect isolation, a hostile prompt, and the letter admission. | 34 ms across six turns |

Generation rejected malformed or ambiguous drafts and reviews with missing or undiscovered citations. A wrong culprit triggered a successful revision in its fixture. The suspect regression tests also rejected ineligible output and stale writes and verified retryable error responses. All of these were expected test outcomes.

| Scripted SDK usage | Requests | Input tokens | Output tokens |
| --- | ---: | ---: | ---: |
| Generator | 20 | 200 | 100 |
| Critic | 71 | 710 | 355 |
| Suspect | 12 | 144 | 36 |

### Live measurement

The V1 integration owner recorded one successful live generation evaluation, a separate live generation timeout during playtesting, and 5 of 6 live suspect scenarios passing. The archive and PR do not include per-call tokens, measured latency or billing records. A human completed the V2 flagship with live characters on December 6; narrative engagement improved, but dialogue grounding, request failures and strict proof selection require fixes. Usage and latency for that playthrough were not captured. Offline token counts come from scripted responses. [V1 integration PR #21](https://github.com/AroraS13/alibi/pull/21) · [Verified V1 archive](https://github.com/AroraS13/alibi/tree/archive/v1-verified)

Capture actual usage, time and outcome after approval for a bounded run on the final build. Calculate each model's token cost from the observed uncached input, cached input and output tokens and the corresponding rates, then sum across roles. Record failed calls with missing usage separately. [Generation evaluation limits](evaluation/generation_README.md)

For the default global standard models, the published USD rates checked December 5, 2026, are below. Recheck the configured model, region, and billing tier at run time. Text output includes reasoning where billed. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3)

| Model | Uncached input / 1M | Cached input / 1M | Text output / 1M |
| --- | ---: | ---: | ---: |
| Gemini 3.5 Flash-Lite (generator and suspect) | $0.30 | $0.03 | $2.50 |
| Gemini 3.5 Flash (critic) | $1.50 | $0.15 | $9.00 |

The student-authored `DESIGN.md` and the real `submission.json` are separate submission requirements. The example JSON contains placeholders.
