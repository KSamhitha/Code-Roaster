# Code Roaster

Roasts your code, then gives real fixes. Roasts are grounded in static analysis (ESLint for JS/TS, Ruff for Python) plus code facts computed by the API.

## Why grounding matters: same code, before and after

The test file [`buggy_get_user.js`](evals/cases/buggy_get_user.js) has two real bugs: an off-by-one that makes every call crash, and a missing `return`.

| | Day 1: prompt only | Day 2: linter + confidence levels |
| --- | --- | --- |
| Off-by-one crash | Called an "opinion" | **SUSPECTED**, with failing input `getUser([{ id: 1 }], 1)` → TypeError |
| Missing return | Called an "opinion" | **SUSPECTED**, with an input |
| `var`, `==`, unused variable | Mentioned loosely | **LINTER**, with exact line numbers from ESLint |
| Invented facts | Yes (on clean code: a false "3-space indentation") | None. Formatting facts are computed in code |

**What changed:** every issue is now labeled by how it's known. LINTER means a tool proved it. SUSPECTED means the model found it and must give an input that breaks the code. OPINION is style only and can't state facts about the code.

![Day 2 roast with linter panel](docs/images/day2-buggy-roast.png)

Full outputs: [Day 1 roast](docs/before-after/day1-buggy-roast.md) · [Day 2 roast](docs/before-after/day2-buggy-roast.md)

## Project layout

```
api/      FastAPI backend (Python 3.14); api/lint/ holds the ESLint + Ruff config
web/      Next.js frontend
prompts/  Prompt templates, loaded at runtime
evals/    Test cases for the roast prompt, with expected results
docs/     Before/after roast outputs and screenshots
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