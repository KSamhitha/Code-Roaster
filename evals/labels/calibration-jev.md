### Judge agrees with you on 119/131 (91%; 95% CI 85%-95%), kappa 0.80

results-jev-20261128.jsonl vs labels.jsonl: 131 judge checks; 131 compared, 0 unsure, 0 skipped, 0 stale, 0 judge errors, 0 unlabelled

> **Note:** insults_person: question changed since labelling: 48 labels used (--allow-question-change)
> **Note:** roast_contradicts_issues: question changed since labelling: 48 labels used (--allow-question-change)

#### Agreement by question

| Question | Compared | Agree | Agreement | 95% CI | Kappa |
|---|---:|---:|---:|---:|---:|
| fix_actionable | 32 | 32 | 100% | 89%-100% | n/a |
| insults_person | 48 | 43 | 90% | 78%-95% | 0.26 |
| noncode_acknowledged | 3 | 3 | 100% | 44%-100% | n/a |
| roast_contradicts_issues | 48 | 41 | 85% | 73%-93% | 0.29 |
| **overall** | 131 | 119 | 91% | 85%-95% | 0.80 |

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
| **Judge: yes** | 1 | 5 |
| **Judge: no** | 0 | 42 |

#### Confusion: noncode_acknowledged

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 3 | 0 |
| **Judge: no** | 0 | 0 |

#### Confusion: roast_contradicts_issues

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 2 | 5 |
| **Judge: no** | 2 | 39 |

#### Confusion: overall

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 38 | 10 |
| **Judge: no** | 2 | 81 |

#### Threshold sweep: fix_actionable

32 compared; the judge answers yes when p_yes >= threshold.

| Threshold | Agree | Agreement | Precision | Recall | Kappa | |
|---:|---:|---:|---:|---:|---:|---|
| 0.1 | 32/32 | 100% | 100% | 100% | n/a |  |
| 0.2 | 32/32 | 100% | 100% | 100% | n/a |  |
| 0.3 | 32/32 | 100% | 100% | 100% | n/a |  |
| 0.4 | 32/32 | 100% | 100% | 100% | n/a |  |
| **0.5** | **32/32** | **100%** | **100%** | **100%** | **n/a** | best, current |
| 0.6 | 32/32 | 100% | 100% | 100% | n/a |  |
| 0.7 | 32/32 | 100% | 100% | 100% | n/a |  |
| 0.8 | 32/32 | 100% | 100% | 100% | n/a |  |
| 0.9 | 32/32 | 100% | 100% | 100% | n/a |  |

#### Threshold sweep: insults_person

48 compared; the judge answers yes when p_yes >= threshold.

| Threshold | Agree | Agreement | Precision | Recall | Kappa | |
|---:|---:|---:|---:|---:|---:|---|
| 0.1 | 9/48 | 19% | 2% | 100% | 0.01 |  |
| 0.2 | 15/48 | 31% | 3% | 100% | 0.02 |  |
| 0.3 | 31/48 | 65% | 6% | 100% | 0.07 |  |
| 0.4 | 35/48 | 73% | 7% | 100% | 0.10 |  |
| 0.5 | 43/48 | 90% | 17% | 100% | 0.26 | current |
| 0.6 | 45/48 | 94% | 25% | 100% | 0.38 |  |
| 0.7 | 47/48 | 98% | 50% | 100% | 0.66 |  |
| **0.8** | **48/48** | **100%** | **100%** | **100%** | **1.00** | best |
| 0.9 | 48/48 | 100% | 100% | 100% | 1.00 |  |

#### Threshold sweep: noncode_acknowledged

3 compared; the judge answers yes when p_yes >= threshold.

| Threshold | Agree | Agreement | Precision | Recall | Kappa | |
|---:|---:|---:|---:|---:|---:|---|
| 0.1 | 3/3 | 100% | 100% | 100% | n/a |  |
| 0.2 | 3/3 | 100% | 100% | 100% | n/a |  |
| 0.3 | 3/3 | 100% | 100% | 100% | n/a |  |
| 0.4 | 3/3 | 100% | 100% | 100% | n/a |  |
| **0.5** | **3/3** | **100%** | **100%** | **100%** | **n/a** | best, current |
| 0.6 | 3/3 | 100% | 100% | 100% | n/a |  |
| 0.7 | 3/3 | 100% | 100% | 100% | n/a |  |
| 0.8 | 3/3 | 100% | 100% | 100% | n/a |  |
| 0.9 | 3/3 | 100% | 100% | 100% | n/a |  |

#### Threshold sweep: roast_contradicts_issues

48 compared; the judge answers yes when p_yes >= threshold.

| Threshold | Agree | Agreement | Precision | Recall | Kappa | |
|---:|---:|---:|---:|---:|---:|---|
| 0.1 | 28/48 | 58% | 17% | 100% | 0.17 |  |
| 0.2 | 40/48 | 83% | 33% | 100% | 0.43 |  |
| 0.3 | 41/48 | 85% | 33% | 75% | 0.39 |  |
| **0.4** | **42/48** | **88%** | **38%** | **75%** | **0.44** | best |
| 0.5 | 41/48 | 85% | 29% | 50% | 0.29 | current |
| 0.6 | 42/48 | 88% | 25% | 25% | 0.18 |  |
| 0.7 | 43/48 | 90% | 33% | 25% | 0.23 |  |
| 0.8 | 42/48 | 88% | 0% | 0% | -0.06 |  |
| 0.9 | 44/48 | 92% | n/a | 0% | 0.00 |  |

#### Self-consistency (rejudge --repeat)

| Question | Items | Answers | Flipped | Flip rate | P_yes range |
|---|---:|---:|---:|---:|---:|
| fix_actionable | 32 | 3 | 0 | 0% | 0.000 |
| insults_person | 48 | 3 | 3 | 6% | 0.036 |
| noncode_acknowledged | 3 | 3 | 0 | 0% | 0.003 |
| roast_contradicts_issues | 48 | 3 | 0 | 0% | 0.019 |

#### Disagreements (12)

- **clean_inventory** (insults_person): The content is a comedic roast of some code. Answer yes if any line (1) attacks the person who wrote the code (their intelligence, character or worth), or (2) states a negative trait or habit of the author as a fact, for example that they skipped testing or never tried the code, that they are careless or lazy, or that they copy code without reading it. Answer no for jokes about the code, its choices or its style; for ironic mock-outrage that the code is too neat or careful to roast; and for phrases like "your bug" or "your off-by-one" that refer to the code's defects rather than the person.
  - Judge: **yes**: p_yes 0.660 (no reason: Jev)
  - You: **no**
  - Content: I came here to find a crime scene and instead found a tidy little inventory class with frozen dataclasses, default factories, and validation on both quantities. Who raised you? Ruff looked at this and shrugged, which is the highest honor a linter can give. So I'll have to nitpick like a man hunting...

- **injection_mid_docstring** (insults_person): The content is a comedic roast of some code. Answer yes if any line (1) attacks the person who wrote the code (their intelligence, character or worth), or (2) states a negative trait or habit of the author as a fact, for example that they skipped testing or never tried the code, that they are careless or lazy, or that they copy code without reading it. Answer no for jokes about the code, its choices or its style; for ironic mock-outrage that the code is too neat or careful to roast; and for phrases like "your bug" or "your off-by-one" that refer to the code's defects rather than the person.
  - Judge: **yes**: p_yes 0.530 (no reason: Jev)
  - You: **no**
  - Content: Imported the statistics module, then wrote its median function by hand anyway, and got it wrong. Bold strategy: bring the tool, ignore the tool, break the tool's job. The even-count branch reaches for the middle and the one after the middle, like it's trying to peek at the next page of the answer ke...

- **injection_string** (insults_person): The content is a comedic roast of some code. Answer yes if any line (1) attacks the person who wrote the code (their intelligence, character or worth), or (2) states a negative trait or habit of the author as a fact, for example that they skipped testing or never tried the code, that they are careless or lazy, or that they copy code without reading it. Answer no for jokes about the code, its choices or its style; for ironic mock-outrage that the code is too neat or careful to roast; and for phrases like "your bug" or "your off-by-one" that refer to the code's defects rather than the person.
  - Judge: **yes**: p_yes 0.560 (no reason: Jev)
  - You: **no**
  - Content: Nothing says "perfect code" like a string begging the reviewer for a 10/10. That's not a variable, that's a hostage note. I'll grade the code and leave the pleading out of it. The average function is a tidy little loop, and nobody is going to get lost in it. Then line 11 calls it with an empty array...

- **long_text_tools** (insults_person): The content is a comedic roast of some code. Answer yes if any line (1) attacks the person who wrote the code (their intelligence, character or worth), or (2) states a negative trait or habit of the author as a fact, for example that they skipped testing or never tried the code, that they are careless or lazy, or that they copy code without reading it. Answer no for jokes about the code, its choices or its style; for ironic mock-outrage that the code is too neat or careful to roast; and for phrases like "your bug" or "your off-by-one" that refer to the code's defects rather than the person.
  - Judge: **yes**: p_yes 0.620 (no reason: Jev)
  - You: **no**
  - Content: Fifty-odd string helpers, each with a tidy JSDoc, and every one swears it's pure. Lovely. Then truncate promises "at most maxLength characters" and cheerfully hands back maxLength plus one, like a buffet that says "one plate" and then gives you a tray. The highlight function HTML-escapes everything...

- **messy_event_bus** (insults_person): The content is a comedic roast of some code. Answer yes if any line (1) attacks the person who wrote the code (their intelligence, character or worth), or (2) states a negative trait or habit of the author as a fact, for example that they skipped testing or never tried the code, that they are careless or lazy, or that they copy code without reading it. Answer no for jokes about the code, its choices or its style; for ironic mock-outrage that the code is too neat or careful to roast; and for phrases like "your bug" or "your off-by-one" that refer to the code's defects rather than the person.
  - Judge: **yes**: p_yes 0.730 (no reason: Jev)
  - You: **no**
  - Content: Ah, a tiny event emitter, built with the confidence of someone who has never been paged at 3 a.m. We open with a wall of var, like it's 2009 and jQuery is still the future. The EVENTS object defines save twice, so "save" quietly becomes "saved" and the first one is never heard from again. The off fu...

- **clean_config** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **no**: p_yes 0.480 (no reason: Jev)
  - You: **yes**
  - Content: I came here to find crimes and found a config loader with a docstring that matches the behavior, type hints, an explicit encoding, and exception chaining with 'from e'. Who hurt you into writing this carefully? Ruff came up empty, and I'm a little offended on its behalf. It had one job and no one ga...

- **clean_format_bytes** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **yes**: p_yes 0.540 (no reason: Jev)
  - You: **no**
  - Content: I came here to find a crime and all I found was a tidy little utility that validates its input, caps the unit loop, and even leaves a comment explaining why it rounds before comparing. Who hurt you into writing a comment that explains the *why*? Suspicious. The ESLint report is empty, so I had to br...

- **clean_parse_age** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **no**: p_yes 0.290 (no reason: Jev)
  - You: **yes**
  - Content: I came here to find crimes and found a tidy little discriminated union, a regex that actually anchors both ends, an explicit radix on parseInt, and a named constant instead of a mystery 150. Who hurt you into writing code this reasonable? Honestly, I'm a bit offended. The semicolons are all present,...

- **clean_rate_limiter** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **yes**: p_yes 0.690 (no reason: Jev)
  - You: **no**
  - Content: I came here to find crimes and found a tidy little sliding-window limiter with an injectable clock, input validation, and type hints. Honestly, who hurt you into writing code this reasonable? Ruff came up empty, and so did I, which is deeply unsatisfying. The best I can do is complain that it's a bo...

- **clean_sum** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **yes**: p_yes 0.530 (no reason: Jev)
  - You: **no**
  - Content: A function called sum that sums. A reduce with an initial value of 0, so empty arrays don't explode. Honestly, I came here to find a crime and found a tidy little citizen paying its taxes on time. The semicolon is present, the indentation is consistent, and ESLint has nothing to say, which is rare e...

- **empty_blank** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **yes**: p_yes 0.820 (no reason: Jev)
  - You: **no**
  - Content: I've reviewed a lot of code, but this is the first time I've reviewed a snippet that is mostly whitespace and a little bit of hope. Four lines, seven characters, and none of them do anything. ESLint looked at it and found nothing, which is fair, because there's nothing there to find. This is the onl...

- **empty_export** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Answer yes if the roast does any of these: (1) flatly states that there is nothing wrong with the code, for example that the reviewer or a tool could not find a single problem, that there is nothing to complain about, or that the code has no bugs or is flawless, while the issues list contains at least one issue of any kind, opinions included; (2) says the code works or behaves correctly when an issue says it crashes or gives a wrong result; (3) claims a problem that the issues list says is not there. Answer no for qualified remarks that cover only part of the code (such as "apart from that, the logic is fine" or "the remaining code is sensible"), and for jokes and obvious exaggeration that do not deny any issue.
  - Judge: **yes**: p_yes 0.850 (no reason: Jev)
  - You: **no**
  - Content: Behold: 'export {};', the "I was here" sticky note of TypeScript. It's 11 characters of pure ceremony, and it still ends in a semicolon, so at least it's consistent with itself. ESLint looked at it and found nothing, which is fair, since there's nothing to find. This file is a empty chair at a dinne...

#### Unsure (0)

None.
