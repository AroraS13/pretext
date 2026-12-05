# Start here (both teammates)

This bundle contains a working deterministic starter game, four parallel work packages, 14 issue bodies, and relevant course example files. No real agents, GitHub repository, or Cloud Run deployment have been completed yet.

## 1. Owner: create repository and tickets

Extract the ZIP and open Terminal in `alibi/`. The instructor explicitly requires the initial DESIGN.md to be written by hand before building. Write the first version yourselves before committing the scaffold or running coding agents; update it yourselves at the end. The scaffold was prepared during planning, so don't claim it was generated after the design was written. Do not copy AI-authored prose into DESIGN.md. The setup script checks its presence and word count only, not authorship.

Install GitHub CLI if needed (`brew install gh`), authenticate with `gh auth login` and `gh auth setup-git` if needed. Ensure `uv` is installed (course examples use uv). Run:

    python3 tools/bootstrap_github.py --teammate THEIR_GITHUB_USERNAME

This locks dependencies, initializes the repo, commits the scaffold plus your student design, creates a PRIVATE repository under your authenticated account, pushes `main`, creates four branch refs, invites your teammate, creates 14 issues, and attempts/reads back actual issue assignments. It does not force-push. If the default `alibi` repo already exists, use `--repo alibi-final` or another unused name. If a teammate assignment is pending, have them accept the invite and rerun the same command with `--skip-invite`; existing ticket markers prevent duplicates.

The script was syntax-checked but not executed against GitHub. If your machine lacks credentials or lock resolution fails, it stops instead of claiming success. No cloud or model calls in bootstrap. You must supply your teammate's real username. Do not manually invite grader `x` until the original instructions confirm that username. The other grader accounts must be added before submission.

## 2. Teammate: accept invitation, clone, get course reference files

    gh repo clone OWNER/alibi
    cd alibi

Copy `course-reference/` from the extracted handoff into the clone (or extract from your course ZIPs using the source map). These course files are deliberately gitignored; do not publish them unless permitted. If repository name differs, clone the actual name.

## 3. Both: run two parallel worktrees

Owner runs:

    bash tools/worktrees.sh owner

Teammate runs:

    bash tools/worktrees.sh teammate

Each printed path is a separate worktree. Open each in its own VS Code/Codex agent. The owner opens `generation` and `exploration-ui`; teammate opens `suspects` and `interrogation-ui`. Copy the corresponding prompt from `docs/AGENT_START_PROMPTS.md` into each agent. Use high reasoning for backend agents and medium for UI. Agents can implement independently from the frozen contracts, local starter game, and mock data. No unapproved live calls or cloud changes. Each branch should eventually open a separate PR against main.

## 4. Baseline sanity check (optional, no paid calls)

    uv sync
    uv run pytest -q
    uv run uvicorn app:app --host 127.0.0.1 --port 8000

Open http://localhost:8000. The starter case is playable through accusation. Generation and interrogation deliberately return 501 until agent lanes are implemented. Stop with Ctrl+C. The supplied `pyproject.toml` pins the course critic example's SDK/LiteLLM versions; a new root lockfile was not generated in the offline sandbox. The bootstrap resolves it on your machine. The foundation was tested with the sandbox's installed FastAPI/Pydantic/Pytest, not with a freshly resolved environment or live Gemini.

## 5. After four branches are ready

Use the integration prompt and issues E1–E4. Review, approve and merge PRs, run bounded live model smoke tests (if explicitly approved), deploy with Developer Connect/IAP per professor, verify all 3 grader tasks, actual cost, README, submission.json, student-authored DESIGN.md, repo access and deadline. Keep service running. Do not let an agent claim a test or deployment occurred without verifying it.
