# Code Roaster

Roasts your code, then gives real fixes. Roasts are grounded in static analysis (ESLint / Ruff, coming soon).

```
api/      FastAPI backend (Python 3.12+)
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

### 2. Web (http://localhost:3000)

```bash
cd web
npm install
cp .env.example .env.local    # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

Open http://localhost:3000, paste some code, click **Roast**.

## Tests

```bash
cd api
pytest
```

The tests mock the Anthropic client, so they need no API key and make no network calls.

## API

- `GET /health` returns `{"status": "ok"}`
- `POST /roast` takes `{"code": str, "language": "javascript"|"typescript"|"python", "level": "mild"|"medium"|"savage"}` and returns `{"roast": str}`. Code over 20,000 characters gets a 413.

Each LLM call logs model, tokens in/out, estimated cost and latency to stdout.
