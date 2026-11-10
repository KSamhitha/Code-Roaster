# Code Roaster

Roasts your code, then gives real fixes. Roasts are grounded in static analysis (ESLint for JS/TS, Ruff for Python) plus code facts computed by the API.

```
api/      FastAPI backend (Python 3.14); api/lint/ holds the ESLint + Ruff config
web/      Next.js frontend
prompts/  Prompt templates, loaded at runtime
```

## Run locally

### 1. API (http://localhost:8000)

```bash
cd api
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # then set ANTHROPIC_API_KEY
uvicorn app.main:app --reload --port 8000
```

Check it: `curl http://localhost:8000/health` should print `{"status":"ok"}`.

Outside Docker, linting needs Node 22 and the pinned ESLint toolchain (`cd api/lint && npm ci`); Ruff comes from `requirements.txt`. Without them the roast still works, but the response says the linter was unavailable.

### Or run the API in Docker

```powershell
docker compose up --build        # API on http://localhost:8000, reads api/.env
```

### 2. Web (http://localhost:3000)

```bash
cd web
npm install
cp .env.example .env.local    # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

Open http://localhost:3000, paste some code, click **Roast**.

## Tests

```powershell
# Everything, including the real-linter tests (recommended):
docker build -f api/Dockerfile --target test -t code-roaster-api:test .
docker run --rm code-roaster-api:test

# Locally (tests marked `linters` are skipped if ESLint/Ruff aren't installed):
cd api; pytest
```

The tests mock the Anthropic client, so they need no API key and make no network calls.

## API

- `GET /health` returns `{"status": "ok"}`
- `POST /roast` takes `{"code": str, "language": "javascript"|"typescript"|"python", "level": "mild"|"medium"|"savage"}` and returns `roast`, `findings` (tool, rule, line, column, message, severity), `linter_ok`, `linter`, `linter_error`, `facts`, `model` (the model that actually answered) and `served_by_fallback`. Code over 20,000 characters gets a 413.

Each LLM call logs requested model, the model that answered, served_by_fallback, tokens in/out, estimated cost (priced from the model that answered) and latency to stdout.
