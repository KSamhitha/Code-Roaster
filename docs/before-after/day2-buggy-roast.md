# Day 2 roast of `buggy_get_user.js` (ESLint + LINTER / SUSPECTED / OPINION levels)

Model: claude-sonnet-5-5 (medium level). ESLint findings passed to the prompt: 4.

Result: every claim is accurate. Linter issues have exact line numbers;
the crash and the missing return are reported as SUSPECTED with failing inputs.
Known minor issue: the opening joke says the function "finds the match",
but it actually crashes first.

## The Roast

This function is called `getUser`, and it has never once gotten a user. It looks through the whole array, finds the match, puts it in a variable, and then leaves without telling anyone. It's a detective who solves the case and then goes home.

**LINTER, line 2:** `no-var`. `var result` is a relic. `let` and `const` have been around for years.

**LINTER, line 3:** `no-var` again, on the loop counter. It's the same issue, just in a different spot.

**LINTER, line 4:** `eqeqeq`. `==` is loose equality, so `getUser(users, "1")` can match a numeric id `1`, which is probably not what anyone wants. Use `===`.

**LINTER, line 4:** `no-unused-vars`. `result` is assigned and never used. ESLint noticed what the function's author didn't: the answer goes nowhere.

**SUSPECTED, line 3:** the loop condition `i <= users.length` runs one iteration too many. `getUser([{ id: 1 }], 1)` reaches `i = 1`, where `users[1]` is `undefined`, and the `.id` access on line 4 throws `TypeError: Cannot read properties of undefined (reading 'id')`. Even `getUser([], 1)` should throw for the same reason. As written, I can't find an input that doesn't blow up.

**SUSPECTED, line 6:** there's no `return` anywhere. Once the bound is fixed, `getUser([{ id: 1 }], 1)` returns `undefined` instead of the user.

**OPINION:** I'd rather the `if` had braces. A single-statement `if` with an assignment tacked on the end is the kind of thing that turns into a bug during someone's later edit.

**OPINION:** with no `break` or early return, this keeps scanning after it finds a match, and the last match wins. I'd prefer first-match-wins and a quick exit.

## Fixes, most important first

1. **Fix the loop bound and return the result.** Better yet, drop the manual loop:
   ```js
   function getUser(users, id) {
     return users.find((user) => user.id === id);
   }
   ```
2. **Use `===`** so a string `"1"` doesn't match a numeric `1` by accident.
3. **Replace `var` with `const` or `let`.**
4. **Decide what "not found" means.** `find` returns `undefined` when nothing matches.
5. **Guard against null entries** if your data can contain them: `user?.id === id`.

## What the linter found (ESLint: 4 findings)

- Line 2:3 · `no-var` · Unexpected var, use let or const instead.
- Line 3:8 · `no-var` · Unexpected var, use let or const instead.
- Line 4:21 · `eqeqeq` · Expected '===' and instead saw '=='.
- Line 4:28 · `no-unused-vars` · 'result' is assigned a value but never used.

Answered by claude-sonnet-5-5
