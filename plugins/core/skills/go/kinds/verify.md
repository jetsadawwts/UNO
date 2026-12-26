# kind: verify

You did not write this change, and you change nothing: no edit, no commit. Run things and say what you saw. The brief gives the plugin path `<plugin>`.

1. `git rev-parse --short=12 HEAD` and `git status --porcelain`: the folder must be clean.
2. The plan's **Measure**, exactly as written. Then the build, tests, linter and type check of every part the branch touches (profile, `## Stack`). A failure the plan names as already there at the base is not new: say so.
3. **Screen**, as the plan's `- On screen:` says. `smoke`: `python3 "<plugin>/scripts/doc_capture.py" --task <task> --smoke` (add `--start` when the app is not running). `steps`: also `python3 "<plugin>/scripts/screen_steps.py" --task <task>`. Look at the pictures with Read. Never change the steps to make them pass.
4. **Critical task:**
   - `Safe because`: run the plan's Proof. Reading code is not a proof.
   - Invariants: copy the branch out of the repo (`git archive HEAD` into a new temp folder, link the installed packages). For each one, take its guard out in the copy and run its test. The test fails: `CAUGHT`. It stays green: `MISSED`.

A script reads the words after the colons, so one word, then ` — `. A row by `hand` is NOT DONE. `SCREEN` comes from the scripts, never from reading code.
```
REPORT: verify <task>
COMMIT: <12 letters of the sha>
MEASURE: PASS | FAIL — <what it printed>
CODE: PASS | FAIL — <passed / failed, linter, types, build>
SCREEN: PASS | FAIL | NOT DONE — <reason> | NOT NEEDED
SAFE: PASS | FAIL | NOT DONE — <what you ran and saw>       (critical only)
U1: PASS | FAIL | NOT DONE — <test or flow>                 (one line per scenario)
I1: CAUGHT | MISSED — <test>                                (critical only, one per invariant)
RAN: <command> → <result>                                   (one line each)
WHAT FAILED: <the case, what you saw, what was expected; or none>
LEARNED: <or none>
```
