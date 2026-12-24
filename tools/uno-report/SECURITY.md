# uno-report — what it does on this machine

For IT / security review, and for anti-malware alerts. Applies from UNO v0.5.17; updated for v0.5.56.

## Summary
`uno-report` is a local dashboard built from source in this repository (`cargo install --path tools/uno-report --locked`). It reads UNO's own log and task files under `~/UNO/data`, writes one HTML file there, and can serve that page on `127.0.0.1` only. It has no code that sends data off the machine. Since v0.5.25, `--serve` opens a TCP connection to each host a project profile lists, as a server check (nothing is sent or read). Since v0.5.52, `--serve` can also edit UNO's own config files from the Settings tab, but only after a Google Authenticator unlock and only in the default folders (see "Settings writes"). The Manual and Settings tabs make no network calls.

## What it reads
- `~/UNO/data/<project>/audit.log`, `tasks.md`, `heartbeat/*.json` and, since v0.5.22, `office.log` (written by UNO's Claude Code hooks), `~/UNO/data/manual.md` and `manual.th.md`.
- Since v0.5.25, with `--serve`: the `## Preview` section of `~/UNO/data/<project>/project-profile.md` (only its `- Health:` and `- Allowed hosts:` lines are used) and its own `server-checks.json`.
- Since v0.5.54, `~/UNO/uno/registry/projects.yaml` (path from `--uno`): each project's `linked:` line, for the "Works with" card and cross-project waits. The `.uno/links.json` cache is not read.
- Since v0.5.39, `~/UNO/data/<project>/tasks/<T#>/ledger.json` (deliverables and their status).
- Since v0.5.53, `~/UNO/data/team-models.json` (the model pinned per team member; names only, no key). Since v0.5.55 it may also hold `local_fallback` and `context_tokens`.
- Since v0.5.55, `~/UNO/data/local-ai-state.json`, read-only: whether Local AI is up, the model names LiteLLM lists and whether each can use tools (a plain file of at most 256 KB, never a link). It holds no key and no address. The dashboard never reads the LiteLLM master key (`~/UNO/litellm/master.key`) and never contacts LiteLLM or Ollama.
- Since v0.5.52, for Settings (read for display, no unlock needed): the Settings files listed under "Settings writes", `settings.json`, and the last lines of `settings-history.log`.
- Since v0.5.52, the unlock secrets (see "Unlock vault"). They are used only to check a code; the secret is never sent to the page.
- Nothing else: no browser profiles, cookies, SSH or cloud credentials. Environment: `HOME`, two `UNO_REPORT_FAKE_*` test variables, and the home folder from the user database (`getpwuid`) for the vault and the default folders.

## What it writes
- `~/UNO/data/uno-report.html` (via `uno-report.html.tmp`, then rename).
- Since v0.5.25, with `--serve`: `~/UNO/data/<project>/server-checks.json` (via `.server-checks.json.tmp`, then rename), one line per host: host or URL as written in the profile, up or down, since when and the latest check time. Rewritten only when a host goes up or down. Nothing else.
- Since v0.5.52, Settings writes (below), `<data>/.auth/state.json` (unlock counters) and `<data>/.auth/` files from `--setup-auth`.
- Since v0.5.22 the page embeds the Office tab art (WebP files in `assets/office/`, built into the binary, inlined as `data:` URLs); the page loads nothing from outside.

## Settings writes (since v0.5.52)
Only from the Settings tab, only after the unlock, and only when `--data` and `--uno` are the default folders (`~/UNO/data`, `~/UNO/uno`); otherwise saving answers 403. The list of files is fixed; any other path is refused:
- `~/UNO/uno/registry/projects.yaml` (a project's registry fields; `linked:` is refused, it is set only by `/core:link`).
- `~/UNO/data/<project>/project-profile.md`: only the `## Preview` section (Health and Allowed hosts lines, test hosts only).
- `~/UNO/data/<project>/zones`.
- `~/UNO/data/settings.json` (auto-lock minutes).
- `~/UNO/data/team-models.json` (model per member, since v0.5.53; Local AI name, fallback and context size, since v0.5.55). Created with mode 0600 on the first pin.
- `~/UNO/data/settings-history.log`: one line per change (time and what changed; never a code, secret or file content).

How a write is done: the file is read again and its sha256 must equal the one the page was built from (changed meanwhile: refused, nothing written); the old text is kept in `<file>.bak`; the new text goes to a temp file in the same folder and is renamed over it; a symlink is refused. A save with several files is all or nothing (earlier files are put back if a later write fails). Every POST must pass the Host, Origin, per-run token, content-type and session-cookie checks (body limit 64 KB).

## Unlock vault (since v0.5.52)
- `uno-report --setup-auth` (needs a terminal) makes a TOTP secret and 10 recovery codes. On macOS the secret and the recovery hashes are stored in the Keychain (service `uno-report`, accounts `totp` and `recovery`) through the `keyring` crate; elsewhere in `~/UNO/data/.auth/totp` and `recovery` (mode 0600, folder 0700). Only hashes of recovery codes are stored. The QR code and the recovery codes are shown once in the terminal.
- `~/UNO/data/.auth/state.json` (0600, locked with `flock`) holds the failure count, the pause and the newest accepted code step, signed with an HMAC so a hand edit counts as a 24 h pause.
- The plugin's `guard_secrets.py` denies reads of `~/UNO/data/.auth/**` by Claude Code in every project. A process running as you can still read the files: same-user limit.
- The unlock session is a cookie (`HttpOnly`, `SameSite=Strict`) kept in memory; auto-lock is 5, 10 or 30 minutes.

## Processes it starts
- `date` (local time for the page header) and, only with `--open`, `open <file or http://localhost:PORT/>`.
- Since v0.5.52, only with `--setup-auth`: `git config user.name` (the name shown in the Authenticator entry; `owner` if empty).
- Since v0.5.52 a small amount of `unsafe` code in `adapters-os`: `getpwuid_r` (home folder) and `flock` (the state file lock).
- Since v0.5.17 it no longer runs `lsof` or `ps`; open Claude Code sessions are counted from UNO's hook events in `audit.log` and, since v0.5.19, `heartbeat/*.json` (time, session id, tool name, agent id and, since v0.5.20, state, since when and task id only; since v0.5.21 also the plugin version; since v0.5.22 one file per running subagent, `<session>.<agent_id>.json`, removed when it stops; and `office.log`, one line per subagent start, tool, stop and returned answer: time, session id, agent id, agent type, step and tool name only, trimmed to the newest 1,000 lines past 1 MB). Since v0.5.22 the guards' `audit.log` lines also carry `name`: `uno` or the member's agent type, nothing else.
- Since v0.5.44 it also reads `tokens.log` (written by the plugin's `trace_tokens.py` on Stop and SubagentStop): one line per stop with time, session id, member (`uno` or the agent type), model name and four whole numbers (input, output, cache read, cache write tokens). The hook reads only the `usage` numbers, the message id and the model name from the session transcript; it never copies a prompt, answer, command or path. It keeps how far it has read as a byte position and the last message ids in `.uno/tokens_pos.json` (no path). `tokens.log` is trimmed to the newest 5,000 lines past 2 MB. No money amounts are stored or shown. Since v0.5.47 each line also holds `expected`: the model name pinned in the member's agent file (read from the plugin's own `agents/` folder only); still names only, no content.
- Separate from `uno-report`: since v0.5.20 the plugin's `trace_heartbeat.py` hook runs `git rev-parse --abbrev-ref HEAD` in the project to read the task id from the branch name; only the id is stored.

## Network
- `--serve` listens on `127.0.0.1:<port>` (default 8765) only. Every request must carry `Host: localhost:<port>` or `127.0.0.1:<port>`; `/ws` also refuses a foreign `Origin`; GET only; at most 8 WebSocket connections.
- `GET /shot/{project}/{task}/{name}` (v0.5.60) serves one test picture, which can show what was on the app's screen: checked names only, no symlinks, PNG only, at most 10 MB, refused for `Sec-Fetch-Site: cross-site` and `same-site`, `Cross-Origin-Resource-Policy: same-origin`. Another program running as you on this machine can read it, as it can read the file. The saved HTML file holds no picture and no link to one.
- No HTTP client in the code or its dependencies (`hyper` is built with the `server` feature only). No data from `~/UNO/data`, the vault or the Settings files leaves the machine.
- The Manual and Settings tabs make no network calls and the page loads nothing from outside. The only outgoing connections are the server checks below. The Local AI launcher (`plugins/core/scripts/local_ai.py`) is part of the plugin, not of `uno-report`; it is the only UNO code that talks to the owner's LiteLLM gateway, and it does that before `claude` starts.
- Since v0.5.25, with `--serve` and not `--no-server-checks`: once a minute, a TCP connection (5 s timeout) to each host the project profiles list (`- Health:` line, else `- Allowed hosts:` without localhost), using the system resolver. The connection is opened and closed at once: no request is sent, nothing is read, no data from `~/UNO/data` leaves the machine. The owner chooses the hosts by writing them in the profile.

## Persistence
- None by default. `launchd/com.uno.report.plist` is optional: it starts `uno-report --serve` at login (`RunAtLoad`) and, since v0.5.17, does not restart it when stopped (no `KeepAlive`).

## Files watched
- `~/UNO/data` (FSEvents via the `notify` crate) to refresh the live page, and the folder of `manual.md` when it is outside `~/UNO/data`. Reads (Access events) are ignored. `team-models.json` is included, so a hand edit reaches the open page.

## How to check a build
```
codesign -dv ~/.cargo/bin/uno-report        # arm64 binaries are ad-hoc "linker-signed" by Apple's linker
shasum -a 256 ~/.cargo/bin/uno-report
cargo audit                                  # in tools/uno-report; RustSec advisories
grep -rn 'Command::new' tools/uno-report/crates tools/uno-report/src
```

## Audit of 2026-11-27 (v0.5.16 → v0.5.17)
This audit is dated. Later versions add the Settings writes, the unlock vault (Keychain), `git config user.name` and a little `unsafe`, all described above; it has not been repeated for v0.5.56.
- Source: every `Command::new` is `date`, `open`, and the removed `lsof`/`ps`; no `unsafe`; the only file write is the HTML file above; no network client; no access to credential stores.
- Dependencies: 90 crates in the release build (`cargo tree -e normal`), 108 in `Cargo.lock` with dev and other-platform crates; `cargo audit` against 1,568 RustSec advisories: no vulnerabilities. Versions are pinned by `Cargo.lock` and installed with `--locked`; cargo verifies each crate's checksum on download.
- Anti-malware: CleanMyMac reported the v0.5.15 binary as an infostealer ("AvengerAgent"). No public description of that name was found; the binary matched a behaviour pattern (unsigned-looking binary, login item that restarts itself, process listing, home-folder watching). v0.5.17 removes the process listing and the restart.
