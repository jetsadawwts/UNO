# UNO tasks: <project-name>

Statuses: `proposed` (needs a human) · `ready` · `in-progress` · `in-review` · `done` · `escalated` · `dropped`
Only a human moves a task from `proposed` to `ready`, and from `in-review` to `done` (by merging).
Priority: P1 (do first) · P2 · P3 (when time allows). Empty counts as P2. Alpha proposes it; the owner confirms it when moving a task to `ready`. `task_queue.py` and the dashboard order the work by it and by `depends_on`.
Closed tasks and older Done log entries move to `tasks-archive.md` by themselves (`archive_tasks.py`, at the start of `/core:work` and `/core:intake`).

| ID | Task | Priority | Level | Mode | Zones touched | Acceptance check | depends_on | Status | Branch | PR | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1 | | P3 | L1 | small | normal | | — | proposed | | | |

## Escalations
<!-- date · task · what was tried · last error · what a human must decide -->

## Done log
<!-- Newest first. One entry per merged task; point to git, do not copy code.

### T6 — fix easy lint (done 2026-11-18)
- branch: chore/T6-easy-lint → PR #12 (merged a1b2c3d) · lead time 1d
- changed: 11 lint fixes, no logic
- Epsilon: PASS · review: quick · retries: 0
- model: anthropic claude (backend and model from the plan's Approved-by line)
- lesson: (optional, one line worth reusing)
-->
