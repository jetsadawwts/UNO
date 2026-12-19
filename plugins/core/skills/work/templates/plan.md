# Plan <task-id>: <task title>

- Branch: `<type>/<task-id>-<slug>` from `origin/<default>` at `<short sha>` (rollback point)
- UNO release: <version from the installed plugin's plugin.json>
- Mode: small | full · Tier: <tier> · Expected review label: quick | careful (Zeta decides at the end from its 11 conditions)
- Local AI: <member> (<Name>), … | none   <!-- members pinned to Local AI that run on it this session (see the work skill); else "none" -->

## Goal and acceptance check
<one or two lines; the exact command or observation that proves it is done>

## ผลกระทบข้ามโปรเจ็ต / Cross-project impact — only when `.uno/links.json` lists linked projects; else write "none: no linked projects"
<!-- one block per linked project, filled from Beta's impact answer (worktree files only) -->
- <other>: origin/<default> @ <sha7>   <!-- exactly the line `links.py worktree <other>` printed; offline form: `<other>: <default> @ <sha7> (not fetched: offline)` -->
  - Result: none | list | other side first
  - Affected on the other side: <file:line and why; or "nothing">
  - Needed from the other side: <what must exist first; or "nothing">
  - Follow-up task for <other>: <`<other>:T<n>` made by link_task.py, or "will be proposed at handover", or "none">
  - Merge order if this breaks existing use: <which PR first, or "no ordering needed">

## UI design (Gamma) — required when the task changes how anything looks; else write "none"
<paste Gamma's DESIGN PROPOSAL here: intent, screens/components, before → after, states,
sensitive fields and how they are shown, accessibility, new tokens/dependencies, needs human decision>
BEFORE: <Gamma's screenshot names in .uno/evidence/<task-id>/raw/, e.g. home-before-1280.png, or "none: <reason>">

## Files to change
<!-- A user document Theta writes is three rows: <doc>.md (source), <doc>.html, <User docs>/assets/<doc>/*.png -->
| File | Zone | What changes |
|---|---|---|

## Deliverables (from `route.py c1`; one ledger item each after approval)
| Member | Rule | Deliverable | Step |
|---|---|---|---|

## Dependencies (install / upgrade / remove)
<exact package names and versions, e.g. `xlsx 0.20.3 (upgrade, fixes CVE)`, or "none".
Installs are checked against this list by `guard_plan` (no separate prompt); a package not listed here is a plan change.>

## Steps (one commit each by Mu, so any step can be reverted alone; name who does each: Mu, Delta, Gamma, Iota, Kappa, Theta;
commit message `<type>(<task-id>): <step>`, e.g. `test(T1): pin --version output`)
1.
2.

## Verification
<commands Delta (verify) runs: lint, tsc, tests, build, plus the acceptance check; baseline counts on the base>
<on screen: none | smoke | smoke + steps | smoke + steps + screenshots | smoke + steps + open the file — and the steps>

## Rollback
- Before merge: delete the branch, or `git revert <step commit>`.
- After merge: `git revert -m 1 <merge commit>`.
- Anything git cannot undo (data, config on a server, a dependency in production): <none | describe>

## Decisions during the work
<added after approval only when the plan changes (then approve again): date · what changed · options considered · chosen and why.
Notes that leave the plan unchanged go to .uno/tasks/<task-id>/decisions.md, never here: any edit here voids the approval.>

## Risks and out of scope
- Risk:
- Not doing:
