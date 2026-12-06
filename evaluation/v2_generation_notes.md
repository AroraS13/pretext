# V2 creative generation and evaluation

The online architect invents the exhibit, the gathering and the player's stake, the historical dispute, the guests' relationships and secrets, and the reason the culprit wants to stop the comparison. The compiler assigns the timeline, rear-shelf theft, access, alibis, lock codes, interview gates and proof. The current mechanism uses four suspects, five existing rooms, 14 clues and two locks. Four statements are essential to the full who, how and why proof. A false lead resolves through an unrelated delivery, a cash receipt identifies a separate transaction, and the archive and witness account expose the motive behind the theft. The three existing offline samples and the authored *Widow’s Ruby* fallback remain available through the same launcher.

The writer gets stable presentation IDs and local fact packets. It must rewrite the opening and at least one evidence passage and one statement. The overlay preserves puzzle instructions, exact quotes, private ledger and proof. The archive letter, recorder trace and final motive statement remain compiler-rendered. The factual verifier audits the architect's fragments as well as proposed edits. The independent detective sees the surveys, lock hints and observations available through a fresh player session. The harness checks its actual citations against all three hypothesis axes and the canonical proof groups, independently of the player filing flow in issue #38. The detective's five narrative ratings are evaluated separately from factual fidelity and logical support.

An attempt can trigger one revision. Writer revisions reuse the same compiled case and receive slot-specific feedback. Draft or logical failures can request a new architecture. The production deadline is 68 seconds inside the route's 75-second timeout. Each architect, writer and verifier stage has a one-turn cap. The detective gets up to four tool batches and a final verdict. Provider retries are disabled. The public trace uses the existing generator and critic labels. Local logs and evaluation reports distinguish the four stages and include elapsed time, reported usage and redacted failures.

| Stage | Environment override | Default |
| --- | --- | --- |
| Architect | `ALIBI_V2_GENERATOR_MODEL` | `vertex_ai/gemini-3.5-flash-lite` |
| Writer | `ALIBI_V2_WRITER_MODEL` | `vertex_ai/gemini-3.5-flash` |
| Factual verifier | `ALIBI_V2_VERIFIER_MODEL` | `vertex_ai/gemini-3.5-flash` |
| Detective critic | `ALIBI_V2_CRITIC_MODEL` | Existing `ALIBI_CRITIC_MODEL`, otherwise `vertex_ai/gemini-3.5-flash` |
| Characters | `ALIBI_MODEL` | `vertex_ai/gemini-3.5-flash-lite` |

## Offline regression

```sh
ALIBI_V2_LIVE_GENERATION=0 ALIBI_V2_LIVE_CHARACTERS=0 uv run pytest -q
uv run python -m evaluation.v2_generation_eval
```

The offline evaluator replays two different creative premises. It also checks rejection of unearned proof, a successful same-case rewrite after fidelity rejection, and honest fallback after a timeout. Vertex regression replaces ADC and HTTP transport and exercises the real SDK schemas, tools and request settings. These tests measure enforcement and game reachability with mocked responses. Human play time, editorial quality and provider latency still need observation.

## First live generation, after explicit budget approval

Set up existing course Vertex ADC and an authorized `GOOGLE_CLOUD_PROJECT`. The following proposes one sample, at most 16 model calls, and a total input-plus-output reservation limit of 1.2 million tokens. Each call reserves the supported models' full input window and configured output cap before dispatch, then settles against reported usage. Failed or unaccounted calls keep their reservation, which can stop later calls. The approved token ceiling and any approved spend limit should determine the final arguments.

```sh
umask 077
alibi_eval_dir="$(mktemp -d)"
uv run python -m evaluation.v2_generation_eval --live --samples 1 \
  --max-calls 16 --max-tokens 1200000 --deadline 68 \
  --save-case "$alibi_eval_dir/case.json" > "$alibi_eval_dir/generation.json"
```

Use `--rates /path/to/approved-vertex-rates.json` to include estimated USD per stage. That file maps exact model IDs to `[input USD per million, output USD per million]` for the billing tier and date. Estimates use reported input and output counts. Use the provider billing record for requests with unknown usage or charges outside those figures. The report contains elapsed time, actual model IDs, stage outcomes, token counts, whether proof and fidelity passed, and the five narrative ratings.

Compare the observed synchronous result with the 68-second budget. If generation is too slow, use a separately approved run with `--deadline 150` to pre-generate an accepted case. Keep the resulting case JSON private. It contains the full solution and must live outside the frontend and git. Its stored digest checks for accidental edits. Loading is intended for trusted evaluator artifacts.

```sh
ALIBI_V2_LIVE_GENERATION=1 ALIBI_V2_LIVE_CHARACTERS=0 \
  ALIBI_V2_PREGENERATED_PATH="$alibi_eval_dir/case.json" \
  uv run uvicorn app:app --host 127.0.0.1 --port 8878
```

In this configuration **AI-generated mystery** opens a new session from the already reviewed case, retaining its generated source and trace with zero generation requests. A missing or invalid configured artifact loads the labeled reference fallback.

## Paired writer pilot, after separate budget approval

The command below generates one shared architecture and runs a Flash-Lite writer and a Flash writer using the same fact packets and evaluation criteria. Each arm has one attempt. The report contains the shared packet digest and the arm's elapsed time plus the shared architecture cost in time. Stage-level usage and cost attribution keep the shared architect call counted once.

```sh
umask 077
alibi_writer_dir="$(mktemp -d)"
uv run python -m evaluation.v2_generation_eval --live --compare-writers --samples 1 \
  --max-calls 15 --max-tokens 1200000 --deadline 68 \
  --save-arms "$alibi_writer_dir" > "$alibi_writer_dir/comparison.json"
```

Use the same optional rates file for both arms. Keep outputs private, mask which model wrote each arm for editorial preference, and give each cold player only one arm because the solution is shared. Record completion time and stalls. The release case should be an accepted generated artifact and pass a fresh human playtest within the intended 15–30 minutes. No live trial or comparative quality claim is included in this change.
