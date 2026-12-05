# Lane A generation evaluation

Run the full test suite and the offline gold comparison from the repository root.

```sh
uv sync --locked
uv run pytest -q
uv run python -m evaluation.generation_eval
```

The offline runner scripts responses at the SDK model boundary. The real agent runner, output schemas, tool execution, compiler, engine, and acceptance checks still run. The gold fixtures cover all four culprits, including a code starting with zero. Rejection scenarios cover an ambiguous intersection, malformed output, a wrong guess followed by a changed draft, missing citations, and citations asserted without tool discovery. The CLI exits nonzero when a scenario misses its expected outcome.

## Scoring

- **Generator-only formal validity** scores the first draft on each sample against the template-read requirement and deterministic compiler and validator. The reviewed pipeline starts with that same draft.
- **Independent critic accuracy** counts correct culprit guesses across all attempted critic runs. Invalid or absent verdicts count as misses.
- **Evidence-supported acceptance** adds a clear, solvable verdict and requires distinct citations for all required evidence from the critic's actual discoveries.
- **Reviewed generation success, fallback, and revision** use generation requests as the denominator. The starter fallback counts as a fallback even though it passes deterministic validation.
- **Usage and latency** report SDK requests and input, output and total tokens plus wall-clock milliseconds per run, grouped by role. Failed or canceled calls can lack usage. The offline counts come from the mock transport.

## Live validation after owner approval

Use an existing course Vertex AI project and application default credentials. The evaluation supports the course's Vertex Gemini 3.5 Flash and Flash-Lite model IDs. Confirm availability in the project. The web endpoint loads the live adapter on request, so exercise it with mocked models during offline testing.

Example of one sample, with explicit limits to approve before executing:

```sh
uv run python -m evaluation.generation_eval --live --samples 1 --max-calls 20 --max-tokens 1250000
```

The live CLI requires all three budget arguments. One ledger covers both roles and all samples. Each call reserves 1,114,112 tokens before contacting Vertex, using the published 1,048,576 context and 65,536 maximum output bounds. The request also asks the provider to cap output at 1,024 tokens. A completed call with usable SDK usage settles the reservation against its reported total. Failed, canceled, and unreported calls retain the full reservation. The runner stops making calls when either limit would be exceeded. There are no preflight model calls or automated provider retries. The sample stays subject to the same 75-second wall-clock deadline and two-attempt limit as the API. [Gemini 3.5 Flash limits](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash), [Gemini 3.5 Flash-Lite limits](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite)

For a cost estimate, multiply reported billable input and output tokens by the corresponding per-million rates for each role's model and location, then add the two subtotals. Check billing for cache, reasoning, and requests without reported usage. No live availability, model quality, latency, usage, or cost has been measured. The mocked scenarios are regression checks, and the reviewed pipeline still uses the compiler's fixed world and clue structure. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing)
