# syntax=docker/dockerfile:1
# Image for the agent: reads email tasks from Redis, returns plans (ADR-002, ADR-011).
# Build from the repository root (the uv workspace):
#   docker build -f services/agent/Dockerfile -t scheduling-agent-agent .
#
# Same hardening as the other images. The agent gets no database driver and no Google
# libraries: only its own code, shared, and the Anthropic SDK (CI checks this).

# ---- Stage 1: install dependencies with uv -----------------------------------------
FROM python:3.13-slim@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90 AS build

COPY --from=ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# uv needs every workspace member's pyproject.toml to read the workspace (tests/test_repo.py).
COPY pyproject.toml uv.lock ./
COPY packages/db/pyproject.toml packages/db/
COPY packages/shared/pyproject.toml packages/shared/
COPY services/agent/pyproject.toml services/agent/
COPY services/api/pyproject.toml services/api/
COPY services/google_gateway/pyproject.toml services/google_gateway/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --package agent --no-install-workspace

COPY packages/shared packages/shared
COPY services/agent services/agent
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --package agent --no-editable

# ---- Stage 2: runtime -------------------------------------------------------------
FROM python:3.13-slim@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90

# No pip at runtime: dependencies come from uv in the build stage, and pip's own vendored
# libraries (urllib3, msgpack, ...) were the only HIGH findings in Trivy's first scan.
RUN rm -rf /usr/local/lib/python3.13/site-packages/pip /usr/local/lib/python3.13/site-packages/pip-*.dist-info /usr/local/bin/pip*

# Security fixes Debian published after this base image was built (Trivy, 17.11 and 30.11). Pinned, so a
# rebuild installs the same thing. Remove when the base image includes them.
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade zlib1g=1:1.3.dfsg+really1.3.1-1+deb13u1 libzstd1=1.5.7+dfsg-1+deb13u1 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

COPY --from=build --chown=root:root /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

USER 10001:10001

# A queue worker: no port, no HTTP server, so no health check. Compose restarts it.
CMD ["python", "-m", "agent.worker"]
