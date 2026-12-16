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
| `domain` | `Project`, `Task`, `AuditRecord`, `Event`/`EventKind`, counting rules (`Project::apply`, `finish`), agent names, `open_sessions`, `parse_time`; `settings` (the Settings rules: `Snapshot`, `Change`, `validate`, the line-level editors for the registry, `## Preview` and zones, protected lines) and `totp` (RFC 6238 codes, base32, `otpauth_uri`, `sha256_hex`) | `hmac`, `sha1`, `sha2` (no I/O) |
| `app` | ports `ProjectStore`, `ManualSource`, `SessionProbe`, `Clock`, `ChangeFeed`, `SettingsStore`, `AuthVault`; use cases `build_dashboard`, `signature`, `Watch`, `apply_changes` (all-or-nothing save) | `domain` |
| `adapters-fs` | `FsStore` (project folders, `audit.log`, `tasks.md`, `heartbeat/*.json`, `office.log`, `tokens.log`, `server-checks.json`), `check_targets` / `read_checks` / `write_checks` (server checks from `project-profile.md`), `FsManual`, `manual_stamp`, parsers, `FsChangeFeed` (notify), `AuditSessions` (open sessions from audit events), `FsSettings` (the `SettingsStore`: the fixed list of files, `.bak`, `settings.json`, `settings-history.log`) | `app`, `domain`, `serde_json`, `notify` |
| `adapters-os` | `SystemClock`, `OsVault` (the `AuthVault`: macOS Keychain item `uno-report`, or `<data>/.auth/totp` with the file backend / off macOS; recovery hashes in `<data>/.auth/recovery`), `--setup-auth` pairing | `app` |
| `adapters-web` | `render_page`, `PageMode`, overview (`home.rs`: needs attention, cross-project queue, four numbers, project cards; one block per project filter), project page (`project_page.rs`: Tasks and Stats tabs), Stats tab (`stats.rs`), `manual_html`, `office` (Office tab: data pane and page frame; art in `assets/office/`, people and walking in `JS`), `render_panes`, `diff_message`, charts, CSS/JS, `Server` (axum: 127.0.0.1, Host check, GET pages and `/ws`, `/api/*` POSTs), Settings tab (`settings_view.rs`), `api.rs`, `auth.rs` (unlock state) | `app`, `domain`, `pulldown-cmark`, `serde_json`, `tokio`, `axum` |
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
- Safety: 127.0.0.1 only; Host checked on every route; `/ws` refuses a foreign `Origin`; at most 8 sockets; the live feed never acts on what the browser sends (the only writes are the `/api` POSTs of the Settings tab, below).
- `tests/e2e_live.py` (Playwright, run by hand) checks the whole loop.

## Settings tab (v0.5.50)
The Settings tab edits UNO's own config after a Google Authenticator unlock. Display needs no unlock.

- **Ports** (`app::ports`): `SettingsStore` (`snapshot` → settings plus the sha256 of each file as read, `read`, `write(file, old_rev, text)`, `log`, `history`, `auto_lock_minutes`) and `AuthVault` (`secret`, `recovery_hashes`, `burn_recovery`). Adapters: `FsSettings` (adapters-fs) and `OsVault` (adapters-os). The rules live in `domain::settings`, codes in `domain::totp`; neither does I/O.
- **Files** (the whole list; anything else is refused): `<uno>/registry/projects.yaml`, each project's profile (`## Preview` only) and `.uno/zones` (through its data folder), `<data>/settings.json` (auto-lock) and `<data>/settings-history.log`. `--uno DIR` (default `~/UNO/uno`) points at the plugin folder that holds the registry. The fifth file, `<data>/team-models.json` (v0.5.51, below), is edited from the Team section.
- **Write path:** browser → `api.rs::post_settings` (checks below) → `app::apply_changes` → `FsSettings::write`. `apply_changes` validates the whole set (`domain::validate`; every message in English and Thai), compares each touched file's sha256 with the `revs` the page sent (stale → 409, nothing written), edits each file once in memory, writes each file once, and rolls earlier files back if a later write fails. `FsSettings::write` re-reads the file, compares the rev again, keeps the old text in `<file>.bak` and renames a temp file from the same folder over it. One history line per change goes to `settings-history.log` (never a code). A save bumps the change signal, so open pages refresh.
- **Auth state** (`adapters-web/auth.rs`): sessions (cookie, expiry) in memory per process; the failure count, the pause and the newest accepted TOTP step behind the `AuthStateStore` port (`FileAuthState` in adapters-os: `<vault>/state.json`, 0600, read-modify-written under an exclusive `flock`, shared by every process and kept across restarts; `MemoryAuthState` in tests). The file carries `mac` = HMAC-SHA256(HMAC-SHA256(secret, "uno-report state v1"), canonical JSON of the other fields); an invalid or missing mac counts as a 24 h pause, and `--setup-auth` writes a signed fresh state. During a pause 6-digit codes get 429 unchecked; a valid recovery code still unlocks and resets the counters. A 6-digit code is accepted once (the current and the previous 30-second step are tried; a step at or before the newest accepted one never works again); a recovery code is checked against the SHA-256 list and burned (`AuthVault::burn_recovery`). 5 wrong codes in a row pause everyone for 5 minutes; each next pause doubles, up to 24 h; only a success resets it. Auto-lock is 5, 10 or 30 minutes (default 10).
- **Routes:** `GET /api/settings` (snapshot, revs, `unlocked`, `remaining`, history, auto-lock; no unlock needed), `POST /api/unlock` (`{code}` → cookie `uno_s`, HttpOnly, SameSite=Strict), `POST /api/lock`, `POST /api/settings` (`{changes, revs, auto_lock?}`). Existing: `/`, `/version`, `/ws`.
- **Check order** for every `/api` POST: Host (middleware, all routes) → body size (64 KB; 413 from the declared length or while reading) → `Origin` is `http://localhost:<port>` or `http://127.0.0.1:<port>` → `X-UNO-Token` equals the per-run token (constant-time; the page gets it when served) → `Content-Type: application/json` → the route; saving also needs a live session cookie (checked again inside the blocking task). Any failure is 403 and nothing is written.
- **Secret storage:** the vault folder is fixed, `<passwd home>/UNO/data/.auth` (home from `getpwuid`, never `$HOME` or `--data`). On macOS the TOTP secret and the recovery hashes are in the Keychain (service `uno-report`, accounts `totp` and `recovery`); elsewhere `totp` and `recovery` files (0600 in a 0700 folder). `--serve` makes Settings writable only when `--data` and `--uno` canonicalize to `<passwd home>/UNO/data` and `<passwd home>/UNO/uno` (`Server::writable`); otherwise unlock and save answer 403 `not-default-folders`. `--setup-auth` refuses when recovery hashes or `state.json` exist without the secret. The `core` plugin's `guard_secrets.py` denies `~/UNO/data/.auth/**` to the Read tool and to Bash in every project. `--setup-auth` needs a terminal (stdin and stdout), shows the QR and the 10 recovery codes once, and re-pairing needs the old pairing (a code or a recovery code).

## Team models (v0.5.51)
- **Fifth settings file:** `<passwd home>/UNO/data/team-models.json`, `{"version": 1, "members": {"<agent id>": "inherit|opus|sonnet|haiku"}}`; the UI value `auto` removes the member. It goes through the same path as the other four: domain editor and rules in `domain::settings` → `app::apply_changes` → `FsSettings::write` (rev check, `.bak`, history line, atomic O_NOFOLLOW write; a missing file is created 0600 on the first pin; removing the last pin leaves an empty `members` map). Unreadable or wrong-shape files read as "everyone auto" and raise a Settings warning and one dashboard Needs-you item; bad entries inside a good file are dropped.
- **Plugin side (`plugins/core`):** `scripts/team_models.py` is the one reader (explicit path argument; default is the passwd home, never `$HOME`) and a CLI that prints the pin or `auto`. `hooks/guard_model.py` (PreToolUse `Task|Agent`) applies the pin rule (alias: `model` must equal it; `inherit`: `model` must be absent or empty, the literal `inherit` is tolerated; the Agent tool takes aliases only), denies with exit 2 and an EN + TH reason, logs to `.uno/audit.log`, and allows on any error. `trace_tokens.expected_model` order: owner alias pin (through `ANTHROPIC_DEFAULT_<ALIAS>_MODEL`; an `inherit` pin skips it), agent file `model:`, `CLAUDE_CODE_SUBAGENT_MODEL`, Uno's model. Mu's agent file has no `model:`. A top-level `version` that is present and not 1 is a newer file: `domain::team_is_newer` flags it (`Snapshot.team_newer`), `edit_team` refuses to edit it, Settings shows it read-only (`data-locked` selects), and `team_models.load` returns `({}, True)`. `FsStore::stamp` includes `<data>/team-models.json`, so hand edits reach the open page; `load` never raises. `skills/work/SKILL.md` reads the pin before each member call.
- **Parity:** a file written by the Rust editor is the fixture `tools/uno-report/tests/fixtures/team-models.json`, which `test_team_models.py` reads with the Python reader, so the two cannot drift. Same-user limit: an agent running as the owner can edit the file directly.

## Open sessions
UNO's `trace_session.py` hook writes `session-start` / `session-end` to the project's `audit.log`, and every hook event carries the session id. `trace_heartbeat.py` also overwrites `heartbeat/<session>.json` (main thread, Uno) and, since v0.5.22, `heartbeat/<session>.<agent_id>.json` for each running subagent on every state change (state, since, tool, agent type, task id from the branch name); SubagentStop, or the main thread's PostToolUse of a waited-for Agent call, removes a subagent's file and SessionEnd removes them all; the same hook appends each subagent step to `office.log` (action `office`: start, tool, stop, return), which `FsStore` reads into `Project::steps` and `domain::handoffs` matches to Uno's agent calls (`Project::calls`) for the hand-off timeline; `FsStore` reads these with the audit records (action `heartbeat`). They feed the session count, the activity card (`Project::activity`) and its live lines (`Project::live`, one per heartbeat file, dropped after that session's `session-end`), never counts or the feed. The page counts each line's duration itself and hides lines older than 30 minutes. The Office tab (since v0.5.22) renders only data in the `ofc-data` pane (each member's newest live line, agent calls from `audit.log`, the `tasks.md` status of task ids seen in lines); the page script seats a member only while it works or receives a hand-off, keeps Uno in his office while any session is open (an `s` entry carries the open-session count), walks everyone else between lounge spots (decoration only), and walks Uno to a member's desk for each hand-off; since v0.5.24 it also lists the projects (`p` entries, same `p0`… ids as the Dashboard picker) for the chips, filters and groups the side panels by project, and keeps the chosen project in step with the picker and fills the panels, so live updates never restart the scene. Since v0.5.44 `trace_tokens.py` (Stop, SubagentStop) appends one line of token counts per stop to `tokens.log` (action `tokens`; `AuditRecord::tokens` = input, output, cache read, cache write); `Project::apply` adds them into `Project::tokens`, `tokens_by_member` and `tokens_by_day` and returns without creating an event or changing any count; the overview and project page show a "Tokens used" tile (input + cache write + output, with the cache's share of the input) and two charts only when there is data. Each heartbeat also carries the hook's plugin version, shown on its line and flagged when it differs from the binary's. Since v0.5.22 the guards' `allowed` / `blocked` lines carry `name` (`uno` or the member's agent type); `Project::apply` puts that member on `EventKind::Edited` and `EventKind::Blocked` for the feed (empty for older lines, which then name no one). Session start and end are not activity. A session counts as open when its latest event is not `session-end` and is at most 30 minutes old (`SESSION_IDLE_SECS`: Claude Code can exit without running SessionEnd). uno-report does not look at other processes on the machine.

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
- Fixtures use invented names only. A golden change must be deliberate: regenerate with the
  command in `tests/golden.rs` and review the diff.

## Server checks and walking routes (v0.5.25)

- `uno-report --serve` starts a thread (`spawn_server_checks` in `src/main.rs`): every 60 s it asks `adapters_fs::check_targets` for each project's hosts (`## Preview` → `- Health:`, else `- Allowed hosts:`), calls `adapters_os::reachable` (TCP connect, 5 s, nothing sent) in parallel, and rewrites `<project>/server-checks.json` only when a host goes up or down. `FsStore` reads it as `server-check` records; `Project::apply` keeps the latest per host in `Project::checks` (no count changes); the change watcher refreshes the page. The Office pane lists failing hosts as `x` entries.
- The Office scene's walk graph (`walk.nodes`, `walk.edges`, `walk.spots`), the blocked areas (`blocked`) and the desk footprint live in `assets/office/layout.json`; the page script only reads them. `office::tests::walking_routes_avoid_furniture_and_reach_every_seat` checks every plain edge against every blocked polygon and desk footprint and that every seat and spot is reachable.
