# Eval baseline for CI

`summary.json` is the `summary.json` from the run that CI compares every new eval run
against (`prompt-ci compare`). It is committed on purpose. A test that passes here and fails in
a new run is a **regression** and fails the `evals` job. A new `llm_judge` failure is only
**needs review**, because CI runs compare with `--warn-only llm_judge`.

**The baseline comes from CI, not from a local run.** Pull requests restore CI's prompt-ci
cache, and that cache holds CI's roasts, not your local ones. A baseline made from local
results would compare a PR against roasts CI never produced, so every run-to-run difference
between the two caches would look like a regression or a fix.

The current file is from the first CI run: workflow_dispatch on `main`, run
`20261127T031953696425Z`, fresh cache, $0.96. It has 39/48 tests and 445/454 checks passing,
with prompts and pipeline unchanged since commit debde18. Its 9 failing tests are explained in
[../BASELINE.md](../BASELINE.md) (section "Day 10: first CI run"). They show up as "still
failing", not as regressions.

It holds pass/fail per test and check, the cost and the cache counts. It has no outputs, no
details and no environment values.

## Updating it on purpose

Update it only when a change is meant to move the baseline (for example, a prompt fix that
makes a failing case pass, or a new case), and say why in the commit message. Never update it
just to make a red CI run green.

1. **Run the suite in CI.** Merge the change to `main` first, then go to Actions > evals >
   *Run workflow* on `main`, with `max_cost` 2.00. The run also saves its cache, which pull
   requests then restore.
2. **Read the report** in the run's step summary. Every regression and every "needs review"
   row should be explained before you accept the run as the new baseline.
3. **Download the artifact** `eval-results-<run id>-<attempt>` from the run page and unzip it,
   for example to `C:\Users\<you>\Downloads\ci-run-N`.
4. **Copy and commit it**, from the repo root in PowerShell:

   ```powershell
   $run = "C:\Users\<you>\Downloads\ci-run-N"
   # Check the file first: it should compare cleanly with itself (exit 0).
   api\.venv\Scripts\prompt-ci.exe compare "$run\evals\results\suite\summary.json" "$run\evals\results\suite\summary.json"; $LASTEXITCODE
   Copy-Item "$run\evals\results\suite\summary.json" evals\baseline\summary.json
   git add evals/baseline/summary.json
   git commit -m "Evals: baseline from CI run <run id> (<why>)"
   ```

5. **Add a section to [../BASELINE.md](../BASELINE.md)** that explains the new numbers: the
   run id, the cost, and what changed since the previous baseline.

A local run (`api\.venv\Scripts\prompt-ci.exe run evals/roast_suite.yaml ...`, see the README)
is still useful to try a change before you pay for a CI run, but don't copy its
`summary.json` here.
