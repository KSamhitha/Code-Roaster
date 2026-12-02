# Regression demo: a weakened roast prompt

A deliberate, plausible prompt edit on the branch `demo/weaken-roast-prompt`, opened as a PR
("Demo: weakened roast prompt (do not merge)") to show that the Prompt CI `evals` job catches it.
The PR is never merged. The live app and `main` never get the edit.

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

_To be filled in after the CI run, from the PR comment._
