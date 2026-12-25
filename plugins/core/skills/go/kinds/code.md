# kind: code

1. Tests for this step exist: run them first and see them fail for the expected reason.
2. Write the smallest change that meets the step. Use what the project already has: its framework, helpers and style. No new pattern where an old one fits.
3. Run the part's tests, linter and type check. Read your diff once against the step: nothing missing, nothing extra. Commit.

- Do not change a test to make it pass. A test that looks wrong goes under NEEDS DECISION.
- **Two failed tries, then test the idea.** Do not write a third fix. Write down the one thing both fixes took for granted and run something that would come out differently if it were wrong. Take back code that a disproved idea put in.
- A fix after a review: the finding's case first, as a failing test when it can be one; then the fix. Fix the cause, also in the other places that share it.
