FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /uvx /bin/
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock* ./
RUN uv sync --frozen --no-dev || uv sync --no-dev
COPY backend/ .
RUN uv sync --frozen --no-dev || uv sync --no-dev

FROM python:3.12-slim
RUN groupadd --system agent && useradd --system --gid agent --home /app agent
WORKDIR /app
COPY --from=builder --chown=agent:agent /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN mkdir -p /data/artifacts && chown agent:agent /data/artifacts
USER agent
EXPOSE 8000
CMD ["uvicorn", "enterprise_agent.main:app", "--host", "0.0.0.0", "--port", "8000"]
