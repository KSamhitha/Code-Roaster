# Code Roaster: project context

## What this is
A web app that roasts code in a funny way and then gives real, useful feedback. Every roast is grounded in real static-analysis findings (ESLint for JS/TS, Ruff for Python) and in code facts computed by the API (line count, indentation, semicolons). The model labels every issue LINTER (from a finding), SUSPECTED (its own bug, only with a line, a concrete failing input and the result) or OPINION (style; may not state facts about the code unless they come from the code facts).

## Stack
- /web: Next.js (App Router, TypeScript, Tailwind), deployed on Vercel
- /api: Python 3.14, FastAPI, Pydantic v2, deployed with Docker on Render or Fly.io (api/Dockerfile, built from the repo root; also bundles Node 22, ESLint 9 and Ruff, with lint config in api/lint/)
- /prompts: prompt templates as .md files, loaded at runtime, never hardcoded
- /evals: test cases for prompts (added in week 2)
- Storage: Supabase (Postgres)
- LLM: Anthropic Claude API via the official Python SDK; model name from env var ROAST_MODEL

## Rules
- Never commit secrets. All keys come from env vars; keep .env.example up to date.
- Every external call (LLM, linter subprocess, GitHub) has a timeout and clear error handling.
- Log tokens in/out, cost estimate and latency for every LLM call.
- Write tests with pytest for /api logic. Run them before saying a task is done.
- Small commits with clear messages. Do not refactor unrelated code.
- Before coding a task: show a short plan and the files you will touch, then proceed.
- When done: list what changed, how to run it, and anything left unfinished.
