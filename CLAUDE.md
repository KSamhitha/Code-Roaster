# Code Roaster: project context

## What this is
A web app that roasts code in a funny way and then gives real, useful feedback. Every roast is grounded in real static-analysis findings (ESLint for JS/TS, Ruff for Python) and in code facts computed by the API (line count, indentation, semicolons). The model labels every issue LINTER (from a finding), SUSPECTED (its own bug, only with a line, a concrete failing input and the result) or OPINION (style; may not state facts about the code unless they come from the code facts).

## Stack
- /web: Next.js (App Router, TypeScript, Tailwind), deployed on Vercel
- /api: Python 3.14, FastAPI, Pydantic v2, deployed with Docker on Render or Fly.io (api/Dockerfile, built from the repo root; also bundles Node 22, ESLint 9 and Ruff, with lint config in api/lint/)
- /prompts: prompt templates as .md files, loaded at runtime, never hardcoded
- /evals: eval suite for the roast pipeline, run by Prompt CI (sibling folder ../prompt-ci; see "Evals" below)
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

## Evals
- evals/roast_suite.yaml is the single source of truth for what each case in evals/cases/ should produce (expected_rules, planted_bugs, score_range in each test's vars). Don't repeat expectations elsewhere.
- CI (.github/workflows/evals.yml): job "checks" (every PR, free: api pytest with real linters, suite --dry-run --no-env-file); job "evals" (paid) only on the "run-evals" PR label or workflow_dispatch (input max_cost, default 2.00). It compares the run with evals/baseline/summary.json (`prompt-ci compare --warn-only llm_judge`) and posts one PR comment, found by `<!-- prompt-ci-report -->`. The job fails only on a regression or exit 2. Never trigger evals on push, and never use pull_request_target. Secrets: ANTHROPIC_API_KEY and PROMPT_CI_TOKEN.
- evals/baseline/summary.json is what CI compares against. It comes from a CI run's artifact, never a local run (PRs restore CI's cache). Update it only on purpose (see evals/baseline/README.md), never just to turn a red run green.
- evals/roaster_target.py runs the /roast pipeline in-process for Prompt CI (no rate limit, no budget); evals/checks.py holds the custom checks. Baseline and failure analysis: evals/BASELINE.md.
- Setup (once, from api/): `.\.venv\Scripts\python.exe -m pip install -e ../../prompt-ci` (a local dev tool; never add it to requirements.txt).
- Run from the repo root: `api\.venv\Scripts\prompt-ci.exe run evals/roast_suite.yaml --dry-run`, then with `--max-cost 2.00 --timeout 200 --out evals/results/suite`. Real runs cost money (~$1 for all 48): only the user starts them.
- Vars are part of the cache key: editing a test's expectations re-runs that test. Editing checks is free, except llm_judge checks.
- llm_judge checks (judge: claude-haiku-5-5, set in the suite's `judge:` section) cover what rules can't: roast_contradicts_issues and insults_person (all tests), fix_actionable (planted, messy, long, injection), noncode_acknowledged (non-code). Verdicts are cached separately in .prompt-ci-cache/judge/; a new or reworded question re-asks the judge (~$0.0002 a call; all 131 cost $0.021) but never re-runs a roast. Keep questions narrow and yes/no. A judge failure is not a roast failure until someone reads the roast: BASELINE.md records judge-right vs judge-wrong for each one.
- The suite's `env_file: ../api/.env` gives judge calls the key, even when every roast is cached. New cases need a real failing input that you ran, and must pass api/tests/test_eval_suite.py (real linter output == expected_rules).
- An eval day only measures: don't change prompts or pipeline behaviour unless the task says so.
