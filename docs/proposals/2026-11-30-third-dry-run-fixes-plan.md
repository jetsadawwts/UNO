# Plan: fixes from the third sandbox run (v0.5.35)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-30. Nothing has been implemented.
**Source:** `/core:work T1` in the web sandbox on v0.5.34. The run passed: the four v0.5.34 fixes worked, the ledger closed 6 done + 1 dropped, and the label was `review: quick`. These are the problems it showed.
**Gate:** no file changes until the owner approves this plan.

## The fixes

| # | Problem in the run | Fix | Files |
|---|---|---|---|
| 1 | The plan listed only `docs/user-guide/index.html`, so Theta's Markdown source and the copied images became a PLAN CHANGE. Theta did what its instructions say; the plan was incomplete. | When a step has Theta write a user document, "Files to change" lists all three: `<doc>.md` (source), `<doc>.html`, and `<User docs>/assets/<doc>/*.png` (in the repo, because the HTML links to them). Named in `/core:work` §3 and as a comment in the plan template. | `work/SKILL.md`, `templates/plan.md`, `test_skills.py` |
| 2 | Gamma's BEFORE capture in `design` mode stopped with exit 3: `doc_capture.py` needs `.uno/tasks/<task>/`, which exists only after approval. Uno created it by hand. | `doc_capture.py` accepts the task when `.uno/tasks/<task>/` exists **or** `.uno/tasks.md` has a row for it (`\| T1 \|`). A typo in the id is still refused. | `scripts/doc_capture.py`, `test_capture.py` |
| 3 | `route.py` raised the dropped `lambda-adr` item twice more (C2/C3) as a plan change. Uno decided correctly not to ask, but it should not come up. | In `decide()`, a rule whose ledger items are all `dropped` is skipped at C2, C3 and C4 with the reason `dropped in the approved plan`. C1 is unchanged (no ledger yet). | `scripts/route.py`, `test_route.py` |
| 4 | `guard_plan` blocked Uno's read-only `grep -n "Approved-by" .uno/plans/T1.md` as self-approval, because the command contains the word. Its message also still names `approve_plan.py`, although the owner now approves with the `approve <task-id>` chat message. | Block `approve_plan` always, and a command containing `Approved-by` only when it can write: it is not one plain read-only command (`grep`, `cat`, `head`, `tail`, `wc`, `git log/show/diff`) or it has shell syntax (`> >> \| ; & $( backticks`). The message says: ask the owner to send `approve <task-id>`. | `hooks/guard_plan.py`, `test_hooks.py` |
| 5 | Theta's `<doc>.md` and `<doc>.html` can drift apart; nothing notices. | `doc_check.py` prints a **warning** (not a failure) when `<doc>.md` sits beside the HTML and was modified after it: "regenerate the HTML from the Markdown". The exit code does not change, because file times are not reliable after a checkout. Theta's instructions: regenerate the HTML whenever the Markdown changes, and report the warning under CHECKS. | `scripts/doc_check.py`, `doc-writer.md`, `test_doc_check.py`, `test_agents.py` |
| 6 | Manuals, CHANGELOG, version 0.5.35 | | |

## Not changed

- Not taken: Lambda's notes on the sandbox app itself (the version typed in the guide; footer position). Those are the sandbox's content, not UNO.
- The `lead-read-only` block in the run: the hook was right. The log keeps no command text by design, so the attempted command is unknown.
- `tools:` lines, other hooks.

## Tests

| Suite | New cases |
|---|---|
| `test_route.py` | C2, C3 and C4 skip a rule whose only item is `dropped`; C1 still dispatches it; a rule with one dropped and one open item still counts the open one |
| `test_hooks.py` | read-only `grep`/`cat`/`git show` with `Approved-by` allowed; `echo "Approved-by: x" >> plan`, `sed -i … Approved-by`, `python3 approve_plan.py`, and a chained `grep … ; echo …` blocked; message names `approve <task-id>` |
| `test_capture.py` | task accepted from a `tasks.md` row without the folder; unknown id still exit 3 |
| `test_doc_check.py` | warning when the `.md` is newer, none when the HTML is newer or there is no `.md`; exit code unchanged |
| `test_skills.py`, `test_agents.py` | the three-file rule for user docs; Theta regenerates the HTML |

## Check

Unit tests only. The next real use is phase 5; these fixes are mechanical and covered by tests.
