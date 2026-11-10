# Day 1 roast of `buggy_get_user.js` (no linter, linter-only rule)

Model: Claude (medium level). Linter findings passed to the prompt: none.

Result: the model noticed both real bugs but labeled them "opinions",
because the prompt said only linter findings may be called bugs.

## Roast (medium heat)

The static analysis came back with **nothing**, so officially this function is flawless and I'm not allowed to call anything a bug. I'll stick to opinions, which are free and plentiful.

**Opinions, not bugs:**

- **Line 2, `var`:** It's 2025 (ish). `var` is like showing up to a video call with a fax machine. *(Opinion.)*
- **Line 3, the loop:** A hand-rolled `for` loop to find one item in an array feels like building a sandwich by first planting wheat. `Array.prototype.find` exists. *(Opinion.)*
- **Line 3, the loop condition:** I'd personally double-check that boundary. I can't call it a bug because the tooling didn't flag it, but I'd want a test with an empty array and a missing id before trusting it. *(Opinion, plus a gentle nudge.)*
- **Line 4, `==`:** Loose equality is a style choice that makes some reviewers twitch. I'm twitching. *(Opinion.)*
- **Line 4, no early exit:** The loop keeps going after finding a match. It's very thorough, like checking every other house on the street after you've found your friend's. *(Opinion.)*
- **Overall:** A function called `getUser` that makes me hunt for where the user goes. I'd expect a `return` somewhere, and `result` seems to be working hard for something. *(Opinion, and worth a test run.)*

## Actionable fixes

1. **Use `find`:**
   ```js
   const getUser = (users, id) => users.find(user => user.id === id);
   ```
2. **Use `const`/`let`** instead of `var`.
3. **Use `===`** so `"1"` and `1` don't quietly become friends.
4. **Make sure the function returns its result.**
5. **Run a linter** so the static analysis has more to say next time.
