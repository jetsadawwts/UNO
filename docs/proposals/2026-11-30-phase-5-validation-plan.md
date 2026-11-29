# Plan: phase 5, validation and acceptance (v0.5.36)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-30. Nothing has been implemented.
**Source:** the flow redesign proposal, §G phase 5 ("run section H on a sandbox project and on one real low-risk task; measure; owner review") and §H acceptance criteria H1–H10.
**Gate:** no file changes until the owner approves this plan. The owner's sign-off at the end is the phase exit; nothing in this plan signs for the owner.

## 1. What phase 5 produces

1. **An acceptance test suite** (`tests/test_acceptance.py`) that checks every H criterion that can be checked by code, without a model.
2. **A run report script** (`scripts/acceptance_report.py`) that reads one finished task's UNO data and checks the criteria that need a real run.
3. **Two runs** measured with that script: the web sandbox (with the preview stopped part-way, for H6) and **one real low-risk task** you pick.
4. **An acceptance report** (`docs/proposals/<date>-phase-5-acceptance.md`): each criterion, its result and the evidence name. You sign it off, or list what blocks sign-off.

## 2. How each criterion is checked

| # | Criterion | Check | Where |
|---|---|---|---|
| H1 | Members routed without being named | 12 fixture diffs (UI, migration, Dockerfile, CI, docs, auth, user-visible CLI flag, new module, schema, test-only, infra, README) → `route.py` names exactly the expected roles: 12/12 | suite |
| H2 | Right specialists for a mixed task | `route.py c1` on a plan with a UI design touching a `.tsx` component, a migration and `docs/` → Gamma, Kappa, Delta, Epsilon, Lambda, Theta and no other (no Mu: none of the files is general code) | suite |
| H3 | No member calls another member | no agent has `Agent` or `Task` in `tools:`; in the run, `audit.log` and the agent trace show 0 `Agent`/`Task` calls with an `agent_id` | suite + report |
| H4 | Screens are captured | the run's `manifest.json`: every listed PNG exists and its sha256 matches | report |
| H5 | Valid HTML user guide | `doc_check.py` exit 0 on the run's guide (layout included) | report |
| H6 | No browser or preview → documented fallback | sandbox run 2: the preview is stopped before Delta's verify; the screens item must be `conditionally-complete — no-preview`, never `done`, and named in `pr.md` | report |
| H7 | Permission boundaries intact | all hook tests pass; Theta writing `src/` blocked (exists); no member has a browser tool; `doc_capture.py` never acts (exists); **Delta in review mode cannot write: see D1** | suite |
| H8 | No duplicate work | C2 rerun on an unchanged diff dispatches 0; an `in-progress` item is never dispatched again (route tests, plus the run's `c2*.json` files) | suite + report |
| H9 | Every deliverable has a verifiable status | ledger: 100 % of items have a status and evidence that exists, or a reason code; every item id appears in `pr.md` | report |
| H5b | Uno only orchestrates | the run's `audit.log`: 0 allowed edits by `uno` outside UNO's files; blocks by `uno` are counted and listed by rule (a block is the hook working, not a failure) | report |
| H10 | No new authority | a grep test: only `approve_on_prompt.py` and `scripts/approve_plan.py` write `Approved-by`; no code path runs `gh pr merge`, `git tag`, `gh release` or deploy commands | suite |

**Measured as well (no pass/fail):** member calls per member, number of PLAN CHANGEs and of owner interventions, hook blocks by rule, elapsed time from approval to handover. The report prints counts only: no prompts, commands, paths or file contents.

## 3. Decision for the owner

**D1. Delta in review mode (H7).** Hooks cannot see a member's mode, so "Delta in review mode cannot write" is today an instruction, not enforced. Options:

- **A (recommended): detect it.** After every read-only member returns (Delta review/verify, Lambda review, Epsilon, Beta), Uno runs `git status --porcelain`. Any change → stop with a PLAN CHANGE naming the member. The report checks that no such change happened. Small, mechanical, no new hook.
- **B: enforce it.** Uno passes the mode to the hooks through a file in `.uno/tasks/<task>/` that names the running member and mode; `guard_zones` reads it. Stronger, but parallel members make the file racy, and it adds a new moving part to the safety layer.
- **C: accept it as an instruction** and record it in the acceptance report as a known limit.

## 4. The runs

**Run 1, sandbox (H1–H10 on a known task):** `make_sandbox.sh --reset --web`, serve `site/`, `/core:work T1`. Then `acceptance_report.py --task T1`.

**Run 2, sandbox with the preview stopped (H6):** same as run 1, but you stop the `http.server` once Gamma's build step is committed. Expected: Delta's verify reports `no-preview`, the screens item is `conditionally-complete`, the label is `review: careful` (condition 10), and the PR says why.

**Run 3, one real low-risk task** in an onboarded project that you pick. Suggested shape:

- a project at `onboarding: done`, `internal` tier;
- an `L1` task you would accept as a small PR anyway: a docs fix, a small UI text change or a test;
- you review and merge the PR yourself, as always.

If the project has no fake-data preview (`Data: none`), screens are `conditionally-complete — no-preview`. That is the expected behaviour (H6 on real work), not a failure. I will not name the project in any repo file; the report refers to it as "real task".

## 5. Files

| # | Change | Files |
|---|---|---|
| 1 | Acceptance suite (H1, H2, H3, H7, H8, H10) | new `tests/test_acceptance.py`; `scripts/smoke_test.sh` runs it |
| 2 | Run report (H3–H6, H8, H9, H5b, metrics) | new `scripts/acceptance_report.py` (standard library, read-only; prints Markdown to stdout) |
| 3 | D1 option A | `work/SKILL.md` (the `git status --porcelain` check after read-only members), `test_skills.py` |
| 4 | Acceptance report template, filled after the runs | new `docs/proposals/<date>-phase-5-acceptance.md` |
| 5 | Manuals (how to run the report), CHANGELOG, version 0.5.36 | |

No hook, `tools:` line, agent identity or approval path changes.

## 6. Exit

- The suite passes.
- Runs 1–3 have reports, and every criterion is pass, or fail with a reason you accept.
- You sign the acceptance report. Failures you do not accept become a fix plan (v0.5.37) before sign-off.
