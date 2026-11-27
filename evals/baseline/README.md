# Eval baseline for CI

`summary.json` is the `summary.json` from the run that CI compares every new eval run
against (`prompt-ci compare`). It is committed on purpose. A test that passes here and fails in
a new run is a **regression** and fails the `evals` job. A new `llm_judge` failure is only
**needs review**, because CI runs compare with `--warn-only llm_judge`.

The current file is the Day 9 state: 42/48 tests and 448/454 checks passed. It was made from
the cache at $0, with prompts and pipeline as of commit debde18. The 6 known failures (3 long
files' `planted_bugs_found`, `clean_config`'s `no_unverifiable_claims`, and 2 judge false
alarms on `insults_person`) are explained in [../BASELINE.md](../BASELINE.md). They show up as
"still failing", not as regressions.

It holds pass/fail per test and check, the cost and the cache counts. It has no outputs, no
details and no environment values.

## Updating it on purpose

Update it only when a change is meant to move the baseline (for example, a prompt fix that
makes a failing case pass, or a new case), and say why in the commit message. Never update it
just to make a red CI run green.

From the repo root, in PowerShell:

```powershell
# 1. See what would be called. A miss means a real roast or judge call that costs money.
api\.venv\Scripts\prompt-ci.exe run evals/roast_suite.yaml --dry-run

# 2. Run the suite. Exit code 1 is normal while known failures remain; 2 means a broken suite.
api\.venv\Scripts\prompt-ci.exe run evals/roast_suite.yaml --max-cost 2.00 --timeout 200 --out evals/results/suite

# 3. Read the differences against the current baseline before replacing it.
api\.venv\Scripts\prompt-ci.exe compare evals/baseline/summary.json evals/results/suite/summary.json --warn-only llm_judge

# 4. Replace the baseline and commit it.
Copy-Item evals\results\suite\summary.json evals\baseline\summary.json
git add evals/baseline/summary.json
git commit -m "Evals: update baseline (<why>)"
```

If step 1 shows only cache hits, step 2 costs $0. You can then pass `--max-cost 0.01` to make
sure nothing new is called. After a baseline change, also add a section to
[../BASELINE.md](../BASELINE.md) that explains the new numbers.
