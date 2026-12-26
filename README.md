# UNO

Personal Claude Code plugin marketplace: an AI engineering team that works under rules.
Owner: jetsadawwts. Not shared with any team or company.

UNO decides **what** may change and **how safe** it must be — registry, onboarding, zones,
autonomy levels, backlog and guard hooks. How one task gets coded is delegated to
[Superpowers](https://github.com/obra/superpowers) when it is installed.

## Contents

| Path | What |
|---|---|
| `plugins/core/skills/` | 10 skills: `go` (the short way, v0.6.0), `portfolio-scan`, `onboard`, `new-project`, `intake`, `work`, `refactor`, `release`, `incident`, `link` |
| `plugins/core/agents/` | `worker` and `advisor` (used by `/core:go`), and the 12 members (Alpha to Mu, used by `/core:work`); each member has a Responsibility section and ends every reply with HANDOFF and DELIVERABLES |
| `plugins/core/hooks/` | 11 guards: `guard_notes` (`NOTES.md` stays short and holds nothing private), `guard_zones`, `guard_plan`, `guard_git`, `guard_secrets`, `guard_infra`, `guard_danger`, `guard_browser`, `guard_lead_bash` (Uno: one plain read-only command per call), `guard_model` (the model pinned per member) and `guard_links` (linked repos are read-only); traces `trace_agents`, `trace_heartbeat`, `trace_session`, `trace_tokens`; `approve_on_prompt`, `allow_uno_scripts`, `load_notes` (NOTES.md at session start), `keep_report` (saves the reports `/core:go` closes on); `hooks.json` (which hook runs on which event); `member_scopes.json` (who may write what) |
| `plugins/core/scripts/` | `close.py` (the gate of `/core:go`), `go_plan.py` (its one-page plan), `notes.py` (`NOTES.md`), `route.py` (who a task needs, checkpoints C1–C4), `uno_routing.py` (helpers for route and ledger), `ledger.py` (one record per deliverable), `task_queue.py` (which task is first), `screen_plan.py` and `screen_steps.py` (scenarios, and the click-through screen tests of an approved plan), `doc_capture.py` (members' screenshots of the fake-data preview), `doc_check.py` (HTML user-doc check), `team_models.py` (reads the model pinned per member), `local_ai.py` (Local AI launcher), `links.py` and `link_task.py` (linked projects); installed with the plugin |
| `plugins/core/skills/work/references/` | team, routing registry (`responsibilities.yaml`) and its rules (`routing.md`) |
| `scripts/` | `approve_plan.py` (plan approval), `check_no_company_data.py` (data check), `acceptance_report.py`, `smoke_test.sh` (also `local-ai` mode), `make_sandbox.sh` (a local project for dry runs; `--web` adds a static site for capture) |
| `tools/uno-report/` | the local dashboard and manual (Rust, built from source): Dashboard, Office, Manual and Settings tabs; see its `ARCHITECTURE.md` and `SECURITY.md` |
| `docs/local-ai/` | `litellm.example.yaml`, the example LiteLLM config for Local AI |
| `docs/proposals/`, `docs/superpowers/` | design proposals, specs and plans (history; not instructions) |
| `tests/` | Python tests for hooks, scripts, skills and agents; `.githooks/pre-commit` runs the data check; CI (`.github/workflows/ci.yml`) runs all of them plus the Rust tests on every pull request and push to `main` |
| `registry/projects.example.yaml` | shape of the local project registry |
| `THIRD_PARTY.md` | third-party plugins UNO may use |
| `ONBOARDING.md` | playbook: flows, loops, install, update, rollback, Local AI, linked projects, limits |
| `CHANGELOG.md` | what changed in each version |

## Install

Real work uses one `core@uno` plugin installed from GitHub, at user scope:

```
claude plugin marketplace add https://jetsadawwts@github.com/jetsadawwts/UNO.git
claude plugin install core@uno
```

The GitHub user in the URL makes the keychain pick the right account. A change in `~/UNO/uno`
reaches your sessions only after it is committed and pushed, then `claude plugin marketplace
update uno && claude plugin update core@uno`. See "One installed UNO for daily use" in
`ONBOARDING.md`. `/plugin marketplace add ~/UNO/uno` is only for testing a local copy.

Then copy `registry/projects.example.yaml` to `registry/projects.yaml` (ignored by git).
To build the dashboard: `cargo install --path tools/uno-report --force --locked`.

## Versioning

Each change bumps `plugins/core/.claude-plugin/plugin.json`, adds a `CHANGELOG.md` entry,
and is tagged `vX.Y.Z`. Roll back with `git checkout vX.Y.Z`, then update and reinstall
`core@uno` in Claude Code (see `ONBOARDING.md`).

## Data rule

This repo holds only generic skills, agents, hooks and templates. No company names, project
details, patient data or project `.uno/` files are ever committed here.
