# V2 creative generation and evaluation

The online architect invents the exhibit, the gathering and the player's stake, the historical dispute, the guests' relationships and secrets, and the reason the culprit wants to stop the comparison. The compiler assigns the timeline, rear-shelf theft, access, alibis, lock codes, interview gates and proof. The current mechanism uses four suspects, five existing rooms, 14 clues and two locks. Four statements are essential to the full who, how and why proof. A false lead resolves through an unrelated delivery, a cash receipt identifies a separate transaction, and the archive and witness account expose the motive behind the theft. The three existing offline samples and the authored *The Queen’s Fare* fallback remain available through the same launcher.

The writer gets fact packets with stable presentation IDs and may keep the compiler's wording. The overlay rejects duplicate and out-of-scope keys and discards edits that fail local text, quotation or lock-code checks. The factual verifier audits every retained edit and the architect's fragments, even when the writer makes no edits. The independent detective investigates through a fresh player session. Acceptance requires admissible citations that uniquely support each finding and cover a complete proof path. Prose, atmosphere, character depth and editorial suggestions remain advisory. The narrative rubric can still be used for separate evaluation.

Generation allows one revision. An unsupported filing can trigger a second independent investigation of the same verified case. A malformed filing can trigger one tool-free correction using the saved public transcript and field-level diagnostics. A full attempt starts at most ten requests, including up to six investigation batches and one final verdict. Two complete attempts start at most twenty. Provider retries are disabled. Reports keep stage usage and proof diagnostics server-side and expose only redacted activity to the player.

## Model and thinking configuration

Set `ALIBI_V2_<ROLE>_MODEL` or `ALIBI_V2_<ROLE>_THINKING_LEVEL` to override one stage. Model IDs use the `vertex_ai/` prefix. The Gemini 3.5 adapter supports `MINIMAL`, `LOW`, `MEDIUM` and `HIGH`. [Vertex thinking levels](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/thinking)

| Stage | Role | Default model | Thinking | Output cap |
| --- | --- | --- | --- | --- |
| Architect | `GENERATOR` | Gemini 3.5 Flash | MEDIUM | 6,144 |
| Writer | `WRITER` | Gemini 3.5 Flash | MEDIUM | 6,144 |
| Factual verifier | `FACTUAL_VERIFIER` | Gemini 3.5 Flash | LOW | 3,200 |
| Independent critic | `CRITIC` | Gemini 3.5 Flash | MEDIUM | 6,144 |
| Suspect | `SUSPECT` | Gemini 3.5 Flash | MINIMAL | 768 |
| Interview verifier | `INTERVIEW_VERIFIER` | Gemini 3.5 Flash | MINIMAL | 320 |
| Director | `DIRECTOR` | Gemini 3.5 Flash-Lite | MINIMAL | 192 |

Explicit role overrides take precedence. The legacy `ALIBI_V2_VERIFIER_MODEL` can still select both verifiers, `ALIBI_CRITIC_MODEL` can select the critic, and `ALIBI_MODEL` can select the character stages. Remove a legacy override to use the new defaults. Vertex location uses `ALIBI_VERTEX_LOCATION`, then `VERTEXAI_LOCATION`, then `global`. Checkpoints record the actual model, thinking level, output cap and turn bound for each stage.

## Timeout profiles

| Stage | Synchronous stage / provider seconds | Extended stage / provider seconds |
| --- | --- | --- |
| Architect | 24 / 23 | 40 / 39 |
| Writer | 27 / 26 | 50 / 49 |
| Factual verifier | 20 / 19 | 35 / 34 |
| Detective critic | 62 / 24 | 80 / 40 |
| Overall | 135 | 210 |

Select `--timeout-profile extended` in the evaluator for a longer experiment or to prepare a case outside an HTTP request. `--deadline` can shorten the selected profile's overall budget. The SDK request timeout and LiteLLM transport timeout are bounded by the time available at stage start. The stage deadline covers every SDK turn, all critic tool calls, and the fidelity verifier's model call. The overall deadline includes any revision.

The synchronous launcher uses the 135-second profile inside its 142-second route limit. An extended run can generate an artifact for the launcher to replay. Evaluation JSON records the effective stage, SDK and provider limits, the timeout boundary when known, and how many requests started. SDK-reported usage can be absent for a request that timed out. Its token reservation is retained.


## Vertex review diagnostics

A historical live candidate, *The Glassmaker’s Ledger*, passed factual review without earning independent detective acceptance. Its title promised a ledger, but the identifying clue was on a sextant. The Admiralty commission and private workshop engraving did not establish the investor’s lack of title to the unspecified collateral. This observation motivated checking documentary support for the motive independently of factual fidelity. [Critic follow-up](https://github.com/AroraS13/alibi/pull/47)

The second live attempt reached the factual verifier and received HTTP 400. The redacted report gives the status and stage. The original provider explanation was unavailable for this investigation.

Capturing the request at the mocked HTTP transport showed that the pinned Agents SDK and LiteLLM sent the review contracts as `response_json_schema`. The architect request already used a nullable object and references and succeeded live. The writer request used a single array capped at 16. The verifier request combined a 96-item limit, nullable explanations in each item, a nullable correction object, references, and string constraints. The critic request used four nullable objects, nested citation arrays and five narrative notes, alongside its investigation tool. Vertex documents schema complexity and large array limits as possible causes of HTTP 400. Those features are plausible contributors to the verifier failure. [Vertex structured output guidance](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/control-generated-output)

The verifier and critic now send compact response schemas with inline definitions and simple types, enums, required properties and nullable branches. The SDK still validates every response against the full local Pydantic model. The generation harness still requires exact passage coverage, semantic fidelity, and independently cited proof. The critic uses scoped tools for investigation and a separate tool-free filing. Mock transport checks cover this request shape, and provider acceptance still requires the bounded live probe.

Review reports classify actionable HTTP 400s as `provider_schema_rejected`, `provider_invalid_parameters`, or `provider_unsupported_configuration`. A generic provider rejection remains `provider_bad_request`. These categories use only recognized signals from the provider error and never include its text. Writer reports identify rejected keys and count accepted and discarded optional edits by safe reason.

## Isolate the factual verifier after budget approval

The probe sends two synthetic records through the same verifier transport, response schema and local validator. The model must approve an equivalent paraphrase and flag a changed quantity. It sends no playable case, draft, or investigation tools. It uses one request, a 30-second deadline and the existing extended verifier transport cap. A rejected request or unexpected verdict exits nonzero with a redacted JSON report.

```sh
uv run python -m evaluation.v2_generation_eval --live --verifier-only \
  --samples 1 --max-calls 1 --max-tokens 1056000 \
  --timeout-profile extended --deadline 30
```

## Offline regression

```sh
ALIBI_V2_LIVE_GENERATION=0 ALIBI_V2_LIVE_CHARACTERS=0 uv run pytest -q
uv run python -m evaluation.v2_generation_eval --timeout-profile extended
```

The offline evaluator replays two different creative premises. It also checks rejection of unearned proof, a successful same-case rewrite after fidelity rejection, and honest fallback after a timeout. Vertex regression replaces ADC and HTTP transport and exercises the real SDK schemas, tools and request settings. These tests measure enforcement and game reachability with mocked responses. Human play time, editorial quality and provider latency still need observation.


## Isolate the architect and resume a private checkpoint

The live report's previous `invalid_output` labels do not identify which validation failed. The earlier validator rejected entire drafts for ordinary punctuation, all numbers, and any occurrence of cast-name tokens. The model now receives a structural schema. Local validation normalizes whitespace and terminal punctuation, allows descriptive numbers and ordinary punctuation, and reports safe corrections by field. It still rejects unknown fields, invalid guest IDs, repeated or self-referential guests, reused exhibit and transaction objects, and authored clock times. The compiler keeps lock codes distinct from authored numbers.

Start one architect request with the configured model and an owner-only directory outside the repository. A successful request saves the validated draft. A rejection records redacted field corrections for the next explicit architect invocation.

```sh
umask 077
alibi_checkpoint="$(mktemp -d)"
uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_checkpoint" --stage architect \
  --max-calls 1 --max-tokens 1056000 --deadline 30
```

To compare the two architect models, use a fresh parent directory. Each arm gets identical instructions, a one-request allowance, and the same validation and compilation criteria with the same compiler seed. The token cap covers both full reservations even if the first arm returns no usage.

```sh
umask 077
alibi_architect_pair="$(mktemp -d)"
uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_architect_pair" --stage compare-architects \
  --max-calls 2 --max-tokens 2112000 --deadline 60
```

After the comparison, set `alibi_checkpoint` to the passing arm's `flash-lite` or `flash` subdirectory. The comparison already compiles passing arms. For an architect-only checkpoint, run the local compile step first. An already completed stage returns its checkpoint status without a request. A compiled checkpoint with a writer failure can rerun the writer command directly. The relaxed writer policy requires no checkpoint migration.

```sh
uv run python -m evaluation.v2_generation_checkpoint \
  --checkpoint-dir "$alibi_checkpoint" --stage compile \
  --max-calls 0 --max-tokens 0 --deadline 10

uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_checkpoint" --stage writer \
  --max-calls 1 --max-tokens 1052000 --deadline 40

uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_checkpoint" --stage verifier \
  --max-calls 1 --max-tokens 1056000 --deadline 30

uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_checkpoint" --stage critic --export \
  --max-calls 7 --max-tokens 7400000 --deadline 80
```

Use `--stage resume --export` with an approved budget to run all remaining stages. From a validated draft, the writer, verifier, and critic need at most nine model calls total within the 210-second extended profile. The command stops at the first nonpassing stage. A transport failure retains the previous checkpoint and its charged reservations. The `--revise-writer` option remains available for legacy checkpoints rejected by the former editorial gate. A draft audit rejection requires a fresh architect checkpoint.


For a semantic rejection, use the targeted repair command. The checkpoint keeps rejected findings
with their passage IDs, categories, and reasons in the private file. Repair restores rejected
optional passages to canonical text. If the briefing was rejected, the writer receives only its
briefing packet and specific finding. Every unaffected edit is retained. The repaired candidate
must pass a fresh factual verification before the independent critic can run.

```sh
uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_checkpoint" --stage verifier --repair-fidelity \
  --max-calls 3 --max-tokens 1200000 --deadline 100
```

The command allows one repair. An older rejected checkpoint may need one verifier call to recover
its findings. Repair then uses at most one briefing call and one full verification call. A second
semantic rejection blocks acceptance. After a passing repair, resume or run the critic stage with
its own approved budget.


The private checkpoint records stage results, model configuration, tool provenance, cumulative reported usage, and unsettled reservations. It checks the stored digest, recompiles with the stored seed, reapplies the writer overlay, checks factual review coverage, and replays the critic's investigation against the current rules before export. The digest detects accidental edits to trusted local artifacts. Keep the checkpoint directory and its accepted replay file outside Git and frontend assets. Earlier checkpoints and accepted replays retain their original case names when resumed or played.

Only a passed critic stage with all prior gates passed can produce `accepted-case.json` through `--export`. If review completed previously, use `--stage export --max-calls 0 --max-tokens 0 --deadline 10`. To play the resulting case, set `ALIBI_V2_PREGENERATED_PATH="$alibi_checkpoint/accepted-case.json"` in the launcher command below.


## Finish or retry the detective critic

The critic gets up to six investigation turns, followed by one structured verdict request
with tools disabled. The report distinguishes investigation turn exhaustion from verdict
validation failures, malformed tool arguments, and model refusals. A legacy `invalid_output`
entry with five requests does not identify which failure occurred.

With factual verification already complete, run the critic under a seven-call bound.

```sh
uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_checkpoint" --stage critic --export \
  --max-calls 7 --max-tokens 7400000 --deadline 80
```

If the final request fails, the private checkpoint saves the transcript, retrieved evidence
and ordered tool batches. The next critic invocation replays those batches against the game
engine and confirms that the transcript matches. It then allows one tool-free verdict retry.
A factually verified checkpoint that exhausted its verdict retry under the previous critic contract gets one fresh investigation under the revised contract. Use the seven-call budget for that upgrade. The checkpoint retains its original draft, writing, factual review and usage history.

```sh
uv run python -m evaluation.v2_generation_checkpoint --live \
  --checkpoint-dir "$alibi_checkpoint" --stage critic --export \
  --max-calls 1 --max-tokens 1056000 --deadline 20
```

## Playtest a factually verified candidate before acceptance

```sh
uv run python -m evaluation.v2_generation_playtest \
  --checkpoint-dir "$alibi_checkpoint" --port 8878
```

Open `http://127.0.0.1:8878/`. This developer-only server binds to loopback, uses scripted
witnesses, and labels the candidate **UNVALIDATED**. It leaves the checkpoint untouched and
creates no export. The accepted replay loader rejects its preview case ID.

## Full synchronous-style evaluation, after explicit budget approval

Set up existing course Vertex ADC and an authorized `GOOGLE_CLOUD_PROJECT`. The following proposes one sample, at most 16 model calls, and a total input-plus-output reservation limit of 1.2 million tokens. Each call reserves the supported models' full input window and configured output cap before dispatch, then settles against reported usage. Failed or unaccounted calls keep their reservation, which can stop later calls. The approved token ceiling and any approved spend limit should determine the final arguments.

```sh
umask 077
alibi_eval_dir="$(mktemp -d)"
uv run python -m evaluation.v2_generation_eval --live --samples 1 \
  --timeout-profile extended --deadline 210 --max-calls 20 --max-tokens 21100000 \
  --save-case "$alibi_eval_dir/case.json" > "$alibi_eval_dir/generation.json"
```

Use `--rates /path/to/approved-vertex-rates.json` to include estimated USD per stage. That file maps exact model IDs to `[input USD per million, output USD per million]` for the billing tier and date. Estimates use reported input and output counts. Use the provider billing record for requests with unknown usage or charges outside those figures. The report contains elapsed time, actual model IDs, stage outcomes, token counts, whether proof and fidelity passed, and the narrative ratings.

Use the observed stage times to assess whether synchronous generation fits the 135-second budget. Keep the resulting case JSON private. It contains the full solution and must live outside the frontend and git. Its stored digest checks for accidental edits. Loading is intended for trusted evaluator artifacts.

```sh
ALIBI_V2_LIVE_GENERATION=1 ALIBI_V2_LIVE_CHARACTERS=0 \
  ALIBI_V2_PREGENERATED_PATH="$alibi_eval_dir/case.json" \
  uv run uvicorn app:app --host 127.0.0.1 --port 8878
```

In this configuration **Accepted generated case replay · no live generation** opens a new session from the already reviewed case, retaining its generated source and trace with zero generation requests. If the configured artifact is missing or invalid, the replay option is disabled. A direct generation request in that state returns the labeled reference fallback.

## Paired writer pilot, after separate budget approval

The command below generates one shared architecture and runs a Flash-Lite writer and a Flash writer using the same fact packets and evaluation criteria. Each arm has one attempt. The report contains the shared packet digest and the arm's elapsed time plus the shared architecture cost in time. Stage-level usage and cost attribution keep the shared architect call counted once.

```sh
umask 077
alibi_writer_dir="$(mktemp -d)"
uv run python -m evaluation.v2_generation_eval --live --compare-writers --samples 1 \
  --timeout-profile extended --deadline 210 --max-calls 19 --max-tokens 20100000 \
  --save-arms "$alibi_writer_dir" > "$alibi_writer_dir/comparison.json"
```

Use the same optional rates file for both arms. Keep outputs private, mask which model wrote each arm for editorial preference, and give each cold player only one arm because the solution is shared. Record completion time and stalls. The release case should be an accepted generated artifact and pass a fresh human playtest within the intended 15–30 minutes. No live trial or comparative quality claim is included in this change.
