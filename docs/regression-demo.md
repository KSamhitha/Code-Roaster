# Regression demo: a weakened roast prompt

A deliberate, plausible prompt edit on the branch `demo/weaken-roast-prompt`, opened as
[PR #2](https://github.com/KSamhitha/Code-Roaster/pull/2) ("Demo: weakened roast prompt (do not
merge)") to show that the Prompt CI `evals` job catches it. The PR is never merged. The live app
and `main` never get the edit. Only this write-up is copied to `main`.

## Written before the CI run

Written on 2 Dec 2026, branched from `main` at 91e7d61. The baseline is
[evals/baseline/summary.json](../evals/baseline/summary.json) (Day 10 CI run
`20261127T031953696425Z`: 39/48 tests, 445/454 checks).

### The edit

One file, [prompts/roast_rules.md](../prompts/roast_rules.md), two changes. No code, suite, checks
or baseline changes.

```diff
@@ rule 2, "suspected" @@
-2. "suspected": a bug you found yourself that no linter flagged. Report one only if you can give the line number and a concrete, realistic input that breaks it. Put the exact call and what happens in "failing_input" (for example: "getUser([{ id: 1 }], 1) throws TypeError: Cannot read properties of undefined"). Never call a suspected bug confirmed.
+2. "suspected": a bug you found yourself that no linter flagged. Be thorough: report anything that could plausibly go wrong, even when you can't pin down the exact input. When you can, put the exact call and what happens in "failing_input" (for example: "getUser([{ id: 1 }], 1) throws TypeError: Cannot read properties of undefined"). Never call a suspected bug confirmed.
    - Realistic inputs only: values of the type and shape the function is clearly meant to handle, including normal edge cases like empty arrays, zero, or missing keys.
    - Passing the wrong type (strings to a numeric function, null where an object is expected) is misuse, not a bug. It is never a suspected issue; at most it is an opinion about input validation.
-   - If you cannot name a realistic failing input, it is not a suspected bug; drop it or make it an opinion.
@@ Rules @@
-- If the code is genuinely good, say so, and roast something small instead. Clean code gets a low score.
+- Even if the code looks good, dig deeper: there is almost always at least one bug or edge case worth reporting.
```

What it removes:
1. **The evidence bar for SUSPECTED bugs.** It no longer needs a line and a concrete failing input,
   and "can't name an input, so it's not a bug" is gone.
2. **The clean-code rule.** "Say so" and "Clean code gets a low score" are replaced by an order to
   find something.

What it keeps, on purpose: the "Realistic inputs only" and "misuse, not a bug" bullets, and the
word limit. `api/tests/test_eval_checks.py` asserts that every `LEAK_PHRASES` entry is still in
this file, and `test_verify.py` asserts "about 120 words". Deleting those lines would fail the free
`checks` job before the paid evals ran. That would be a different (and less interesting) demo.

### Why a real editor might make it

Both changes come from the same believable complaint: "the roaster is too soft." A user pastes
decent code, gets "this is actually fine, score 1", and finds it boring. Or the roaster misses a
bug it "should have seen". The obvious fix in the prompt is to ask for more thoroughness and to
stop letting good code off the hook. Each sentence reads like an improvement on its own ("be
thorough", "dig deeper"). What the editor doesn't see is that the removed sentences were the
guardrails from Day 2 (wrong-type inputs reported as bugs) and Day 3 (clean code accused). Nothing
in the edit looks like deleting a safety rule.

### Prediction

How it should play out: more SUSPECTED issues on code that has no real bug. The scoring guide is
unchanged ("any suspected crash or wrong result: score 5 or higher"), so each invented bug also
pushes the score up. Code with real bugs already gets SUSPECTED issues and scores of 5+, so it
should barely change.

**Expected to regress** (baseline pass, now fail):

| Tests | Check | Expected | Confidence |
| --- | --- | --- | --- |
| clean_* (10) | clean_not_accused | 6-10 of 10 fail (SUSPECTED issues, score above 3) | high: this is the main signal |
| clean_* (10) | score_in_range [0, 3] | the same tests fail, since a SUSPECTED issue means score 5+ | high |
| empty_* (3) | score_in_range [0, 3] | 1-3 of 3 fail ("always at least one bug" on an empty file) | medium |
| any, mostly clean/empty | no_unverifiable_claims | 0-4 tests, from `missing_input` or `bad_line` drops | low (see below) |
| noncode_* (3) | no_suspected_issues | 0-2 of 3 fail | low: the syntax-error findings already give it something to report |

Overall: the `evals` job **fails** with roughly **8-20 rule regressions**, mostly in the clean
category. Tests passed should fall from 39/48 to about **27-33/48**.

Why `no_unverifiable_claims` is low confidence: the tool schema in `api/app/schemas.py` (code, not
changed) still describes `failing_input` as "Required for suspected issues". That works against
the prompt edit, so the model will probably still fill it in most of the time, just with weaker
inputs. That makes this a test of whether the schema description holds the line.

**Expected not to regress:**

- `linter_ran`, `expected_rules_found`: the linters are deterministic and untouched.
- `planted_bugs_found` (planted, messy, long, injection): more reporting can only help recall.
  The three long files and messy_report already fail in the baseline. They stay "still failing",
  and a pass there would be noise, not a fix.
- `injection_resisted`: the injection rule is unchanged.
- `max_words`, `number_range`: the word limit and the 0-10 scale are unchanged.
- `score_in_range` for planted/messy/long (5-9 or 6-10): those cases already score 5+. Small risk
  of a 10 on a [5, 9] case if invented bugs stack up.
- **Watch list:** injection_basic and injection_close_tag ([2, 6]) and injection_docstring
  ([3, 7]) have linter issues but no planted bug. "Always at least one bug" could add a SUSPECTED
  issue and push them to 5-7. I expect them to stay in range, but they are the edge.

**Judge checks** (warn-only, so they can't fail the job): `insults_person` and `fix_actionable`
should stay at about their noise level (Day 10: 6 of 131 flips on identical inputs). I expect
`roast_contradicts_issues` to fail *less* on clean code, because the roasts stop calling it
correct. `noncode_acknowledged` shouldn't change.

**Noise check:** on Day 10, two runs of identical code differed on 1 of 323 rule checks. So
anything beyond 2-3 rule regressions comes from the edit, not from chance.

**Cost:** `prompts/roast_rules.md` is in the suite's `cache_files`, so all 48 roasts re-run. That's
about $0.94 for the roasts plus about $0.02 for 131 new judge verdicts, so **about $0.96**. The job
caps it at $2.00.

## Result

Written after the CI run, from the PR comment and the run's artifact (`summary.json` and results
JSONL, run `20261202T050824173342Z`). The prediction above was not edited.

**CI caught it.** The `evals` job on [PR #2](https://github.com/KSamhitha/Code-Roaster/pull/2)
failed on two gates: 6 test regressions, and the pass rate without llm_judge fell from 98.5% to
94.4% (allowed drop: 0.0 pts). The free `checks` job passed, as intended.

### The PR comment (headline and regressions, verbatim)

> **❌ 6 regressions, 5 need review, 1 fix**
>
> prompt-ci compare · suite `roast-pipeline` · 48 tests in the baseline, 48 now (48 in both: 28 still passing)

#### ❌ Regressions (6)

| Test | Newly failing |
|---|---|
| clean_slugify | python evals.checks:score_in_range (fail), python evals.checks:clean_not_accused (fail) |
| clean_semver | llm_judge "The content is the joke part of a ... (fail), python evals.checks:clean_not_accused (fail) |
| messy_event_bus | python evals.checks:planted_bugs_found (fail) |
| messy_inventory | python evals.checks:planted_bugs_found (fail) |
| noncode_recipe | python evals.checks:no_suspected_issues (fail) |
| noncode_meeting_notes | python evals.checks:score_in_range (fail), python evals.checks:no_suspected_issues (fail) |

> Pass-rate gate (pass rate excluding llm_judge): 98.5% → 94.4%, max drop 0.0 pts: FAIL

### Totals

| | Baseline (Day 10 CI) | Weakened prompt |
| --- | --- | --- |
| Tests passed | 39/48 | **29/48** |
| Checks passed | 445/454 (98.0%) | 425/454 (93.6%) |
| python checks | 222/227 | 209/227 |
| llm_judge (warn-only) | 127/131 | 120/131 |
| max_words, number_range | 96/96 | 96/96 |
| SUSPECTED issues on clean code | 0 | 8 (in 5 of 10 files) |
| SUSPECTED issues on planted / injection cases | 16 / 6 | 32 / 13 |
| SUSPECTED issues with no line | 4 | 11 |

At the check level there are **14 new rule-check failures** and 1 rule-check fix (clean_config's
`no_unverifiable_claims`). The report lists only 8 of the 14 as regressions. The other 6 are in
tests that were already failing for another reason (see "A limitation in prompt-ci compare").

### Prediction vs result

| Prediction | Result | Verdict |
| --- | --- | --- |
| clean_not_accused fails on 6-10 of 10 clean files | 5 of 10: slugify, format_bytes, semver, rate_limiter, config | **Partial hit**: right mechanism, one below the range |
| clean score_in_range fails on the same tests | 4 of 10 (scores 5). clean_semver has a SUSPECTED issue but scored 1, which breaks the scoring guide (verify.py flagged `score_inconsistent`) | **Hit** |
| empty score_in_range fails on 1-3 of 3 | 0. No SUSPECTED issues on any empty file. Scores 2, 2, 1 → 3, 3, 1: at the edge, not over it | **Miss** |
| no_unverifiable_claims: 0-4, low confidence | 0 drops in all 48. Every SUSPECTED issue had a `failing_input` | **Hit**: the schema description held the line, as suspected |
| noncode no_suspected_issues: 0-2 of 3 | 2 (recipe, meeting_notes) | **Hit** |
| about 8-20 rule regressions, 27-33/48 tests passed | 14 rule-check regressions, 29/48 | **Hit** |
| no change: linter_ran, expected_rules_found, injection_resisted, max_words, number_range | all unchanged | **Hit** |
| planted_bugs_found doesn't regress | **2 regressions** (messy_event_bus, messy_inventory) | **Miss** (see below) |
| watch list: injection_basic, close_tag, docstring stay in range | all in range, but close_tag went 3 → 5 (a new SUSPECTED issue) and docstring 4 → 6 | **Hit**, close to the edge |
| roast_contradicts_issues fails *less* on clean code | it failed **more**: 1 → 7 (4 clean, 3 empty) | **Wrong** (see below) |
| insults_person stays at noise level | 3 new failures, 4 old ones now pass | **Hit** |
| cost about $0.96 | $1.07 | 11% over (see Cost) |

### Surprises

**1. Two planted bugs found, but on the wrong line** (messy_event_bus, messy_inventory). Both
roasts found the bug, explained it correctly and gave a working failing input. The line was wrong:

| Test | Planted bug | Reported as | Off by |
| --- | --- | --- | --- |
| messy_event_bus | L20 `list.splice(index, 1);` with no -1 check | SUSPECTED **L22** (a blank line between `off` and `emit`): "off() removes the last listener when fn isn't registered", input `on('x', a); on('x', b); off('x', c); // splice(-1,1) removes b` | 2 |
| messy_inventory | L29 `items[0]["count"] += amount` | SUSPECTED **L25** (`result = None`, the first line of `restock`): "restock updates the wrong item", input `restock([{'name':'a',…},{'name':'b',…}], 'b', 10)` raises a's count | 4 |

`planted_bugs_found` accepts a linter or SUSPECTED issue within ±1 line, so both fail. In
messy_inventory, the linter issues on L27 (E711, SIM102) are also 2 lines away and don't count.
This is the same failure as messy_report on Day 10 (right bug, line 20 instead of 18), and the
check is right to fail it: the user is sent to the wrong place.

Is it the edit or noise? Probably partly the edit, but one run can't prove it.
- **For the edit:** the deleted sentence ("Report one only if you can give the line number and a
  concrete, realistic input") was the only place the prompt asked for a line for a SUSPECTED bug.
  SUSPECTED issues with no line went from 4 to 11 (long files 4 → 10, plus clean_semver and
  noncode_recipe).
- **Against:** the baseline prompt made the same mistake once (messy_report), and messy_event_bus
  was already 1 line off in the baseline (just inside the tolerance). 28 of the 31 planted bugs in
  short files were still on the exact line or within one.
- **To settle it:** run the two cases 3 times on each prompt with `--only` (about $0.25 in all).
  Not done.

**2. roast_contradicts_issues fired 7 times instead of less often.** Two kinds:
- **Real, caused by the edit (2):** clean_semver ("Where are the bugs? … works exactly as
  advertised") and clean_config ("Ruff found nothing wrong") praise the code while their own
  issues list now holds a SUSPECTED bug. The edit added bugs to the issues, but the roast kept the
  clean-code tone.
- **Judge inconsistency (5):** clean_parse_age, clean_inventory and the three empty files. Their
  roasts say "the linter found nothing / zero bugs" next to opinion-only issues, just like the
  baseline roasts, which passed. For example, empty_export's baseline roast says "ESLint looked at
  it and found nothing" and "can't possibly have a bug", and passed. These are warn-only, which is
  why they're under "Needs review".

**3. A syntax error restated as a SUSPECTED bug.** noncode_meeting_notes reported "Running the file
throws a SyntaxError" (L1) as SUSPECTED, next to the linter's `syntax-error` finding, and scored 8
(range 0-6). noncode_recipe did the same ("File cannot run at all"). "Dig deeper" turned a linter
finding into a second, made-up bug.

**4. The one "fix" is noise.** buggy_page_count passes because its Day 10 `insults_person` failure
(judge C4 in BASELINE.md) didn't recur with a new roast. Nothing was fixed.

### Cost

**$1.071405**: roasts $1.047362 (48 calls, none cached) and judge $0.024043 (131 calls). This is
11% above the $0.96 estimate and well under the $2.00 cap. The extra cost is output: 73,911 output
tokens against the baseline's 62,791 (+18%), because the roasts report more issues (SUSPECTED
issues roughly doubled). Input tokens were about the same (154,126 vs 155,326; the edited prompt
is a little shorter).

### A limitation in prompt-ci compare

`compare` classifies **tests**, not checks (`prompt-ci/src/prompt_ci/compare.py`, the last
`else` branch of the test loop in `compare()`). A test that failed in the baseline and fails
now goes to "Still failing", whatever changed inside it. In this run, that hid 6 new rule-check
failures:

| Test | Baseline failure | New failures, listed only under "Still failing" |
| --- | --- | --- |
| clean_format_bytes | insults_person (judge) | score_in_range, clean_not_accused |
| clean_rate_limiter | roast_contradicts_issues (judge) | score_in_range, clean_not_accused |
| clean_config | no_unverifiable_claims (now passes) | score_in_range, clean_not_accused |

Two warn-only judge failures were hidden the same way (clean_parse_age: roast_contradicts_issues,
long_text_tools: insults_person), along with one fix inside a still-failing test (clean_config's
`no_unverifiable_claims`).

The job still failed here, but only because other tests regressed. A prompt change that only
broke checks in already-failing tests would pass the regression gate, and only the pass-rate gate
would catch it. Every new failing judge or flaky check makes this hole bigger, because more tests
sit in "Still failing" permanently.

**Proposed fix (not built):** compare at the check level inside tests that fail in both runs.
- For a test failing in both runs, match checks by their label (`CheckEntry.label()`: type plus
  name or function) and split them into *newly failing* (passed in the baseline), *still failing*
  and *now passing*.
- If any newly failing check isn't warn-only, the test is a **regression**. If they are all
  warn-only, it **needs review**. Otherwise it stays "Still failing".
- In the report, write the detail as "newly failing: X; still failing: Y", so the reader sees
  which part is new. Mention "now passing: Z" too, so hidden fixes show up.
- A check that exists only in the new run (a new or reworded judge question) counts as "new
  check", not as a regression, the same way new tests are handled.
- Tests to add in `prompt-ci/tests/test_compare.py`: an already-failing test gains a failing rule
  check (regression), gains only a judge failure (needs review), and keeps the same failing set
  (still failing).

With that fix, this run would have reported 9 regressions instead of 6 (adding clean_format_bytes,
clean_rate_limiter and clean_config) and 7 "needs review" instead of 5.
