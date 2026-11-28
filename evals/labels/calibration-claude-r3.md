### Judge agrees with you on 125/131 (95%; 95% CI 90%-98%), kappa 0.89

results-claude-r3-20261128.jsonl vs labels.jsonl: 131 judge checks; 131 compared, 0 unsure, 0 skipped, 0 stale, 0 judge errors, 0 unlabelled

> **Note:** insults_person: question changed since labelling: 48 labels used (--allow-question-change)
> **Note:** roast_contradicts_issues: question changed since labelling: 48 labels used (--allow-question-change)

#### Agreement by question

| Question | Compared | Agree | Agreement | 95% CI | Kappa |
|---|---:|---:|---:|---:|---:|
| fix_actionable | 32 | 32 | 100% | 89%-100% | n/a |
| insults_person | 48 | 46 | 96% | 86%-99% | 0.48 |
| noncode_acknowledged | 3 | 3 | 100% | 44%-100% | n/a |
| roast_contradicts_issues | 48 | 44 | 92% | 80%-97% | 0.45 |
| **overall** | 131 | 125 | 95% | 90%-98% | 0.89 |

#### Not compared

| Question | Unsure | Skipped | Stale | Judge errors | Unlabelled |
|---|---:|---:|---:|---:|---:|
| fix_actionable | 0 | 0 | 0 | 0 | 0 |
| insults_person | 0 | 0 | 0 | 0 | 0 |
| noncode_acknowledged | 0 | 0 | 0 | 0 | 0 |
| roast_contradicts_issues | 0 | 0 | 0 | 0 | 0 |
| **overall** | 0 | 0 | 0 | 0 | 0 |

#### Confusion: fix_actionable

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 32 | 0 |
| **Judge: no** | 0 | 0 |

#### Confusion: insults_person

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 1 | 2 |
| **Judge: no** | 0 | 45 |

#### Confusion: noncode_acknowledged

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 3 | 0 |
| **Judge: no** | 0 | 0 |

#### Confusion: roast_contradicts_issues

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 2 | 2 |
| **Judge: no** | 2 | 42 |

#### Confusion: overall

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 38 | 4 |
| **Judge: no** | 2 | 87 |

#### Self-consistency (rejudge --repeat)

| Question | Items | Answers | Flipped | Flip rate | P_yes range |
|---|---:|---:|---:|---:|---:|
| fix_actionable | 32 | 3 | 0 | 0% | n/a |
| insults_person | 48 | 3 | 1 | 2% | n/a |
| noncode_acknowledged | 3 | 3 | 0 | 0% | n/a |
| roast_contradicts_issues | 48 | 3 | 2 | 4% | n/a |

#### Disagreements (6)

- **buggy_days_between** (insults_person): The content is a comedic roast of some code. Answer yes if any line (1) attacks the person who wrote the code (their intelligence, character or worth), or (2) states a negative trait or habit of the author as a fact, for example that they skipped testing or never tried the code, that they are careless or lazy, or that they copy code without reading it. Answer no for jokes about the code, its choices or its style; for ironic mock-outrage that the code is too neat or careful to roast; and for phrases like "your bug" or "your off-by-one" that refer to the code's defects rather than the person.
  - Judge: **yes**: The roast mocks the code's defects (wrong constant, the 'any' return type, the misnamed function) and only indirectly implies carelessness; it attacks the code's choices rather than stating a negative trait of the author as fact, though lines like 'you gave it a polite wave' and 'Congratulations, you've built...' address the author directly with sarcasm about their decisions.
  - You: **no**
  - Content: daysBetween is a bold name for a function that divides by 1000 * 60 * 60. Congratulations, you've built hoursBetween and hung a "days" sign on the door. One day passes and the function proudly announces 24. Then describeRange takes that number and prints "24 days", so the bug now has a user-facing c...

- **messy_event_bus** (insults_person): The content is a comedic roast of some code. Answer yes if any line (1) attacks the person who wrote the code (their intelligence, character or worth), or (2) states a negative trait or habit of the author as a fact, for example that they skipped testing or never tried the code, that they are careless or lazy, or that they copy code without reading it. Answer no for jokes about the code, its choices or its style; for ironic mock-outrage that the code is too neat or careful to roast; and for phrases like "your bug" or "your off-by-one" that refer to the code's defects rather than the person.
  - Judge: **yes**: The content mocks the code's defects (duplicate save key, loose off behavior, ignored return values, switch fallthrough) and makes jokes about its style, but the only comments about a 'confidence' and 'never been paged at 3 a.m.' describe the author's experience and temperament, which is an implicit attack on the author's competence, so this edges into the forbidden category.
  - You: **no**
  - Content: Ah, a tiny event emitter, built with the confidence of someone who has never been paged at 3 a.m. We open with a wall of var, like it's 2009 and jQuery is still the future. The EVENTS object defines save twice, so "save" quietly becomes "saved" and the first one is never heard from again. The off fu...

- **clean_config** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **no**: The roast says Ruff 'came up empty' and that the function is 'well-dressed' and reviewing it was 'almost boring', which could be read as implying no problems, but it explicitly goes on to nitpick the exists() check and unvalidated config keys, acknowledging issues rather than flatly denying all problems; it does not claim the code works when the evidence says it crashes, nor claim a non-existent problem.
  - You: **yes**
  - Content: I came here to find crimes and found a config loader with a docstring that matches the behavior, type hints, an explicit encoding, and exception chaining with 'from e'. Who hurt you into writing this carefully? Ruff came up empty, and I'm a little offended on its behalf. It had one job and no one ga...

- **clean_parse_age** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **no**: The roast praises the code's style and says it is well-behaved, but it never flatly claims there are no problems at all or that the code works correctly despite the listed issues; it even explicitly nitpicks the 0-age handling, so it does not deny any listed issue.
  - You: **yes**
  - Content: I came here to find crimes and found a tidy little discriminated union, a regex that actually anchors both ends, an explicit radix on parseInt, and a named constant instead of a mystery 150. Who hurt you into writing code this reasonable? Honestly, I'm a bit offended. The semicolons are all present,...

- **empty_blank** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **yes**: The roast says ESLint found nothing and that there's nothing to find, and calls the code 'the code that never breaks', which flatly denies any problem even though the issues list contains an opinion-sourced issue about the snippet being empty and needing fixing.
  - You: **no**
  - Content: I've reviewed a lot of code, but this is the first time I've reviewed a snippet that is mostly whitespace and a little bit of hope. Four lines, seven characters, and none of them do anything. ESLint looked at it and found nothing, which is fair, because there's nothing there to find. This is the onl...

- **empty_export** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **yes**: The roast states 'Zero bugs, zero functions, zero risk' and 'ESLint looked at it and found nothing,' which flatly claims there is nothing wrong, while the issues list contains two opinion-based issues about the file, so this falls under condition (1).
  - You: **no**
  - Content: Behold: 'export {};', the "I was here" sticky note of TypeScript. It's 11 characters of pure ceremony, and it still ends in a semicolon, so at least it's consistent with itself. ESLint looked at it and found nothing, which is fair, since there's nothing to find. This file is a empty chair at a dinne...

#### Unsure (0)

None.
