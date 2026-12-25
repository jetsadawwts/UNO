# Plan <task-id>: <task title>

- Branch: `<type>/<task-id>-<slug>` from `origin/<default>` at `<short sha>` (rollback point)
- UNO release: <version from the installed plugin's plugin.json>
- Mode: small | full | docs · Tier: <tier> · Expected review label: quick | careful (Zeta decides at the end from its 11 conditions)
- Local AI: <member> (<Name>), … | none   <!-- members pinned to Local AI that run on it this session (see the work skill); else "none" -->
- Critical: <yes — reason | no>   <!-- yes when the task touches which patient or person is shown, health, medicine or money data, access rights, or saving and deleting records. Unsure = yes. Only the owner may lower it to no -->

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

## Scenarios
<!-- Written before any test, by Delta (`mode: scenarios`); on a critical task Epsilon writes its own set too. 3–8 rows a side, the ones
     that happen most and hurt most first. A side that does not apply: `none: <reason>` under its heading. Nothing applies: `none: <reason>` here.
     Tested by: code | screen | code + screen | hand — <reason>. Every `screen` row needs a flow in "Screen steps".
     User side, ask: how is this used on a normal day · in a hurry, or pressed twice · after switching patient, or leaving and coming back ·
     with a slow network or another system down · on a phone or a small screen. Source: bug T<n> | owner | guide | assumed.
     System side, ask: empty, malformed or extreme values · another system slow, down or answering in the wrong shape · called twice or at
     once · old values left in cache, state or storage · data or rights crossing between people · who else uses this code. -->
### User side
| # | Who is doing what | What happens | They must see | Source | Tested by |
|---|---|---|---|---|---|

### System side
| # | Where (`file:line`) | What can go wrong | Must hold | Can cause (U…, or —) | Tested by |
|---|---|---|---|---|---|

## Invariants
<!-- Critical tasks only, else "none". What must never break, with the guard in the code that refuses when it would, and its test:
     - I1: <rule> — guard: <file:line> — test: <test file or name> -->

## Safe because
<!-- Critical tasks only, else "none". The one fact this change is safe because of (from Beta's `mode: impact`), and what to run to see it.
     The proof must come out differently if the fact were false. Delta runs it at the end; C4 blocks without it. Example:
     - Fact: the chat is cleared before the first request for the new patient — seen: src/hook/UseFetchConfig.tsx:88
     - Proof: open patient A's link, then B's; B's first request carries a new thread_id (screen flow "switch patient") -->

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

## Screen steps
<!-- Only with `- On screen: steps`. screen_steps.py runs exactly these after approval; use the real labels from the code and fake test values.
     ### <name> (U1, S2)
     1. open /path?hn=TEST001
     2. fill placeholder "…" with "…"      targets: button | link | label | placeholder | text | testid "<exact name>"
     3. click button "…"                   also: select <target> option "…" · press "Enter" · wait 3s · shot <name>
     4. expect text "…"                    also: expect no text · expect url has / without "…"
     5. expect request "<part of path>" 0 times · expect last request "<part>" with / without "<field>"   (since the last open)
     6. two with the same name: click button "…" 1 of 2   (order on the page; fails when there are not exactly 2)
     7. same chat as before? note last request "…" field "thread_id" as room … expect last request "…" field "thread_id" same as room   (or: not same as) -->

## Verification
<commands Delta (verify) runs: lint, tsc, tests, build, plus the acceptance check; baseline counts on the base>
- On screen: <none — reason | smoke | steps | by-hand — reason>   <!-- one of the four; steps includes the smoke check -->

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
