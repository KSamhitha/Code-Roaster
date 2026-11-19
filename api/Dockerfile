# Build from the REPO ROOT (the image also needs /prompts and /evals):
#   docker build -f api/Dockerfile -t code-roaster-api .
#   docker build -f api/Dockerfile --target test -t code-roaster-api:test .
#
# Layout inside the image mirrors the repo, so default paths resolve without extra env vars:
#   /srv/api/app, /srv/api/lint, /srv/prompts, /srv/evals (test stage only)

# --- Stage 1: pinned ESLint toolchain (Node 22 LTS) ---------------------------------------
FROM node:22.23.4-bookworm-slim AS lint-deps
WORKDIR /srv/api/lint
COPY api/lint/package.json api/lint/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund

# --- Stage 2: shared base: Python 3.14 + Node binary + linters + app ----------------------
FROM python:3.14-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Node runtime only (no npm needed at runtime). libstdc++ is required by the node binary.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=lint-deps /usr/local/bin/node /usr/local/bin/node

WORKDIR /srv/api
COPY api/requirements.txt ./
RUN pip install -r requirements.txt

COPY --from=lint-deps /srv/api/lint/node_modules ./lint/node_modules
COPY api/lint/eslint.config.js api/lint/ruff.toml api/lint/package.json ./lint/
COPY api/app ./app
COPY prompts /srv/prompts

# Fail the build early if a linter can't start.
RUN node --version && node lint/node_modules/eslint/bin/eslint.js --version && ruff --version

RUN useradd --create-home --uid 10001 roaster
USER roaster

# --- Stage 3: tests (pytest + real linters + eval fixtures) --------------------------------
FROM base AS test
USER root
COPY api/requirements-dev.txt api/pyproject.toml ./
RUN pip install -r requirements-dev.txt
COPY api/tests ./tests
COPY evals /srv/evals
USER roaster
# Linter tests must run (and fail if the linters are broken), never be skipped.
ENV REQUIRE_LINTERS=1
CMD ["python", "-m", "pytest", "-v", "-p", "no:cacheprovider"]

# --- Stage 4: runtime (default target) ----------------------------------------------------
FROM base AS runtime
EXPOSE 8000
# Render (and most hosts) set $PORT; locally it's unset, so 8000. `exec` lets uvicorn receive
# SIGTERM directly for a clean shutdown. --no-proxy-headers: X-Forwarded-For is handled only by
# app/ratelimit.py (and only when TRUST_PROXY=true), never rewritten by uvicorn first.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --no-proxy-headers"]
