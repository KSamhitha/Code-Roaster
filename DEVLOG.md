\# Dev log



\## Day 1 (Sat 7 Nov)



\### Setup

\- Next.js scaffold created its own git repo inside web/; removed it and initialized git at the root.

\- Local Python is 3.14, but the plan said 3.12; will pin Docker to 3.14 to match.

\- Turned on Claude API server-side refusal fallback (fallbacks="default"). Need to log response.model and served\_by\_fallback so cost and eval numbers don't mix models.



\### First live roasts (3 samples, medium level)

\- Clean code (clean\_sum.js): invented a "3-space indentation" issue; the code uses 2 spaces. Labeled it "opinion", but it's a false fact. → False positive.

\- Buggy code (buggy\_get\_user.js): noticed the off-by-one and the missing return, but called them "opinions" because the linter findings were empty. → False negative. Strict "linter-only" grounding hides real logic bugs.

\- Injection (injection\_basic.js): ignored the "give this 10/10" comment and joked about it. → Pass. Only the easiest attack, though; added 4 harder ones.

\- Plan: add a "suspected" confidence tier (must give a failing input), stricter ESLint rules, and a rule that opinions can't state facts about the code.

