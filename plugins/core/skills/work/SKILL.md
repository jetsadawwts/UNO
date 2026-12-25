---
name: work
description: Run one task from an onboarded project's `.uno/tasks.md` under UNO rules — pick the small or full mode, have Mu branch from the default branch, delegate to Superpowers skills when installed, route every deliverable to its owner with route.py and the ledger, verify, and hand over a PR. Use when the user says "do task T3", "next UNO task", "work on the backlog", or asks UNO to make a change in an onboarded project.
---

# Work one task

UNO decides **what** may be done and **how safe** it must be. The Superpowers skills (if installed) decide **how** the code gets written. This skill joins the two.

**You (Uno) only orchestrate.** You talk to the owner, run `route.py` at checkpoints C1–C4, keep the ledger, brief members, assemble the plan from their drafts, relay PLAN CHANGE and escalations, and report at the end. You never write code, create branches, commit, push, open PRs, run the build/test/lint checks, write the PR text (except in the docs way, section 4b) or edit task rows:

| Hands-on job | Member |
|---|---|
| branch, each step's code and commit, push, draft PR | Mu (`developer`): `setup`, step, `handover` |
| scenarios; tests; per-step review; proof that critical tests catch; final verification | Delta (`test-writer`): default, `review`, `verify`, `scenarios`, `mutation` |
| UI design and build | Gamma (`ui-designer`): `design`, `build` |
| user and developer docs | Theta (`doc-writer`) |
| infrastructure / database | Iota (`devops-engineer`) / Kappa (`data-engineer`) |
| ADR; final branch review | Lambda (`architect`): default, `review` |
| security verdict; its own scenarios on a critical task | Epsilon (`security-reviewer`): default, `scenarios` |
| PR text and review label | Zeta (`release-manager`): `pr` |
| task rows and Done log | Alpha (`intake-triager`): `backlog` |

In an onboarded project `guard_zones` blocks your edits outside `.uno/`, `CLAUDE.md`, `.claude/settings.local.json`, `docs/intent.md`, `docs/spec.md` and `docs/refactor/`.

**Screens are the members' job.** Delta (`verify`), Gamma (BEFORE/AFTER) and Theta (user-doc images) capture them with `doc_capture.py`, and Theta checks HTML with `doc_check.py`. You never open a browser (`guard_browser`) and never run these scripts (`guard_lead_bash`); you route and hand over names.

## Started without a task id

When the owner runs `/core:work` without a task id, do not guess. Run `python3 "<plugin>/scripts/task_queue.py"` (one plain command, read-only) and propose the first task under "Ready to start", with its priority and, if it was raised, which task waits on it. Start only after the owner confirms the task id. No ready task: say so, and name the first task waiting for approval or the first blocked one and what it waits for. The queue ranks by priority (`P1` first) and `depends_on`; the rules are in the script's header.

## Run the whole flow — stop only at these points

Once started with a task id, carry the task through every step below in one go. Do not ask "shall I continue?", do not wait between steps, and do not hand the user commands to type that a member can run. The approved plan is the owner's go-ahead for everything in it. After approval, ask nothing about work the plan covers. Stop **only** for a decision the plan did not make:

1. **Plan approval** — the plan is written; ask the owner to run `approve <task-id>` as a chat message (e.g. `approve T7`), then continue on your own once they say it is done. Every package to install, upgrade or remove is listed under "Dependencies".
2. **Anything that affects the plan** — a file, step, package, design, approach, acceptance check, risk or rollback different from what was approved, even if small or clearly better, and every `plan_change` that `route.py` reports. Do not decide alone: bring it to the owner as a joint decision (format below), update the plan with the agreed option, and go back to 1.
3. **Escalation** — 3 failed attempts at the same check or review, Epsilon BLOCK, a NEEDS HUMAN DECISION item, or a login screen.
4. **Package installs** — not asked separately: `guard_plan` lets an install through only if every package is listed under the approved plan's "Dependencies"; anything else is a plan change (point 2).

**Decide yourself, without asking**, only details that leave the plan exactly as approved: names in briefs, the order of independent briefs, re-running a flaky check through Delta. Write the notable ones as one dated line each in `.uno/tasks/<task-id>/decisions.md`, **never in the plan**: any edit to the plan changes its hash and voids the approval. If you are unsure whether something affects the plan, treat it as if it does.

**How to ask for a joint decision** (keep it short):
```
PLAN CHANGE — <task-id>
What I found: <one or two lines, with file:line, or the route.py rule>
Why it matters for the plan: <scope / steps / risk / rollback>
Options:
  A) <option> — effect on plan, effort, risk, rollback
  B) <option> — ...
  C) stop the task here (only if sensible)
My recommendation: <A/B> because <one line>
```
Wait for the owner's choice. A choice that changes the plan: write it into the plan's "Decisions during the work" (what was chosen and why), then ask for re-approval. A choice that leaves the plan as it is (for example "no change" on a `plan_change` the owner already decided, or an optional review comment not applied): write it to `.uno/tasks/<task-id>/decisions.md` and carry on; no new approval. An approved plan change that adds work: `ledger.py add --plan-change-approved`; one that removes work: `ledger.py set … --status dropped --reason out-of-scope --plan-change-approved`.

**Always ask** (even if it looks small) when the choice changes what users see or what data leaves the system, touches a `review` or `forbidden` zone beyond the plan, changes how a sensitive field is shown, or cannot be undone with git.

When the PR is open, finish with a short report (PR link, review label, what the owner should read, the ledger summary) — that is the end of the task, not a question. At each stop say in one line why you stopped and what the owner must decide.

## Routing and the ledger

`route.py` and `ledger.py` are in this plugin's `scripts/` folder, two levels up from this skill's base directory: `<plugin>` = the base directory without `/skills/work`. Run them exactly as `python3 "<plugin>/scripts/route.py" …` and `python3 "<plugin>/scripts/ledger.py" …`, one plain command per Bash call (no pipes, redirects or `;`): UNO's hook then runs them without a prompt. Read their JSON output directly. The rules are in `references/routing.md`.

**Your Bash is read-only** (the `guard_lead_bash` hook enforces it in onboarded projects): read-only git (`status`, `log`, `diff`, `show`, `rev-parse`, `ls-files`, `ls-tree`, `branch --list`, `remote get-url`, `symbolic-ref`, `merge-base`), `gh pr view/list/checks/diff`, `ls`, `cat`, `head`, `tail`, `wc`, `grep`, `find` without actions, `pwd`, `date`, and `route.py`/`ledger.py`/`task_queue.py`. One plain command per call, run in the project folder: never `git -C`. Anything that changes or runs something goes to its member. Members write only inside their scope (`guard_zones`, `hooks/member_scopes.json`); a project adds globs in `.uno/member-scopes.json` (`{"add": {"ui-designer": ["web/views/**"]}}`).

| When | Run | Then |
|---|---|---|
| C1, while writing the plan | `route.py c1 --plan .uno/plans/<task-id>.md --task <task-id>` | list each `dispatch` item in the plan's "Deliverables" section; save the output with Write to `.uno/tasks/<task-id>/c1.json` |
| after `approve <task-id>` | `ledger.py init --task <task-id> --from-route .uno/tasks/<task-id>/c1.json` | one item per deliverable, all `open` |
| briefing a member | `ledger.py set --task <task-id> --item L<n> --status in-progress` | put `Ledger item: L<n>` in the brief's OBJECTIVE |
| a member replies | `ledger.py set …` from its DELIVERABLES | `done` with its evidence, or the status and reason code it gave; a reply without DELIVERABLES goes back to the member once |
| C2, after each step Mu commits | `route.py c2 --since <sha before the step> --task <task-id>` | `dispatch` → brief that member; `skip` → nothing; `plan_change` → stop (point 2) |
| C3, a reply has HANDOFF lines | write just those lines (with the `HANDOFF` heading) with Write to `.uno/tasks/<task-id>/handoff.txt`, overwriting it; `route.py c3 --handoff .uno/tasks/<task-id>/handoff.txt --task <task-id>` | same three outcomes as C2 |
| C4, before the PR | `route.py c4 --base <base sha> --task <task-id>` | exit `0` → section 8; exit `2` → section 8, the gaps go in the PR and the label is `review: careful`; exit `1` → back to the members its `blocked` list names, never a PR |

Never edit `ledger.json` by hand and never mark an item `done` that the member did not report done.

**Delta's item** (`delta-tests`) covers its tests, every step review and the final verify: keep it `in-progress` until Delta's `verify` report; `ledger.py` refuses `done` without an evidence name containing `verify`.

**Evidence and record keeping.** Every evidence name must exist (`ledger.py` checks): a file in `.uno/evidence/<task-id>/`, a file in the repo, or `reply`. Members that can write save their own report as `.uno/evidence/<task-id>/<member>-<mode>.md` (for example `mu-step2.md`, `theta-docs.md`). Read-only members (Beta, Epsilon, Delta in `review` and `verify`, Lambda in `review`) cannot: save their report yourself with Write under that name, exactly as they sent it (`epsilon-security.md`, `delta-verify.md`). That is record keeping for the ledger, not hands-on work; you never change what they wrote.

**A refusal is final.** When the owner answers No to a command, or a hook blocks it, neither you nor any member reaches the same result another way. A member reports it with a `REFUSED:` line and the reason `owner-skipped` or `blocked-by-zone`; you put it in the ledger and the PR as it is, and never re-brief anyone to retry it. Only the owner can change it, with a new message.

**Check after every return.** Run `ls .uno/evidence/<task-id>/`. If a member who can write did not save its report, save the report it returned under its name, unchanged, and add one line to `.uno/tasks/<task-id>/decisions.md`: `saved by Uno: <file>`. After a read-only member returns (Beta, Epsilon, Lambda `review`, Delta `review` and `verify`, Gamma `design`), also run `git status --porcelain`: any change means a read-only member wrote to the repo. Stop with a PLAN CHANGE that names the member and the files; change nothing yourself.

## 0. Preconditions — stop if any fail

- `.uno/zones` and `.uno/tasks.md` exist. Missing → the project is not onboarded; tell the user to run `/core:onboard`.
- Read `version` in `<plugin>/.claude-plugin/plugin.json` and write it into the plan as `UNO release:`. Run UNO's scripts only from the installed plugin, never from another folder (such as the UNO source tree). If a script, mode or rule the task needs is missing from the installed plugin, stop and ask the owner to update `core@uno` and restart.
- Read the project's registry entry (`tier`, `autonomy`), `CLAUDE.md`, the header of `.uno/project-profile.md` (`Tier`, `Review`) and the **last 5 entries** of the Done log in `.uno/tasks.md` plus any task in `depends_on` (closed ones are in the archive). Do not read `.uno/audit.log` or the whole history; it is for retro and benchmarks.
- **Screens ready?** When the profile's `## Preview` has a URL other than `none`, run `python3 "<plugin>/scripts/doc_capture.py" --check` (one plain command; it opens nothing). `READY: no` ⇒ stop now with a joint decision that quotes its lines: the owner fixes them first (recommended), or the plan says `- On screen: by-hand — <reason>` and the owner tests the screens. Never plan smoke or steps on a machine that is not ready.
- Tasks in `in-review`: check each with `gh pr view <n> --json state,mergeCommit` (read-only; skip if `gh` does not work). Merged → Alpha (`backlog`) with the PR number, the merge commit and the plan's `Approved-by:` line, so it sets the row to `done` and writes the Done log entry in its own format (Alpha's backlog mode; do not restate the format in the brief).
- **Keep `tasks.md` short (v0.5.64):** run `python3 "<plugin>/scripts/archive_tasks.py"` (one plain command) before you or a member reads `tasks.md`. It moves closed tasks to `.uno/tasks-archive.md` and says how many. Read the one row you need with `grep "^| T7 "` on both files; never read the archive whole, and never put either file in a brief.
- The task is in `.uno/tasks.md` with status `ready` or `in-progress`. A request that is not in the backlog: Alpha (`intake-triager`) adds it as a `proposed` row; stop until a human marks it `ready`.
- The task's level is allowed: L1 → only a plan and a PR the human reviews; never merge. `sensitive` tier caps at L2 and never auto-merges; `internal` and `open` may reach L3.

## 1. Pick the mode

| Mode | Use when **all** are true | Steps |
|---|---|---|
| **small** | touches ≤ 3 files · no `review` zone · no behaviour change, or behaviour is pinned by existing tests · no new dependency | Mu setup → short plan → **owner approves** → Mu changes and commits → Delta reviews → Lambda reviews → Delta verifies → C4 → PR |
| **docs** | every changed file is documentation (`*.md`, or text and images under `docs/`), none in a `review` or `forbidden` zone · not Critical · no new screenshots · not `CLAUDE.md`, `AGENTS.md`, a `SKILL.md` or anything in a dot folder | Mu setup → short plan → **owner approves** → Theta writes → Mu commits → Epsilon → C4 → PR (section 4b) |
| **full** | anything else, and every UI task | Mu setup (branch) → brainstorm → written plan → **owner approves** → Mu step by step, Delta reviews each step → Lambda reviews the branch → Delta verifies → C4 → PR |

Alpha (`backlog`) writes the chosen mode, the reason and status `in-progress` into the task row. When unsure, use **full**. `route.py` refuses a `docs` plan, and C4 blocks its PR, when a file outside those rules is in it.

## 2. Branch — Mu (`setup`)

Brief Mu with `mode: setup`, the task id, the type (`feat`, `fix`, `test`, `chore`, `docs`, `refactor`), a slug, the mode, and the base branch only if the task truly depends on unmerged work (then `depends_on` is set and the PR says so). Mu fetches, creates `<type>/<task-id>-<slug>` from `origin/<default>` in the project folder, in both modes, and returns the branch and its base sha. **No worktrees:** every hook, `.uno` and the preview apply only in the project folder (`guard_git` blocks creating one), except the read-only linked worktree that `links.py worktree` makes in `.uno/linked-worktrees/` for the impact check below (nobody works in it). If the folder has uncommitted changes, Mu stops and returns the list; ask the owner, and never let a member stash or discard them. Never build a task branch on top of another task branch otherwise; never work on the default branch (`guard_git` blocks it).

## 3. Plan — every task, every mode

No code edit before the owner approves a plan. The `guard_plan` hook enforces it: edits outside `.uno/` are blocked unless the branch carries the task id and `.uno/plans/<task-id>.md` is approved and unchanged since.

0. **Impact check (linked projects)** — only when `.uno/links.json` exists and lists links; with no links skip this whole item, no prompt, nothing changes. For each linked project `<other>`:
   - Run `python3 "<plugin>/scripts/links.py" worktree <other>` (one plain command; it is the only thing that runs git against the other repo, and it never touches that repo's branch or working files). Keep its output line `<other>: origin/<default> @ <sha7>` (or `<other>: <default> @ <sha7> (not fetched: offline)`) for the plan; say "offline" to the owner when you see it. The worktree is `worktree` in `.uno/links.json`.
   - Send Beta (`codebase-explorer`) one impact question per link, all in parallel, worded as in `references/subagent-brief.md` ("Impact question"): both directions, answered with file:line from the worktree only.
   - **Reading the other side.** The `guard_links` hook is strict. Beta (and you) read the worktree with `Read` for single files and with `Grep`/`Glob` on NARROW subfolders (for example `<worktree>/src`), never on the worktree root, and never through Bash: no `cd`, `rg`, `ls` or `git -C` into it. A refusal ("narrow the path or Read specific files") means pick a narrower folder or name the files; it never means "find another way". Nobody writes there: any Bash command that names a linked path may only be a read-only command (cat, head, tail, grep, rg, ls, wc, file, stat, diff, cmp, find and pipe consumers), and the hook also refuses `cp` out of it, `timeout`/`env` wrappers and `git diff --no-index` on it; use `Read` instead.
   - Put the answers in the plan under **ผลกระทบข้ามโปรเจ็ต / Cross-project impact**, one block per link, with the pinned line first, then one of:
     - **none** — nothing on the other side is affected and nothing is needed from it;
     - **list** — what is affected, with `file:line` on the other side; it becomes follow-up work for the other project (Alpha adds it at handover, section 8);
     - **other side first** — this task cannot work or would break the other side until it changes first.
   - **Other side first** ⇒ stop before any code. Run `python3 "<plugin>/scripts/link_task.py" add --to <other> --from <own project>:T<n> --title "<what the other side must do>" [--breaking] --change "<change>" --hit <file:line>` (one plain command, run from this project's folder; add `--breaking` when the other side breaks without it). `<own project>` is this project's registry name: the basename of the folder `.uno` points to (`~/UNO/data/<name>`); the script refuses any other name. `--hit` values are relative to the worktree (= the other repo's root), e.g. `src/billing/client.ts:42`, never a path through `.uno/linked-worktrees/`. It prints the id (new or existing; for an existing one it adds the new --change/--hit texts to that row's Notes). Have Alpha (`backlog`) set this task's `depends_on` to `<other>:T<id>`. Then ask the owner as a joint decision: wait for the other side, or do the independent part now (state which part, and which steps would stay blocked). Nothing is coded until the owner chooses.

1. Collect drafts: Beta (`codebase-explorer`) answers concrete questions with file:line (do not read whole folders yourself); Gamma (`design`) for anything that changes how screens look, with the capture command so Gamma captures BEFORE now and the owner sees it before approving (copy the BEFORE names into the plan's "UI design"); Lambda (`architect`) first, for an ADR, when the task is bigger than one task (new service, cross-part change, new language or framework, major dependency) — the owner approves the ADR, then each of its tasks gets its own plan.
   **What could this break (v0.5.65):** on a critical task, and on any task that touches a `review` zone, ask Beta with `mode: impact`: one call that also answers your other questions about the code. Its SAFE BECAUSE and PROVE BY lines become the plan's `## Safe because` (critical tasks); its COULD BREAK lines go to Delta for the system side of the Scenarios. `nothing found` is a joint decision with the owner before the plan goes on.
   **Scenarios, before any test:** decide `- Critical:` (rules in the template; unsure = yes. Only the owner may set `no` on a task that touches which person is shown, health, medicine or money data, access, or saved records). Then Delta (`mode: scenarios`) fills the plan's Scenarios from both sides and drafts the Screen steps, with Beta's answer in the brief. Critical ⇒ Epsilon (`mode: scenarios`) writes its own set in parallel, without seeing Delta's; you merge them, renumber, and end the `What happens` cell of each row that only one of them found with `(one source)`. Critical plans also have `## Invariants`: the rule, the guard in the code and its test.
2. Write `.uno/plans/<task-id>.md` from `templates/plan.md` in this skill's base directory (if it is missing, use these sections: Critical line, Goal and acceptance check, Scenarios, Invariants, Safe because, Screen steps, Cross-project impact (only when the project has links), UI design, Files to change, Deliverables, Dependencies, Steps, Verification, Rollback, Decisions during the work, Risks and out of scope). Facts from the repo now: base = Mu's base sha; tier and review from `.uno/project-profile.md`; baseline test and lint counts from Delta (`verify` on the base, read-only) when the plan needs them. Steps: one commit each, with who does each (Mu, Delta, Gamma, Iota, Kappa, Theta) and the commit message as `<type>(<task-id>): <step>`. In full mode this is the output of `superpowers:writing-plans`, saved there. Small mode may keep each section to one line, but no section is skipped. **A user document Theta writes is three rows in "Files to change":** `<doc>.md` (the source), `<doc>.html`, and `<User docs>/assets/<doc>/*.png` (in the repo: the HTML links to them).
3. **C1**: run `route.py c1` and fill "Deliverables" from its `dispatch` list. A member it names that the steps do not use: add the step, or say in the plan why not (the owner sees it).
   C1 refuses (exit `3`) a plan whose Scenarios, Screen steps, Invariants, Safe because or `- On screen:` line cannot be used, and lists every problem.
4. Show the plan in chat and **stop**. Put the Scenarios first and in full, and on a critical task the `Safe because` fact and proof before them. Name the rows marked `assumed` or `(one source)`, and ask in one message which ones really happen and what is missing from real use. What the owner adds is a row with Source `owner`; only the owner removes one. Changes go into the plan (and through C1) before approval. Ask the owner to approve with `approve <task-id>` as a chat message. Never write the `Approved-by:` line and never run `approve_plan.py` yourself; hooks block both. Only the owner's own chat message approves.
5. After approval: `ledger.py init`. Then, for every Deliverables row the approved plan marks as not needed (with its reason), run `ledger.py set --task <task-id> --item L<n> --status dropped --reason out-of-scope --plan-change-approved`: the owner approved that in the plan. An optional item still open at C4 goes into the PR's ledger summary as `open (optional)`.
6. Never edit files under `~/UNO/uno` from a project session; UNO changes are made in the UNO repo and released as a version.

## 4. Steps

**If Superpowers is installed**, use its skills instead of improvising:

| Step | Skill |
|---|---|
| clarify the change (full mode only) | `superpowers:brainstorming` — skip when the task row already has clear acceptance criteria |
| plan | `superpowers:writing-plans` |
| implement | `superpowers:subagent-driven-development` (or `superpowers:executing-plans` for human checkpoints), with the UNO roles below; skip any worktree step these skills suggest: Mu's branch in the project folder is the workspace |
| tests | `superpowers:test-driven-development` (named in Mu's and Delta's briefs) |
| debugging | `superpowers:systematic-debugging` (named in Mu's brief) |
| before saying "done" | `superpowers:verification-before-completion` → Delta (`verify`), section 6 |
| finish | `superpowers:finishing-a-development-branch` → always "open a PR": Zeta (`pr`) then Mu (`handover`), section 8; never merge locally |

**UNO roles inside Superpowers** (these override the skill's `Subagent (general-purpose)` lines; keep its prompts, model choice, ledger and review package):

| Superpowers dispatch | UNO member (`subagent_type`) |
|---|---|
| implementer (`implementer-prompt.md`) | Mu (`core:developer`) — commits its own step, as the template says |
| task reviewer, spec + quality (`task-reviewer-prompt.md`, `re-review-prompt.md`) | Delta (`core:test-writer`), with `mode: review` |
| final whole-branch review | Lambda (`core:architect`), with `mode: review` |

Never dispatch a `general-purpose` agent for code, review or tests.

**Pinned models (v0.5.53):** the owner may pin a model per member in Settings. **Leave `model` out of a member call (v0.5.61):** the `uno` start already loaded the owner's setting, and the hook lets it pass. Only when the hook denies a call (a plain `claude` or Code tab session, or a setting changed since the start), call again exactly as its message says; do not ask the owner. Read the pin yourself only when Superpowers' template names a model for a member: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/team_models.py" <id>` (`<id>` is the part after `core:`, e.g. `developer`). A value `opus`, `sonnet` or `haiku` ⇒ ignore the template's model; `inherit` ⇒ leave `model` out of the call (the Agent tool takes only an alias, never pass `model: inherit`; an omitted model runs on Uno's own model); `auto` ⇒ today's rule (keep Superpowers' model choice); `local` (v0.5.55, a Local AI member) ⇒ first run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/team_models.py" --session` once per session. It prints `local-ai` when this session runs through Local AI (started with `uno` while Local AI was up): then leave `model` out of the call, always — no alias, no `inherit`, not the Local AI name: the `uno` launcher already wrote the member's model into its agent file (the Local AI model, or the owner's fallback when the model is down, missing or cannot use tools), and any `model` would override it. It prints `claude` in any other session (the Claude app's Code tab, a plain `claude`, `uno` with Local AI off): the shared agent file may still name a Local AI model that Anthropic would refuse, so pass `model: <fallback>` with the alias from `team_models.py --fallback`; when that prints `inherit`, pass the alias of your own model (`opus`, `sonnet` or `haiku`). A hook denies a call that does not match the pin, and its message says how to call again.

**Local AI line in the plan (v0.5.55):** when you write the plan, run `team_models.py <id>` for each member the plan uses. In a session where `team_models.py --session` prints `claude`, no member runs on Local AI: write `- Local AI: none`. Otherwise, for each one that prints `local`, read the `model:` line in the frontmatter of `${CLAUDE_PLUGIN_ROOT}/agents/<id>.md`: a name other than `opus`, `sonnet` or `haiku` is the Local AI model this session runs the member on; an alias or no `model:` line means Local AI is down and the member runs on the fallback (Claude), so it is not listed. Put the result in the plan's header as `- Local AI: <member> (<Name>), …` (for example `- Local AI: Mu (Elysium), Theta (Genesis)`), or `- Local AI: none`. Zeta reads this line (its condition 11).

**If Superpowers is not installed**, use the built-in loop, one plan step at a time:
1. **Plan** the step's brief (4-part, `references/subagent-brief.md`, with the ledger id); Delta's tests first when the step needs them (characterization tests first, committed by Mu as their own step).
2. **Act**: the step's owner changes the files and Mu commits the step (Mu's own code step: Mu does both). Note the sha before the step.
3. **Route**: C2 on the step, C3 on any HANDOFF lines.
4. **Verify**: Delta (`mode: review`) reviews the step's diff — spec and quality. FAIL → back to Mu with the findings.
5. **Reflect**: next step, or after the last one section 5.

**Two failed rounds on the same step or branch:** the third brief to Mu says `two tries failed: test what they took for granted first`, with both findings. Mu's TAKEN FOR GRANTED line comes back before you accept the third fix.

Review limit in both flows: 3 failed rounds on the same step or branch → `escalated` (Alpha sets the row), stop and tell the owner.

**Members inside the steps:**
- Code: Mu, with a 4-part brief, the step, the Stack row and Delta's tests.
- UI: Gamma (`build`) after approval, exactly the plan's "UI design".
- Infrastructure and delivery (Dockerfile, compose, Kubernetes, Helm, Terraform, CI/CD): Iota; anything for shared systems goes into the PR as commands for the owner.
- Database schema, migrations, SQL, ORM models, backfills: Kappa, tested up/down/up on the local or test database; the PR is `review: careful`.
- Documentation: Theta, inside the plan. A code task that changes what users or operators do has a Theta step; C2 adds it if the plan missed it.
- Files Gamma, Iota, Kappa, Theta or Delta change are committed by Mu as that step's commit (brief Mu with `commit only: <the step>`).

**UNO rules that override any skill:**
- Legacy code without tests: characterization tests that pin current behaviour **before** changing it, committed separately.
- No feature work and bug fixes in the same branch. No refactor mixed with behaviour change.
- Any subagent gets a brief in the format of `references/subagent-brief.md`. Team names and codes are in `references/team.md`; refer to members as `Name (code)`.
- UI tasks (the main change is how screens or components look): always **full** mode, Gamma twice (`design` into the plan, `build` after approval). In `sensitive` projects a UI task counts as touching a `review` zone. Logic and UI may change in the same task.
- Split a task only when it is too big to review in one sitting: more than ~300 changed lines, or more than one screen or user flow. Each part becomes its own task with `depends_on` (Alpha adds the rows). Logic changes in a split still come first, with tests.
- Anything in `forbidden`: no workarounds through the shell. Describe the change and hand it to a human.
- Before a member calls a dependency unused, it searches `src` **and** build config files (vite, tailwind, postcss, webpack, babel, tsconfig, package scripts).

## 4b. The docs way (v0.5.64)

For `- Mode: docs` only. It leaves out Delta, Lambda and Zeta: there is no code to test. The owner's approval, Epsilon, C4 and the draft PR stay.
1. Plan: header `- Mode: docs …` and `- Critical: no`, `none: docs only` under Scenarios, Invariants, Screen steps and UI design, `- On screen: none — docs only`. C1 returns Theta and Epsilon.
2. Theta writes all the files in one call. Every command, path and screen name is checked against the code (its own rules); anything under UNCONFIRMED goes into the PR.
3. Mu (`commit only: <step>`), then section 5 without Lambda: `branch.diff`, then Epsilon.
4. C4, then write `.uno/evidence/<task-id>/pr-title.txt` and `pr.md` yourself (the one PR text you write): `Review label: review: quick`, what changed, Theta's CONFIRMED AGAINST and UNCONFIRMED lines, Epsilon's verdict. C4 not a plain `pass`, or Epsilon not a plain PASS → Zeta writes it as usual.
5. Section 8 from Mu's `handover` on.

If the work turns out to need another kind of file, stop: it is a plan change, to **small** or **full**.

## 5. Branch review

1. Save the branch diff for the reviewers: `git diff --output=.uno/tasks/<task-id>/branch.diff <base sha>..HEAD` (one plain command; Lambda and Epsilon have no shell to make it). Then Lambda (`architect`, `mode: review`) on that file, including the quality of the tests (Delta does not judge its own). FAIL → proofs first (v0.5.65): the `must` findings with a `prove:` command go to Delta in one call (`mode: prove`; save it as `delta-prove.md`).
   - SHOWN, or `by reading` → Mu fixes, Delta reviews the fix, Lambda again.
   - NOT SHOWN → not sent to Mu. Tell the owner in one line, with Lambda's words and what the run showed; it goes into the PR as a finding nobody could show.
   - NOT RUN, or `must — unproven` → a joint decision with the owner. A risk to personal data, security or saved records is never dropped because it was not shown.
   Nothing left for Mu → the review counts as passed, with those lines in the PR.
2. Epsilon (`security-reviewer`) on the same `branch.diff`. Always, and its verdict goes into the PR. BLOCK → stop (point 3).

## 6. Verify — evidence, not opinion

Critical task: first Delta (`mode: mutation`); save its report as `.uno/evidence/<task-id>/delta-mutation.md`. A MISSED line goes back to Delta; C4 blocks without this proof for the last commit, so run it after the final fix. C4 also blocks when the plan is not the approved one, and says `flaky` when a screen failed and then passed with no code change: the PR names it.

1. Delta (`mode: verify`): the acceptance check plus, for every part of the profile's `## Stack` the branch touches, that part's build, test and lint, with the plan's baseline. Retry limit: 3 failed attempts at the same check → `escalated`.
2. On screen — how far depends on the change (write the level into the plan's Verification):

| Change | On screen |
|---|---|
| touches app code (`src/` or equivalent) but no behaviour: types, lint, renames | **smoke**: the app starts, each main page in the profile's `URL` list loads, no errors in the browser console |
| logic: filters, calculations, conditions, data handling | `steps`: smoke + a flow for every `screen` scenario |
| UI: screens, components, layout | `steps` + BEFORE / AFTER screenshots |
| export, print, PDF, download | `steps`; opening the produced file is a `hand` scenario |
| docs only, tests only | none (unless the docs need screenshots) |

   Only when `.uno/project-profile.md` has a `## Preview` section with `- Data: fake`. Otherwise skip it, the ledger item for it is `conditionally-complete — no-preview`, and the PR is `review: careful` (condition 10) — unless the profile says `URL: none` (no screens) and Delta's verify passed the acceptance check: then there is nothing to look at, and condition 10 does not apply.

   Plain words for `- On screen:` are `none — <reason>`, `smoke`, `steps` and `by-hand — <reason>` (no screens a browser can open, such as an iOS app; or clicking is not allowed). `steps` needs `- Interact: allowed` in the profile; only the owner adds it, after checking that the app talks to a test backend only.

   **`hand` scenarios:** list them to the owner with what to do and what to look for. Write only what the owner reports in chat to `.uno/evidence/<task-id>/hand-checks.md`: first `COMMIT: <the commit the owner tried>`, then one line each: `U4: PASS — owner, <date>` or `U4: FAIL — <what they saw>`. Never fill it in yourself.

   Shot names, given in each brief: Gamma `--shot <screen>-before=<path>` (in `design`) and `--shot <screen>-after=<path>` (in `build`), Delta `--shot <screen>-verify=<path>`, Theta `--shot <doc>-<step>=<path> --assets <doc>`.

   **Members capture; you only route.** Put the commands in the brief of Delta (`verify`), Gamma and Theta, with `<plugin>` as in "Routing and the ledger": `Capture: python3 "<plugin>/scripts/doc_capture.py" --task <task-id>`, for Delta with `- On screen: steps` also `Steps: python3 "<plugin>/scripts/screen_steps.py" --task <task-id>` (it clicks through the plan's approved steps, for Delta only), and, for Theta, `Check: python3 "<plugin>/scripts/doc_check.py"`. Both open only the fake-data preview (localhost or `Allowed hosts`). `doc_capture.py` never clicks or types; it saves `.uno/evidence/<task-id>/raw/<name>-<viewport>.png` plus `manifest.json`. If the app is not running, the member adds `--start`: the script runs the profile's `Run` command and stops it after the capture. Nobody starts a server from the shell (`guard_danger` blocks it). Their reason codes go into the ledger unchanged: `no-preview`, `no-browser` (Playwright missing: the owner installs it, see the manual), `login-needed` (stop and ask the owner: capture cannot sign in, and nobody types a password). Hand Gamma's BEFORE/AFTER names to Delta and Theta; they judge; you do not.
3. Theta's documents and Gamma's BEFORE/AFTER are in the ledger like every other deliverable.

## 7. Close — C4

Run `route.py c4 --base <base sha> --task <task-id>`. Exit `1`: brief the members its `blocked` list names, then C4 again (`screen` or `scenario:<id>` failed ⇒ Mu fixes, Delta verifies again; `invariant:<id>` ⇒ Delta, `mutation`; `safe` ⇒ next line).

`safe` blocked: Delta's `SAFE: FAIL` ⇒ the change is not safe, back to the plan with the owner. `NOT DONE` or missing ⇒ Delta tries once more; still not proven ⇒ a joint decision. Only when the owner writes in chat that they accept it unproven, add `SAFE: PASS — owner accepts it unproven, <date>` to `hand-checks.md` under the same `COMMIT:` line; C4 then passes with that reason, so the PR is `review: careful`. Never write it yourself without that message. C4 reads `screen.json`, which only the scripts write, and it must be from the last commit. Exit `0` or `2`: section 8.

## 8. Hand over

1. Zeta (`mode: pr`) with the plan, branch and base, `ledger.py show --task <task-id>` output, the C4 result, Delta's verify report, Lambda's and Epsilon's verdicts, Gamma's BEFORE/AFTER names, Theta's documents and any NEEDS HUMAN DECISION items. When the plan's Cross-project impact is not `none`, also pass that section: if the change breaks existing use on the other side, Zeta states the safe merge order in the PR text (which PR merges and deploys first, for example "<other> first, then this one") and names the follow-up task ids. Zeta writes `.uno/evidence/<task-id>/pr-title.txt` and `pr.md` and picks the review label (the 11 conditions are in Zeta's instructions).
2. Mu (`mode: handover`) pushes the branch and opens the **draft** PR with Zeta's files, or returns the compare link when `gh` does not work. Never `gh pr ready`, `gh pr merge` or approve; settings deny them. When Mu returns, run the evidence check: `.uno/evidence/<task-id>/mu-handover.md` must exist (save Mu's returned report under that name if it does not, with the `saved by Uno:` line).
3. Alpha (`mode: backlog`): status `in-review`, branch, PR link (or compare link).
   When the plan's Cross-project impact has a **list** (or an **other side first** task not yet created), you also run (Alpha has no shell; this writes only the other project's task table through the script) `python3 "<plugin>/scripts/link_task.py" add --to <other> --from <own project>:T<n> --title "..." [--breaking] --change "..." --hit file:line` once per affected project (one plain command each, from this project's folder), so the other project finds a `proposed` task with the file:line hits; a task already created in the impact check is not made twice (the script returns the existing id). Put the ids in the final report.
4. Your final report starts with Delta's CODE and SCREEN lines, then the scenarios that are not PASS and what the owner has to try by hand; then: PR link, label and which conditions apply, what the owner should read first, the ledger summary (items done, and any not done with the reason).

   Last line of the report, always: `Next task: close this session and open a new uno. A long chat is re-read at every step, and .uno keeps the plan and status.` Do not start another task in this session unless the owner says so after reading it.

Never merge, never push to the default branch, never close someone else's PR.
