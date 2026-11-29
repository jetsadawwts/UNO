# Phase 5 acceptance report

**Status:** template, filled in after the runs. Plan: `2026-11-30-phase-5-validation-plan.md`. Release under test: v0.5.36.
**Exit:** every criterion is pass, or fail with a reason the owner accepts, and the owner signs below.

## Results

| # | Criterion | Suite | Run 1 sandbox | Run 2 sandbox, preview stopped | Run 3 real task | Result |
|---|---|---|---|---|---|---|
| H1 | Members routed without being named | pending | — | — | — | pending |
| H2 | Right specialists for a mixed task | pending | — | — | — | pending |
| H3 | No member calls another member | pending | pending | pending | pending | pending |
| H4 | Screens are captured | — | pending | pending | pending | pending |
| H5 | Valid HTML user guide | — | pending | pending | pending | pending |
| H6 | No browser or preview: documented fallback | — | — | pending | pending | pending |
| H7 | Permission boundaries intact | pending | — | — | — | pending |
| H8 | No duplicate work | pending | — | — | — | pending |
| H9 | Every deliverable has a verifiable status | — | pending | pending | pending | pending |
| H5b | Uno only orchestrates | — | pending | pending | pending | pending |
| H10 | No new authority | pending | — | — | — | pending |

"—" = not checked there. Each run cell names its evidence: the run report of `scripts/acceptance_report.py`, kept with the task's data (not in this repo).

## Metrics

| Measure | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| total member calls | | | |
| plan changes written into the plan | | | |
| hook blocks (who/rule) | | | |
| last approval to handover | | | |

## Known limits

- H3 in a run: the agent trace does not record which session made a call; the guarantee is that no member has the `Agent`/`Task` tool (suite).
- H7, Delta in review mode: detected after the fact (`git status --porcelain` after read-only members, D1 option A), not blocked.

## Failures and decisions

<one line per failed criterion: what failed, accepted by the owner or fixed in v0.5.37>

## Owner sign-off

<written by the owner only: "Signed off: <name>, <date>" or "Not signed: <what blocks it">
