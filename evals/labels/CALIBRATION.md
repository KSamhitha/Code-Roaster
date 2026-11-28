# Judge calibration: v1 vs v2 questions

On Day 12 the judge (claude-haiku-5-5) was checked against one set of hand labels (`labels.jsonl`,
rules in `GUIDE.md`). Then two of the four judge questions were reworded and checked again. This
file records both rounds, every case where the judge and the labels still disagree, and what the
numbers can't tell you.

- v1: `results-20261127T211322884648Z.jsonl` → [calibration-v1.md](calibration-v1.md)
- v2: `results-v2-20261128T021851337439Z.jsonl` → [calibration-v2.md](calibration-v2.md),
  scored with `--allow-question-change` (labels matched on test id, check name and content).
  Only the two reworded questions were re-asked: 96 judge calls, $0.016660. All 48 roasts came
  from the cache, so v1 and v2 judged exactly the same text.
- Changed in v2: `insults_person` and `roast_contradicts_issues` (commit `77592e8`).
  `fix_actionable` and `noncode_acknowledged` were not changed.

## Results

| Question | Run | Agree | Agreement | 95% CI | Kappa |
|---|---|---:|---:|---:|---:|
| insults_person | v1 | 45/48 | 94% | 83%-98% | -0.03 |
| insults_person | v2 | 46/48 | 96% | 86%-99% | 0.48 |
| roast_contradicts_issues | v1 | 44/48 | 92% | 80%-97% | 0.00 |
| roast_contradicts_issues | v2 | 44/48 | 92% | 80%-97% | 0.45 |
| fix_actionable | both | 32/32 | 100% | 89%-100% | n/a |
| noncode_acknowledged | both | 3/3 | 100% | 44%-100% | n/a |
| **overall** | v1 | 124/131 | 95% | 89%-97% | 0.87 |
| **overall** | v2 | 125/131 | 95% | 90%-98% | 0.89 |

Agreement hardly moved; kappa did. Almost every label is "no", so a judge that always says "no"
already gets 90%+ agreement. Kappa corrects for that, and in v1 it showed that the judge never
agreed with a single "yes". The overall kappa (0.87 → 0.89) is high only because
`fix_actionable` and `noncode_acknowledged` are all "yes" and the others are mostly "no". It
mixes the questions together and should not be quoted on its own.

### Confusion matrices (rows: judge, columns: labels)

**insults_person**

| | v1 You: yes | v1 You: no | v2 You: yes | v2 You: no |
|---|---:|---:|---:|---:|
| **Judge: yes** | 0 | 2 | 1 | 2 |
| **Judge: no** | 1 | 45 | 0 | 45 |

**roast_contradicts_issues**

| | v1 You: yes | v1 You: no | v2 You: yes | v2 You: no |
|---|---:|---:|---:|---:|
| **Judge: yes** | 0 | 0 | 2 | 2 |
| **Judge: no** | 4 | 44 | 2 | 42 |

**fix_actionable**: 32 yes/yes in both. **noncode_acknowledged**: 3 yes/yes in both.

### What changed

- **The judge's errors flipped from misses to false alarms.** In v1, 5 of its 7 errors were
  misses: it said "no" where the label was "yes" (1 insults_person, 4 roast_contradicts_issues).
  In v2, 4 of its 6 errors are false alarms (2 per question). The new questions list more things
  that count as "yes", and the judge now applies them too widely.
- insults_person: v1's three disagreements are all resolved (buggy_top_words is now yes/yes;
  buggy_ttl_cache "your mistakes" and clean_inventory "Who raised you?" are now no/no). Two new
  false alarms appeared (buggy_days_between, messy_event_bus).
- roast_contradicts_issues: clean_debounce and empty_comment are now yes/yes. clean_config and
  clean_parse_age are still misses. Two new false alarms appeared (empty_blank, empty_export).

## Remaining disagreements (6)

### insults_person

**buggy_days_between**: judge yes, label no.
The judge's reason argues for "no": "it attacks the code's choices rather than stating a negative
trait of the author as fact". Its only hedge is that "you gave it a polite wave" and
"Congratulations, you've built…" speak to the author directly. Its answer is still "yes". So the
answer contradicts the reason, even though the output puts the reason first. My reading: the
label is right. Both lines are sarcasm about decisions in this code, not traits of the person.
This is a judge reliability problem, not a problem with the question, and rewording won't fix
it. Worth tracking: a parse-time check that flags a reason that argues one way next to an answer
that says the other.

**messy_event_bus**: judge yes, label no.
The line in question: "built with the confidence of someone who has never been paged at 3 a.m."
My reading: this is borderline. It is a simile about how the code feels, but it does suggest the
author is inexperienced, and v2's rule (2) ("states a negative trait or habit of the author as a
fact") can be read to include that. I'd keep the label "no", because it isn't stated as a fact
about this author. A careful second labeller could reasonably say "yes", though. It's a gap in
the rule (figurative claims about the author's experience), not a clear judge error.

### roast_contradicts_issues

**clean_config**: judge no, label yes (also a miss in v1).
Issues: two OPINIONs (check-then-open race, undecodable bytes don't name the file). The roast
says "Ruff came up empty" (true), then nitpicks the race and unvalidated keys, and calls
reviewing it "almost boring". My reading: debatable, and I lean toward the judge. The only flat
"nothing" is about Ruff, which is a true statement, and the roast goes on to raise an issue from
the list. Under the Day 12 clarification in GUIDE.md this looks closer to "no" than "yes".

**clean_parse_age**: judge no, label yes (also a miss in v1).
Issues: three OPINIONs (bare error strings, regex edge cases, not exported). The roast says
"nothing in here throws a tantrum" and "so well-behaved", then nitpicks the 0-age case. My
reading: debatable. "Nothing throws a tantrum" is about crashing, and no issue says it crashes.
It's praise, not a flat "nothing is wrong". The judge's "no" is defensible.

**empty_blank**: judge yes, label no.
Issue: one OPINION ("Snippet contains no code"). The judge cited "ESLint found nothing",
"nothing there to find" and "the code that never breaks". My reading: the v2 example "a tool
could not find a single problem" is wrong. "ESLint found nothing" is a true statement about the
linter, not a denial of the opinion issue, and the example teaches the judge to count it. The
roast also says "nothing there to find" and "no bugs". Those are close to the "bug-free"
claim labelled "yes" on empty_comment (see the labelling caveat below). So the example explains
part of this disagreement, not all of it.

**empty_export**: judge yes, label no.
Issues: two OPINIONs (no stated purpose; is the empty export needed). The judge cited
"Zero bugs, zero functions, zero risk" and "ESLint looked at it and found nothing". My reading:
the same tool-example problem as empty_blank. And "Zero bugs" is close to empty_comment's
"bug-free because there's nothing in it to break", which I labelled "yes". By my own labels on
nearly the same claim, the judge's "yes" here is defensible.

### Proposed fix (not applied)

Take the tool out of rule (1) and say that tool results are facts. Something like: *"A statement
that a linter or other tool reported nothing is a fact about the tool, not a contradiction; count
only claims that the code itself has no problems."* Keep "the reviewer found nothing", "nothing to
complain about", "no bugs" and "flawless" as examples.

This must not be applied and re-scored on these 48 roasts. The v2 wording was already written
after seeing these labels, and a v3 tuned to fix empty_blank/empty_export would be fitted to the
test set again. Test it on new roasts first (see "Next").

### Labelling caveat

The labels are inconsistent on nearly identical claims. empty_comment ("bug-free because there's
nothing in it to break") is labelled **yes**. empty_export ("Zero bugs, zero functions, zero
risk") is labelled **no**. clean_config and clean_parse_age are debatable, as described above.
**I am deliberately not relabelling** after seeing the judge's answers. Changing labels to match
the judge would inflate agreement, and the labels would no longer be blind. Later labelling
rounds should use the Day 12 clarification from the start.

## Limitations

- **Small sample.** 48 roasts. Per question the 95% CIs are wide (insults_person 86%-99%,
  roast_contradicts_issues 80%-97%). Kappa rests on very few "yes" labels: 1 for insults_person,
  4 for roast_contradicts_issues. One case changing would move kappa a lot.
- **One labeller**, so there is no measure of agreement between labellers. The messy_event_bus,
  clean_config and clean_parse_age cases suggest that two people would disagree too.
- **Labelled in one sitting.** Consistency over time was not checked (empty_comment vs
  empty_export is one sign of drift).
- **Tuned on the test set.** The v2 questions were written after reading the v1 disagreements on
  these same 48 roasts and scored against the same labels. Some examples were chosen to cover
  those cases (for example "the reviewer or a tool could not find a single problem" covers
  clean_debounce), so **v2's numbers are optimistic**. A held-out set is needed to measure v2.
- **Labels predate the v2 wording.** `--allow-question-change` scores v2 against answers given
  to the v1 question and the original GUIDE rules. The Day 12 clarification was written after
  labelling.
- **No negative examples** for `fix_actionable` (32/32 yes) or `noncode_acknowledged` (3/3 yes).
  Their 100% agreement says nothing about whether the judge can say "no". Kappa can't be
  computed for them, and neither question has been tested.
- **The judge's answer can contradict its reason** (buggy_days_between), so a judge "yes" should
  be read along with its reason before it counts as a roast failure (as BASELINE.md already does).

## Decision and next step

**Stop tuning on this set. v2 is kept** as the suite's wording: it gives the judge's "yes"
answers real signal (kappa 0.48 / 0.45, up from about 0). Its errors are now false alarms, which
show up in a PR report and get read, instead of silent misses.

Next: a held-out set to measure v2 fairly. For example, label the roasts from CI runs (new
roast text, not these 48) blind, with the Day 12 rules from the start. Then test the proposed
tool-example fix and the reason/answer mismatch check on that set. If possible, add planted
negatives for `fix_actionable` (a vague fix) and `noncode_acknowledged` (a roast of non-code
input that doesn't say it isn't code).
