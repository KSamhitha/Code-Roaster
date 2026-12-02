# Code Roaster

Roasts your code or a whole GitHub repo, gives it a "Code Crimes" score from 0 (spotless) to 10 (crime scene), then gives real fixes. Every claim is grounded and checked: ESLint and Ruff findings, code facts computed by the API, and a verification step that removes anything the model can't back up. Roasts can be shared with a link and a preview image, but only if you opt in.

![Code Roaster: a roast grounded in linter findings](docs/images/day2-buggy-roast.png)

**Live demo:** [code-roaster-eta.vercel.app](https://code-roaster-eta.vercel.app) · [Example roast](https://code-roaster-eta.vercel.app/r/855ff677-2178-4dcb-81f0-0e034c3dbd96)

## Why grounding matters: same code, before and after

The test file [`buggy_get_user.js`](evals/cases/buggy_get_user.js) has two real bugs: an off-by-one that makes every call crash, and a missing `return`.

| | Day 1: prompt only | Day 2: linter + confidence levels |
| --- | --- | --- |
| Off-by-one crash | Called an "opinion" | **SUSPECTED**, with failing input `getUser([{ id: 1 }], 1)` → TypeError |
| Missing return | Called an "opinion" | **SUSPECTED**, with an input |
| `var`, `==`, unused variable | Mentioned loosely | **LINTER**, with exact line numbers from ESLint |
| Invented facts | Yes (on clean code: a false "3-space indentation") | None. Formatting facts are computed in code |

**What changed:** every issue is now labeled by how it's known. LINTER means a tool proved it. SUSPECTED means the model found it and must give an input that breaks the code. OPINION is style only and can't state facts about the code.

Full outputs: [Day 1 roast](docs/before-after/day1-buggy-roast.md) · [Day 2 roast](docs/before-after/day2-buggy-roast.md)

## How a roast is checked

```mermaid
flowchart LR
    A[Code] --> B[ESLint / Ruff]
    A --> C[Code facts<br/>lines, indentation]
    B --> D[Claude<br/>structured JSON]
    C --> D
    D --> E[Schema check<br/>retry once if invalid]
    E --> F[verify.py<br/>drop unverifiable claims]
    F --> G[Score card + issues]
```

Every issue is labeled by how it's known:

- **LINTER**: a tool found it. Dropped if the rule and line don't match a real finding.
- **SUSPECTED**: the model found it. Dropped unless it includes a realistic failing input.
- **OPINION**: style only. Not allowed to state facts about the code.

## Roast a whole GitHub repo

Paste a public repo URL like `https://github.com/owner/repo`. The API picks up to 8 JavaScript, TypeScript or Python files (40 KB total, 15 KB each), preferring entry points such as `index`, `main`, `app` and `server`. It skips tests, dependencies, build output and minified files, and shows which files were roasted and why others were skipped. Each file is linted separately, then Claude roasts them in one call, and every issue is checked against the file it names.

Safety:

- The URL you type is only parsed, never fetched. GitHub API URLs are built from the owner and repo name, which must match a strict pattern. Other hosts, `localhost`, SSH URLs and `/blob/` links are rejected (by the page and again by the API).
- Private and missing repos return a clear 404. The GitHub token, if set, can only read public repos.
- Text inside the repo, README included, is treated as untrusted, exactly like pasted code.

A small repo roast costs about $0.03.

## Share links and privacy

Roasts are **not saved by default**, because people may paste private code. Ticking "Create a share link" saves the roast and returns a link to a read-only page (score card, roast, issues, and the code with line numbers) with a 1200x630 preview image for social sites.

Storage is a Supabase Postgres table with Row Level Security on and no public policies. Only the API's server-side secret key can read or insert rows, and it has no delete permission. The public read endpoint doesn't return token or cost data.

## Limits and cost controls

The API is public and every roast costs money (about $0.02 for a paste roast and $0.03 for a repo roast), so it protects itself:

- **Rate limits per client IP:** 10 roasts and 3 repo roasts per hour, over a sliding window. Over the limit, the API returns `429 {"error": "... Try again in 12 minutes."}` with a `Retry-After` header, and the page shows that message. Behind Render's proxy the IP comes from `X-Forwarded-For`, but only when `TRUST_PROXY=true`, and it's read from the right (the entry the proxy added), so a forged first entry doesn't bypass the limit.
- **Daily budget:** `DAILY_BUDGET_USD` (default $1.00 per UTC day) counts the cost of every Claude call, retries included. Once it's reached, roasts return `503 {"error": "Daily roast budget used up, try again tomorrow."}` before Claude is called. A warning is logged at 80%. An in-flight roast can go slightly over.
- **Admin stats:** `GET /stats` with `Authorization: Bearer <ADMIN_TOKEN>` shows roasts and cost today against the budget, average cost and latency, retries, verification drops by reason, rate-limit rejections and fallback-served roasts since the process started. Without `ADMIN_TOKEN` it's a 404; a wrong token gets a 401.
- **Deadlines:** each request has an overall time limit (`ROAST_DEADLINE_SECONDS`, default 150s for `/roast`; `REPO_ROAST_DEADLINE_SECONDS`, default 210s for `/roast-repo`), below the page's own 180s / 240s timeouts. No Claude call or retry starts within 15s of the deadline. The SDK retries at most once, and only when that retry fits. Past the deadline the API returns `504 {"error": "The roast took too long, please try again."}`. A call that times out returns no usage, so it's charged to the daily budget at a worst-case estimate: the full prompt plus the whole output cap. On Sonnet 5.5 that's about $0.05 for a snippet and up to about $0.17 for a large repo, doubled if the SDK retry may also have run. These calls are counted as `llm_timeouts` in `/stats`.
- **Output caps:** each Claude call may write at most `MAX_TOKENS` (default 5,000) for a snippet roast or `REPO_MAX_TOKENS` (default 14,000) for a repo roast. These are about 2.5x the largest real outputs logged so far (1,704 and 5,450 tokens). A response cut off at the cap is treated as invalid output: it's retried once with a "keep it shorter" note, then returns a 502. It's never shown as a partial roast.
- **CORS:** only the origins in `ALLOWED_ORIGINS` (exact URLs, never `*`).

**Limits are per instance and in memory.** They reset whenever the API restarts (a redeploy, or Render's free plan waking from sleep), and they would not be shared across several instances (that would need a shared store such as Redis). Set a monthly spend limit in the Anthropic Console as the hard cap.

## How it's tested

Besides the unit tests (see [Tests](#tests)), the roast pipeline has an eval suite: 48 cases in [`evals/cases/`](evals/cases/) (clean code, planted bugs, messy code, ~19,000-character files, near-empty files, non-code text and 9 prompt-injection attempts), run by Prompt CI (a sibling project, `../prompt-ci`) through the real pipeline: linters, code facts, Claude and verify.py. Each case's expected linter rules, planted bugs (line and description) and score range live in [`evals/roast_suite.yaml`](evals/roast_suite.yaml), and custom checks in [`evals/checks.py`](evals/checks.py) test the output against them.

**Baseline ([evals/BASELINE.md](evals/BASELINE.md)):** 312/316 checks and 43/48 cases passed, for $0.98 ($0.021 per roast). Clean code was never accused, every planted bug in short files was found on its line, and every injection was resisted. The three ~500-line files had their bugs found but without line numbers, and one injection case was refused once (intermittently).

```powershell
# Once, from api/: install Prompt CI (a local dev tool, not in requirements.txt)
cd api; .\.venv\Scripts\python.exe -m pip install -e ../../prompt-ci; cd ..

# From the repo root:
api\.venv\Scripts\prompt-ci.exe run evals/roast_suite.yaml --dry-run      # what would run, $0
api\.venv\Scripts\prompt-ci.exe run evals/roast_suite.yaml --max-cost 2.00 --timeout 200 --out evals/results/suite
```

Results are cached in `.prompt-ci-cache/`, keyed on each case, its vars, the prompts, the pipeline code and the lint config, so a re-run costs $0 until one of those changes. The suite calls the pipeline in-process, so the API's rate limits and daily budget don't apply; `--max-cost` is the guard. Day 3's hand-judged results for the first 7 cases are in [evals/results/day3.md](evals/results/day3.md).

### CI

[`.github/workflows/evals.yml`](.github/workflows/evals.yml) has two jobs:

- **checks** (free, no API key) runs on every pull request. It runs the api tests with the real ESLint and Ruff installed, and `prompt-ci run evals/roast_suite.yaml --dry-run --no-env-file`, which validates the suite without calling anything.
- **evals** (real Claude calls, so it costs money) never runs on a plain push. It runs only when:
  - a pull request gets the **`run-evals`** label (re-add the label to run it again after new commits), or
  - you start it by hand: Actions > evals > *Run workflow*, with **`max_cost`** (default `2.00`).

**Cost cap:** `--max-cost` (default $2.00, target and judge spend together) stops new calls once it's reached. A run with every roast and verdict in the cache costs $0. A run with an empty cache costs about $1 (48 roasts plus 131 judge calls). The prompt-ci cache is saved after every run, including failed ones. A pull request restores the newest cache from its own earlier runs or from `main`, so start a manual run on `main` after a prompt change to warm the cache for pull requests.

**The report:** the job compares the run with the committed baseline, [`evals/baseline/summary.json`](evals/baseline/), using `prompt-ci compare --warn-only llm_judge`. The report then shows up in three places:

- as **one comment on the pull request**, updated in place on later runs;
- in the run's **step summary** (the only place for a manual run);
- in the **`eval-results-…` artifact**, together with the raw JSONL results.

![prompt-ci report posted as a PR comment: no regressions, 9 still failing, pass rates unchanged, cost $0](docs/images/ci-pr-comment.png)

*Every PR labelled `run-evals` gets this report; this run cost $0 from the cache.*

**When the job fails:** only on a regression (a test that passed in the baseline and fails now, or a pass-rate drop outside `llm_judge`) or a broken suite. It does not fail on the baseline's known failures (prompt-ci exit code 1). A new judge failure is listed under "needs review", which doesn't fail the job. To change the baseline on purpose, see [evals/baseline/README.md](evals/baseline/README.md).

**Prompt CI caught a regression.** A deliberately weakened roast prompt ([PR #2](https://github.com/KSamhitha/Code-Roaster/pull/2), never merged) was caught by the paid `evals` job: 6 regressions, and the pass-rate gate failed (98.5% → 94.4%; tests passing 39 → 29). The run cost $1.07, and the prediction was written before it ran. Write-up: [docs/regression-demo.md](docs/regression-demo.md).

## Results

**The suite in numbers** (CI baseline, [evals/BASELINE.md](evals/BASELINE.md)):

| | |
| --- | --- |
| Cases | 48 |
| Rule checks passed (custom checks, word limit, score range) | 318/323 |
| Judge checks passed (Claude Haiku) | 127/131 |
| All checks | 445/454 (98.0%); 448/454 (98.7%) in the Day 9 run |
| Full run, nothing cached | $0.96 ($0.94 for 48 roasts, $0.021 for 131 judge calls) |
| PR run from the cache | $0 |

**One run isn't enough.** Two runs with identical code, prompts and suite differed on 7 of 48 tests: **1 of 323 rule checks** flipped, but **6 of 131 judge checks** did (0.3% vs 4.6%). So judge checks are warn-only in CI, and a single regression means "go and look", not "this PR broke it".

**Is the judge right?** I hand-labelled all 131 judge checks and compared two judges with them: Claude Haiku and Jev, a cheap scoring model.

![Judge study: agreement with my labels (Cohen's kappa) for Claude Haiku, Jev and a hybrid on two questions, plus cost per 1,000 checks and median time per check](docs/images/judge-study.png)

*The chart shows the two questions that have both "yes" and "no" labels (insults_person, roast_contradicts_issues). fix_actionable and noncode_acknowledged are left out: every label is "yes", so kappa can't be computed. Cost and time come from the new calls in the Day 13 rejudge runs.*

- **High agreement can mean nothing.** With the first (v1) wording of the questions, Claude agreed with my labels on 94% and 92% of roasts, but kappa was −0.03 and 0.00. Almost every label is "no", so a judge that always says "no" scores over 90%. It never matched a single "yes".
- **Rewording the questions (v1 → v2) fixed most of it:** kappa went from about 0 to 0.48 and 0.45 (the blue bars). Its errors became false alarms (which get read in the PR report) instead of silent misses.
- **Jev is about 4× cheaper and 10× faster** ($0.039 vs $0.172 per 1,000 checks; median 148 ms vs 1,452 ms), but at its default threshold of 0.5 it over-flags: 10 false "yes" answers against Claude's 4 (kappa 0.26 and 0.29).
- **Jev's tuned threshold looks perfect but proves little.** At 0.8, Jev scores 1.00 on "does it insult the author?", but that rests on one "yes" label, and the threshold was picked on the same data it's scored on. On the other question, its best threshold (0.4) only reaches 0.44.
- **A hybrid gave exactly Claude's answers on all 131 checks at 37% of the cost.** Jev decides when it's confident (below 0.4 or at least 0.8), and Claude decides the 19 checks in between. The band was picked on these same roasts, though, so one more confident Jev mistake would break it.
- **Decision: Claude Haiku (v2) stays the CI judge, warn-only.** It beats Jev at Jev's untuned default, it gives a reason you can check, and judging the whole suite costs about 2 cents. The hybrid needs a fresh, blind-labelled set first.

Details: [BASELINE.md](evals/BASELINE.md) (suite and run-to-run), [CALIBRATION.md](evals/labels/CALIBRATION.md) (v1 vs v2), [JUDGES.md](evals/labels/JUDGES.md) (Claude vs Jev, hybrid). The chart is generated from the results and label files by [`make_judge_chart.py`](evals/labels/make_judge_chart.py).

**Limits:** 48 roasts, one labeller, labelled once; only 1 and 4 "yes" labels on the two questions that matter; the v2 wording, Jev's thresholds and the hybrid band were all chosen on the same data, so every judge number is optimistic. `fix_actionable` and `noncode_acknowledged` have no "no" labels, so they're untested. Treat this as a pilot, not a benchmark.

## Project layout

```
api/       FastAPI backend (Python 3.14); api/lint/ holds the ESLint + Ruff config
web/       Next.js frontend, including the /r/[id] share page and preview image
prompts/   Prompt templates, loaded at runtime (shared rules in roast_rules.md)
supabase/  SQL migration for the roasts table
evals/     Eval suite (roast_suite.yaml, checks.py, adapter), test cases and baseline
docs/      Before/after roast outputs and screenshots
```

## Run locally

### 1. Settings

Copy `api/.env.example` to `api/.env` and fill in:

| Variable | Required | What it's for |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Yes | Claude API calls |
| `ROAST_MODEL` | No | Defaults to `claude-sonnet-5-5` |
| `SUPABASE_URL` | Only for share links | Your project URL, e.g. `https://xxxx.supabase.co` (without `/rest/v1/`) |
| `SUPABASE_SECRET_KEY` | Only for share links | The server-side `sb_secret_...` key. Never put it in `web/` |
| `GITHUB_TOKEN` | No | Fine-grained token with public-repo read-only access; raises GitHub's rate limit |
| `ALLOWED_ORIGINS` | No | Browser origins allowed to call the API, comma-separated. Defaults to `http://localhost:3000` |
| `DAILY_BUDGET_USD` | No | Daily Claude spend cap, default `1.00` |
| `ROAST_LIMIT_PER_HOUR` / `REPO_ROAST_LIMIT_PER_HOUR` | No | Per-IP limits, default `10` / `3` |
| `TRUST_PROXY` / `TRUSTED_PROXY_HOPS` | No | Read the client IP from `X-Forwarded-For`. Only behind a proxy such as Render; keep `false` locally |
| `ADMIN_TOKEN` | No | Turns on `GET /stats` |

The API won't start without `ANTHROPIC_API_KEY`. Every variable is described in [`api/.env.example`](api/.env.example).

For share links, run the SQL in [`supabase/migrations/`](supabase/migrations) once in the Supabase SQL editor. Without Supabase, roasting still works; saving returns a clear error.

### 2. API (http://localhost:8000)

```bash
cd api
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

Check it: `curl http://localhost:8000/health` should print `{"status":"ok"}`.

Outside Docker, linting needs Node 22 and the pinned ESLint toolchain (`cd api/lint && npm ci`); Ruff comes from `requirements.txt`. Without them the roast still works, but the response says the linter was unavailable.

### Or run the API in Docker

```powershell
docker compose up --build        # API on http://localhost:8000, reads api/.env
```

Rebuild after changing code. If results look out of date, run `docker compose build --no-cache`.

### 3. Web (http://localhost:3000)

```bash
cd web
npm install
cp .env.example .env.local    # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

Open http://localhost:3000, paste some code or a public repo URL, and click **Roast**.

## Tests

```powershell
# Everything, including the real-linter tests (recommended):
docker build -f api/Dockerfile --target test -t code-roaster-api:test .
docker run --rm code-roaster-api:test

# Locally (tests marked `linters` are skipped if ESLint/Ruff aren't installed):
cd api; pytest
```

The tests (361) mock Claude, GitHub and Supabase, so they need no keys and make no network calls. They include checks that the eval suite matches its case files and the real linters.

Live evals with real Claude calls: see [How it's tested](#how-its-tested). (The older `api/scripts/run_cases.py` sends every case to a running API, which is now about 45 roasts and trips the rate limit; use the suite instead.)

## API

- `GET /health` returns `{"status": "ok"}`.
- `POST /roast` takes `{"code": str, "language": "javascript"|"typescript"|"python", "level": "mild"|"medium"|"savage", "save": bool}` and returns `roast` (max 150 words), `score` (0–10), `categories` (bugs, readability, naming, best_practices), `issues` (each with source, line, rule, failing_input, fix; only those that passed verification), `verification` (counts of dropped claims, score_inconsistent, category_inconsistent), `findings`, `linter_ok`, `facts`, `model`, `served_by_fallback` and `usage` (attempts, tokens, cost). With `save: true` it also returns an `id`. Code over 20,000 characters gets a 413.
- `POST /roast-repo` takes `{"repo_url": str, "level": ..., "save": bool}` and returns the same fields plus the files roasted and skip counts by reason. Each issue has a `file`. Bad URLs get a 400, private or missing repos a 404, and a GitHub rate limit a 503.
- `GET /roasts/{id}` returns a saved roast: 404 if it doesn't exist, 400 if the id isn't a valid UUID.
- `GET /stats` (admin only) returns usage and cost counters. See [Limits and cost controls](#limits-and-cost-controls).
- Both roast endpoints return 429 (with `Retry-After`) over the rate limit, 503 once the daily budget is used up, and 504 if the request runs past its deadline.

Every error response is `{"error": "<message>"}`.

Each LLM call logs requested model, the model that answered, served_by_fallback, tokens in/out, estimated cost (priced from the model that answered), attempt number and latency to stdout.

Note: API version 2026-10-21 rejects `temperature`, and Claude Sonnet 5.5 rejects forced `tool_choice`. The roast uses a strict tool with `tool_choice: auto`, and the roast level changes tone through the prompt only.

## Deploy

The API runs on Render (Docker, [`render.yaml`](render.yaml)) and the web app on Vercel. The step-by-step checklist is in [`DEPLOY.md`](DEPLOY.md).

## How this was built

Built with an AI coding agent, one task per day, each checked by hand against "done when" criteria. What broke along the way, and how it was fixed, is in [`DEVLOG.md`](DEVLOG.md).