# uno-report architecture

Ports & Adapters (hexagonal). The core knows nothing about files, `lsof`, HTML or HTTP; the
outside world plugs in through traits. Cargo enforces the direction: a crate cannot use what
it does not depend on.

```
                 ┌──────────── root package `uno-report` (src/main.rs) ────────────┐
                 │  CLI (clap) · picks adapters · test seams UNO_REPORT_FAKE_*    │
                 └──────┬──────────────┬───────────────┬──────────────┬───────────┘
                        ▼              ▼               ▼              ▼
                  adapters-fs     adapters-os     adapters-web    adapters-file
                  ~/UNO/data      date            views, server   write HTML file
                        │              │               │
                        └──────► app (ports + use cases) ◄┘
                                       │
                                       ▼
                                    domain
```

| Crate | Owns | Depends on |
|---|---|---|
| `domain` | `Project`, `Task`, `Deliverable` (ledger item: task, id, rule, status, reason), `AuditRecord`, `Event`/`EventKind`, counting rules (`Project::apply`, `finish`), agent names, `open_sessions`, `parse_time` | std only |
| `app` | ports `ProjectStore`, `ManualSource`, `SessionProbe`, `Clock`, `ChangeFeed`; use cases `build_dashboard`, `signature`, `Watch` | `domain` |
| `adapters-fs` | `FsStore` (project folders, `audit.log`, `tasks.md`, `tasks/<task>/ledger.json`, `heartbeat/*.json`, `office.log`, `server-checks.json`), `check_targets` / `read_checks` / `write_checks` (server checks from `project-profile.md`), `FsManual`, `manual_stamp`, parsers, `FsChangeFeed` (notify), `AuditSessions` (open sessions from audit events) | `app`, `domain`, `serde_json`, `notify` |
| `adapters-os` | `SystemClock` | `app` |
| `adapters-web` | `render_page`, `PageMode`, `manual_html`, `office` (Office tab: data pane and page frame; art in `assets/office/`, people and walking in `JS`), `render_panes`, `diff_message`, charts, CSS/JS, `Server` (axum: 127.0.0.1, Host check, GET only, `/ws`) | `app`, `domain`, `pulldown-cmark`, `serde_json`, `tokio`, `axum` |
| `adapters-file` | `write_atomic` | std only |
| root | `Cli`, wiring, `LocalClock`/`LocalSessions` (honour `UNO_REPORT_FAKE_NOW` / `UNO_REPORT_FAKE_SESSIONS`), watcher thread, tokio runtime for `--serve` | all of the above, `clap`, `tokio` |

## Live updates (`--serve`)
```
FsChangeFeed (notify, 300 ms debounce) ──┐
every 5 s (session expiry) ──────────────┴─► Watch::step → new signature ─► tokio watch channel
                                                                                │
browser ◄── /ws: {"sig","panes":{changed only},"meta"} or {"sig","reload":true} ◄┘ per socket
```
- Panes: `psel` (picker options), `all`, `p0`…, `ofc-data` (Office data), `manual`. Each socket remembers what it last sent and sends only the panes whose HTML changed; a different set of panes (project added or removed) sends `reload`.
- The page swaps panes in place, keeping the selected project, language and open sections. If the socket drops it polls `/version` and reconnects after 1, 2, 4 … 30 s. Header: Live / Polling / Disconnected.
- Reads are not changes: the watcher ignores `Access` events (rendering opens every file), `uno-report.html`, `*.tmp` and `trash/`.
- Safety: 127.0.0.1 only; Host checked on every route; `/ws` refuses a foreign `Origin`; at most 8 sockets; the server never acts on what the browser sends.
- `tests/e2e_live.py` (Playwright, run by hand) checks the whole loop.

## Open sessions
UNO's `trace_session.py` hook writes `session-start` / `session-end` to the project's `audit.log`, and every hook event carries the session id. `trace_heartbeat.py` also overwrites `heartbeat/<session>.json` (main thread, Uno) and, since v0.5.22, `heartbeat/<session>.<agent_id>.json` for each running subagent on every state change (state, since, tool, agent type, task id from the branch name); SubagentStop, or the main thread's PostToolUse of a waited-for Agent call, removes a subagent's file and SessionEnd removes them all; the same hook appends each subagent step to `office.log` (action `office`: start, tool, stop, return), which `FsStore` reads into `Project::steps` and `domain::handoffs` matches to Uno's agent calls (`Project::calls`) for the hand-off timeline; `FsStore` reads these with the audit records (action `heartbeat`). They feed the session count, the activity card (`Project::activity`) and its live lines (`Project::live`, one per heartbeat file, dropped after that session's `session-end`), never counts or the feed. The page counts each line's duration itself and hides lines older than 30 minutes. The Office tab (since v0.5.22) renders only data in the `ofc-data` pane (each member's newest live line, agent calls from `audit.log`, the `tasks.md` status of task ids seen in lines); the page script seats a member only while it works or receives a hand-off, keeps Uno in his office while any session is open (an `s` entry carries the open-session count), walks everyone else between lounge spots (decoration only), and walks Uno to a member's desk for each hand-off; since v0.5.24 it also lists the projects (`p` entries, same `p0`… ids as the Dashboard picker) for the chips, filters and groups the side panels by project, and keeps the chosen project in step with the picker and fills the panels, so live updates never restart the scene. Each heartbeat also carries the hook's plugin version, shown on its line and flagged when it differs from the binary's. Since v0.5.22 the guards' `allowed` / `blocked` lines carry `name` (`uno` or the member's agent type); `Project::apply` puts that member on `EventKind::Edited` and `EventKind::Blocked` for the feed (empty for older lines, which then name no one). Session start and end are not activity. A session counts as open when its latest event is not `session-end` and is at most 30 minutes old (`SESSION_IDLE_SECS`: Claude Code can exit without running SessionEnd). uno-report does not look at other processes on the machine.

## Rules
- `domain` and `app` never do I/O. Anything that touches the machine is an adapter.
- Adapters never depend on each other; only the root wires them.
- Text for people (English and Thai) is made in `adapters-web`; `domain` stores what happened (`EventKind`).

## Adding an adapter
1. Implement the port from `app::ports` in a new `crates/adapters-<name>` (depend on `app`, `domain`).
2. Test its parsing with plain strings, not the real machine.
3. Choose it in `src/main.rs`.

## Build
- One version with the plugin: `[workspace.package] version` here must equal `plugins/core/.claude-plugin/plugin.json` (`tests/version.rs`). After changing it run `cargo update -w --offline` for `Cargo.lock`.
- Rust 1.91 or newer (`rust-version` in `Cargo.toml`). Install with `cargo install --path tools/uno-report --force --locked` so `Cargo.lock` is used.

## Tests
- `cargo test --workspace` — unit tests per crate, `tests/golden.rs` (page and `--help`
  byte-identical to v0.5.12 for the fixtures in `tests/fixtures/data`), `tests/cli.rs`.
- Fixtures use invented names only (`alpha` and `beta` also have ledgers since v0.5.39). A golden change must be deliberate: regenerate with `UNO_GOLDEN_WRITE=1 cargo test --test golden golden_file_output_matches` (noted in `tests/golden.rs`) and review the diff.

## Server checks and walking routes (v0.5.25)

- `uno-report --serve` starts a thread (`spawn_server_checks` in `src/main.rs`): every 60 s it asks `adapters_fs::check_targets` for each project's hosts (`## Preview` → `- Health:`, else `- Allowed hosts:`), calls `adapters_os::reachable` (TCP connect, 5 s, nothing sent) in parallel, and rewrites `<project>/server-checks.json` only when a host goes up or down. `FsStore` reads it as `server-check` records; `Project::apply` keeps the latest per host in `Project::checks` (no count changes); the change watcher refreshes the page. The Office pane lists failing hosts as `x` entries.
- The Office scene's walk graph (`walk.nodes`, `walk.edges`, `walk.spots`), the blocked areas (`blocked`) and the desk footprint live in `assets/office/layout.json`; the page script only reads them. `office::tests::walking_routes_avoid_furniture_and_reach_every_seat` checks every plain edge against every blocked polygon and desk footprint and that every seat and spot is reachable. `office::tests::walkers_bodies_do_not_overlap_furniture_in_front_of_them` (v0.5.41) checks the whole body (28 × 50 px, plus 4 px each side) along every plain edge against blocked areas that reach below the feet; areas listed in `occluders` are skipped, because the page draws a clipped copy of the floor over them at the area's lowest y, in front of anyone behind. `tests/e2e_office.py` (by hand, needs Python Playwright) watches the Office tab and fails on script errors, two people standing on each other for 2 s, or feet inside a wall.
