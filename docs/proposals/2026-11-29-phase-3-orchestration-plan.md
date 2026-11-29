# Phase 3 plan: skills and orchestration (Uno only orchestrates)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-29. Nothing has been implemented.
**Parent:** `docs/proposals/2026-11-29-agent-operational-flow.md` revision 6, sections B.3, B.5, C, F.1–F.4 and G (phase 3). Phase 1 is v0.5.26 (`route.py`, `ledger.py`, registry). Phase 2 is v0.5.27 (Responsibility, HANDOFF, DELIVERABLES).
**Gate:** no file in `plugins/`, `scripts/` or `tests/` changes until the owner approves this plan.

This is the phase that changes how a task actually runs.

---

## 1. Goal and acceptance check

`/core:work` (and `refactor` and `new-project`) run the flow on the right of `uno-flow-old-vs-new.html`:

- **Uno** plans with the members, runs `route.py` at C1–C4, keeps the ledger, relays PLAN CHANGE and escalations, and reports.
  - Uno no longer creates branches, commits, pushes or opens PRs.
  - Uno no longer runs the checks, writes the PR text or edits task rows.
- **Hands-on work moves to:**

  | Member | Takes over |
  |---|---|
  | Mu | branch, commits, push, draft PR |
  | Delta | final verification |
  | Zeta | PR text and review label |
  | Alpha | `tasks.md` rows and the Done log |

**Done when:**

1. **Tests:**
   - `test_agents.py` is updated: Mu now owns commits, and every new mode has a return block.
   - The new `test_skills.py` passes. It checks that `work/SKILL.md` calls C1–C4 and the ledger at the right points, and that no instruction tells Uno to commit, push, open a PR, run the checks, write the PR body or edit task rows.
   - The hook tests cover the new auto-allow rule (D2).
   - Every older suite still passes.
2. **Owner dry run:** a dry run on a sandbox project (§9) shows a branch, commits and a draft PR made by Mu, a ledger with every deliverable closed, and C4 run before the PR.
3. **Docs:** the manuals describe the new flow.

## 2. Decisions for the owner

**D1. The routing scripts move into the plugin.**

- *Problem:* `route.py`, `ledger.py` and `uno_routing.py` live in the repo's `scripts/`, which is not part of the installed plugin. A project session cannot rely on that path. Only `plugins/core/` is installed, and it is the released version.
- *Change:* move them to `plugins/core/scripts/`. Skills call them through the skill's base directory (`<base>/../../scripts/route.py`). Tests follow the move.
- *Recommended.*

**D2. A narrow auto-allow for the two scripts.**

- *Problem:* every `python3 …/route.py` call would stop for a permission prompt (several per step). Paths in settings cannot name them, because the plugin path changes with every version.
- *Change:* add one rule to an existing PreToolUse hook. It allows a Bash call only when the call is exactly `python3 "<this plugin>/scripts/route.py|ledger.py" <args>` and the arguments hold no `;`, `&`, `|`, `` ` ``, `$(`, `>` or `<`. Anything else goes through the normal checks.
- This is the only hook change in phase 3. The Bash read-only rule for Uno stays in phase 4.
- *Recommended.* The alternative is to accept the prompts until phase 4.

**D3. Who looks at the running app (work §3b) until phase 4.** Members cannot drive a browser before phase 4.

- **A (recommended):** Uno keeps the browser for §3b only, as a listed, temporary exception that phase 4 removes. Uno opens the fake-data preview, takes the screenshots Delta, Gamma or Theta ask for, and passes them the file names. Delta and Gamma still judge what the screens show.
- **B:** nobody looks before phase 4. The on-screen check is `conditionally-complete — no-browser`, and every PR that touches app code gets `review: careful` (condition 10).

**D4. New member modes.** No `tools:` line changes: every one of these members already has the tools.

| Member | Mode | Does |
|---|---|---|
| Mu | `setup` | `git fetch`; branch `<type>/<task-id>-<slug>` from `origin/<default>`; worktree in full mode. Edits no file. |
| Mu | (step) | implements one step, runs the Stack checks, **commits the step** (`<type>(<task-id>): <step>`). Also the Superpowers implementer, whose template already commits. |
| Mu | `handover` | `git push`; `gh pr create --draft` with Zeta's text (or writes the compare link when `gh` is missing). Never `gh pr ready`, merge or approve: settings deny them. |
| Delta | `verify` | the acceptance check plus every touched Stack part's build, test and lint on the branch, with summarized output. Does not judge its own tests. |
| Zeta | `pr` | writes `.uno/evidence/<task-id>/pr.md`: title, body, review label with the conditions that apply. The 10 label conditions move from `work/SKILL.md` into Zeta's instructions. |
| Alpha | `backlog` | updates the task row (status, branch, PR link) and, after a merge Uno reports, the Done log entry. |

**D5. Ledger lifecycle in `/core:work`.**

| When | Uno runs | Then |
|---|---|---|
| while planning | `route.py c1 --plan` | the plan gets a new **Deliverables** section listing each member and deliverable |
| after `approve T#` | `ledger.py init` | one item per deliverable, all `open` |
| dispatching a member | `ledger.py set … in-progress` | the brief carries the ledger id (`L3`) |
| member replies | `ledger.py set` from its DELIVERABLES | `done` needs evidence; otherwise a reason code |
| after each Mu commit | `route.py c2 --since <step base>` | `dispatch` → brief the member; `skip` → nothing; `plan_change` → PLAN CHANGE to the owner |
| a reply has HANDOFF lines | `route.py c3` | same three outcomes |
| all steps done, reviews passed | `route.py c4 --base <base>` | `0`: Zeta writes the PR; `2`: Zeta writes it with the gaps listed and `review: careful`; `1`: back to the members, never a PR |

**D6. Scope across skills.**

- `refactor` and `new-project` get the same moves:
  - Mu commits and opens the PRs.
  - Zeta writes the PR text.
  - `route.py` and the ledger are used per PR.
- `release` and `incident` already delegate (to Zeta and Eta) and stay as they are.

## 3. Files

| # | File | Change |
|---|---|---|
| 1 | `scripts/{route,ledger,uno_routing}.py` → `plugins/core/scripts/` | move (D1); `uno_routing.REGISTRY` path follows |
| 2 | one PreToolUse hook (guard_danger or a small new `allow_uno_scripts.py`) + `hooks.json` | D2 auto-allow + tests in `test_hooks.py` |
| 3 | `agents/developer.md` | `setup` / `handover` modes, commits each step; Responsibility moves to the target ownership |
| 4 | `agents/test-writer.md` | `verify` mode; Responsibility adds final verification |
| 5 | `agents/release-manager.md` | `pr` mode, label rules; may write `.uno/evidence/<task-id>/pr.md` |
| 6 | `agents/intake-triager.md` | `backlog` mode |
| 7 | `skills/work/SKILL.md` | rewritten around D5. Kept as is: stop rules, PLAN CHANGE format, preconditions, mode table, plan gate, UNO rules. §3b per D3. |
| 8 | `skills/work/templates/plan.md` | new `## Deliverables` section (from C1); Verification names who checks |
| 9 | `skills/work/references/team.md`, `subagent-brief.md` | Uno row: orchestration only; the brief carries the ledger id |
| 10 | `skills/refactor/SKILL.md`, `skills/new-project/SKILL.md` | the D6 moves |
| 11 | `tests/test_agents.py`, new `tests/test_skills.py`, `tests/test_route.py` (paths) | §6 |
| 12 | CHANGELOG, README, `~/UNO/data/manual.md` + `manual.th.md`, version **0.5.28** | |

**Not in phase 3:** Bash read-only enforcement for Uno, browser access for members, Playwright, `doc_capture.py`, `doc_check.py`, per-member write scopes in `guard_zones`. These are all phase 4.

## 4. `work/SKILL.md` after the change (outline)

0. **Preconditions:** unchanged. Alpha (`backlog`) settles merged PRs. Uno runs `gh pr view` (read-only) and gives Alpha the facts.
1. **Mode:** unchanged.
2. **Branch:** Mu (`setup`).
3. **Plan:**
   - Beta, Gamma (`design`) and Lambda (ADR if needed) draft.
   - `route.py c1`, then Uno assembles the plan with its Deliverables.
   - **Stop for `approve T#`**, then `ledger.py init`.
4. **Steps:**
   - Delta writes the tests first when needed. Mu implements and commits.
   - Run `route.py c2` and C3 on the HANDOFF lines, then Delta (`review`).
   - The Superpowers mapping stays. "Commit its step yourself" goes, because Mu commits.
5. **Branch review:** Lambda (`review`, including test quality), then Epsilon.
6. **Verify:**
   - Delta (`verify`).
   - On-screen check per D3.
   - Theta's docs; Gamma's BEFORE/AFTER.
7. **Close:** `route.py c4`. Exit 1 → back to step 4/6.
8. **Hand over:**
   - Zeta (`pr`), then Mu (`handover`), then Alpha (`backlog`).
   - Uno's final report: PR link, label, what to read, the ledger summary.

## 5. Agents after the change (Responsibility lines that change)

| Member | Line | v0.5.27 | Phase 3 |
|---|---|---|---|
| Mu | Does without asking | implement, run checks; no commit | + create the task branch (setup), commit each step, push and open the draft PR (handover) |
| Mu | Stops and asks | outside the step; default branch; merge | same; plus `gh pr ready`, merge and force push are never done |
| Delta | Owns / Must deliver | tests; per-step review | + final verification report (`verify`) |
| Zeta | Owns / Must deliver | release package | + PR text and review label (`pr`) |
| Alpha | Owns / Does without asking | spec, proposed rows | + task row status, branch, PR link, Done log (`backlog`) |

`test_agents.py`: the case `no_ownership_moves_yet` is replaced by `ownership_moved`. It checks that Mu's Responsibility says it commits and opens the draft PR, and that Delta, Zeta and Alpha name their new modes.

## 6. Tests

| Test | New cases |
|---|---|
| `test_skills.py` (new) | `work/SKILL.md` names `route.py c1`, `c2`, `c3`, `c4` and `ledger.py init`/`set`; C4 comes before Zeta and Mu `handover`. No instruction in Uno's voice to `git commit`, `git push`, `gh pr create`, create a branch, run the Stack checks or edit `tasks.md` rows (a small phrase list checked per section). D3's exception is named as temporary. `refactor` and `new-project` give commits and PRs to Mu. |
| `test_hooks.py` | D2 rule: allowed for the exact plugin script with plain args; refused for a metacharacter, another path, another script, `python3 -c`, or a copy of the script elsewhere |
| `test_agents.py` | new modes have return blocks with HANDOFF/DELIVERABLES; `ownership_moved`; `tools:` still frozen |
| `test_route.py` | paths after the move; the 33 cases unchanged |

## 7. Steps

Changes stay uncommitted until you commit them.

1. Move the scripts (D1) and fix the test paths. No behaviour change. Every suite stays green.
2. The D2 hook rule and its tests.
3. Agents: Mu, Delta, Zeta, Alpha (D4), and the `test_agents.py` update. **I show you the agent diffs.**
4. `work/SKILL.md`, the plan template, `team.md`, `subagent-brief.md`, and `test_skills.py`. **I show you the new `work/SKILL.md` before step 5.**
5. `refactor` and `new-project` (D6).
6. CHANGELOG, README, manuals, version 0.5.28, and a full run of every suite and the data check.
7. **Owner dry run** (§9). I prepare the sandbox and the checklist, and you run `/core:work` there on your Mac.

## 8. Verification

- All suites pass, including the new ones. The data check finds nothing in the changed files.
- `git diff`:
  - The only hook change is the D2 rule.
  - No `tools:` line changes.
  - `release` and `incident` are untouched.

## 9. Owner dry run (sandbox)

1. **I prepare** `~/UNO/sandbox/uno-phase3`. It is a tiny repo with a local bare `origin`, so nothing leaves the Mac. It has:
   - two Python files and a test
   - a `README.md`
   - a fake-data `## Preview`
   - an onboarded `.uno/`
   - task T1: "add a `--version` flag", which touches code, a test and the README, so the routing should name Mu, Delta, Theta, Epsilon and Lambda.
2. **You run** `/core:work T1` in Claude Code with `core@uno` 0.5.28 and approve the plan.
3. **Checklist:**
   - The branch was created by Mu.
   - Every step commit was made by Mu (the audit log names the agent).
   - `.uno/tasks/T1/ledger.json` has every item `done` or with a reason.
   - C4 ran before the PR.
   - The draft PR body came from Zeta and the label is right.
   - The T1 row was updated by Alpha.
   - The audit log shows no commit, push or PR by Uno.
4. **If `gh` has no remote:** Mu writes the compare text instead of a PR. That still counts as passing.

## 10. Rollback

- Before merge: revert the phase 3 commit.
- Plugin users: install `core@uno` v0.5.27 again (`git checkout v0.5.27` in the marketplace clone, then update).
- Ledgers already written stay in `.uno/tasks/`. Nothing else reads them.

## 11. Risks

| Risk | Handling |
|---|---|
| More subagent calls per task (setup, verify, pr, handover, backlog) cost tokens and time | The small ones (`setup`, `handover`, `backlog`) get short briefs. Measure in the dry run; merge `pr` and `handover` into one Mu call if it is too slow. |
| Mu with commit and push rights | `guard_git` already blocks the default branch and force push, settings deny merge and `gh pr ready`, and `guard_plan` still gates edits. Mu only pushes its task branch. |
| The D2 auto-allow lets a crafted command run | Exact interpreter, exact resolved script path inside this plugin, no shell metacharacters. Tested both ways. |
| D3-A keeps one hands-on job with Uno | Listed as temporary, named in `work/SKILL.md` and `test_skills.py`, removed in phase 4. |
| Superpowers' own flow expects the main session to commit and finish the branch | The UNO roles table already overrides its dispatches; `finishing-a-development-branch` becomes Zeta `pr`, then Mu `handover`. Tested in the dry run with Superpowers installed, if you have it. |

## 12. What the owner approves

1. D1: move the scripts into the plugin.
2. D2: narrow auto-allow for `route.py`/`ledger.py`.
3. D3: A (Uno keeps the browser temporarily) or B (skip until phase 4).
4. D4: the new modes; D5: the ledger lifecycle; D6: scope.
5. This plan as a whole (steps, tests, dry run, version 0.5.28).
