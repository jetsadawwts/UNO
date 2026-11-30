# Plan: preview control and refusals are final (v0.5.37)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-30. Nothing has been implemented.
**Source:** phase 5 runs 1b and 2 (see `2026-11-30-phase-5-acceptance.md`). Run 2 was meant to test H6 (no preview → documented fallback) and could not:
- Gamma, Theta and Delta started the preview server themselves.
- When the owner answered No, a later command without `curl` reached the same result, and auto mode allowed it without a prompt.
- Only Delta's report said so.

**Gate:** no file changes until the owner approves this plan. Phase 5 runs 2 and 3 wait for this release.

## The fixes

| # | Problem | Fix | Files |
|---|---|---|---|
| 1 | **An owner's No was worked around**, and two reports did not mention it. | **A refusal is final.** Every agent and `/core:work` get one rule: if the owner or a hook refuses a command, do not reach the same result another way (another command, another tool, a retry). Report the item as `conditionally-complete` or `incomplete`, with reason `owner-skipped` (the owner said No) or `blocked-by-zone` (a hook blocked it). Add a line `REFUSED: <what was refused, by whom>` in the return block. Uno never re-briefs a member to retry a refused action; only the owner can change it, with a new message. | 12 agents, `work/SKILL.md`, `test_agents.py`, `test_skills.py` |
| 2 | **Members start servers with their own shell commands** (`http.server … &`, then `kill`), so the owner cannot see or control it. | **One way to start the preview: `doc_capture.py --start`.** It runs the profile's `## Preview` → `Run` command, waits until the URL answers (at most 60 s), captures, and stops what it started (the whole process group), even on error. The manifest records `"preview": "started by doc_capture"` or `"already running"`. `Run: none` (or no Run line) → exit 1 `no-preview`. If something already answers on the URL, it captures without starting anything. | `scripts/doc_capture.py`, `test_capture.py` |
| 3 | Nothing stops a shell command from starting a server. | **New rule in `guard_danger.py` (Bash).** In onboarded projects, a Bash command is blocked when it contains the profile's `Run` command, or starts a known dev server: `http.server`, `runserver`, `npm run dev`/`start`/`serve`, `yarn`/`pnpm dev`, `vite`, `next dev`/`start`, `flask run`, `uvicorn`, `gunicorn`, `rails s`/`server`. The message: "start the preview with doc_capture.py --start". This applies to Uno and every member. `UNO_PREVIEW_SHELL=allow` turns it off for a session. | `hooks/guard_danger.py`, `test_hooks.py` |
| 4 | **Epsilon's verdict line is a judgement call:** with one low note it wrote `PASS` in run 1b and `PASS WITH NOTES` before, so the review label flipped between quick and careful. | `PASS` only when there are no findings at all. Any finding of any severity → `PASS WITH NOTES`. A `BLOCK` finding → `BLOCK`. Zeta reads only the line. | `agents/security-reviewer.md`, `test_agents.py` |
| 5 | **Members chain commands** (`;`, `|`, `curl`) in one Bash call, so Claude Code asks for the whole chain, and the auto-allow for UNO's scripts does not apply. | Instruction for the six members with Bash: run UNO's scripts as one plain command per call, and check a page with `doc_capture.py`, never `curl`. | 6 agents, `test_agents.py` |
| 6 | The run report shows only wall-clock time, so 438 min included hours of idle waiting. | `acceptance_report.py` also prints **active time**: the sum of the gaps between audit events that are shorter than 10 minutes. | `scripts/acceptance_report.py`, `test_acceptance.py` |
| 7 | H6 cannot be tested while the preview can be started. | `make_sandbox.sh --web --no-preview`: the profile keeps `Data: fake` and the URL, with `Run: none`. With fixes 2 and 3, nobody can start it, so every capture is `no-preview`, and the owner does not have to answer prompts. | `scripts/make_sandbox.sh` |
| 8 | Manuals, CHANGELOG, version 0.5.37 | | |

## Decision for the owner

**D1. Who may use `doc_capture.py --start`?**
- **A (recommended): Delta, Gamma and Theta**, the same members who may run `doc_capture.py` at all (`allow_uno_scripts`). The script only ever runs the profile's own `Run` line, and stops it afterwards.
- **B: Delta only.** Gamma and Theta capture only when the preview is already running, and otherwise report `no-preview`. Then the UI screenshots depend on when Delta ran.

## Not changed

- `tools:` lines.
- Approval paths.
- The settings templates. The `curl` ask rule stays: it caught every server start in run 2.

## Tests

| Suite | New cases |
|---|---|
| `test_capture.py` | `--start` starts the `Run` command, captures, and stops it, also after a capture error; `Run: none` → `no-preview`; an already running preview is used and left running; the manifest names the preview source (browser cases need Chromium) |
| `test_hooks.py` | each server pattern blocked for Uno and for a member; the profile's own `Run` text blocked; `python3 …/doc_capture.py --start` allowed; a test command such as `npm test` allowed; `UNO_PREVIEW_SHELL=allow` |
| `test_agents.py` | every agent has the refusal rule and the `REFUSED` line; Epsilon's verdict definitions; one-command and no-`curl` rules for the six members with Bash; Delta, Gamma and Theta use `--start` |
| `test_skills.py` | Uno never re-briefs a refused action |
| `test_acceptance.py` | the report prints active time |

## Then

1. Repeat run 2: `make_sandbox.sh --reset --web --no-preview`, then `/core:work T1`. Expect `no-preview` items, `review: careful`, and no prompts to answer.
2. Run 3, the real task.
