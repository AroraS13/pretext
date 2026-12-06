# V2 generation and critic handoff

## Integration for the shared owner

Pass an `alibi_agents.v2_generation.V2Generator()` instance as `generator` to `alibi.v2.routes.create_router` for the existing V2 store. Use the integrated #23 suspect runner and wording verifier for generated games. The foundation’s reference dialogue script only recognizes the starter’s topics. `simulate_witness` in this lane is the critic’s local witness simulation. It has also been exercised as an injected test double for the public API.

Connect the shared New Case control to `POST /api/v2/sessions/generated` and display the resulting `source` on the session. The endpoint returns the usual `GameView`. The critic is finished before a generated session is registered and each actual player starts with an empty casebook. A failed run loads the handcrafted case under `source: fallback`. Explicitly label this outcome and let the player retry. The companion `trace` contains allowlisted stage events, elapsed milliseconds and SDK-reported request and token counts. A failed transport can report zero SDK requests even when an attempt was made. The evaluation budget also counts requests reserved before transport.

For an offline integration run, inject a `V2Generator` using the mocked model factory in `evaluation/v2_generation_fixtures.py`. `tests/test_v2_generation.py` walks through the injected router with the public API. Under production wiring the author and critic use the shared Vertex adapter. `ALIBI_CRITIC_MODEL` defaults to `vertex_ai/gemini-3.5-flash` and can select `vertex_ai/gemini-3.5-flash-lite` for a separately approved benchmark. `ALIBI_MODEL` independently selects the author.

## Case variation and review

- **The Wren Clock’s Last Strike** uses rehearsal timing, a scenery lift, reflected sightlines and a falsified conservation invoice.
- **The Greyhaven Dispatch** uses basket chains, a rail diversion, disputed cuff custody and a sealed family affidavit.
- **The False Light of Winter** uses a projected decoy, a rear mounting release, a disputed rubbing and the hearing over the staff cottages.

The model selects a scenario, sitting and opening lead through a structured draft. The compiler writes the timelines, public records, cover stories, statement prerequisites, hypothesis rules and proof groups from authored templates. Each scenario has 17 physical clues, two evidence-dependent locks, two pressure checkpoints and three physically viable suspects before testimony. Both lock codes vary across sessions, and the selectable sittings change the timeline consistently. The current catalog has three culprit, method and motive combinations. Alternate sittings and leads vary presentation within those combinations.

Each critic starts in a fresh private game session. A local room sweep inspects unlocked objects and requests the visible hints. One tool batches lock attempts and interviews. The tool uses engine-authorized actions and discloses only observed records and witness statements. Newly discovered items can be presented in the next batch. The critic does not receive the template selections, private ledger, gate definitions, proof groups or expected verdict. The harness checks each declared deduction’s citations against the corresponding hypothesis axis, then runs the engine’s unconfirmed filing check. The model reviews the meaning and coherence of the public prose. The harness validates the cited proof structure and independent verdict.

There is one initial attempt and at most one revision using a different scenario and allowlisted feedback. Stage limits are 10 seconds for authoring and 22 seconds for review, inside a 68-second lane deadline and the router’s 75-second timeout. The author has one SDK turn, the critic has up to five turns and four investigation batches, and the Vertex adapter uses per-request timeouts with retries disabled. Each golden path used one authoring request and three critic requests offline. Actual latency, live critic accuracy, the 15–30 second target, and cold player difficulty remain unmeasured.

## Evaluation

```sh
uv run pytest -q
uv run python -m evaluation.v2_generation_eval
```

The offline suite covers all three solutions, physical giveaways, a contradictory inference, ambiguous final hypotheses, unreachable testimony, an incorrect critic verdict, guessed references, timeout, revision, fallback and the generated case’s public HTTP filing flow. The pinned Vertex adapter is exercised through mocked HTTP and ADC for both critic settings.

The same detective run also returns five grounded narrative notes. See the editorial acceptance rules, writer fidelity interface and cold-play card in [V2 narrative review](v2_narrative_notes.md).

A live benchmark requires explicit owner approval plus positive `--samples`, `--max-calls` and `--max-tokens` passed with `--live`. The same caps and sample count should be used for a Flash and Flash-Lite comparison. The existing evaluation budget reserves the full Vertex input context bound and the configured output cap before each call, then settles against reported usage where available. Unreported or canceled calls keep their reservation. Compare fallback rates, stage timings, request counts and cited-proof acceptance across both models. The evaluation here ran offline.
