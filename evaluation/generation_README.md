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
uv run --locked python -m evaluation.generation_eval --live --diagnostics --samples 1 --max-calls 17 --max-tokens 1250000
```

`--diagnostics` adds the failed role, a fixed error category, and a numeric status when available. The entry is local to the evaluation report. It carries only those fields. `calls_started` counts budget reservations at the SDK model boundary. A local parameter rejection can take a reservation and still report zero SDK requests and tokens.

The course model IDs use the `vertex_ai/` route. The adapter resolves `VERTEXAI_PROJECT` before `GOOGLE_CLOUD_PROJECT` and `ALIBI_VERTEX_LOCATION` before `VERTEXAI_LOCATION`, with `global` as the default location. LiteLLM 1.83.0 lacks the Gemini 3.5 model capability entries used to validate its generic `reasoning_effort` parameter. The adapter sends native `generationConfig.thinkingConfig` for those two models. The HTTP regression test exercises the actual serializer with mocked credentials and responses. [Vertex thinking levels](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/thinking#supported-thinking-levels-by-model)

The live CLI requires all three budget arguments. One ledger covers both roles and all samples. Before each request it reserves 1,048,576 input tokens, the published context window, plus the configured 1,024 response and thinking tokens. The input reservation covers instructions, tool and output schemas, and accumulated messages and tool results on every request. A completed call with consistent SDK usage settles the reservation against its reported input and output. Failed, canceled, and incompletely reported calls retain the full reservation. Usage above the reservation aborts the evaluation. The runner checks request and token limits before contacting Vertex. The sample stays subject to the same 75-second wall-clock deadline and two-attempt limit as the API. [Gemini 3.5 Flash limits](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash), [Gemini 3.5 Flash-Lite limits](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite), [Vertex thinking token limits](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/thinking#token-limits)

The suspect gold evaluation also requires owner approval for all three limits. For example, a six-interview run can use:

```sh
uv run python -m evaluation.suspect_gold --live --max-requests 12 --max-input-tokens 1250000 --max-output-tokens 3072
```

The suspect CLI has separate input and output caps. It uses the same per-request input reservation and spreads the output allowance across the six two-request interviews, up to 256 tokens per request. Both CLI budgets apply to evaluation commands. The running app uses its own per-run turn, timeout, and output limits. Use **Start investigation** to play through the starter without credentials. The pytest suite exercises generation and interrogation together with scripted model responses.

For a cost estimate, multiply reported billable input and output tokens by the corresponding per-million rates for each role's model and location, then add the two subtotals. Check billing for cache, reasoning, and requests without reported usage. The first live attempt stopped during local parameter validation. Live model availability, quality, latency, usage, and cost for successful requests still need verification. The mocked scenarios are regression checks, and the reviewed pipeline still uses the compiler's fixed world and clue structure. [Google Cloud pricing](https://cloud.google.com/model-garden/pricing)
