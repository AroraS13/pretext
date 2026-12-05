# Course source map

The two supplied ZIP exports contain 35 nested examples. The handoff includes selected source files (not large datasets) in the gitignored `course-reference/` directory. Keep the original course archives for teammates if needed.

- `agents-sdk-web/app.py`: Agent, Runner, ModelSettings, LitellmModel, function_tool, RunHooks; SQLiteSession (instance-local). `pyproject.toml` provides dependency baseline. We use engine-owned session state rather than a second independent SDK conversation store to avoid cross-character contamination.
- `wikipedia-deck-critic/common.py`: RunContextWrapper and tools writing into a dataclass, model defaults, MAX_ROUNDS. `call_loop.py`: Python invokes separate generator and critic runs and relays feedback. We prefer that variant over handoffs/critic-as-tool to enforce isolation and deterministic bounds. Its `critic_tool.py` and `handoffs.py` are retained as optional reading, not extra claimed concepts.
- `guardrails-password-challenge-web/app.py`: typed `output_type=Verdict`, `@output_guardrail`, `GuardrailFunctionOutput`, tripwire handling. Adapt deterministic authorized testimony checks, not password string matching or merely prompting.
- `nyc-311-agent-improved/task.py`: inspect_ai `deterministic_checks`, known targets and metrics. We use pytest/JSON gold fixtures and deterministic checks rather than bring the large dataset or SQL stack. Its `main.py` illustrates permission enforcement in code, not just prompt.
- `gemini-web-tool-calling/app.py`, `tools.py`: basic tool-call loop and FastAPI host. Main runtime uses SDK version rather than duplicate custom loop.
- Class deployment guide (read separately): Developer Connect, automatic builds on main, bind `$PORT` and `0.0.0.0`, IAP access restricted to Columbia. The course suggests buildpack with `uvicorn app:app --host 0.0.0.0 --port $PORT`; a Dockerfile is included for explicit reproducibility.

The excerpts are course-provided baselines. Keep attribution and do not commit course references unless redistribution permission is confirmed. No code was copied from unrelated Project 1/2 repositories.
