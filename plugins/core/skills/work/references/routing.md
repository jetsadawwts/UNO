# Routing: checkpoints, ledger and statuses

Reference for the routing registry (`responsibilities.yaml`, same folder), `route.py` and `ledger.py` (in the plugin's `scripts/` folder, `plugins/core/scripts/` in the UNO repo).
Added in v0.5.26 (phase 1 of the flow redesign, `docs/proposals/2026-11-29-agent-operational-flow.md`).
**Not used by any skill yet.** `/core:work` and the other skills start calling it in phase 3.
`route.py` and `ledger.py` need PyYAML (`python3 -m pip install --user pyyaml`); hooks do not.

## Who owns what

The table below is the registry. `tests/test_route.py` fails if it differs from `responsibilities.yaml`.
To refresh it after editing the YAML: `python3 tests/test_route.py --print-table`.

<!-- registry-table:start -->
| Rule | Member | Fires on paths | Except | Plan sections | Events | Deliverable | Needed at C4 |
|---|---|---|---|---|---|---|---|
| mu-code | Mu | `**` | `tests/**` `test/**` `**/__tests__/**` `*_test.*` `*.test.*` `*.spec.*` `test_*.py` `docs/**` `*.md` `.uno/**` `.github/**` `.claude/**` `*.tsx` `*.jsx` `*.vue` `*.svelte` `*.css` `*.scss` `**/templates/**` `*.xib` `*.storyboard` `*.xcassets/**` `**/res/layout*/**` `**/res/drawable*/**` `*Tests/**` `*Tests.swift` `*Test.swift` `**/androidTest/**` `migrations/**` `*.sql` `**/schema.*` `**/models/**` `Dockerfile*` `docker-compose*` `compose*.yml` `k8s/**` `helm/**` `*.tf` `.gitlab-ci.yml` | — | — | code change + checks run | yes |
| delta-tests | Delta | — | — | — | `step-done` | tests + per-step review of Mu's code (never of its own tests) + final verification | yes |
| gamma-ui | Gamma | `*.tsx` `*.jsx` `*.vue` `*.svelte` `*.css` `*.scss` `**/templates/**` `*.xib` `*.storyboard` `*.xcassets/**` `**/res/layout*/**` `**/res/drawable*/**` | — | `UI design` | — | design proposal, UI build, BEFORE/AFTER | yes |
| epsilon-security | Epsilon | `**/auth/**` `*auth*` `package.json` `*.lock` `Cargo.toml` `requirements*.txt` `pyproject.toml` `go.mod` `**/config/**` `*logging*` | — | — | `branch-ready` | security verdict | yes |
| kappa-migration | Kappa | `migrations/**` `*.sql` `**/schema.*` `**/models/**` | — | — | — | migration up/down/up evidence | yes |
| iota-infra | Iota | `Dockerfile*` `docker-compose*` `compose*.yml` `k8s/**` `helm/**` `*.tf` `.github/workflows/**` `.gitlab-ci.yml` | — | — | — | validated config + owner command list | yes |
| theta-docs | Theta | `*.tsx` `*.jsx` `*.vue` `*.svelte` `*.css` `*.scss` `**/templates/**` `**/routes/**` `**/cli/**` `*settings*` `.env.example` `README*` `docs/**` | — | — | — | user docs (HTML) / developer docs (Markdown) | yes |
| lambda-review | Lambda | — | — | — | `branch-ready` | branch review verdict, including test quality | yes |
| lambda-adr | Lambda | — | — | — | `new-module` | ADR | no |
| beta-evidence | Beta | — | — | — | `request` | findings with file:line | no |
| alpha-spec | Alpha | — | — | — | `request` | spec + proposed tasks | no |
| zeta-release | Zeta | — | — | — | `release` | release notes, rollback | yes |
| eta-incident | Eta | — | — | — | `incident` | incident record | yes |
<!-- registry-table:end -->

A rule fires when **any** of its paths, plan sections or events matches, and the file is not in `Except`.
Uno is in no rule: Uno orchestrates and owns no deliverable.

### How paths match

- A pattern without `/` matches the file name at any depth: `*.sql` matches `db/v2/001.sql`.
- A pattern with `/` matches the path from the repo root: `docs/**` matches `docs/a/b.md`, not `src/docs/x`.
- `**` spans any number of folders, including none.
- Paths only. A flag or route added inside a file that matches no rule is missed here; Mu reports it with `HANDOFF Theta` (checkpoint C3).

### Events

| Event | Raised by |
|---|---|
| `request` | a new request or bug report reaches Uno (C1) |
| `step-done` | Mu returns a finished plan step (C2) |
| `branch-ready` | all plan steps are done, before the PR (C4) |
| `release` | `/core:release` |
| `incident` | `/core:incident` |
| `new-module` | `route.py` sees a new top-level folder, a file type the base branch did not have, or a new dependency manifest |

### Per-project additions

A project may keep `.uno/responsibilities.yaml` with extra globs for existing rules:

```yaml
version: 1
add:
  gamma-ui: ["web/views/**"]
  kappa-migration: ["db/changes/**"]
```

It may only add paths. It cannot remove a rule, change `Except`, or add an owner, so no project can switch off Epsilon or Lambda.

## Checkpoints

| Checkpoint | When | Input | Result |
|---|---|---|---|
| C1 Plan | while the plan is written | the plan (or request) and Beta's file list | members and deliverables to put in the plan |
| C2 Step | after each finished step | `git diff --name-only <step base>..HEAD` | owners triggered by what really changed |
| C3 Handoff | a member returns `HANDOFF` lines | the lines | new ledger items; out of plan → PLAN CHANGE |
| C4 Close | before the PR | the whole branch diff and the ledger | pass, pass with reasons, or blocked |

- **No duplicates.** A rule that already has an `open` or `in-progress` item is skipped. At C2 a rule whose items are all `done` is skipped too (`already done`), unless it has `repeat: per-step` (Delta reviews every step). C3 still dispatches a done member when a HANDOFF asks for new in-plan work.
- **C4 only checks.** It dispatches nobody; members it matches appear under `skip` (`close check only`) or `plan_change`.
- **No silent scope growth.** At C2 and C3 a match that the approved plan does not list becomes a PLAN CHANGE for the owner, never a dispatch.
- `route.py` only reads: git, the registry, the plan and the ledger. It writes nothing and makes no network calls.

**Mode docs (v0.5.64).** With `- Mode: docs` in the plan's header only `theta-docs` (for every changed document) and `epsilon-security` are needed at C1, C2 and C4. C1 refuses the plan, and C4 blocks, when a file is not documentation (`*.md`; `.html`, `.txt` and images under `docs/`), is an instruction file for agents, sits in a dot folder, or is in a `review` or `forbidden` zone.

**Safe because (v0.5.65).** On a critical task C1 needs `## Safe because` with `- Fact:` and `- Proof:`, and C4 needs `SAFE: PASS` in `delta-verify.md` for the last commit. `SAFE: PASS` in `hand-checks.md` (the owner accepts it unproven) closes with a reason, but never over Delta's `SAFE: FAIL`. A plan approved before v0.5.65 has no section and closes as before.

**C4 exit codes:** `0` every required item `done` · `2` some items `conditionally-complete` or `incomplete`, each with a reason (PR may open with `review: careful` and lists them) · `1` blocked (an item still `open`/`in-progress`, or a reason missing) · `3` bad input (one line, no traceback).

## Ledger

One file per task: `.uno/tasks/<T#>/ledger.json`, written only by `scripts/ledger.py` (tmp file + rename).

| Status | Meaning | Allowed next |
|---|---|---|
| `open` | routed, not started | `in-progress`; `dropped` only through an approved plan change, or right after approval when the approved plan marks it not needed (`--reason out-of-scope --plan-change-approved`) |
| `in-progress` | a member is on it | `done`, `conditionally-complete`, `incomplete` |
| `done` | finished, with evidence | — (final) |
| `conditionally-complete` | finished in part, e.g. text without screenshots | `in-progress` (retry) |
| `incomplete` | not finished | `in-progress` (retry) |
| `dropped` | removed by an approved plan change | — (final) |

- `done` needs at least one evidence entry, and every evidence name must exist: a file in `.uno/evidence/<T#>/`, a file in the repo (such as the source file Mu changed), or `reply` when the member's reply is the deliverable. Every other final status needs a reason.
- A rule with `done_when: verify` (Delta's `delta-tests`) is `done` only with an evidence name containing `verify`; before that it stays `in-progress`, and `conditionally-complete`/`incomplete` need the reason `owner-skipped`.
- **Reason codes** (no free text): `no-preview`, `no-browser`, `login-needed`, `needs-hand-check`, `owner-skipped`, `blocked-by-zone`, `out-of-scope`, `other`.
- **Evidence** is a name relative to the task's evidence folder or the repo (`.uno/evidence/<T#>/`, or `~/UNO/data/<project>/evidence/<T#>/` for user-doc shots). Absolute paths and `..` are refused.
- **Never stored:** prompts, member answers, commands, file contents or changed-file lists. A rule id says why an item exists.
