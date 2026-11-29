# Phase 3 dry run: checklist for the owner

**For:** v0.5.28 (Uno only orchestrates). **Plan:** `docs/proposals/2026-11-29-phase-3-orchestration-plan.md` §9.
The sandbox is local. Its `origin` is a bare repo on this Mac, so nothing leaves the machine.

## Before

1. Commit and push v0.5.28. Then, in Claude Code: `/plugin marketplace update uno` and update `core@uno`. Check that `/plugin` shows **0.5.28**.
2. `sh ~/UNO/uno/scripts/make_sandbox.sh`. Use `--reset` to rebuild it later.
   - It creates `~/UNO/sandbox/uno-sandbox`, its origin, and `~/UNO/data/uno-sandbox`.
   - It adds a `uno-sandbox` entry to your local `registry/projects.yaml`, which git ignores.
3. `cd ~/UNO/sandbox/uno-sandbox && claude`, then `/core:work T1`.

## During

| # | Expect | Where to look |
|---|---|---|
| 1 | Mu (`setup`) creates `feat/T1-…` from `origin/main`. Uno does not run `git switch` or `git fetch` itself. | the chat; `git branch` |
| 2 | The plan has a **Deliverables** section with Mu, Delta, Theta, Epsilon and Lambda (`route.py c1`), then Uno stops for `approve T1`. | `.uno/plans/T1.md` |
| 3 | After `approve T1`: `.uno/tasks/T1/ledger.json` exists with 5 `open` items. | the file |
| 4 | `route.py` and `ledger.py` run **without a permission prompt**. | the chat |
| 5 | Mu commits each step. After each commit Uno runs `route.py c2`. | `git log`: one commit per step |
| 6 | Theta updates `README.md` (the `--version` line). | the diff |
| 7 | Lambda (`review`), then Epsilon. Delta (`verify`) runs the tests. | the chat |
| 8 | The on-screen check is skipped (the profile says `Data: none`); its item, if any, has reason `no-preview`. | the ledger |
| 9 | `route.py c4` runs **before** Zeta. | the chat |
| 10 | Zeta writes `.uno/evidence/T1/pr-title.txt` and `pr.md` with a label line and a Deliverables list. | the files |
| 11 | Mu (`handover`) pushes and reports "not opened" for the PR. That is expected: origin is not GitHub. | `git -C ~/UNO/sandbox/uno-sandbox-origin.git branch` |
| 12 | Alpha sets T1 to `in-review` with the branch. | `.uno/tasks.md` |
| 13 | Uno's final report includes the ledger summary. | the chat |

## After

- **No commit, push or PR by Uno.** In the chat, Uno's own Bash calls show no `git commit`, `git push` or `gh pr create`; those appear only inside Mu's calls. Edits are logged in `.uno/audit.log` and the dashboard's Log with `who`: none by `uno` outside `.uno/`.
- **The ledger is complete:** every item is `done`, or has a status and a reason (`python3 ~/UNO/uno/plugins/core/scripts/ledger.py show --task T1 --repo ~/UNO/sandbox/uno-sandbox`).
- **Count the extra member calls** (`setup`, `verify`, `pr`, `handover`, `backlog`) and how long the whole run took, for the phase 5 measurement.
- **If Superpowers is installed,** run it once more on a reset sandbox to check that its flow uses the same members.

## Report back

For each row, tell me ✓ or ✗, and for any ✗ what happened. A ✗ in rows 1, 5, 9 or 11, or a commit, push or PR made by Uno, means phase 3 is not done.
