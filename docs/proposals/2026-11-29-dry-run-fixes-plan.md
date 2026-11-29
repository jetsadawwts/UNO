# Plan: fixes from the phase 3 dry run (v0.5.29)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-29. Nothing has been implemented.
**Source:** the dry run of `/core:work T1` in the sandbox on 2026-11-29. Phase 3 passed; these are the 7 problems it showed.
**Gate:** no file changes until the owner approves this plan.

## The fixes

| # | Problem in the dry run | Fix | Files |
|---|---|---|---|
| 1 | C1 called Gamma because "UI design" said `none (CLI, no screens)`; only a bare `none` counted as empty | A section is empty when every real line **starts with** "none" (any case), e.g. `none`, `none.`, `none (CLI)`, `None — no screens` | `plugins/core/scripts/route.py`, tests |
| 2 | The sandbox's `python3 -m unittest -q` found 0 tests (no `tests/__init__.py`), so a check would pass whatever the code did | The sandbox gets `tests/__init__.py`, and its Stack test command becomes `python3 -m unittest discover -s tests -q` (pytest when installed) | `scripts/make_sandbox.sh` |
| 3 | Delta's one ledger item covers tests, every step review **and** the final verify, so Uno closed it early (`conditionally-complete — other` after step 1) | The registry can say what closes an item. `delta-tests` gets `done_when: verify`: `ledger.py` refuses `done` unless an evidence name contains `verify`, and refuses `conditionally-complete`/`incomplete` before that unless the reason is `owner-skipped`. `work/SKILL.md`: Delta's item stays `in-progress` through tests and reviews. | registry, `ledger.py`, `routing.md`, `work/SKILL.md`, tests |
| 4 | `ledger.py` accepted any well-formed evidence name, even for a file that does not exist | `done` needs every evidence name to exist, either in `.uno/evidence/<task-id>/` or as a file in the repo (e.g. Mu's `src/cli/args.rs`). `reply` stays allowed for read-only members (see 6). | `ledger.py`, tests |
| 5 | Writing a note under "Decisions during the work" changed the plan's hash, voided the approval, and blocked Mu's push | Notes that **leave the plan unchanged** (an optional review comment not applied, a skipped duplicate routing, choosing "no change" on a plan_change) go to `.uno/tasks/<task-id>/decisions.md`, not the plan. Decisions that **change** the plan stay in the plan and need re-approval, as today. **No hook change.** | `work/SKILL.md`, plan template comment, `test_skills.py` |
| 6 | Read-only members (Delta in review/verify, Lambda review, Epsilon) cannot write their reports, so Uno copied them into `.uno/evidence/` | Two parts. (a) Members that can write (Mu, Delta in its default mode, Gamma build, Iota, Kappa, Theta) save their own report as `.uno/evidence/<task-id>/<member>-<mode>.md`. Their instructions now allow that one folder in `.uno/`. (b) For read-only members, Uno saves the report under that name as **record keeping**. This is the ledger's job, named in the skill, and is not hands-on project work. No `tools:` change. | 6 agents, `work/SKILL.md`, `test_agents.py` |
| 7 | Uno chained commands in one Bash call (`P=…; ls …; cat … \| head`), which made Claude Code ask | New hook `guard_lead_bash.py` (PreToolUse, Bash). It is active only in onboarded projects and only for the main session (Uno; subagents are not affected). It blocks `;`, `&&`, `\|\|`, `\|`, `$(`, backticks, `>`/`<` redirects and a leading `VAR=` assignment, with the message "one plain command per call". `UNO_LEAD_BASH=allow` turns it off, like `UNO_LEAD_EDITS`. Phase 4 extends this hook to make Uno's Bash read-only. | new hook, `hooks.json`, `test_hooks.py` |

**Also checked:** the commit message format. The plan wrote `feat: T1 …`; Mu's rule says `feat(T1): …`. I will read the sandbox's `git log` (needs read access to `~/UNO/sandbox`) and report which one Mu used. If it was the plan's form, Mu's instruction gets one example line. No other change.

## Not changed

- Hooks other than the new one.
- `tools:` lines.
- `release` and `incident`.
- Members' browser access. That is still phase 4.

## Tests

| Suite | New cases |
|---|---|
| `test_route.py` | `none (…)` / `None — …` / `none.` count as empty; `Intent: none of the old colours` still counts as filled; `done_when: verify` refuses early `done` and early partials; evidence must exist (evidence folder or repo); `reply` allowed |
| `test_skills.py` | decisions that leave the plan unchanged go to `decisions.md`; the record-keeping rule for read-only reports is named; Delta's item closes at verify |
| `test_agents.py` | members that can write name `.uno/evidence/<task-id>/<member>-<mode>.md`; `tools:` still frozen |
| `test_hooks.py` | `guard_lead_bash`: plain command allowed; each operator blocked for the main session; a subagent is not blocked; a non-onboarded folder is not blocked; `UNO_LEAD_BASH=allow` |
| sandbox | `make_sandbox.sh` in a fake home: the discover command runs 2 tests, and `--reset` works |

## Steps

Changes stay uncommitted until you commit them.

1. Fixes 1, 3 and 4 (route, registry, ledger) with their tests.
2. Fixes 5 and 6 (skill, template, agents) with their tests.
3. Fix 7 (hook) with its tests.
4. Fix 2 (sandbox), CHANGELOG, README, manuals, version 0.5.29, and every suite and the data check.
5. Optional: you rerun `make_sandbox.sh --reset` and `/core:work T1` to confirm the 7 are gone.

## Rollback

Revert the v0.5.29 commit, or reinstall `core@uno` v0.5.28.
