# Plan: fixes from the phase 5 runs (v0.5.38)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-30. Nothing has been implemented.
**Source:** phase 5 runs 1b, 2 (repeat) and 3 (`2026-11-30-phase-5-acceptance.md`, "Failures and decisions"). Every H criterion passed. These are the eight smaller findings, fixed before sign-off as the owner chose (A).
**Gate:** no file changes until the owner approves this plan.

## The fixes

| # | Found in | Problem | Fix | Files |
|---|---|---|---|---|
| 1 | run 3 | `route.py` counted a "UI design" section holding only `none: …` and `BEFORE: none: …` as filled, so C1 routed to Gamma. The `BEFORE:` line comes from the v0.5.34 template. | `read_plan` ignores `BEFORE:` lines when it decides whether a section is empty. A section with real design text plus `BEFORE:` stays filled. | `scripts/route.py`, `test_route.py` |
| 2 | run 3 | `doc_capture.py --start` takes a `Run` value without backticks as a shell command. Run 3's real profile had free text there (`Xcode / iOS Simulator only. [unknown]`). | `--start` runs only a command in backticks. Free text or `none` → exit 1 `no-preview`, with the message "put the exact command in backticks in the profile". `guard_danger` matches only the backticked command too. The profile template already shows backticks. | `scripts/doc_capture.py`, `hooks/guard_danger.py`, tests |
| 3 | real project | `guard_lead_bash` blocked the read-only `git branch --contains <sha>`, which Uno used to check that a commit reached master. | Allow `--contains`, `--no-contains`, `--merged`, `--no-merged` and `--points-at`, each with one commit argument, as read-only. Creating, renaming or deleting a branch stays blocked. | `hooks/guard_lead_bash.py`, `test_hooks.py` |
| 4 | run 3 | Mu's handover report was not saved in the evidence folder, although Uno's rule is to check after every return. It was the last return before Alpha; Uno went straight on. | The handover row in `/core:work` §8 names the file (`mu-handover.md`), and the evidence check is part of that row. `route.py c4` runs before the handover, so this cannot be a C4 check. Instead, `acceptance_report.py` lists every member call with no saved report as a finding. | `work/SKILL.md`, `scripts/acceptance_report.py`, tests |
| 5 | real project | The Done log entry format was unclear. Alpha followed the template (newest first, 7-character commit), and Uno called that a deviation, because its brief said otherwise. | Alpha's backlog mode states the format: newest entry first, under `## Done log`; commit ids are 7 characters, as in `templates/tasks.md`. Uno's brief points at that rule instead of restating it. | `agents/intake-triager.md`, `work/SKILL.md`, tests |
| 6 | runs 1b, 2, 2-repeat | Theta typed the version number into the guide 4 times; no test checks it, so it goes stale at the next version bump. The cause is Theta's own rule: "Date or version the document (`As of v1.3.0`)". | Theta dates a document (`As of 2026-11-30`) and never types the app's version number. If a reader needs the version, the guide says where the app shows it. | `agents/doc-writer.md`, `test_agents.py` |
| 7 | run 3 | `acceptance_report.py` counted the whole `audit.log`: 18 calls and 3 blocks from earlier tasks were reported for T2. | The report keeps only audit events inside the task's window: from the oldest to the newest file in `.uno/tasks/<task>/` and `.uno/evidence/<task>/`, plus 2 minutes after for Alpha's last step. The report prints the window. | `scripts/acceptance_report.py`, `test_acceptance.py` |
| 8 | run 3 | Wall-clock and active time showed "unknown" because `mu-handover.md` was missing. | The window from fix 7 gives the end time when the handover report is missing. | same |
| 9 | | Manuals, CHANGELOG, version 0.5.38 | | |

## Not changed

- Hooks other than the two named.
- `tools:` lines.
- Approval paths.

## Tests

| Suite | New cases |
|---|---|
| `test_route.py` | "UI design" with `none` + `BEFORE: none` is empty; with design text + `BEFORE:` it is filled |
| `test_capture.py` | `Run` without backticks → `no-preview` with the backticks message; with backticks it starts |
| `test_hooks.py` | `git branch --contains/--merged/--no-merged/--points-at <sha>` allowed for Uno; `git branch new`, `-d`, `-m` still blocked; free-text Run not matched by `guard_danger` |
| `test_agents.py` | Alpha's Done log format; Theta dates instead of typing a version |
| `test_skills.py` | §8 names `mu-handover.md` and the evidence check |
| `test_acceptance.py` | events outside the task window are not counted; end time from the window when the handover report is missing; a member call with no report is listed |

## After

Recount run 3 (T2) with the fixed report, fill it into the acceptance report, and then the owner signs off. No new run is needed: fixes 1–6 are covered by tests, and fixes 7–8 are checked on run 3's own data.
