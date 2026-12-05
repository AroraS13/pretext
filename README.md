# Alibi

Alibi is an agentic detective game at Blackwood Manor. This is the initial development scaffold: the deterministic investigation is playable, while mystery generation and suspect agents remain to be implemented. The goal is dynamic replayable cases and evidence-driven interrogation.

## Setup

Install Python/uv, run `uv sync`, `uv run pytest -q`, then `uv run uvicorn app:app --reload --port 8000`. Open http://localhost:8000. Starter case runs without model credentials. Follow `docs/HANDOFF.md` and `docs/CONTRACTS.md` for parallel work. `course-reference/` is local-only course material, not tracked.

## Submission status (integration owner to complete)

Deployment URL: **not deployed yet**. Replace this with the verified Cloud Run URL before submission.

Three grader tasks (planned; verify exact steps, expected results and duration after implementation):
1. Start the starter case, inspect the display case and catalog card, inspect the register, unlock and inspect the safe, cite the relevant clues and accuse the correct suspect. Expected: deterministic case resolution.
2. Start another starter case, question a suspect, gather and present the register, ask about their credential, revisit their testimony. Expected: agent makes a valid scoped disclosure and remembers the admission.
3. Generate a new mystery, inspect its redacted validation trace, then investigate it. Expected: independent critic uses game tools; accepted case is labeled generated, fallback explicitly labeled if validation fails.

Planned course concepts (replace with verified file references after implementation): structured output, RunContext/State, guardrails, Generator/Critic, offline eval suite. See `docs/HANDOFF.md` for planned mapping. Do not claim unimplemented concepts.

Course-required `DESIGN.md` must be handwritten by students and committed before development. Final `submission.json` needs the actual deployment URL and both Columbia UNIs/emails. See `submission.example.json` only as a reminder; it is not a valid submission.
