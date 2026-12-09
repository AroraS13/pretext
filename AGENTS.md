# Pretext coding-agent rules

- Read the [architecture](docs/V2_CONTRACTS.md), [deployment guide](docs/V2_PLAYTEST.md), and assigned issues. Work on the assigned branch and coordinate shared engine, contract, compiler and frontend changes. Leave the student-authored `DESIGN.md` untouched.
- Use the OpenAI Agents SDK, LiteLLM, Vertex AI and FastAPI. Keep local agent code in `pretext_agents/`. Course examples stay private in `course-reference/`. Keep the existing `ALIBI_` configuration aliases and `X-Alibi-Activity-*` headers compatible.
- The engine owns canonical evidence, testimony and proof. Check ownership, gates, supersession and revisions on the server. Ordinary generated dialogue stays unverified in the transcript. Verify selected testimony and label canonical recovery. Keep private case data, prompts, credentials and raw traces out of browser payloads, shared logs and Git.
- Keep provider timeouts, SDK turns and session budgets bounded. Only suspect and interview-verifier timeouts may retry once within their existing deadlines. Generation gets at most one revision. Paid calls, cloud actions, force pushes, PR merges and deployment require explicit authorization.
- Use `uv run pytest -q` and the [offline evaluations](evaluation/README.md). Smoke-test changed UI with mocked responses. Report actual checks, failures and unresolved risks in the PR.
