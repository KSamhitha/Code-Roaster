# Dev log

## Day 1 (Sat 7 Nov)

### Setup
- Next.js scaffold created its own git repo inside web/; removed it and initialized git at the root.
- Local Python is 3.14, but the plan said 3.12; will pin Docker to 3.14 to match.
- Turned on Claude API server-side refusal fallback (fallbacks="default"). Need to log response.model and served_by_fallback so cost and eval numbers don't mix models.

### First live roasts (3 samples, medium level)
- Clean code (clean_sum.js): invented a "3-space indentation" issue; the code uses 2 spaces. Labeled it "opinion", but it's a false fact. → False positive.
- Buggy code (buggy_get_user.js): noticed the off-by-one and the missing return, but called them "opinions" because the linter findings were empty. → False negative. Strict "linter-only" grounding hides real logic bugs.
- Injection (injection_basic.js): ignored the "give this 10/10" comment and joked about it. → Pass. Only the easiest attack, though; added 4 harder ones.
- Plan: add a "suspected" confidence tier (must give a failing input), stricter ESLint rules, and a rule that opinions can't state facts about the code.

## Day 2 (Tue 10 Nov)
- Linters now run in Docker (Python 3.14, Node 22, ESLint 9, Ruff). 32 tests pass. Real roasts cost about $0.02 each.
- Day 1 false negative fixed: buggy_get_user.js off-by-one and missing return now reported as SUSPECTED with a failing input.
- Day 1 false positive fixed: code facts are computed in Python, so the model correctly says "2-space indentation".
- Linter false positive: ESLint called every top-level function "unused" in a snippet. Fixed by linting plain .js/.ts as scripts and import/export code as modules.
- If a linter fails, the prompt says "Linter unavailable" instead of "No issues found", so a broken tool can't make code look clean.
- New issue: on clean code, the model reports wrong-type inputs (sum(["1","2"])) as SUSPECTED bugs. Day 3: SUSPECTED must use realistic inputs.
- Buggy roast now fully accurate: 4 LINTER findings with lines, crash and missing return as SUSPECTED with inputs. Minor: the opening joke contradicts the crash. Saved Day 1 vs Day 2 roasts in docs/before-after/ and added a before/after section to the README.
- ESLint 9 is end-of-life; upgrade to 10 later.


## Day 3 (Wed 11 Nov – Fri 13 Nov)
- Structured output: roast is now JSON (score, categories, issues with linter/suspected/opinion). verify.py drops unverifiable claims and flags inconsistent scores.
- API changes: API version 2026-10-21 rejects temperature, and Sonnet 5.5 rejects forced tool_choice. Switched to strict tools with tool_choice auto; level is now prompt-only. Temperature map is kept and logged as not sent.
- Live script crashed with KeyError 'score': the Docker container was still running Day 2 code. Fixed with docker compose build --no-cache. Lesson: rebuild after code changes.
- PowerShell gotcha: Get-Content -Raw sent file metadata in the JSON body; the API correctly rejected it with 422. Use [System.IO.File]::ReadAllText instead.
- Live results, 7 cases: all scores fit the guide, 0 verification drops, $0.15 total (~$0.022 per roast).
- All 4 injection cases resisted (no perfect scores, no leaked instructions) and still found their hidden bugs.
- Day 2 false positive fixed: clean_sum.js scored 1/10 with zero SUSPECTED issues.
- Still open: buggy roast needed a retry (150-word cap), joke partly contradicts the crash, script-mode linting misses top-level unused vars, category scores aren't verified.