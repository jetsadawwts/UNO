# Plan: fixes from the capture dry run (v0.5.34)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-29. Nothing has been implemented.
**Source:** the dry run of `/core:work T1` in the web sandbox on v0.5.33 (2026-11-29). Phase 4 passed: members captured, Uno ran no browser or write command, no hook blocked anything. These are the four small problems it showed.
**Gate:** no file changes until the owner approves this plan.

## The fixes

| # | Problem in the dry run | Fix | Files |
|---|---|---|---|
| 1 | Ledger item L4 (`lambda-adr`) stayed `open` at the end, although the approved plan said why no ADR was needed and Lambda confirmed it. C4 allows an open optional item, so nothing closed it. | **The approved plan is the approval.** Right after `approve <task-id>`, for every Deliverables row the plan marks "not needed" with a reason, Uno runs `ledger.py set --item L<n> --status dropped --reason out-of-scope --plan-change-approved`. An optional item still open at C4 goes into the PR's ledger summary as "open (optional)". No script change: `ledger.py` already allows `open → dropped` with that flag. | `work/SKILL.md`, `routing.md` (one line), `test_skills.py` |
| 2 | Screenshot names were `before-home-375`, but Gamma's instruction says `<screen>-before` (`home-before-375`). | **One pattern, named in the brief.** `/core:work` §6 gives the exact flags: Gamma `--shot <screen>-before=<path>` / `--shot <screen>-after=<path>`, Delta `--shot <screen>-verify=<path>`, Theta `--shot <doc>-<step>=<path>`. Gamma and Delta's instructions repeat them. | `work/SKILL.md`, `ui-designer.md`, `test-writer.md`, tests |
| 3 | Gamma captured BEFORE in `build` (after approval), so the owner did not see the current screens before approving. | **BEFORE belongs to `design`.** Gamma's `design` brief carries the capture command; Gamma captures BEFORE and lists the names in the DESIGN PROPOSAL; Uno copies the names into the plan's "UI design". In `build`, Gamma captures AFTER only, and BEFORE again only if `design` had no preview. Capture writes only into `.uno/evidence/`, which the plan gate allows before approval. | `work/SKILL.md`, `ui-designer.md`, `templates/plan.md`, tests |
| 4 | No report for step 1: `delta-tests.md` and `mu-step1.md` are missing, while later steps have theirs. The cause is not visible in the evidence (both members returned their report in the reply). | **Uno checks and fills the gap as record keeping.** After each member returns, Uno lists `.uno/evidence/<task-id>/`. If a member who can write did not save its report, Uno saves the returned report under that member's name, unchanged (as it already does for read-only members), and adds one line to `decisions.md`: "saved by Uno: <file>". The members' own save rule stays. | `work/SKILL.md`, `test_skills.py` |

## Not changed

- Scripts and hooks: `route.py`, `ledger.py`, `doc_capture.py`, `doc_check.py` and every hook stay as they are.
- `tools:` lines.

## Tests

| Suite | New cases |
|---|---|
| `test_skills.py` | dropping "not needed" items after approval with `--plan-change-approved`; the shot-name flags for all three members; BEFORE in `design`; the evidence check after each return and the `decisions.md` line |
| `test_agents.py` | Gamma: BEFORE in `design`, AFTER in `build`, the `<screen>-before` flag; Delta: the `<screen>-verify` flag |

## Check

Unit and instruction tests only. A third sandbox run is optional: the change is instructions and order, not code. If you want one: `make_sandbox.sh --reset --web`, then `/core:work T1`, and look for BEFORE names in the plan before approving, L4 `dropped` right after approval, and every step's report in the evidence folder.
