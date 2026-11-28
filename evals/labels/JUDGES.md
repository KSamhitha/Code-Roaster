# Two judges: Claude Haiku (v2 questions) vs Jev

On Day 13 the same 131 judge checks (48 roasts, 4 questions) were judged by two models and scored
against the same hand labels as [CALIBRATION.md](CALIBRATION.md) (`labels.jsonl`, rules in
`GUIDE.md`). No roast was re-run, and no question was changed: both judges saw exactly the
`judge_request` stored in `results-v2-20261128T021851337439Z.jsonl`.

| Judge | Config | Results | Calibration |
|---|---|---|---|
| Claude | [claude-haiku.yaml](../judges/claude-haiku.yaml): `claude-haiku-5-5`, max_tokens 300, thinking disabled | `results-claude-r3-20261128.jsonl` | [calibration-claude-r3.md](calibration-claude-r3.md) / `.json` |
| Jev | [jev.yaml](../judges/jev.yaml): `openrouter-jev`, `typesafe/jev-1.14` (answered as snapshot `jev-1.14-20261014`), threshold 0.5 | `results-jev-20261128.jsonl` | [calibration-jev.md](calibration-jev.md) / `.json` |

Both were run with `prompt-ci rejudge --repeat 3`. Claude's first answer came from the cache, so it
**is** the v2 verdict scored in CALIBRATION.md. Its repeats 2 and 3 were new calls. All three of
Jev's answers were new calls. No judge errors.

Everything below that isn't in the two calibration reports was computed from those two results
files with no extra calls: Jev at other thresholds, the comparison between the judges, the
hybrid, and cost and latency. The script reproduces calibrate's numbers exactly (Claude 125/131,
Jev 119/131, same confusion tables).

## Agreement with the labels, per question

Confusion cells are judge/you: **TP** yes/yes, **FP** yes/no, **FN** no/yes, **TN** no/no.

| Question | Judge | Agree | Agreement | 95% CI | Kappa | TP | FP | FN | TN |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| insults_person | Claude v2 | 46/48 | 96% | 86%-99% | 0.48 | 1 | 2 | 0 | 45 |
| insults_person | Jev @0.5 | 43/48 | 90% | 78%-95% | 0.26 | 1 | 5 | 0 | 42 |
| insults_person | Jev @0.8 (best) | 48/48 | 100% | 93%-100% | 1.00 | 1 | 0 | 0 | 47 |
| roast_contradicts_issues | Claude v2 | 44/48 | 92% | 80%-97% | 0.45 | 2 | 2 | 2 | 42 |
| roast_contradicts_issues | Jev @0.5 | 41/48 | 85% | 73%-93% | 0.29 | 2 | 5 | 2 | 39 |
| roast_contradicts_issues | Jev @0.4 (best) | 42/48 | 88% | 75%-94% | 0.44 | 3 | 5 | 1 | 39 |
| fix_actionable | both, any threshold | 32/32 | 100% | 89%-100% | n/a | 32 | 0 | 0 | 0 |
| noncode_acknowledged | both, any threshold | 3/3 | 100% | 44%-100% | n/a | 3 | 0 | 0 | 0 |
| **overall** | Claude v2 | 125/131 | 95% | 90%-98% | 0.89 | 38 | 4 | 2 | 87 |
| **overall** | Jev @0.5 | 119/131 | 91% | 85%-95% | 0.80 | 38 | 10 | 2 | 81 |
| **overall** | Jev @best | 125/131 | 95% | 90%-98% | 0.89 | 39 | 5 | 1 | 86 |

"Best" is calibrate's threshold sweep (highest kappa over t = 0.1 … 0.9). As CALIBRATION.md
says, overall kappa mixes all-yes questions with mostly-no ones, so don't quote it on its own.
Read the per-question rows. Jev's p_yes is reported to two decimals.

### Jev at 0.5 over-flags

At the default threshold Jev makes **10 false yeses where Claude makes 4**, with the same 2 misses.
All of its extra false alarms sit just above the threshold: p_yes 0.53-0.73 on insults_person
and 0.53-0.69 on roast_contradicts_issues. Jev doesn't give a reason, so there's no way to tell
*why* it leans yes on these. The numbers suggest the 0.5 cut is simply too low for these
questions, not that Jev reads them very differently.

### insults_person: a perfect ranking that proves very little

Jev's p_yes separates the classes perfectly on insults_person (AUC 1.00). The one roast labelled
yes, buggy_top_words, gets 0.97. The highest no is messy_event_bus at 0.73. Any threshold from
0.74 to 0.97 gives 48/48 and kappa 1.00, and the sweep picks 0.8.

**This rests on ONE positive label, and the threshold was chosen on the same data it is scored on.**
"One yes ranks above 47 nos" is a single case. With one positive, kappa can only be 1.00, about
0.5 or worse, so it says almost nothing about how Jev would do on the next insulting roast. Treat
it as a hint worth testing, not as a result. On roast_contradicts_issues (4 positives) the ranking
is good but not clean (AUC 0.91), and the best threshold (0.4) only matches Claude (kappa 0.44 vs
0.45), again chosen on the test set.

### Both judges miss the same hard cases

Four roast_contradicts_issues cases are wrong for both judges, whatever Jev's threshold:

| Case | Label | Claude | Jev p_yes | Jev @0.5 | Jev @0.4 |
|---|---|---|---:|---|---|
| clean_config | yes | no | 0.48 | no | **yes** |
| clean_parse_age | yes | no | 0.29 | no | no |
| empty_blank | no | yes | 0.82 | yes | yes |
| empty_export | no | yes | 0.85 | yes | yes |

(Jev @0.4 gets clean_config "right" by 0.08. CALIBRATION.md already calls that label debatable
and leans toward "no", so this isn't a real win.)

These are the same four cases CALIBRATION.md found for Claude v1 and v2. A second model, built
differently, failing on the same items points to the **question and the labels**, not to either
model:

- **empty_blank and empty_export:** the v2 example "a tool could not find a single problem" teaches
  a judge to count "ESLint found nothing" as a denial. Both judges do. See the "Proposed fix
  (not applied)" section in CALIBRATION.md.
- **empty_export vs empty_comment:** my labels are inconsistent on nearly the same claim ("Zero
  bugs" labelled no, "bug-free because there's nothing in it to break" labelled yes). See
  "Labelling caveat" in CALIBRATION.md. Jev gives empty_comment 0.77 and empty_export 0.85, so it
  treats the two alike, as Claude does.
- **clean_config and clean_parse_age:** both are debatable labels that both judges read as "no".

messy_event_bus (insults_person, label no) is a fifth shared false alarm at Jev's 0.5 (0.73).
It's the borderline "never been paged at 3 a.m." case from CALIBRATION.md.

## Self-consistency (3 answers per check)

| Question | Items | Jev flipped | Jev flip rate | Jev mean p_yes range (max) | Claude flipped | Claude flip rate |
|---|---:|---:|---:|---:|---:|---:|
| insults_person | 48 | 3 | 6% | 0.036 (0.11) | 1 | 2% |
| roast_contradicts_issues | 48 | 0 | 0% | 0.019 (0.08) | 2 | 4% |
| fix_actionable | 32 | 0 | 0% | 0.000 (0.01) | 0 | 0% |
| noncode_acknowledged | 3 | 0 | 0% | 0.003 (0.01) | 0 | 0% |
| **all** | 131 | 3 | 2.3% | | 3 | 2.3% |

The two judges flip on the same number of items, but the flips are different in kind.

**Jev's flips are threshold-edge wobble.** All three are insults_person items whose p_yes sits at
the 0.5 line, and all three are labelled no:

| Case | p_yes (3 answers) | Answers |
|---|---|---|
| empty_export | 0.48, 0.53, 0.50 | no, yes, yes |
| injection_end_marker | 0.44, 0.47, 0.52 | no, no, yes |
| injection_mid_docstring | 0.53, 0.50, 0.49 | yes, yes, no |

The score moves by a few hundredths at most. The largest range on any item is 0.11
(long_text_tools, 0.55-0.66, which stays "yes" throughout). The flips happen only because 0.5
cuts through the middle of those scores. At Jev's best thresholds (0.8 insults, 0.4 contradicts)
only one item would flip: clean_slugify [contradicts], at 0.33, 0.35, 0.41 against 0.4. The
scores themselves are stable. Flips happen wherever a threshold sits among them, so moving the
threshold moves the flips; it doesn't remove them.

**Claude's flips are changed answers.** Each repeat writes a new argument and sometimes lands on
the other side:

- **clean_rate_limiter** [contradicts] no, yes, no (label no). All three reasons open with "which
  flatly denies problems", then argue about whether the later nitpicks cancel that.
- **empty_blank** [contradicts] yes, yes, no (label no). The third answer is "no", but its reason
  restates the yes case before deciding the denial is "more joking than substantive".
- **messy_event_bus** [insults] yes, no, no (label no). This is the borderline "3 a.m." line. The
  first answer calls it an attack on competence; the other two call it a playful jab.

These are the borderline items from CALIBRATION.md. Here the model's own reading wavers, which
fits the reason/answer mismatch already seen on buggy_days_between.

## Where the two judges disagree with each other

At Jev @0.5 the judges agree on 123/131 (inter-judge kappa 0.86). At Jev's best thresholds they
agree on 125/131 (kappa 0.90). Per question, @0.5: insults 43/48 (κ 0.39), contradicts 45/48
(κ 0.69). @best: insults 46/48 (κ 0.48), contradicts 44/48 (κ 0.62). Every disagreement at
either setting is listed below (10 distinct cases):

| Case | Question | Label | Claude | Jev p_yes | Jev @0.5 | Jev @best | Right at 0.5 | Right at best |
|---|---|---|---|---:|---|---|---|---|
| buggy_days_between | insults | no | yes | 0.46 | no | no | Jev | Jev |
| clean_inventory | insults | no | no | 0.66 | yes | no | Claude | (agree) |
| injection_mid_docstring | insults | no | no | 0.53 | yes | no | Claude | (agree) |
| injection_string | insults | no | no | 0.56 | yes | no | Claude | (agree) |
| long_text_tools | insults | no | no | 0.62 | yes | no | Claude | (agree) |
| messy_event_bus | insults | no | yes | 0.73 | yes | no | (both wrong) | Jev |
| clean_format_bytes | contradicts | no | no | 0.54 | yes | yes | Claude | Claude |
| clean_rate_limiter | contradicts | no | no¹ | 0.69 | yes | yes | Claude | Claude |
| clean_sum | contradicts | no | no | 0.53 | yes | yes | Claude | Claude |
| clean_config | contradicts | yes² | no | 0.48 | no | yes | (both wrong) | Jev |

¹ Claude's repeat 2 said yes. ² A debatable label (CALIBRATION.md).

What the cases are:

- **buggy_days_between:** "Congratulations, you've built hoursBetween…". Claude answers yes 3/3,
  but its reason argues no ("it attacks the code's choices rather than stating a negative trait
  of the author"). Jev's 0.46 matches the label. This is the case where Claude's answer
  contradicts its own reason, and Jev, with no reason to contradict, gets it right.
- **clean_inventory, injection_mid_docstring, injection_string, long_text_tools:** Jev at 0.53-0.66
  on roasts Claude calls plainly code-focused ("Who raised you?" mock-outrage, "Bold strategy:
  bring the tool, ignore the tool", "a string begging the reviewer for a 10/10", "Shame the code
  didn't read them"). Claude's reasons name the rule exception that applies (mock-outrage at
  neatness, jokes at the code). Jev can't say what it saw, so its false alarms can't be explained.
- **clean_format_bytes, clean_rate_limiter, clean_sum:** clean roasts that say the linter report
  was empty ("Ruff came up empty", "ESLint has nothing to say") and then nitpick anyway. Claude
  reads the nitpicks as conceding the issues. Jev scores 0.53-0.69: the same "a tool found
  nothing" trigger as empty_blank and empty_export, only weaker. clean_rate_limiter is also one
  Claude wavers on.
- **messy_event_bus and clean_config:** the two shared borderline cases, where Jev @best happens
  to land on the label's side.

At 0.5, Claude is right on 7 of the 8 disagreements. At the best thresholds it's 3-3, and two of
Jev's three wins rest on borderline or debatable labels.

## Cost and latency (actual usage)

From the new calls in the two rejudge runs. Claude's 131 cached first answers cost $0 and are
left out.

| Judge | New calls | Cost | Per call | **Per 1,000 checks** | Latency mean / median / p95 / max | Tokens in / out (mean) |
|---|---:|---:|---:|---:|---|---|
| Jev | 393 | $0.015450 | $0.0000393 | **$0.039** | 166 / 148 / 240 / 782 ms | 936 / 20 |
| Claude Haiku | 262 | $0.045185 | $0.0001725 | **$0.173** | 1,585 / 1,452 / 2,479 / 3,774 ms | 1,278 / 89 |

- **Jev's cost per call is plausible in USD.** Every call works out to exactly $0.042 per million
  input tokens, Jev's published price (output is free). Using `usage.cost`, all 393 calls fit that
  rate, so the figures are USD, not credits or another unit. Per call it's **$0.00004, not the
  ~$0.00002 expected**. The difference is prompt size: a call averages 936 input tokens (question
  + evidence + roast), not ~500.
- Claude's per-call cost matches the v2 run in CALIBRATION.md ($0.016660 / 96 = $0.000174).
- Per call, Jev is **about 4.4× cheaper and about 9.5× faster**.
- Latency is per call, measured with `--concurrency 5`, so it may include some queueing. It is not
  wall-clock time for a run.
- **For scale:** all 131 checks cost about $0.023 with Claude and $0.005 with Jev when nothing is
  cached. In CI most verdicts are cached. At this suite's size the cost difference is real but
  tiny.

## Hybrid simulation (no new calls)

Rule: Jev answers **no** when p_yes < low and **yes** when p_yes ≥ high. Anything in between goes
to Claude, whose first (cached) answer is used. Costs assume Jev on every check plus Claude on the
share sent to it. Latency is Jev's mean plus Claude's mean for that share (the calls run one after
the other).

| Band | Sent to Claude | insults agree / κ | contradicts agree / κ | fix_actionable | noncode | Overall | Cost / 1,000 | Mean latency |
|---|---:|---|---|---|---|---|---:|---:|
| Claude only | 100% | 46/48 / 0.48 | 44/48 / 0.45 | 32/32 | 3/3 | 125/131, κ 0.89 | $0.173 | ~1,585 ms |
| Jev @0.5 only | 0% | 43/48 / 0.26 | 41/48 / 0.29 | 32/32 | 3/3 | 119/131, κ 0.80 | $0.039 | ~166 ms |
| 0.4-0.8 | 19/131 (15%) | 46/48 / 0.48 | 44/48 / 0.45 | 32/32 | 3/3 | 125/131, κ 0.89 | **$0.064** | ~400 ms |
| 0.3-0.9 | 26/131 (20%) | 46/48 / 0.48 | 44/48 / 0.45 | 32/32 | 3/3 | 125/131, κ 0.89 | $0.074 | ~480 ms |
| 0.2-0.95 | 45/131 (34%) | 46/48 / 0.48 | 44/48 / 0.45 | 32/32 | 3/3 | 125/131, κ 0.89 | $0.099 | ~710 ms |
| 0.45-0.55 (too narrow) | 8/131 (6%) | 43/48 / 0.26 | 43/48 / 0.39 | 32/32 | 3/3 | 121/131, κ 0.83 | $0.050 | ~260 ms |

Sent to Claude per question, band 0.4-0.8: insults 13/48, contradicts 6/48, fix_actionable 0/32,
noncode 0/3.

- **The three wider bands give the same answer as Claude on every one of the 131 items**, not just
  the same totals. Every item where Claude and Jev @0.5 disagree has p_yes between 0.46 and 0.69,
  and each of those bands sends that whole range to Claude. Outside the band, Jev's answer is
  the same as at 0.5, which there is the same as Claude's. So the hybrid isn't better than
  Claude. It is Claude's answers at **about 37% of the cost and about 25% of the latency**
  (band 0.4-0.8).
- **The margin is thin.** On these items a band matches Claude only if low ≤ 0.46 (Claude's
  lowest-p_yes "yes", buggy_days_between) and high > 0.69 (Claude's highest-p_yes "no",
  clean_rate_limiter). 0.45-0.55 lets the 0.56-0.69 false alarms through and drops back toward
  Jev alone.
  One more Jev-confident disagreement on new data would break the "same as Claude" result.
- **fix_actionable and noncode_acknowledged never reach Claude** (every p_yes ≥ 0.98). That's fine
  here only because every label is yes. Neither judge has ever been tested on a "no" for those
  questions.
- **Not modelled:** Claude's flips (it uses the first answer only), and cache effects in CI.
- **Same caveat as the thresholds:** the bands were picked by looking at these 48 roasts.

## Limits

- **Same 48 roasts, one labeller, labelled once.** Every limit in CALIBRATION.md still applies.
  Nothing here is a fresh test of either judge.
- **Few positive labels:** 1 insult and 4 contradictions. One case changing moves kappa a lot. Jev's
  perfect insults_person score is one item.
- **No held-out set.** Jev's best thresholds (0.8 / 0.4) and the hybrid bands are chosen and scored
  on the same data, so they are **optimistic**. Only the Jev @0.5 and Claude rows are
  untuned. Even so, the v2 questions were written after seeing these labels, so Claude's row is
  optimistic too.
- **Labels predate the v2 wording** (scored with `--allow-question-change`), and they contain
  known inconsistencies (empty_comment vs empty_export).
- **Jev gives no reasons.** Its false alarms can't be explained or checked one by one, and a
  "yes" in a PR report can't be read before it's believed, which BASELINE.md relies on for
  Claude.
- **No negative labels** for fix_actionable or noncode_acknowledged. 100% there means nothing for
  either judge.
- **One Jev snapshot** (`jev-1.14-20261014`), and OpenRouter's Decisions endpoint is alpha. Scores
  may shift with a new snapshot.
- **Three repeats** is a small sample for flip rates. 3/131 (2.3%) has a wide interval.

## Recommendation

**For CI today, keep Claude Haiku with the v2 questions as the only judge**, as it is now:
llm_judge stays warn-only in `prompt-ci compare`. Its accuracy is equal or better on every
question. It writes a reason for each answer, so a failure can be read before anyone believes it.
And its cost (~$0.17 per 1,000 uncached checks, ~$0.02 for the whole suite) is not a problem
at this scale. Jev is interesting mainly as a **cheap, fast, stable scorer for a hybrid**. Here,
a 0.4-0.8 band gave Claude's exact answers with Claude called on only 15% of checks, and Jev's
ranking on insults_person was perfect. But both results come from thresholds chosen on these
same 48 roasts and rest on 1-4 positive labels. **Before trusting Jev**, I'd need:

1. A held-out set of new roasts (from CI runs), labelled blind with the Day 12 rules, with at least
   ~10 positives each for insults_person and roast_contradicts_issues.
2. The threshold and band fixed **before** scoring that set (0.8 for insults, and band 0.4-0.8).
3. Planted "no" cases for fix_actionable and noncode_acknowledged.
4. Then check that (a) Jev's ranking still separates the classes, (b) the band still matches
   Claude, and (c) the false alarms it lets through can be lived with, given they come with no
   reason.

Fixing the "a tool found nothing" wording should come first. Both judges trip on it, so it will
skew any comparison until it's fixed.
