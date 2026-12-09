# Pretext evaluation

## Offline regression

Run from the repository root with the locked environment and both live flags off.

```sh
uv run --offline --frozen pytest -q
uv run --offline --frozen python -m evaluation.v2_generation_eval
uv run --offline --frozen python -m evaluation.v2_suspect_offline
uv run --offline --frozen python -m evaluation.v2_suspect_release_eval
```

| Check | Coverage |
| --- | --- |
| Pytest | Authorization, gates, case proof, recovery, API contracts and SDK transport |
| Generation evaluator | Compilation, factual fidelity, optional edits, revision and advisory critic outcomes |
| Suspect verifier | Scripted verdicts for scoped dialogue, retractions and adversarial assertions |
| Suspect release comparison | Scripted SDK interviews, claim continuity, recovery and actual stage dispatch |
| Browser replay | Public rendering, interviews, both locks, events, casebook and filing |

The [deployment guide](../docs/V2_PLAYTEST.md) documents browser setup. Keep the [spoiler walkthrough](../tests/fixtures/v2/SPOILERS.md) closed during human play. Offline checks exercise preset responses. Live quality depends on human evaluation.

## Bounded live tools

Use existing Vertex ADC and a separately approved request and token budget for live evaluation. Use `--help` for each command’s supported switches.

| Tool | Purpose |
| --- | --- |
| `evaluation.v2_generation_eval` | Full generation, factual verifier probe or paired writer review. Live runs take explicit call and token caps. |
| `evaluation.v2_generation_checkpoint` | Inspect, resume and export a private checkpoint under stage and budget limits. |
| `evaluation.v2_generation_playtest` | Open a factually reviewed private checkpoint on loopback. Scripted characters are the default. |
| `evaluation.v2_suspect_release_eval` | Compare Flash-Lite and Flash with a fixed verifier. Live runs require explicit call, input and output caps. |
| `evaluation.v2_suspect_timing` | Summarize redacted latency, stage outcomes and observed usage. |

Keep private checkpoints and exported cases outside Git and browser assets. Report actual usage and latency, leave unreported usage unknown, and distinguish provider completion from game-state acceptance. For an editorial comparison, hold the case constant and compare whether reviewed copy preserves clue meaning, ownership, chronology and disclosure. Use a fresh player for each cold playthrough.

## Recorded results

The final checkout passed **360 pytest tests**, with generation **8/8**, suspect verifier **16/16** and suspect release comparison **16/16** in offline runs. Desktop and mobile Chrome walkthroughs passed with scripted routes and mocked SDK responses. Both Playwright interview suites passed at desktop and mobile sizes.

The latest reported human playtest displayed generated dialogue for all eight ordinary turns. The first invoice attempt reached a semantic contradiction verdict, the second failed the suspect output guardrail, and the third recorded verified generated testimony. Both failure paths now recover the uniquely authorized authored statement in offline regression. Live performance of the confrontation fix remains unmeasured.

Before testimony-only verification, three eight-turn Flash sessions displayed 3/8, 7/8 and 6/8 generated replies. Their timeout counts were 4/14, 3/10 and 1/17, and median turn latency was about 15 s, 3.7 s and 3.9 s. These were different configurations, including an unverified experiment that displayed incorrect denials. A separate eight-call character comparison reported 12,249 input and 438 output tokens. Flash voiced the relationship and invoice responses, and the Flash-Lite arm had one verified response and one verifier guardrail recovery.

At `36d9898`, all three fresh live mysteries passed compilation and factual verification. Their private replays each solved both locks, collected 14 records, obtained the four essential statements and filed a supported 3/3 accusation.

| Live sample | Editorial result | Critic outcome | Calls | Input | Output | Latency | Estimated cost |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Golden Sextant Legacy | 13 edits reverted | Call cap | 10 | 34,638 | 8,479 | 43.900 s | $0.1283 |
| Disputed Legacy of the Gilt Chronometer | 8 edits retained | Provider timeout | 6 | 12,184 | 3,452 | 45.161 s | $0.0493 |
| Disputed Lorn Seal | Audited compiler text | Provider timeout | 5 | 4,790 | 1,528 | 82.256 s | $0.0209 |
| **Total** | | **0 final verdicts** | **21** | **51,612** | **13,459** | **45.161 s median** | **$0.1985** |

Critic accuracy remains unmeasured. The historical cost estimate uses reported tokens at global Vertex rates of $1.50 per million uncached input tokens and $9.00 per million output tokens, including reasoning. Four timed-out calls without reported usage are excluded.
