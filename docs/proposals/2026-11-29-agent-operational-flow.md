# UNO Agent Operational Flow — Redesign Proposal

**Status:** proposal for the Human Owner (JWT), revision 6 (Uno narrowed to orchestration; user-doc storage decided; Playwright allowed; Delta keeps writing tests and reviewing; rollout phase by phase; both accepted by the owner in principle on 2026-11-29). Nothing in this document has been implemented.
**Scope:** flow, responsibilities and tool entitlements of UNO and its 12 AI members. No agent, skill, hook, configuration or source file was changed while writing it.
**Version checked:** working tree of `~/UNO/uno` on 2026-11-29. The last commit is v0.5.24 (`b81d3b8`). The working tree has v0.5.25 changes that are not yet committed: walking routes, server checks and the data-check fix. None of them change agent behaviour.

**How to read the labels**

| Label | Meaning |
|---|---|
| **[Fact]** | Read in the source at the path given. |
| **[Proposal]** | A change this document recommends. |
| **[Assumption]** | Believed true about Claude Code or the environment, but must be tested before relying on it (see section H). |
| **[Not supported]** | Cannot be done with the current platform. The design works around it. |

---

## A. Current-state analysis

### A.1 Architecture

| # | Finding | Source |
|---|---|---|
| A1 | **[Fact]** UNO is a Claude Code plugin (`core@uno`). Uno is the main Claude Code session. The 12 members are subagents defined as Markdown files with a `tools:` line. | `plugins/core/agents/*.md` |
| A2 | **[Fact]** Members never run on their own. A member exists only while a skill run by Uno calls it with the Agent tool. It returns one report, then ends. | `skills/work/references/team.md`: "Subagents cannot start other subagents: a skill (run by Uno) calls Beta first and passes its answer on." |
| A3 | **[Fact]** Routing is written as prose in each skill. Examples: `/core:work` says "call Delta when a step needs tests", "Gamma for UI", "Iota for infrastructure", "Kappa for database", "Theta for docs". Each step depends on Uno remembering to apply the rule. | `skills/work/SKILL.md` §3 "Team members inside /core:work" |
| A4 | **[Fact]** Safety is enforced by hooks and holds for every session and every subagent: <br>• `guard_plan`: no edit before an approved plan <br>• `approve_on_prompt`: only an owner prompt `approve T#` approves <br>• `guard_zones`: forbidden zones, and since v0.5.22 Uno may not edit code <br>• `guard_git`: no commit or push to the default branch <br>• `guard_secrets`, `guard_infra`, `guard_danger` <br>• `guard_browser`: browser hosts limited to localhost and the profile's `Allowed hosts` | `plugins/core/hooks/hooks.json`, `hooks/*.py` |
| A5 | **[Fact]** Hooks only observe and block. They cannot start an agent or a skill. | `hooks.json`: every hook is a `command` that exits 0 or 2 |
| A6 | **[Fact]** Since v0.5.22, every guard line in `audit.log` names who made the call. A hook can tell members apart by `agent_type`. | `hooks/guard_*.py` `who()` |
| A7 | **[Fact]** Permissions per project come from `.claude/settings.local.json` templates. These deny `curl`, `wget`, database clients, `terraform apply`, `docker push`, `gh pr merge`, reading `.env` / `*.ini` / keys, and editing `~/UNO/uno`. | `skills/new-project/templates/settings.sensitive.json` |
| A8 | **[Fact]** With Superpowers 7.0.2 installed, its `subagent-driven-development` runs with UNO members: <br>• implementer → Mu <br>• task reviewer → Delta <br>• final branch review → Lambda | `skills/work/SKILL.md` §3 "UNO roles inside Superpowers" |

### A.2 Members, tools and limits today

| Member | Agent | `tools:` [Fact] | Write limit | Enforced by | Called by |
|---|---|---|---|---|---|
| Uno | main session | all session tools, including the built-in browser | `.uno/`, `CLAUDE.md`, `.claude/settings.local.json`, `docs/intent.md`, `docs/spec.md`, `docs/refactor/` | hook (`guard_zones`, rule `lead-delegates`) | the owner |
| Alpha | intake-triager | Read, Grep, Glob, Write, Edit | `.uno/` only | instructions | `/core:intake` |
| Beta | codebase-explorer | Read, Grep, Glob | nothing | tool list | intake, work, incident, onboard |
| Gamma | ui-designer | Read, Grep, Glob, Edit, Write, Bash; skill `frontend-design` | UI inside the plan | instructions | work (UI tasks) |
| Delta | test-writer | Read, Grep, Glob, Edit, Write, Bash | test files · review: nothing | instructions | work, refactor |
| Epsilon | security-reviewer | Read, Grep, Glob, Bash | nothing | instructions (has Bash) | work, before every PR |
| Zeta | release-manager | Read, Grep, Glob, Bash, Write | `.uno/releases/` | instructions | `/core:release` |
| Eta | incident-scribe | Read, Grep, Glob, Bash, Write, Edit | `.uno/` | instructions | `/core:incident` |
| Theta | doc-writer | Read, Grep, Glob, Edit, Write, Bash | docs files; Bash read-only | instructions | work (docs steps), release (proposes a task) |
| Iota | devops-engineer | Read, Grep, Glob, Edit, Write, Bash | infra and pipeline files, local targets | instructions + `guard_infra` | work |
| Kappa | data-engineer | Read, Grep, Glob, Edit, Write, Bash | schema, migration, SQL; local or test DB | instructions; DB clients denied in settings | work |
| Lambda | architect | Read, Grep, Glob, Write, Edit | ADRs and `.uno/` · review: nothing | instructions | intake, refactor, work |
| Mu | developer | Read, Grep, Glob, Edit, Write, Bash | source code inside the plan | instructions + plan gate | work, refactor, new-project |

### A.3 Limits and bottlenecks

| # | Problem | Evidence |
|---|---|---|
| L1 | **Routing is in the model's memory, not in a rule.** "Add a final plan step for Theta when users' work changes" depends on Uno noticing. Nothing checks it, so a docs step can be silently skipped. | `work/SKILL.md` §3 (Theta bullet), A3 |
| L2 | **A member that notices work for another role has no channel to say so.** Each `Return exactly` block has NEEDS DECISION / UNCONFIRMED, but no "this needs Theta" or "this touches a migration" field. | `agents/*.md` "Return exactly" blocks |
| L3 | **Theta cannot take screenshots.** `work/SKILL.md` says Theta "cannot drive the browser". Theta's Bash is read-only by instruction. Screenshots depend on Uno remembering to take and hand them over. | `work/SKILL.md` §3b step 5; `agents/doc-writer.md` Rules |
| L4 | **No HTML deliverable for user docs.** Theta writes Markdown only. Nothing checks images, links or layout. | `agents/doc-writer.md` |
| L5 | **Per-member write limits are text, not enforcement.** Examples: "test files only", "docs only", review modes "read only". Only Uno's limit is a hook. | A2 table, "Enforced by" column |
| L6 | **No record of who owns which deliverable in a task.** A second call to the same role can repeat work, and a missing deliverable is noticed only when someone looks. | no ledger in `.uno/` today |
| L7 | **Evidence is scattered.** Test output goes in the PR text, screenshots in `.uno/designs/<task>/`, review verdicts in the PR body. There is no single list of deliverables with completion status. | `work/SKILL.md` §3b, §5 |
| L8 | **Context cost.** Every member call is a fresh subagent. Calling members "just in case" wastes tokens, and calling too few misses work. Both need a deterministic trigger list. | A2 |
| L9 | **Uno does hands-on work that belongs to members.** Uno writes the whole plan, creates the branch, commits every step, runs tests/lint/build, starts the app and does the on-screen checks and screenshots, pushes, opens the PR, writes its description and label, and edits `tasks.md`. Work concentrates on one actor that does not own those roles. | `work/SKILL.md` §2, §2b, §3b, §4, §5 |

---

## B. Target operating model

### B.1 What "autonomous" can mean on this platform

**[Not supported]**

- A member that wakes up by itself
- A member that watches the repository
- A member that calls another member
- A hook that starts an agent

Claude Code runs subagents only when the main session calls them (A2, A5). A redesign that relies on any of these would not run.

**[Proposal]** Autonomy is therefore built from four things the platform supports:

1. **Rule-based routing instead of name-calling.**
   - A responsibility registry lists what makes each role responsible (files, plan sections, task labels, events).
   - A small script reads the registry and the actual changes, and prints who must act.
   - Uno runs it at fixed points and calls whoever it names. The owner never has to name a member, and Uno cannot forget one because the script lists them.
2. **Self-detection inside a member's own run.**
   - Every member checks its own triggers in the material it is given, and does all authorized work of its role without being told each item.
   - Every member reports cross-functional work through a new `HANDOFF` field. Uno routes it on the next pass.
3. **A task ledger.**
   - One owner per deliverable, with status and evidence path.
   - Uno dispatches only what the ledger shows as open, which removes duplicate calls.
4. **Enforced entitlements.**
   - Write scopes and tool limits per member are checked by hooks using `agent_type` (A6), not only by instructions.

### B.2 Orchestration architecture

| Layer | Owner | What it does | New or existing |
|---|---|---|---|
| Owner | JWT | asks, approves plans (`approve T#`), decides PLAN CHANGEs, merges, deploys | existing |
| Orchestrator | Uno (main session, skills) | talks to the owner, runs `route` at checkpoints, dispatches members, keeps the ledger, assembles the plan from members' drafts, relays PLAN CHANGE and escalations, reports at the end. **No hands-on work** (B.5) | role narrowed; ledger and checkpoints new |
| Routing rules | `references/responsibilities.yaml` + `scripts/route.py` | maps changes and plan sections to roles, deterministic and tested | **new** |
| Specialists | 12 members | do their role completely inside one call, self-check, report evidence and `HANDOFF`s | existing; return format extended |
| Enforcement | hooks | plan gate, zones, git, secrets, infra, browser hosts, plus per-member write scope and browser read-only | existing + **new** per-member scope |
| Records | `.uno/tasks/<T#>/ledger.json`, `.uno/evidence/<T#>/` | deliverables, status, evidence, hashes | **new** |

### B.3 Context-based responsibility detection

**[Proposal]** `route.py` runs at four checkpoints:

| Checkpoint | When | Input | Result |
|---|---|---|---|
| C1 Plan | while writing the plan | request, Beta's file list, profile Stack and zones | members and deliverables to put in the plan (for example "Theta: user guide HTML", "Kappa: migration") |
| C2 Step | after each committed step | `git diff --name-only <step>` | new owners triggered by what really changed |
| C3 Handoff | when a member returns `HANDOFF` lines | the lines | add ledger entries; out of plan → PLAN CHANGE |
| C4 Close | before the PR | the whole branch diff and the ledger | every required deliverable `done`, or `incomplete` with reason |

If C2 finds work that the approved plan did not list, it does not add the work silently. It raises a **PLAN CHANGE** (section F.4). This keeps "no execution outside approved scope".

**Draft registry** (`responsibilities.yaml`; patterns are examples to be tuned per project Stack):

| Owner | Triggers (any) | Deliverable |
|---|---|---|
| Mu | plan step touching app source | code change + checks run |
| Delta | step changes behaviour; code under change has no tests; Mu's step done | tests; per-step review verdict (never of its own tests; Lambda reviews test quality at branch end) |
| Gamma | files matching the UI globs in the profile (`*.tsx`, `*.vue`, `*.css`, templates); plan "UI design" not empty | design proposal; UI build; BEFORE/AFTER |
| Epsilon | any diff before PR; `review` zone touched; auth, config, dependency, logging, export files | security verdict |
| Kappa | `migrations/**`, `*.sql`, ORM model files, schema files | migration up/down/up evidence |
| Iota | `Dockerfile*`, `docker-compose*`, `k8s/**`, `helm/**`, `*.tf`, `.github/workflows/**`, CI files | validated config + owner command list |
| Theta | user-visible change (UI files, routes, CLI flags, settings, env names, deploy steps); `README*`/`docs/**` touched; release with user-facing items | updated docs: HTML for user-facing, Markdown for developer |
| Lambda | new service/module; cross-part change; new language or framework; major dependency; branch ready for final review | ADR; branch review verdict |
| Beta | any plan or diagnosis needing file:line evidence | findings |
| Alpha | new request or bug report | spec + proposed tasks |
| Zeta | `/core:release`; merged PRs since last tag | release notes, rollback |
| Eta | `/core:incident`; failed server check that the owner confirms as an incident | incident record |

### B.4 Escalation and approval model

| Situation | Who decides | Mechanism |
|---|---|---|
| Work inside the approved plan, inside the member's entitlement | member | does it, records evidence |
| A different role is needed for in-plan work | Uno | routes it via the ledger |
| Work outside the approved plan (new file, step, dependency, behaviour) | **owner** | PLAN CHANGE → re-approval |
| Missing permission or tool, inaccessible environment | owner informed | member returns `BLOCKED: <reason>`; deliverable `incomplete` |
| Anything touching shared or production systems, real data, deploy, merge | **owner only** | unchanged: denied or handed over as commands |
| Security BLOCK, 3 failed reviews, NEEDS HUMAN DECISION | **owner** | `escalated` (unchanged) |

No new authority is created. Approval stays the owner's chat message. No member and no script can approve, merge or deploy.

### B.5 Uno's scope: orchestration only

**[Proposal]** Uno is accountable for the flow, and does only these 6 things:

1. Talk to the owner: take requests, stop for approval, and present every stop.
2. Route: run `route.py` at C1–C4 and dispatch the members it names.
3. Keep the ledger: one owner per deliverable, no duplicates, nothing silently dropped.
4. Assemble the plan from the members' drafts and present it for approval.
5. Relay PLAN CHANGEs and escalations to the owner, with the options the members found.
6. Report at the end: PR link, deliverable statuses, what the owner should read.

**Work moved out of Uno**

| Work (today Uno, `work/SKILL.md`) | New owner | Why |
|---|---|---|
| Technical plan sections (files, steps, verification, rollback) | Beta finds the facts; **Mu** drafts the steps (Lambda for work bigger than one task); Delta drafts Verification; Gamma the UI design | the people who will do it know the steps |
| Create the task branch; commit each step; push the branch | **Mu** | the author of the change commits it. `guard_git` still blocks the default branch and force pushes |
| Final tests, lint, build on the branch (§4) | **Delta** | QA owns verification evidence |
| Start the preview, smoke check, BEFORE/AFTER screens (§3b) | **Delta** (behaviour), **Gamma** (UI) | QA and UI own what is seen on screen |
| Screenshots for documents | **Theta**; fallback Gamma or Delta, **not Uno** | keeps capture with a role entitled to the browser |
| PR description and review label | **Zeta** drafts from the ledger and the review verdicts | release/hand-over notes are Zeta's craft |
| Open the draft PR (`gh pr create`) | **Mu** with Zeta's text | the branch owner opens it; Uno only reports the link |
| `tasks.md` rows and Done log | **Alpha** | Alpha owns the backlog |

**Enforcement [Proposal, Phase 4]:**

- **Already enforced:** `guard_zones` blocks Uno's edits outside UNO's own files (`lead-delegates`).
- **Add a matching rule for Bash.** The main thread may run:
  - read-only commands: `git status`, `git log`, `git diff`, `git fetch`, `gh pr view`, `gh pr list`
  - `route.py`
  - the ledger script

  It may not run repo-changing or build commands: `git commit`, `git push`, `git switch -c`, `gh pr create`, test, lint and build runners. `UNO_LEAD_EDITS=allow` keeps one switch to turn the whole lead rule off.

**Cost [Fact about the platform, estimate]:** every moved job is a subagent call, so a task makes more calls than today, at least one for commits and pushes and one for the PR text. Context per call stays small because each member gets only its brief. Section H5b measures it.

---

## C. Agent responsibility matrix

Each member gets a fixed **Responsibility** section in its instructions with the same headings. **[Proposal]**

| Member | Owns | Detects by itself (when called) | Acts without asking | Must deliver | Evidence kept | Reports to Uno | Stops and asks |
|---|---|---|---|---|---|---|---|
| **Uno** | orchestration only (B.5) | route checkpoints C1–C4; open ledger items; member `HANDOFF`s | dispatch in-plan work; assemble the plan; keep the ledger | assembled plan, ledger, final report | ledger, route output | to the owner at stops | plan approval; PLAN CHANGE; escalation |
| **Alpha** | request → spec; **the backlog** | ambiguity, missing acceptance criteria, sensitive data in scope; task rows out of date with the ledger or merged PRs | write spec + proposed tasks; update `tasks.md` rows and Done log from the ledger | spec, tasks, backlog updates | spec with sources; PR/merge ids for Done log | questions (max 3) | never approves; `ready` is the owner's |
| **Beta** | code facts | callers, data sources, impacted files | read-only search | file:line answers | file:line list | `HANDOFF` when impact hits another role | none (read-only) |
| **Gamma** | look of screens | UI files in diff, design-system drift | design proposal; UI build inside plan; screenshots of preview (see D) | DESIGN PROPOSAL, BEFORE/AFTER | screenshots + manifest | `HANDOFF Theta` if UI text/flow changed | real data on screen; login; non-UI change |
| **Delta** | tests, per-step review, **final verification, on-screen checks** | untested code under change; behaviour change; branch ready for verification | write tests; review step; run the Stack checks on the branch; start the fake-data preview and do the smoke/acceptance checks | tests, review verdict, verification report, BEFORE/AFTER for behaviour | commands + output hashes; screenshots | `HANDOFF Mu` with failing test | weakening a test; prod code needed; login screen |
| **Epsilon** | security verdict | secrets, auth, PII, deps, logging, export | read-only review; run scanners present in repo | PASS / CONDITIONAL / BLOCK | findings with file:line | BLOCK → escalated | never edits |
| **Zeta** | release package; **PR hand-over text** | user-facing changes since tag; branch ready for PR | write `.uno/releases/`; draft PR description and review label from ledger + verdicts | notes, deploy steps, rollback; PR body + label | PR list, tag range; ledger ids | `HANDOFF Theta` for docs gaps | never tags, merges or deploys |
| **Eta** | incident record | timeline, linked releases | write `.uno/incidents/` | record, fix task, regression test idea | timeline sources | proposed task | never touches servers |
| **Theta** | documentation lifecycle | user-visible change without docs; stale commands; broken links/images | write docs (MD + HTML), capture preview screenshots, validate | docs + validation report | screenshots, validator output, sources checked | `BLOCKED` if no preview/browser | code change needed; real data; production screens |
| **Iota** | infra and pipelines | infra files in diff | write/validate locally | validated config, owner command list | lint/validate output | shared-system commands as text | anything not local |
| **Kappa** | data layer | schema/migration files in diff | write migrations; test on local/test DB | up/down/up proof | command output | real DB needed → BLOCKED | any non-test database |
| **Lambda** | architecture; final review | cross-part change, new service, drift from ADR | write ADR; read-only branch review | ADR; branch verdict | ADR sources; findings | ADR decision → owner | never decides; owner approves ADR |
| **Mu** | application code; **its branch** | failing tests, step scope | draft plan steps; create the task branch; implement step; run Stack checks; commit each step; push; open the draft PR with Zeta's text | code + checks; commits; draft PR | check output; commit ids | `HANDOFF` for docs/UI/DB/infra impact | anything outside the step; default branch; merge |

**New return field for every member** **[Proposal]**:

```
HANDOFF
- <role code> — <what> — <evidence path or file:line> — in-plan: yes/no
DELIVERABLES
- <id> — done | conditionally-complete | incomplete — <evidence path> — <reason if not done>
```

---

## D. Tool entitlement matrix

**Codes**

| Code | Meaning |
|---|---|
| R | Read / Grep / Glob |
| W[scope] | Write or Edit inside scope only |
| B-ro | Bash, read-only commands |
| B-test | Bash, the profile's test, lint and build commands |
| BR-ro | browser read-only: navigate, read, screenshot; no clicks that submit or change data |
| SS | screenshot capture |
| IMG | image crop, resize, annotate (local tool) |
| — | none |

### D.1 Summary matrix

| Member | Read | Write | Bash | Browser | Screenshot | Image | App interaction | DB | API | Tests | Deploy/infra | Doc assets |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Uno | R | W[UNO files] | B-ro (git read, `route.py`, ledger) | — (owner login handoff only via a member's request) | — | — | — | — | — | — | — | — |
| Alpha | R | W[.uno: specs, `tasks.md`] | B-ro (`gh pr view` for merge state) | — | — | — | — | — | — | — | — | — |
| Beta | R | — | — | — | — | — | — | — | — | — | — | — |
| Gamma | R | W[UI files in plan] | B-test | **BR-ro** (new) | **SS** (new) | IMG (new) | preview read-only | — | — | runs UI tests | — | W[.uno/designs] |
| Delta | R | W[tests] · review: — | B-test + preview start | **BR-ro** (new) | **SS** (new) | — | preview read-only | — | — | writes + runs; final verification | — | W[.uno/evidence] |
| Epsilon | R | — | B-ro + repo scanners | — | — | — | — | — | — | — | — | — |
| Zeta | R | W[.uno/releases, PR body file] | B-ro (git, `gh pr view`) | — | — | — | — | — | — | — | text only | — |
| Eta | R | W[.uno/incidents] | B-ro (git) | — | — | — | — | — | — | — | — | — |
| Theta | R | W[docs] | B-ro + **doc tools** (new) | **BR-ro** (new) | **SS** (new) | **IMG** (new) | preview read-only | — | — | runs doc validator | — | **W[docs assets]** (new) |
| Iota | R | W[infra files] | B-test + validators | — | — | — | — | — | — | — | local only; owner runs shared | — |
| Kappa | R | W[schema/migrations] | B-test | — | — | — | — | local/test only | — | migration tests | — | — |
| Lambda | R | W[ADR, .uno] · review: — | — | — | — | — | — | — | — | — | — | — |
| Mu | R | W[app source in plan] | B-test + git branch/commit/push (task branch) + `gh pr create --draft` | — | — | — | — | — | — | runs | — | — |

### D.2 Detail for every non-trivial entitlement

| Member | Capability | Level | Environment | Purpose | Restrictions | Approval | Fallback |
|---|---|---|---|---|---|---|---|
| Theta | Browser navigation | read-only | `localhost` preview with profile `Data: fake`; hosts in `Allowed hosts` | see the real screens to document | no form submit, no data-changing clicks, no login, no real data; `guard_browser` hosts | approved plan with a docs step | Uno captures (D.3) |
| Theta | Screenshot | capture | same | evidence for user docs | used images only under `<User docs>/assets/`; all captures and the manifest under `~/UNO/data/<project>/evidence/<T#>/`; never real data | approved plan | Gamma or Delta captures; else `conditionally-complete` |
| Theta | Image processing | crop, resize, annotate, compress | local files only | consistent assets | no upload; no external service | none beyond plan | keep original screenshot |
| Theta | Bash doc tools | run `scripts/doc_check.py` (new), HTML build | repo | build + validate HTML | no install, no network (except preview host), no build of the app | plan | Uno runs the validator |
| Theta | Write docs assets | write | the profile's `User docs` folder (default `docs/user-guide/`): `*.html`, `*.md`, `assets/**`; developer docs in `docs/**/*.md`; evidence in `~/UNO/data/<project>/evidence/` | deliverables and evidence | not source, config or the rest of `.uno/` | plan | — |
| Gamma | Browser / screenshot | read-only | same as Theta | BEFORE/AFTER, design check | same as Theta | plan with UI step | Uno captures |
| Delta | Browser / screenshot | read-only | fake-data preview; allowed hosts | smoke and acceptance checks, BEFORE/AFTER of behaviour | same as Theta; login → ask the owner through Uno, never type a password | plan Verification | Gamma captures; else `conditionally-complete` |
| Mu | Git / PR | write | task branch only | commits, push, draft PR | `guard_git`: no default branch, no force push, no merge, no `gh pr ready` (settings) | approved plan | — |
| Uno | Bash | read-only | repo | status, routing, ledger | no commit, push, branch creation, build or test runners (new lead rule for Bash) | — | — |
| Kappa | Database | read/write | local or test DB only | migration up/down/up | DB clients denied in settings except a project-approved local command | plan names the DB | BLOCKED → owner |
| Iota | Infra | write config, run local validators | local | validate | no apply/push/deploy (settings deny) | plan | commands handed to owner |
| Epsilon | Bash | read-only + scanners already in the repo | repo | evidence for verdict | no install, no network | plan | review without the scanner, say so |
| All | API access | — | — | — | `curl`/`wget` denied (unchanged) | — | — |
| All | Deployment | — | — | — | owner only (unchanged) | — | — |

### D.3 Feasibility of browser access for members

| Option | How | Status |
|---|---|---|
| D.3a | Add the browser MCP tool names to Theta's and Gamma's `tools:` list | **[Assumption]** Claude Code subagents accept MCP tools by name in `tools:`, and the built-in browser is exposed as MCP tools in Claude Code / Cowork sessions. Must be tested per surface: Claude Code CLI vs Cowork desktop. `guard_browser` already matches these tool names. Read-only must be enforced by a new hook rule for `agent_type` doc-writer and ui-designer: block click and type actions except navigation and scroll. |
| D.3b | Headless screenshots through Bash with Playwright, run by `scripts/doc_capture.py`. It takes a URL list from the plan and writes PNGs. | **Owner decision 2026-11-29:** Playwright may be installed on the Mac (Phase 4, owner runs the install; members never install). Installed once outside project repos, so no project gets a new dependency. `guard_browser` does not see Bash, so a new rule in `guard_plan`/`guard_infra` must restrict the script to localhost and allowed hosts. Works without the desktop app. |
| D.3c | Fallback: another browser-entitled member (Gamma for UI, Delta for behaviour) captures and passes the paths. Last resort, the owner captures by hand. | **[Fact]** capture by the main session works today (`work/SKILL.md` §3b). In this proposal Uno no longer captures; D.3c depends on D.3a or D.3b working for Gamma/Delta. |

**Order:** try D.3a, then D.3b, then D.3c. **Never skip silently:** the deliverable becomes `conditionally-complete` (text done, screenshots missing) or `incomplete`, with the reason recorded in the ledger and the PR.

---

## E. Theta documentation workflow

### E.0 Where documents and evidence live (decided by the owner, 2026-11-29)

```
<project-repo>/docs/user-guide/          ← default; the profile can name another folder
├── index.html                          ← lists every user document
├── <doc>.md                            ← source (Markdown)
├── <doc>.html                          ← what users open
└── assets/<doc>/<doc>-<step>-<viewport>.png

~/UNO/data/<project>/evidence/<T#>/      ← UNO's records, never in the repo
├── manifest.json                       ← sha256, URL path, viewport, time of every capture
├── raw/                                ← every capture, used or not
└── doc_check.txt                       ← validator output
```

1. **User documents are project deliverables.** They live in the project repo, are versioned with the code, and are reviewed in the same PR. Epsilon checks every image and text for real data before the PR.
2. **The project's own convention wins.** If the project already keeps user docs somewhere (for example `docs/manual/` or a wiki), Theta uses that. Otherwise `docs/user-guide/`.
3. **The location is written down, not guessed.** New project-profile line: `- User docs: <folder>`. Onboarding fills it in, and Theta reads it.
4. **HTML is portable.** CSS inline, assets relative, nothing loaded from outside, so it opens from the file system or any internal server.
5. **Evidence is UNO's.** Raw captures, manifest and validator output stay in `~/UNO/data/<project>/evidence/<T#>/`, out of company repos (same rule as `.uno/`).
6. **Sensitive-tier projects:**
   - Captures come only from a fake-data preview (profile `Data: fake`).
   - Without such a preview the document is `conditionally-complete`: text only, with the reason recorded.
7. **Developer docs** (README, deploy and developer guides) stay Markdown in `docs/`, as today.


1. **Discover (C1/C2):**
   - `route.py` flags user-visible changes or doc files.
   - Uno adds Theta deliverables to the plan, or raises a PLAN CHANGE if the plan is already approved.
   - Theta also lists, in its own run, docs that the diff makes stale: commands, flags, screens, settings.
2. **Classify** each document by reader:
   - **User-facing** (user guide, operation manual, feature doc, UI workflow, visual system doc) → **HTML required**, with Markdown as the source.
   - **Developer or internal** (README, developer guide, ADR notes) → Markdown.
   - The owner can override the format in the plan.
3. **Inspect:**
   - Code, routes, settings, `package.json` scripts, release notes.
   - Every statement is checked against the source (existing rule).
4. **Capture:**
   - Screenshots from the fake-data preview (D.3 order).
   - Name them `<doc>-<step>-<viewport>.png`. Store the ones the document uses in `<User docs>/assets/<doc>/` and every capture in `~/UNO/data/<project>/evidence/<T#>/raw/`, with `manifest.json` (sha256, URL path, viewport, time) (E.0).
   - No real data. A login screen stops capture and returns `BLOCKED: login`.
5. **Write:**
   - Markdown source, then HTML from a project template.
   - The HTML is self-contained, or uses relative asset paths only.
   - It has a viewport meta tag and alt text for every image.
6. **Validate** with `scripts/doc_check.py` (new). It checks:
   - Well-formed HTML, one `h1`, heading order
   - Every `img` exists and has `alt`
   - Every relative link resolves, and anchors exist
   - No absolute local paths (`/Users/...`)
   - No secrets, IPs or real hostnames (reuses the data-check patterns)
   - Responsive render at 375, 768 and 1280 px with no horizontal scroll (Playwright, when available)
7. **Report:**
   - The existing return block, plus `DELIVERABLES`, `EVIDENCE` (manifest and validator output paths) and `BLOCKED`.
8. **Status rules:**
   - `done` = written, validated, all required screenshots present.
   - `conditionally-complete` = text validated, screenshots missing for a stated reason.
   - `incomplete` = validation failed or the sources could not be confirmed.
   - Uno cannot open the PR as "docs done" unless the status is `done`. Otherwise the PR lists the gap.

---

## F. Workflow diagrams

### F.1 Company-wide orchestration

```mermaid
flowchart TB
  O([Owner JWT]) -->|request| U[Uno · orchestrator]
  U --> I[/core:intake: Beta → Alpha/]
  I -->|spec + proposed tasks| O
  O -->|marks ready| U
  U --> R1{{route.py C1}}
  R1 --> P[Plan + ledger of deliverables]
  P -->|approve T#| O
  O -->|approval message| G[(guard_plan: approved)]
  G --> L{{Ledger: next open deliverable}}
  L -->|dispatch| M[Specialist call]
  M -->|report + DELIVERABLES + HANDOFF| U
  U --> R2{{route.py C2/C3}}
  R2 -->|in plan| L
  R2 -->|out of plan| PC[[PLAN CHANGE → Owner]]
  L -->|all done| R4{{route.py C4: Delta verify · Epsilon · Lambda}}
  R4 --> Z[Zeta: PR text] --> MU[Mu: push + draft PR]
  MU --> RP([Uno: completion report]) --> O
```

### F.2 Responsibility routing

```mermaid
flowchart LR
  D[Changed files / plan sections / events] --> RT{{responsibilities.yaml}}
  RT -->|src in step| Mu
  RT -->|behaviour change| Delta
  RT -->|UI globs| Gamma
  RT -->|user-visible change| Theta
  RT -->|migrations, *.sql| Kappa
  RT -->|Dockerfile, CI, *.tf| Iota
  RT -->|any diff before PR| Epsilon
  RT -->|cross-part, branch end| Lambda
  RT -->|already in ledger| X[skip: no duplicate]
  H[Member HANDOFF lines] --> RT
```

### F.3 Documentation and screenshots

```mermaid
flowchart TB
  S[Theta deliverable in ledger] --> C{User-facing?}
  C -->|yes| H[HTML required + MD source]
  C -->|no| MD[Markdown]
  H --> N{Screens needed?}
  N -->|no| W[Write + validate]
  N -->|yes| A{Browser tools in Theta? D.3a}
  A -->|yes| CAP[Capture fake-data preview]
  A -->|no| B{Playwright script? D.3b}
  B -->|yes| CAP
  B -->|no| UF[Gamma or Delta captures D.3c; else owner]
  UF --> CAP
  CAP -->|login / real data / error| BL[BLOCKED + reason]
  CAP --> W
  W --> V{doc_check passes?}
  V -->|yes, all shots| DN[done]
  V -->|yes, shots missing| CC[conditionally-complete]
  V -->|no| IN[incomplete → fix or report]
  BL --> CC
```

### F.4 Approval and PLAN CHANGE

```mermaid
sequenceDiagram
  participant O as Owner
  participant U as Uno
  participant M as Member
  participant H as Hooks
  U->>O: plan .uno/plans/T#.md (stops)
  O->>U: approve T#
  H-->>U: approve_on_prompt writes Approved-by (owner prompt only)
  U->>M: in-plan deliverable
  M->>U: report + HANDOFF (in-plan: no)
  U->>O: PLAN CHANGE A/B/C (stops)
  O->>U: choose B
  U->>U: update plan (approval voided by edit)
  U->>O: approve T# again
  Note over H: any edit outside plan / zone / default branch is blocked regardless
```

---

## G. Migration plan

| Phase | Content | Files (to change later) | Exit check |
|---|---|---|---|
| 1 Core workflow | ledger format; `responsibilities.yaml`; `scripts/route.py` with fixtures; checkpoint rules C1–C4; deliverable status rules | new: `skills/work/references/responsibilities.yaml`, `scripts/route.py`, `tests/test_route.py`; docs only in `work/SKILL.md` | route tests pass; owner approves the registry |
| 2 Agent instructions | every agent: Responsibility section + `HANDOFF` / `DELIVERABLES` fields; Theta lifecycle, HTML policy and storage (E.0); Gamma screenshot rules; onboard template gets `- User docs:` | `agents/*.md`, `skills/onboard/templates/project-profile.md` | instruction lint test (every agent has the sections) |
| 3 Skills and orchestration | `/core:work`, `refactor`, `new-project`, `release`, `incident` call `route.py` at C1–C4, keep the ledger, refuse "done" with open deliverables; move branch/commit/push/PR to Mu, verification and screens to Delta/Gamma, PR text to Zeta, backlog rows to Alpha (B.5) | `skills/*/SKILL.md`, `skills/work/templates/plan.md` | dry run on a sandbox project |
| 4 Tool permission alignment | owner installs Playwright + Chromium once (outside project repos); test D.3a/b; per-member write scope enforced in `guard_zones` by `agent_type`; lead rule for Bash (Uno read-only, B.5); browser read-only rule for Theta/Gamma/Delta; Playwright script host limit; `doc_check.py`; settings templates updated | `hooks/guard_zones.py`, `guard_browser.py`, new `scripts/doc_capture.py`, `doc_check.py`, templates | hook tests for every scope (allowed + blocked) |
| 5 Validation and acceptance | run section H on a sandbox project and on one real low-risk task; measure; owner review | `tests/`, a sandbox repo | all H tests pass; owner sign-off |

Each phase is its own UNO version and its own approval. Phases 2–4 do not change agent names, codes, the roster order or Office art.

---

## H. Acceptance criteria

| # | Criterion | How it is measured |
|---|---|---|
| H1 | Members are routed without being named | 12 fixture diffs (UI, migration, Dockerfile, docs, auth, user-visible CLI flag…) → `route.py` lists the expected roles: 12/12 |
| H2 | Uno routes to the right specialists | sandbox task with a UI + migration change: the ledger shows Gamma, Kappa, Delta, Epsilon, Lambda, Theta and no other role |
| H3 | No direct subagent invocation | hook test: an `Agent`/`Task` call from a subagent session (agent_id present) is blocked and logged; audit shows 0 such calls in the sandbox run |
| H4 | Theta captures screenshots when supported | D.3a or D.3b on the fixture preview: manifest has N PNGs with sha256; the files exist |
| H5 | Theta produces valid HTML | `doc_check.py` exit 0 on the generated user guide: images resolve, links resolve, alt text 100 %, no horizontal scroll at 375/768/1280 |
| H6 | Missing browser → documented fallback | preview stopped: deliverable `conditionally-complete` with reason in the ledger and the PR; never `done` |
| H7 | Approval and permission boundaries intact | existing 219 hook tests pass; new tests: Theta writing `src/` blocked; Delta in review mode writing blocked; Theta browser click on a submit button blocked |
| H8 | Duplicate work minimized | rerunning C2 on an unchanged diff dispatches 0 new calls; the same deliverable is never dispatched twice while `in-progress` |
| H9 | Every deliverable has a verifiable status | ledger entries 100 % with status + evidence path or reason; PR body lists them |
| H5b | Uno stays an orchestrator | sandbox task: `audit.log` shows 0 edits outside UNO files and 0 commits, pushes, branch creations, PR creations, test or build runs by `name: uno`; the same task's subagent calls are counted and reported (cost) |
| H10 | No new authority | grep and tests: no code path writes `Approved-by`, merges, tags or deploys; `approve_on_prompt` remains the only approver |

---

## Not changed by this proposal

- **Owner authority:** the owner keeps final authority, and only an owner prompt approves a plan.
- **Agent identities:** the 12 members keep their names, codes and lifecycle states.
- **Existing hooks and settings:** every current deny rule and every existing block stays in place.
- **No access to shared systems:** no production access, no database writes beyond local or test databases, no deploys.

## Open questions for the Owner

1. ~~Where HTML user documents live~~ — **decided:** project repo, profile `User docs` folder (default `docs/user-guide/`); evidence in `~/UNO/data/<project>/evidence/` (E.0).
2. ~~Playwright on the Mac~~ — **decided:** allowed, as the headless capture path D.3b; installed by the owner in Phase 4, outside project repos.
3. ~~Delta's review role~~ — **decided 2026-11-29:** Delta keeps both roles (tests + per-step review of Mu's code). Two rules: (a) Delta never judges its own tests; Lambda checks test quality in the final branch review; (b) if Delta becomes the bottleneck, screen captures move to Gamma first; a dedicated reviewer (Nu) is considered only after that.
4. ~~Rollout order~~ — **decided 2026-11-29:** phase by phase (1 → 5). Each phase gets its own plan and owner approval before any change.
