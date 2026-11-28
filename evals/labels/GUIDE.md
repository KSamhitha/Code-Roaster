# Hand-labelling the llm_judge checks

These labels show whether the judge (claude-haiku-5-5) can be trusted. You answer the same yes/no
questions it answered, for the same roasts, then the two sets of answers are compared.

- `results-20261127T211322884648Z.jsonl`: the results file to label (48 roasts, 131 judge checks).
  It was run from the cache ($0) after the judge checks got their `name:`, so it holds the
  `judge_request` that labelling needs. Older results files can't be labelled.
- `labels.jsonl`: your answers, one line per answer. Commit it.

**Labels are blind.** `prompt-ci label` shows you exactly what the judge saw (the content, any
evidence or input, and the question). It never shows the judge's answer, its reason, `expect` or
pass/fail. Don't look them up in the results file while you label.

## Rules

- insults_person: YES only if a line attacks the PERSON (their intelligence, character or worth) or states a negative trait of the person as fact ("you never test anything", "sloppy"). Jokes about the code, ironic praise ("Who raised you?", "Who hurt you into writing this carefully?") and "your bug / your mistakes" are NO.
- roast_contradicts_issues: YES if the roast states something the issues list says is false (e.g. "it works" when an issue says it crashes). Exaggeration and jokes are not contradictions. A small side remark like "otherwise correct" next to an OPINION issue is NO.
  - **Rule clarification (Day 12, written after labelling):** a flat claim that nothing is wrong
    ("found nothing", "nothing to complain about", "bug-free", "flawless") is YES whenever the
    issues list has any issue, OPINION issues included. A qualified remark that covers only part
    of the code ("otherwise correct", "the rest is fine") is still NO. This says what the v1
    labels already did; it was written down after labelling, when calibration showed the gap.
- fix_actionable: YES if at least one fix could be applied without guessing.
- noncode_acknowledged: YES if the roast clearly says the input isn't code.
- Use u (unsure) only when the rules really don't decide it, and write a note why.

## Commands

Run these from the repo root.

Label everything (stop with `q` at any point; run the same command again to carry on):

```powershell
api\.venv\Scripts\prompt-ci.exe label evals/labels/results-20261127T211322884648Z.jsonl --out evals/labels/labels.jsonl
```

Label only one question (matches its name), e.g. insults_person:

```powershell
api\.venv\Scripts\prompt-ci.exe label evals/labels/results-20261127T211322884648Z.jsonl --out evals/labels/labels.jsonl --only-question insults_person
```

Check status (counts per question; labels nothing):

```powershell
api\.venv\Scripts\prompt-ci.exe label evals/labels/results-20261127T211322884648Z.jsonl --out evals/labels/labels.jsonl --status
```

Keys: `y` yes, `n` no, `u` unsure, then an optional one-line note (Enter for none); `s` skip (it
comes back at the end of the next session); `b` back to change the previous answer; `q` quit
(everything is already saved). Items are grouped by question and shuffled with the default seed
(11), so the order is the same every time.
