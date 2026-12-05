# Copy/paste prompts for four independent coding agents

Run these only after initial DESIGN.md is authored/committed by students and repo bootstrap succeeds. Each prompt assumes you open the named worktree in a separate VS Code/Codex session. Use high reasoning for backend, medium for UI; run independently. Give both agents access to the local course-reference directory. They may write code and offline tests; no live calls or cloud changes unless separately approved.

## Lane A (repo owner, work/generation)

Read AGENTS.md, docs/HANDOFF.md, docs/CONTRACTS.md, issues/A1.md, A2.md and A3.md. Inspect the course examples listed in those tickets, especially wikipedia-deck-critic/common.py and call_loop.py. Implement A1–A3 fully in your owned paths only. Use course OpenAI Agents SDK + LiteLLM Vertex model adapter; the deterministic compiler and engine already exist. Preserve the independent critic's player-only context and actual tool-driven investigation. Add deterministic evaluation fixtures and fake-run tests, bounded opt-in live runner, redacted usage and traces. Do not modify shared files, DESIGN.md, another lane, or run live API calls. If blocked by a contract, report it clearly rather than making unilateral changes. Run offline tests, commit your branch, push if explicitly authorized in your coding session, and report files changed, tests, limitations and PR details. Do not merge.

## Lane B (teammate, work/suspects)

Read AGENTS.md, docs/HANDOFF.md, docs/CONTRACTS.md, issues/B1.md, B2.md and B3.md. Inspect agents-sdk-web/app.py, wikipedia-deck-critic/common.py, guardrails-password-challenge-web/app.py and nyc-311-agent-improved/task.py. Implement stateful scoped suspect agents with actual SDK function tools, structured SuspectDecision and output guardrail, using existing engine context/commit contract. Add deterministic gold evals, fake model tests, bounded opt-in live runner and redacted usage. Only edit owned files. No free-form factual text, secret leakage, live paid calls, cloud changes, DESIGN.md changes or merges. Run offline tests; commit and push if authorized; report tests, limitations and PR details.

## Lane C (repo owner, work/exploration-ui)

Read AGENTS.md, docs/HANDOFF.md, docs/CONTRACTS.md and issues/C1.md,C2.md. Build a polished lightweight noir point-and-click mystery UI in frontend/case.js and case.css, optional original SVG/CSS assets. Keep gameplay responsive, use the existing renderCase/view/action API, tactile safe puzzle, evidence selection, accusation, clear result and redacted generation trace. Use starter and mock generated state; do not wait for other agent lanes or modify shared shell/contracts. No external copyrighted assets, paid calls, DESIGN.md edits or merges. Test desktop/mobile and offline; commit and report PR details if authorized.

## Lane D (teammate, work/interrogation-ui)

Read AGENTS.md, docs/HANDOFF.md, docs/CONTRACTS.md and issues/D1.md,D2.md. Build polished suspect cards, interrogations, contextual quick questions, evidence selection/confrontation, separate testimony history, loading and closed-case states. Use only frontend/interrogation.js, interrogation.css and owned assets, existing renderInterrogation/view/action contract. Mock API until B merges. No shared edits, raw HTML for untrusted text, paid calls, DESIGN.md edits or merges. Run offline UI checks; commit and report PR details if authorized.

## Integration (after all four PRs)

Read issues/E1–E4 and AGENTS.md. Review actual PR changes and tests; merge only with human approval, resolve shared contract issues, run offline full suite and complete browser playthrough, verify source labels and no leaks. Ask humans before live model calls or GCP mutation; use course Developer Connect and IAP guide. Update README with verified details and concept paths, prepare submission.json only after supplied UNIs and live URL. Never author/edit DESIGN.md. Report genuine failures, actual eval and cost, blockers and final checklist.
