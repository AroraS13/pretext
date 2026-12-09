FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY app.py ./
COPY pretext ./pretext
COPY pretext_agents ./pretext_agents
COPY frontend ./frontend
ENV PATH="/app/.venv/bin:$PATH"
ENV PORT=8080
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port \"${PORT}\" --workers 1"]
