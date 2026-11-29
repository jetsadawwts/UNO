# Phase 1 plan: core workflow (routing registry, route.py, ledger)

**Status:** plan for the Human Owner (JWT). Draft 2, 2026-11-29 (D1 decided: YAML with PyYAML). Nothing has been implemented.
**Parent:** `docs/proposals/2026-11-29-agent-operational-flow.md` revision 6. The owner approved it on 2026-11-29 and chose to roll it out phase by phase.
**Gate:** no file in `plugins/`, `scripts/` or `tests/` changes until the owner approves this plan.

---

## 1. Goal and acceptance check

Phase 1 adds the routing machinery that later phases use. On its own it changes no behaviour.

- A registry says which member owns which kind of change.
- `scripts/route.py` reads the registry and answers checkpoints C1–C4.
- `scripts/ledger.py` keeps one record per deliverable for each task.

**Done when:**

- `python3 tests/test_route.py` passes every case, including the 12 fixture diffs of H1, the duplicate checks of H8 and the status checks of H9.
- The existing hook tests (219) and data-check tests (8) still pass.
- The data check passes on all new files.
- The owner has read the registry table (§3) and approved it.

## 2. Scope

**In scope**

| # | New file | Purpose |
|---|---|---|
| 1 | `plugins/core/skills/work/references/responsibilities.yaml` | the registry: owners, triggers, deliverables |
| 2 | `plugins/core/skills/work/references/routing.md` | what C1–C4, the ledger and the statuses mean (reference only) |
| 3 | `scripts/route.py` | checkpoint answers; reads only; prints JSON |
| 4 | `scripts/ledger.py` | create and update `.uno/tasks/<T#>/ledger.json` |
| 5 | `tests/test_route.py` (with `tests/fixtures/route/`) | tests for route and ledger |

There are also small edits:

- `scripts/smoke_test.sh` gets one line to run the new test.
- CHANGELOG, ARCHITECTURE.md, plugin.json and Cargo get version **0.5.26** and a short entry.

**Out of scope (later phases)**

- Nothing calls `route.py` yet. `/core:work`, `refactor` and the other skills stay as they are (phase 3).
- No agent `.md` file changes, and no `HANDOFF` or `DELIVERABLES` fields (phase 2).
- No hook changes and no Bash lead rule (phase 4).
- No Playwright.
- No change to the Office or the Dashboard.

## 3. Registry (`responsibilities.yaml`)

### Decisions for the owner

**D1. Format: YAML, read with PyYAML. Owner decision 2026-11-29.** This is UNO's first outside Python dependency. It is handled like this:

- **Install:** the owner runs it once on the Mac (`python3 -m pip install --user pyyaml`), outside any project repo. Members never install it. First check with `python3 -c "import yaml; print(yaml.__version__)"`.
- **Only `route.py`, `ledger.py` and their test import `yaml`.** Hooks stay standard library only, so a missing PyYAML can never block an edit or a commit.
- **Missing PyYAML:** `route.py` exits `3` with one line, "PyYAML not installed: python3 -m pip install --user pyyaml". There is no traceback. The test file stops with the same message.
- **Loader:** `yaml.safe_load` only. It never runs tags or builds objects.
- **YAML pitfalls are checked by the registry test:**
  - Every glob must be a quoted string. An unquoted `*` would be read as an alias, and `no` or `on` as a boolean.
  - The test fails if any value in `paths`, `plan_sections` or `events` is not a string, or if a rule has an unknown key.
- Comments are allowed in the file. `routing.md` still shows the table, and the test checks that the table matches the YAML.
- **Only the hand-edited registry is YAML.** The files that scripts write and read stay JSON: `route.py` output and `ledger.json`. They are never edited by hand, and JSON needs no dependency.

**D2. Where the C1–C4 rules are written: `references/routing.md`, not `work/SKILL.md`.** The parent proposal says "docs only in `work/SKILL.md`". If phase 1 writes there, Uno's behaviour changes before phase 3 is ready. A separate reference file avoids that, and phase 3 links it from SKILL.md.

### Rule shape

```yaml
- id: kappa-migration
  role: kappa
  deliverable: migration up/down/up evidence
  required_at_close: true
  when:
    paths: ["migrations/**", "**/*.sql", "**/schema.*", "**/models/**"]   # always quoted
```

`when` can hold:

- `paths`: globs on the changed files.
- `plan_sections`: plan sections that are not empty and not "none", e.g. "UI design".
- `events`: `request`, `step-done`, `branch-ready`, `release`, `incident`.

A rule fires when any of them matches.

### Draft rules

This is the registry from proposal B.3 in concrete form. You approve this table.

| Rule | Owner | Fires on | Deliverable | Needed at C4 |
|---|---|---|---|---|
| mu-code | Mu | plan step touching app source (not tests, docs or infra) | code change + checks run | yes |
| delta-tests | Delta | Mu's step done; app source changed | tests + per-step review (never of its own tests) | yes |
| gamma-ui | Gamma | `**/*.tsx` `**/*.jsx` `**/*.vue` `**/*.svelte` `**/*.css` `**/*.scss` `**/templates/**`; plan "UI design" filled | design proposal, UI build, BEFORE/AFTER | yes |
| epsilon-security | Epsilon | `branch-ready`; auth, config, dependency or logging files (`**/auth/**` `**/*auth*` `package.json` `*.lock` `Cargo.toml` `requirements*.txt` `**/config/**` `**/logging*`) | security verdict | yes |
| kappa-migration | Kappa | `migrations/**` `**/*.sql` `**/schema.*` `**/models/**` | migration up/down/up evidence | yes |
| iota-infra | Iota | `Dockerfile*` `docker-compose*` `compose*.yml` `k8s/**` `helm/**` `**/*.tf` `.github/workflows/**` `.gitlab-ci.yml` | validated config + owner command list | yes |
| theta-docs | Theta | UI files (as gamma-ui); `**/routes/**` `**/cli/**` `**/settings*` `.env.example`; `README*` `docs/**` | user docs (HTML) / developer docs (Markdown) | yes |
| lambda-review | Lambda | `branch-ready` | branch review verdict, including test quality | yes |
| lambda-adr | Lambda | new top-level folder; new language file type in the diff; a new dependency file | ADR | no (Lambda decides) |
| beta-evidence | Beta | `request` | findings with file:line | no |
| alpha-spec | Alpha | `request` | spec + proposed tasks | no |
| zeta-release | Zeta | `release` | release notes, rollback | yes (release only) |
| eta-incident | Eta | `incident` | incident record | yes (incident only) |

**Known limit:** routing looks only at paths. A CLI flag or route added inside a file that matches no glob is missed. Mu catches it in phase 2 with `HANDOFF Theta`, which goes through C3. Path globs cannot do better without reading file contents, which this plan avoids.

**Per-project tuning.** `route.py` also reads `.uno/responsibilities.yaml` from the project when it exists. That file may only **add** globs to rules that already exist. It can never remove a rule or add a new owner, so no project can switch off Epsilon or Lambda.

## 4. `route.py`

```
route.py c1 --request|--plan .uno/plans/T7.md [--files a b …]
route.py c2 --since <sha>             # git diff --name-only <sha>..HEAD
route.py c3 --handoff <file>          # HANDOFF lines returned by a member
route.py c4 --base <sha>              # whole branch diff + ledger
          [--task T7] [--repo .]       # common options
```

**Output:** JSON on stdout, sorted, with the same output for the same input.

```json
{ "checkpoint": "c2", "task": "T7",
  "dispatch":    [{"rule": "kappa-migration", "role": "kappa", "in_plan": true}],
  "skip":        [{"rule": "delta-tests", "why": "already in-progress"}],
  "plan_change": [{"rule": "iota-infra", "why": "not in approved plan"}],
  "close":       null }
```

**Rules**

- **No duplicates (H8).** A rule with an open or `in-progress` ledger item goes to `skip`, never to `dispatch`. Running C2 again on the same diff gives 0 dispatches.
- **No silent scope growth.** At C2 and C3, a match with no plan item goes to `plan_change`. It never goes to `dispatch`. Uno takes it to the owner (F.4).
- **Reads only.** It runs `git diff --name-only` and `git rev-parse` and reads the registry, the plan and the ledger. It writes nothing. It makes no network calls.
- **Exit codes at C4:**
  - `0`: every required item is `done`.
  - `2`: items are `conditionally-complete` or `incomplete` and each has a reason. The PR may open with the label `review: careful`, and the PR lists the items.
  - `1`: blocked. An item is still open or `in-progress`, or has no reason.
- **Bad input** (plan missing, unknown checkpoint, not a git repo): exit `3` with a one-line message. There are no tracebacks for expected errors.

## 5. Ledger (`ledger.py`, `.uno/tasks/<T#>/ledger.json`)

```
ledger.py init  --task T7 --from-route <c1.json>
ledger.py add   --task T7 --rule iota-infra --plan-change-approved
ledger.py set   --task T7 --item L3 --status done --evidence screens/after-1.png
ledger.py set   --task T7 --item L4 --status conditionally-complete --reason no-preview
ledger.py show  --task T7
```

**Item:** `id` (L1, L2…), `rule`, `role`, `status`, `source` (c1–c4), `in_plan`, `evidence` (list), `reason`, `created`, `updated` (UTC).

**Statuses and allowed moves**

| From | To |
|---|---|
| `open` | `in-progress`, `dropped` (only through an approved plan change) |
| `in-progress` | `done`, `conditionally-complete`, `incomplete` |
| `conditionally-complete`, `incomplete` | `in-progress` (retry) |
| `done` | nothing (final) |

**Checks the script enforces**

- Only `done` may come without a reason. Other final statuses need one.
- `done` needs at least one evidence entry.

**What is stored (privacy).** This follows the rule never to store prompts, answers, commands or paths:

- `reason` is a code from a fixed list: `no-preview`, `no-browser`, `login-needed`, `owner-skipped`, `blocked-by-zone`, `out-of-scope`, `other`. There is no free text, so no content can slip in.
- `evidence` holds only names **relative to** `.uno/evidence/<T#>/` (or `~/UNO/data/<project>/evidence/<T#>/` for user-doc shots). `..` and absolute paths are refused.
- There are no changed-file lists, commands or member answers. A rule id records *why* an item exists.

The file is written with tmp + rename, so a crash never leaves half a file. The phase 1 tests check this.

## 6. Tests (`tests/test_route.py`)

The tests use the plain-Python runner style of `test_data_check.py`, run in throwaway git repos, and print `n/m passed`.

| Group | Cases |
|---|---|
| H1 fixtures | 12 diffs, each with the roles it must route to: (1) React UI, (2) Vue + CSS, (3) SQL migration, (4) ORM model, (5) Dockerfile, (6) GitHub workflow, (7) Terraform, (8) README / docs, (9) auth module, (10) dependency bump, (11) CLI folder, (12) Rust service source only (Mu + Delta only) |
| H8 duplicates | C2 twice on the same diff → 0 new dispatches; an `in-progress` item never dispatched twice |
| Scope | C2 match outside the plan → `plan_change`, not `dispatch`; C3 `in-plan: no` → `plan_change` |
| C4 / H9 | exit 0 / 2 / 1 cases; missing reason → 1; `done` without evidence refused |
| Ledger | illegal move refused; absolute or `..` evidence refused; free-text reason refused; atomic write; `show` sorted |
| Override | project file adds a glob → it fires; project file trying to remove a rule or add a role → refused |
| Registry | YAML loads with `safe_load`; every glob/section/event is a string; no unknown keys; every role is a real member; the `routing.md` table matches the YAML; missing PyYAML → exit 3, one line |
| Robustness | not a git repo, missing plan, unknown checkpoint → exit 3, one line |

## 7. Steps

Each step is one reviewable unit. Per the standing rule, I leave the changes uncommitted, and you commit and push.

1. Registry YAML + `routing.md` + registry tests (needs PyYAML on the Mac first).
2. `ledger.py` + ledger tests.
3. `route.py` C1/C2 + H1 fixtures + duplicate and scope tests.
4. `route.py` C3/C4 + exit-code tests.
5. Smoke line, CHANGELOG/ARCHITECTURE, version 0.5.26. Full run of all test suites and the data check.

**Before step 1:** v0.5.25 (walking routes, server checks, checker fix, manuals, proposal) is still uncommitted on your Mac. Please commit and push it first, so phase 1 shows up as its own diff.

## 8. Verification

- `python3 tests/test_route.py`: all pass.
- `python3 tests/test_hooks.py`: 219/219.
- `python3 tests/test_data_check.py`: 8/8.
- `python3 scripts/check_no_company_data.py` on the staged new files: no hits.
- `scripts/smoke_test.sh`: passes.
- Check that phase 1 changed no Uno behaviour: `git diff --stat` shows no change in `plugins/core/agents/`, `plugins/core/hooks/` or any `SKILL.md`.

## 9. Rollback

Remove the five new files and revert the small edits. Nothing else depends on them in phase 1.

## 10. Risks

| Risk | Handling |
|---|---|
| Globs miss or over-match in a real project | Per-project add-only override; Mu's `HANDOFF` in phase 2; tuned in phase 5 on a real low-risk task |
| Epsilon fires on most branches (dependency or config files) | Intended: security review stays enforced |
| Ledger grows into a log of content | Fixed reason codes and relative evidence only, enforced by tests |
| PyYAML missing or broken after a Python upgrade | Only routing stops, with a one-line fix message; hooks and edits are unaffected; the smoke test reports it |
| Phase 1 done but unused until phase 3 | Accepted. That is the cost of going phase by phase, and nothing breaks meanwhile |

## 11. What the owner approves

1. ~~D1~~ decided: YAML with PyYAML (owner installs once; hooks stay standard library).
2. D2: the C1–C4 rules go in `references/routing.md`; SKILL.md is left alone until phase 3.
3. The draft rules table in §3, with any edits you want.
4. This plan as a whole (steps, tests, version 0.5.26).
