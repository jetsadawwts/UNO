# Project profile: <project-name>

> Tags: `[seen]` read in code · `[inferred]` deduced · `[unknown]` needs a human · `[confirmed]` verified by owner
> Tier: <open | internal | sensitive> · Review: <self | second-reviewer> · Owner: <name> · UNO release: <vX.Y> · Last reviewed: <YYYY-MM-DD>

## 0. Purpose
- What the system does, for whom:
- Critical user flows (top 3):
- Known pain points (from issues, commits, owner):

## 1. Architecture
- Style (monolith / services / desktop app / scripts):
- Main modules and what each owns:

| Module | Path | Responsibility | Has tests | Notes |
|---|---|---|---|---|

- Entry points (web routes, CLI, jobs, services):

## 2. Conventions actually used
- Language/framework versions:
- Folder and naming conventions:
- Error handling and logging pattern:
- Patterns to follow / patterns to avoid:

## Stack
<!-- One row per part of the system. /core:work, Delta and the smoke check use these commands, whatever the language. -->
| Part | Path | Language / framework | Install from lock | Build | Test | Lint / format | Run locally |
|---|---|---|---|---|---|---|---|
| e.g. web | `/` | TypeScript, React (Vite) | `npm ci` | `npm run build` | `npm test` | `npm run lint` | `npm run dev` |
| e.g. api | `api/` | Rust (axum) | `cargo fetch` | `cargo build` | `cargo test` | `cargo clippy && cargo fmt --check` | `cargo run` |

## Ignore check
<!-- From onboard Phase 1. Paths only; never the content of a secret file. -->
- Tracked but ignored: <`git ls-files -ci --exclude-per-directory=.gitignore`, or "none">
- Tracked, should be ignored: <path — why, [seen] or [inferred]>
- Missing patterns: <pattern — which Stack row needs it>

## Infra
<!-- Read by the guard_infra hook. Agents may build, lint, render (helm template, kustomize build),
     validate and dry-run anything, but may CHANGE only these local targets. -->
- Container build: <e.g. docker build -t app:dev . | none>
- Local clusters: kind-kind, minikube, docker-desktop   <!-- kube contexts agents may apply to -->
- Local services: <e.g. docker compose -f compose.dev.yml up -d (Kafka, Postgres for tests) | none>
- Shared / production systems (never touched by agents): <clusters, registries, Kafka brokers, cloud accounts>

## 3. Build, run, deploy
- Install:
- Run locally:
- Test:
- Lint / format:
- Environments (dev / test / prod) and how deploys happen:

## 4. Data and integrations
| System | Direction | Protocol | Where in code | Owner |
|---|---|---|---|---|

- Databases and main tables:
- Scheduled jobs:

## 5. Security and sensitive data
- Where personal/sensitive data enters, is stored, leaves (paths only, never sample values):
- Auth and access control model:
- Secrets handling (any found in repo → list path, rotate):
- Sensitive fields that appear in logs:
- Compliance notes (e.g. PDPA, company or client policy):

## 6. Quality
- Test types present and how to run:
- Rough coverage and untested critical areas:
- Flaky or slow areas:

## 7. Operations
- CI/CD:
- Monitoring / alerts:
- Recent incidents:

## 8. Zones (summary — machine version in `.uno/zones`)
- forbidden:
- review (Security sign-off):
- normal: everything else

## 9. Risks (top 5)
| # | Risk | Impact | Evidence | Suggested first step |
|---|---|---|---|---|

## 10. Open questions for the owner
- [ ]

## Preview
<!-- How UNO may run and look at the app. Leave "Data: none" until the owner confirms the data is fake.
     The guard_browser hook and scripts/doc_capture.py read these lines: screens are opened only on
     localhost and "Allowed hosts", and only when Data is "fake". Members capture with doc_capture.py. -->
- Run: <e.g. `npm run dev:uat` — local app against the UAT API; members start it only with doc_capture.py --start; `none` = no preview>
- URL: <e.g. http://localhost:5173/log>
- Main pages: <paths the smoke check opens (doc_capture.py --smoke), e.g. /log/opd, /chat?hn=TEST001 — real paths with fake test values, no <…> left>
- Allowed hosts: <UAT host(s) the local app or tests may open, comma separated; never production>
- Health: <optional: URL or host:port uno-report --serve checks every minute; default: the Allowed hosts>
- User docs: <folder for user-facing guides Theta writes, e.g. docs/user-guide/ (the project's own folder if it has one)>
- Data: none   <!-- none | fake. "fake" only after the owner confirms every record is test data -->
- Interact: none   <!-- none | allowed. Clicking can write data: only the owner sets "allowed", after checking that the app, its proxy and its config talk to a test backend only -->
- Confirmed by: <owner, date>
- Login: capture never signs in: a page with a password field stops with login-needed; never type or store passwords

## Display rules for sensitive fields
<!-- Project-specific rules Gamma and Epsilon must follow, e.g. "HN always shown in full, never truncated";
     "amounts always with currency and 2 decimals"; "employee ID masked except last 4". Leave empty if none. -->
