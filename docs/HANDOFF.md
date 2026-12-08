# Pretext parallel build handoff

Objective: a playable point-and-click mystery, with an independent generator/critic loop and stateful suspect agents. Artifact theft, one mansion, four suspects, one safe puzzle, evidence and final accusation. Finish in 1–2 days, do not add a game engine, RAG, voice, Firestore, NPC movement, procedural maps or unrelated integrations. The actual agents are the core; the UI should feel like a game rather than an API demo.

## First (human only)

Both students agree on scope and write the initial DESIGN.md yourselves (six sections, max 1000 words, start before building; update at end). No AI-generated design document. `README.md` and `submission.example.json` are scaffolds; actual `submission.json` must be created with live URL and both UNIs before submission. The scaffold is original project preparation, not a claim that the assignment is done. Follow the professor's deployment guide at https://docs.google.com/document/d/1GZHWyRmOGXGJqsiIPMypKUZFRVTReCDJgC_8AdekaXk/edit.

## What is already here

Validated starter case, schema contracts, deterministic compiler, unique culprit checks, game engine, safe, evidence gating, per-game memory, canonical testimony gating, isolated bounded session store, FastAPI shell, minimally playable starter frontend, agent model adapter, Dockerfile, 7 offline tests, ticket/branch bootstrap, selected local course source files. Agent endpoints are placeholders until A/B complete. No generated case, actual agent interrogation, actual model eval, token estimate, cloud deployment, or GitHub repo has been completed by the scaffold. `uv.lock` must be generated on a network-enabled developer machine. Run `uv sync` or the bootstrap script and commit the resulting lock. No SDK calls have been tested; exact model availability is course-project-dependent.

## Four parallel worktrees (two per person)

| Lane | Owner | Branch | Issues | Exclusive files |
|---|---|---|---|---|
| A | Student 1 (repo owner) | work/generation | A1–A3 | `alibi_agents/generation*`, `alibi_agents/critic*`, `tests/test_generation*`, `evaluation/generation*` |
| B | Student 2 | work/suspects | B1–B3 | `alibi_agents/suspect*`, `tests/test_suspect*`, `evaluation/suspect*` |
| C | Student 1 | work/exploration-ui | C1–C2 | `frontend/case.js`, `frontend/case.css`, `frontend/assets/case/`, `tests/test_case_ui*` |
| D | Student 2 | work/interrogation-ui | D1–D2 | `frontend/interrogation.js`, `frontend/interrogation.css`, `frontend/assets/suspects/`, `tests/test_interrogation_ui*` |

Lanes A/B implement the most important agentic work; UI lanes can begin from the frozen contracts and mock responses independently. Each lane works sequentially on its own issues, all four lanes in parallel. No other branch can modify your owned files. Use separate worktrees rather than switching branches in one directory. Reference folder is gitignored: copy it into each worktree or set a local symlink to the shared original (do not commit). The two students can exchange the handoff ZIP or independently extract course examples; do not publish course source without permission.

A1–A3 and B1–B3 are concept-critical. Merge the agent PRs first, then frontend PRs, then integration owner handles shared files, E1–E4. Each PR should use `Closes #<actual issue number>` after verifying issue numbers from GitHub. Do not claim all completed merely because tests were written. Integration owner resolves actual cross-lane defects; changes to schemas or public APIs must be coordinated.

## Five claimed concepts (three course groups)

1. Structured output (Tools and Harnesses): typed `CaseDraft`, `CriticVerdict`, `SuspectDecision`, actual SDK `output_type` and validation, not just Pydantic API models.
2. RunContext / State (Tools and Harnesses): typed context passed to `Runner.run`, scoped SDK tools use `RunContextWrapper`, persistent per-case progress and suspect-specific history across turns.
3. Guardrails (Tools and Harnesses): actual SDK output guardrail on suspect decision plus deterministic server authorization, candidate/puzzle checks and canonical fact rendering.
4. Generator/Critic (Multi-Agent): separate fresh-context `Runner.run` calls; critic independently plays the case through tools, feedback drives one real revision, acceptance uses ground truth outside critic, deterministic checks; labeled fallback on failure.
5. Offline eval suite (Evaluation): committed gold cases/expected behavior, deterministic scoring of agent runs including allowed disclosures, correct culprit, cited evidence, and leakage; mocked runs useful for repeatability, bounded real eval optional but strongly preferable for meaningful evidence. No need for extra concepts; do not claim Hooks/observability as separate concepts merely because logging exists.

## Start locally

`uv sync` then `uv run pytest -q` and `uv run uvicorn app:app --reload --host 127.0.0.1 --port 8000`. Visit http://localhost:8000. No credentials needed for starter. Use the course's ADC setup and GCP project for live model calls only after explicit approval. `.env.example` documents override variables; set through shell export or `uv run --env-file .env ...` if using a local file. Do not hardcode secrets. The course examples use `vertex_ai/gemini-3.5-flash-lite` with global location; the critic example uses `vertex_ai/gemini-3.5-flash`. Check availability in your actual GCP project. The fallback is visibly labeled, not a successful agent run.

## Scope and completion criteria

Every grader task must work within 5 minutes, ideally <60 seconds generation and <15 seconds interrogation. Cap generation at two attempts, max turns and provider timeout, enforce an overall wall-clock time budget (e.g. 60–90 seconds), no automatic provider retries. Any fallback must be labeled. Make sure generated case really varies. Suspect can withhold or disclose only allowed statements; no arbitrary free-form facts. For live tests use budget agreed by humans, record input/output token usage and time; report observed costs, not an invented price. All tests must be reproducible offline and paid runs opt-in.

Day 1: both write initial doc, bootstrap and start all four lanes; merge core agents first. Day 2: integrate, smoke-test complete playthrough, run bounded model evals if authorized, deploy with continuous deployment, verify grader tasks. December 8 buffer for failures. December 9 11:59 PM submission; December 10 demo. If short of time, drop art/polish first, not the five concepts or deployment. Use a completed run open in another tab.

## Final submission gate

README includes live deploy URL, project description, exact three grader tasks/expected outcomes, five concepts and actual implementation paths. Initial DESIGN.md before code and manually updated final under 1000 words (user story/design/evaluation/token cost/metrics/risks). `submission.json` real URL and both Columbia UNIs/emails; repository access for grader accounts from assignment (verify `x` before invite). GCP Cloud Run Developer Connect GitHub continuous deploy from main, single instance/worker, Identity-Aware Proxy restrict to Columbia per guide, actual grader login smoke test. Verify redeploy on push, keep app running until grades released. No model or deployment success claimed until verified.
