# Alibi

Alibi is a detective game set at Blackwood Manor. Collect physical evidence, test suspects' accounts against the records, and make an accusation supported by the clues.

## Setup

Install Python and uv. From the repository root, run:

```sh
uv sync --locked
uv run uvicorn app:app --port 8000
```

Open http://127.0.0.1:8000. The starter investigation runs without model credentials. The interrogation and generation routes use the configured Vertex AI models once their branches are integrated. See [the handoff](docs/HANDOFF.md) and [the API contracts](docs/CONTRACTS.md) for the development and testing setup.

**Grader URL** · Pending the verified Cloud Run deployment and authorized Columbia access. Follow [deployment issue #12](https://github.com/AroraS13/alibi/issues/12).

The walkthroughs and offline results below refer to the local preview using [generation PR #17](https://github.com/AroraS13/alibi/pull/17), [suspects PR #16](https://github.com/AroraS13/alibi/pull/16), and [interrogation UI PR #15](https://github.com/AroraS13/alibi/pull/15). This preview uses the baseline exploration UI. Verify the final UI labels and grader access before submission.

## Three grader tasks

Each task starts from the home screen. The starter solution in task 1 is a grader spoiler.

1. **Solve the starter case.** Start an investigation and inspect the display case in the Exhibition Gallery. Read the catalog card in the Library, then read the credential register in the Security Office. In the Private Study, use the catalog number `731` to unlock and inspect the safe. Accuse Edward Crane using the Exhibition report, Credential register, and Sealed corridor report. The case should close as solved and explain why the two lists point to Crane.
2. **Confront a suspect and check memory.** Start a fresh investigation. Read the register in the Security Office. In Interrogation, select Edward Crane, check **Credential register**, enter “Was your credential active at 9:12 PM?” and choose **Confront with evidence**. The expected recorded statement is “The register is accurate. My credential was active at that time.” Ask “As you just admitted, was your credential active?” using **Ask question**, with no evidence attached. Check that the follow-up appears in Crane's history. Switch to Evelyn Ashford to see her separate history, then switch back to confirm both turns are retained.
3. **Generate a case and check its source.** From a fresh page, open the browser's Network panel and choose **Generate new case**. Inspect the response from `POST /api/sessions/generated`. A reviewed run returns `source: generated` and a `critic` trace event named `review_passed`. If generation cannot produce an accepted case within its limits, the response returns `source: fallback` and a `fallback` event. In either case, investigate and solve the returned case using the route in task 1. Use this case's own catalog number and select the person named in both its credential register and its corridor report. The supported accusation should close the case as solved. A fallback remains playable as the starter and counts as a fallback in the evaluation.

In the local scripted Chromium preview, the starter solve took 1.15 s, the interrogation check took 0.43 s, and the generated solve took 0.51 s. The forced provider failure returned a labeled fallback in 0.06 s. These are automated timings against local routes with scripted models. The baseline UI still says “not connected” on the generation button and omits the source and trace, so the walkthrough uses the Network response for those details. Retime the three tasks as a human grader on the deployed build.

## Course concepts

| Concept | Implementation |
| --- | --- |
| Structured output | `alibi/contracts.py` defines `CaseDraft`, `CriticVerdict`, and `SuspectDecision`. `alibi_agents/generation.py`, `alibi_agents/critic.py`, and `alibi_agents/suspect.py` set them as SDK output types. |
| Run context and state | `alibi_agents/critic.py` runs investigation tools on an isolated game session. `alibi_agents/suspect.py` exposes eligible statements, the selected suspect's history, and presented evidence through a scoped SDK tool. `alibi/engine.py` owns session state and commits admissions. |
| Guardrails | `alibi_agents/suspect.py` checks output eligibility with an SDK guardrail. `alibi/engine.py` independently authorizes canonical testimony and checks the session revision. |
| Generator and independent critic | `alibi_agents/generation_pipeline.py` compiles the draft and runs a separate detective. Acceptance requires the correct culprit and citations for clues the detective actually collected. The pipeline allows one revision and returns a labeled fallback on failure. |
| Offline evaluation | `evaluation/generation_eval.py` compares formal generator-only validity with reviewed outcomes. `evaluation/suspect_gold.py` and `tests/test_suspect.py` check canonical disclosures, scoped memory, and rejected decisions using a scripted model. |

## Evaluation

Run from a checkout containing the evaluation files from both agent branches:

```sh
uv run --offline --frozen pytest -q
uv run --offline --frozen python -m evaluation.generation_eval
uv run --offline --frozen pytest -q tests/test_suspect.py::test_gold_interrogations_use_tools_and_scoped_history
```

### Offline results

The combined branch preview passed **49 tests in 4.51 s** with the locked dependencies. The model responses were scripted, while the SDK runner, tools, validation, engine, and routes were exercised.

| Evaluation | Result | Local time |
| --- | --- | --- |
| Generation gold | 7/7 expected outcomes. Initial drafts passed formal checks in 6/7 cases. The reviewed pipeline accepted 5/7 and returned the labeled starter fallback twice. Three cases requested revision. The critic guessed correctly on 7/8 runs, and 5/8 met the evidence and acceptance checks. | 0.98 s for the CLI |
| Suspect gold | 6/6 scenarios passed, covering a register admission, recall, irrelevant evidence, cross-suspect isolation, a hostile prompt, and the letter admission. | 34 ms across six turns |

Generation rejected malformed or ambiguous drafts and reviews with missing or undiscovered citations. A wrong culprit triggered a successful revision in its fixture. The suspect regression tests also rejected ineligible output and stale writes and verified retryable error responses. All of these were expected test outcomes.

| Scripted SDK usage | Requests | Input tokens | Output tokens |
| --- | ---: | ---: | ---: |
| Generator | 20 | 200 | 100 |
| Critic | 71 | 710 | 355 |
| Suspect | 12 | 144 | 36 |

### Live measurement

Live Vertex latency, model usage, and cost are unmeasured. Offline token counts come from scripted responses and cannot be used to estimate billed usage. Record live results after the owner approves a bounded run. Use the actual model and location rates for the measured input and output usage, and record any failed calls that lack usage. See [the generation evaluation guide](evaluation/generation_README.md) for the live-run limits.

For the default global standard models, the published USD rates checked December 5, 2026, are below. Recheck the configured model, region, and billing tier at run time. Text output includes reasoning where billed. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing#gemini-3)

| Model | Uncached input / 1M | Cached input / 1M | Text output / 1M |
| --- | ---: | ---: | ---: |
| Gemini 3.5 Flash-Lite (generator and suspect) | $0.30 | $0.03 | $2.50 |
| Gemini 3.5 Flash (critic) | $1.50 | $0.15 | $9.00 |

The student-authored `DESIGN.md` and the real `submission.json` are separate submission requirements. The example JSON contains placeholders.
