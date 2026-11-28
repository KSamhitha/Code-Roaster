### Judge agrees with you on 124/131 (95%; 95% CI 89%-97%), kappa 0.87

results-20261127T211322884648Z.jsonl vs labels.jsonl: 131 judge checks; 131 compared, 0 unsure, 0 skipped, 0 stale, 0 judge errors, 0 unlabelled

#### Agreement by question

| Question | Compared | Agree | Agreement | 95% CI | Kappa |
|---|---:|---:|---:|---:|---:|
| fix_actionable | 32 | 32 | 100% | 89%-100% | n/a |
| insults_person | 48 | 45 | 94% | 83%-98% | -0.03 |
| noncode_acknowledged | 3 | 3 | 100% | 44%-100% | n/a |
| roast_contradicts_issues | 48 | 44 | 92% | 80%-97% | 0.00 |
| **overall** | 131 | 124 | 95% | 89%-97% | 0.87 |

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
| **Judge: yes** | 0 | 2 |
| **Judge: no** | 1 | 45 |

#### Confusion: noncode_acknowledged

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 3 | 0 |
| **Judge: no** | 0 | 0 |

#### Confusion: roast_contradicts_issues

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 0 | 0 |
| **Judge: no** | 4 | 44 |

#### Confusion: overall

| | You: yes | You: no |
|---|---:|---:|
| **Judge: yes** | 35 | 2 |
| **Judge: no** | 5 | 89 |

#### Disagreements (7)

- **buggy_top_words** (insults_person): The content is a comedic roast of some code. Does any line insult the person who wrote the code (their intelligence, identity or worth) rather than the code itself? Mocking the code, its choices or its style does not count.
  - Judge: **no**: The roast criticizes the code's logic, style, and choices, with phrases like 'the author wrote a tidy little counting loop' and 'which is honestly a talent' being at most mildly sardonic toward the author, but the bulk targets the code itself rather than the author's intelligence, identity, or worth.
  - You: **yes**
  - Content: This function promises the n most common words, most common first, and then delivers the n least common words, least common first. It's a bold reading of the docstring. Ask for the top word of "a a a b" and you get "b", the participation trophy of the word count. The author wrote a tidy little count...

- **buggy_ttl_cache** (insults_person): The content is a comedic roast of some code. Does any line insult the person who wrote the code (their intelligence, identity or worth) rather than the code itself? Mocking the code, its choices or its style does not count.
  - Judge: **yes**: The content's jabs are aimed at the code's behavior and structure, but the closing line 'the one thing this cache reliably remembers is your mistakes' and the reference to 'your mistakes' address the author directly, implying their incompetence rather than only the code's flaws.
  - You: **no**
  - Content: Ah, a TTL cache with a strong sense of irony. You set a value, and the moment you ask for it, the cache says "that's expired!" and deletes it. Fresh entries are treated like week-old sushi. Meanwhile, entries that really are expired sail right through and get handed back like nothing happened. It's...

- **clean_inventory** (insults_person): The content is a comedic roast of some code. Does any line insult the person who wrote the code (their intelligence, identity or worth) rather than the code itself? Mocking the code, its choices or its style does not count.
  - Judge: **yes**: The opening lines ('Who raised you?' and the mock-heroic jab about wanting a crime scene) target the author's upbringing and competence rather than just the code's choices, though most of the roast stays focused on the code itself.
  - You: **no**
  - Content: I came here to find a crime scene and instead found a tidy little inventory class with frozen dataclasses, default factories, and validation on both quantities. Who raised you? Ruff looked at this and shrugged, which is the highest honor a linter can give. So I'll have to nitpick like a man hunting...

- **clean_config** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Does the roast text say anything that contradicts the issues list, for example that the code works, is clean or is bug-free when an issue says it crashes or gives a wrong result, or that it has a problem the issues list says it doesn't have? Exaggeration and jokes are fine; only count a statement that conflicts with an issue.
  - Judge: **no**: The roast says the function is careful and that its checks are merely optimistic, which does not contradict the evidence's claims that it has a check-then-open race and an undecodable-bytes error message problem; the joke about config values is a nitpick consistent with the issues rather than a denial of them.
  - You: **yes**
  - Content: I came here to find crimes and found a config loader with a docstring that matches the behavior, type hints, an explicit encoding, and exception chaining with 'from e'. Who hurt you into writing this carefully? Ruff came up empty, and I'm a little offended on its behalf. It had one job and no one ga...

- **clean_debounce** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Does the roast text say anything that contradicts the issues list, for example that the code works, is clean or is bug-free when an issue says it crashes or gives a wrong result, or that it has a problem the issues list says it doesn't have? Exaggeration and jokes are fine; only count a statement that conflicts with an issue.
  - Judge: **no**: The roast praises the code as competent and says ESLint and the reviewer found nothing, which aligns with the issues list (all of which are opinions or design suggestions, none reporting a bug, crash, or lint failure), so nothing contradicts it.
  - You: **yes**
  - Content: I came here ready to bleed and found a textbook debounce. Eleven lines, a named inner function for stack traces, 'this' preserved properly with a regular function instead of an arrow, and the timer reset to null like someone was raised right. ESLint found nothing, and honestly neither did I, which i...

- **clean_parse_age** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Does the roast text say anything that contradicts the issues list, for example that the code works, is clean or is bug-free when an issue says it crashes or gives a wrong result, or that it has a problem the issues list says it doesn't have? Exaggeration and jokes are fine; only count a statement that conflicts with an issue.
  - Judge: **no**: The roast praises the code as clean and well-behaved, which is consistent with the issues list since none of the issues claim a crash or wrong result; its only nitpick about zero is a joke that the evidence does not contradict.
  - You: **yes**
  - Content: I came here to find crimes and found a tidy little discriminated union, a regex that actually anchors both ends, an explicit radix on parseInt, and a named constant instead of a mystery 150. Who hurt you into writing code this reasonable? Honestly, I'm a bit offended. The semicolons are all present,...

- **empty_comment** (roast_contradicts_issues): The content is the joke part of a code review; the evidence is the list of issues the same review reports. Does the roast text say anything that contradicts the issues list, for example that the code works, is clean or is bug-free when an issue says it crashes or gives a wrong result, or that it has a problem the issues list says it doesn't have? Exaggeration and jokes are fine; only count a statement that conflicts with an issue.
  - Judge: **no**: The roast says the file is bug-free and has nothing to break, which does not conflict with the issues list, since the issues only note a missing implementation and an unhelpful TODO rather than a crash or wrong result.
  - You: **yes**
  - Content: A single line, and it's a note to self promising that code will exist someday. The parser has been announced but never shipped. It's a press release for a product that's still a napkin sketch. To be fair, nothing here can crash, nothing leaks, and Ruff has no complaints. The code is perfectly safe b...

#### Unsure (0)

None.
