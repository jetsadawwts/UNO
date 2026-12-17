# Settings page (v0.5.52) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A full-page "Settings" tab in uno-report that shows UNO's settings to anyone and, after a Google Authenticator (TOTP) unlock, edits a fixed set of files line by line through `uno-report --serve`.

**Architecture:** Pure editors, rules and TOTP live in `domain`; `app` gets two ports (`SettingsStore`, `AuthVault`) and an `apply_changes` use case that validates a whole change set before any write; `adapters-fs` reads/writes the files atomically with `.bak` and a history log; `adapters-os` keeps the TOTP secret (macOS Keychain, else a 0600 file); `adapters-web` adds the auth state, four `/api` routes and the new tab. `--setup-auth` in `main.rs` pairs the phone.

**Tech Stack:** Rust 2021 workspace (axum 0.8, tokio), new crates `hmac` 0.12, `sha1` 0.10, `sha2` 0.10, `getrandom` 0.2, `qrcode` 0.14 (no default features), `keyring` 3 (`apple-native`, macOS only). JS in `assets.rs`. Python hook in the plugin.

**Spec:** `docs/superpowers/specs/2026-12-10-settings-page-design.md` · look: canvas https://claude.ai/artifact/WFYeVsqSYwTBvYfRPDtvPX

## Global Constraints

- Version 0.5.52 in `plugins/core/.claude-plugin/plugin.json`, `tools/uno-report/Cargo.toml` (workspace) and `Cargo.lock`.
- Writable files only: `<uno>/registry/projects.yaml`, `<data>/<name>/project-profile.md` (`## Preview` lines), `<data>/<name>/zones`, `<data>/team-models.json` (read-only in this release: never written), `<data>/settings.json`. `<uno>` = `--uno DIR`, default `~/UNO/uno`; `<data>` = `--data`, default `~/UNO/data`.
- Every POST: Origin `http://localhost:<port>` or `http://127.0.0.1:<port>`, header `X-UNO-Token` = the per-run page token, `Content-Type: application/json`, body ≤ 64 KB. `POST /api/settings` also needs a live `uno_s` cookie. Failures → 403, nothing written.
- TOTP: SHA1, 6 digits, 30 s, accept current and previous step, a code is never accepted twice; 5 failures in a row → 5 min pause for everyone; 10 recovery codes, stored as sha256 hex, removed when used.
- Session cookie: 32 random bytes hex, `HttpOnly; SameSite=Strict; Path=/`, lifetime = auto-lock minutes (5 / 10 / 30, default 10) from unlock, no sliding. Server restart = locked.
- A change set is all-or-nothing: any field error → nothing written, per-field reasons returned.
- File edits change only the target line (or add/remove one line); comments, blank lines and order stay. Atomic write (temp file in the same folder + rename), previous content to `<file>.bak`, mode kept. `rev` = sha256 hex of the file as read; mismatch → 409.
- History: `<data>/settings-history.log`, one JSON object per line `{time, kind, file, project, field, old, new}`; unlock success/failure logged with `kind` only. Never log a code.
- Bilingual copy via `t(en, th)`; page fits 390 px; no JS errors.
- Values: tier open|internal|sensitive · autonomy L1|L2|L3, sensitive ⇒ ≤ L2 · wave integer 1–9 · onboarding not-started|discovery|review|setup|done · owner, notes one line ≤ 200 chars · Data none|fake.
- Hosts: `localhost`, `127.0.0.1`, ends `.localhost` or `.test`, or a label (split on `.` and `-`) in staging|stage|dev|test|qa|uat|sandbox|preview; optional `http://`/`https://` and `:port`; anything else refused.
- Zones: one path per line, no surrounding spaces, no leading `/`, no `..`; `.uno/zones` and `.uno/audit.log` can never leave `[forbidden]`; removing from `[forbidden]` needs `confirm` equal to the path.
- Data → fake needs `confirm` equal to the project name; the server also writes `- Confirmed by: <git user.name>, <YYYY-MM-DD>`.

## Review Focus

1. A project name or field that tries to leave its folder (`../x`, `a/b`, `.hidden`, a symlinked `zones`) — refused, nothing outside `<data>`/`<uno>` touched. (Task 4 test `names_cannot_leave_their_folder`.)
2. `projects.yaml` with inline comments, quoted values, a project whose key is missing, and two projects with similar names (`alpha`, `alpha-2`) — only the right block's line changes. (Task 1 tests.)
3. A file changed on disk between GET and POST — 409, no write, page reloads values. (Task 4 `stale_rev_is_refused`, Task 6 `stale_rev_answers_409`.)
4. Two browser tabs: one locks, the other tries to save — 403. Cookie after expiry — 403. (Task 6.)
5. The plugin hooks still read the edited files: `guard_zones.load_zones` and `checks::profile_targets` give the expected result after an edit. (Task 4 `hooks_read_edited_files`.)

---

### Task 1: Pure editors and rules (`domain::settings`)

**Files:**
- Create: `tools/uno-report/crates/domain/src/settings.rs`
- Modify: `tools/uno-report/crates/domain/src/lib.rs` (pub mod + re-exports)

**Interfaces:**
- Produces:
  - `pub enum SettingFile { Registry, Preview, Zones }`
  - `pub struct Change { pub file: SettingFile, pub project: String, pub field: String, pub old: String, pub new: String, pub confirm: Option<String> }` (Zones: `field` = `"forbidden"`/`"review"`, `old` empty = add `new`, `new` empty = remove `old`)
  - `pub struct FieldError { pub index: usize, pub en: String, pub th: String }`
  - `pub fn validate(changes: &[Change], current: &Snapshot) -> Vec<FieldError>`
  - `pub fn edit_registry(text: &str, project: &str, key: &str, value: &str) -> Result<String, String>`
  - `pub fn edit_preview(text: &str, field: &str, value: &str) -> Result<String, String>`
  - `pub fn edit_zones(text: &str, section: &str, remove: Option<&str>, add: Option<&str>) -> Result<String, String>`
  - `pub fn read_registry(text: &str) -> Vec<RegistryEntry>` with `RegistryEntry { name, tier, wave, owner, autonomy, onboarding, notes }` (all `String`)
  - `pub fn read_preview(text: &str) -> Option<BTreeMap<String, String>>` (None = no `## Preview`)
  - `pub fn read_zones(text: &str) -> (Vec<String>, Vec<String>)` (forbidden, review)
  - `pub fn host_allowed(h: &str) -> bool`
  - `pub struct Snapshot { pub registry: Vec<RegistryEntry>, pub preview: BTreeMap<String, BTreeMap<String,String>>, pub zones: BTreeMap<String,(Vec<String>,Vec<String>)> }` (keys = project name; a project missing from a map = that file is missing)

- [ ] **Step 1: Write the failing tests** in `settings.rs` `mod tests`:
  - `registry_edit_changes_one_line_and_keeps_comments`: input = the shape of `registry/projects.example.yaml` with two entries; `edit_registry(t, "internal-wiki", "autonomy", "L2")` → output differs from input in exactly one line: `    autonomy: L1` becomes `    autonomy: L2`, and a trailing `# comment` on that line is kept.
  - `registry_edit_picks_the_exact_name`: entries `alpha` and `alpha-2`; editing `alpha` leaves `alpha-2` unchanged.
  - `registry_missing_key_is_added_at_block_end` and `registry_unknown_project_is_an_error`.
  - `registry_values_with_colon_or_hash_are_quoted`: notes `a: b # c` → `notes: "a: b # c"`.
  - `preview_edit_touches_only_the_preview_section`: a profile with `- Run:` in another section too; only the `## Preview` line changes; missing section → `Err`.
  - `zones_add_and_remove_keep_comments`: add `src/patients/**` to forbidden lands before the first `#` example line after the last path of `[forbidden]`; remove deletes one line.
  - `rules_refuse_bad_values`: each Global Constraint value rule, one accepted and one refused case each (L3 on sensitive refused; tier→sensitive with autonomy L3 accepted only when the same set lowers autonomy).
  - `hosts`: accepted `localhost:5173`, `http://127.0.0.1:9`, `app.test`, `his-uat.example.org`, `staging.alpha.example.com`; refused `example.com`, `prod.example.org`, `10.0.0.5`, `ftp://dev.example.org`, `uatx.example.org`.
  - `zones_protected_lines_never_leave_forbidden`, `forbidden_removal_needs_confirm`, `fake_data_needs_project_name`.
- [ ] **Step 2:** `cargo test -q -p domain settings` → FAIL (module missing).
- [ ] **Step 3:** Implement. Line-based only; registry blocks start at a line matching `^\s*-\s*name:\s*<name>\s*(#.*)?$` and end at the next `- name:` or a line with less indent. `validate` reads current values from `Snapshot` to apply cross-field rules after the whole set is applied in memory.
- [ ] **Step 4:** `cargo test -q -p domain` → PASS.
- [ ] **Step 5:** Commit `feat(settings): line editors and rules for registry, preview and zones`.

### Task 2: TOTP (`domain::totp`)

**Files:**
- Create: `tools/uno-report/crates/domain/src/totp.rs`; Modify: `crates/domain/Cargo.toml` (hmac, sha1, sha2), `lib.rs`

**Interfaces:**
- Produces: `pub fn code_at(secret: &[u8], unix: u64) -> String`, `pub fn base32(secret: &[u8]) -> String`, `pub fn otpauth_uri(secret: &[u8], account: &str) -> String` (issuer `UNO`), `pub fn sha256_hex(b: &[u8]) -> String`.

- [ ] **Step 1: Failing tests:** RFC 6238 SHA1 vectors (secret `12345678901234567890`): unix 59 → `287082`, 1111111109 → `081804`, 1234567890 → `005924`, 2000000000 → `279037` (6-digit truncation of the RFC 8-digit values); `base32(b"12345678901234567890") == "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"`; `otpauth_uri` starts `otpauth://totp/UNO:` and has `secret=`, `issuer=UNO`, `digits=6`, `period=30`; account with spaces percent-encoded.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** `cargo test -q -p domain totp` → PASS. **Step 5:** commit `feat(settings): totp codes`.

### Task 3: Ports and the apply use case (`app`)

**Files:** Modify `crates/app/src/ports.rs`, `crates/app/src/lib.rs`; Create `crates/app/src/settings.rs`

**Interfaces:**
- Consumes: Task 1 types.
- Produces:
  - `pub trait SettingsStore { fn snapshot(&self) -> (domain::Snapshot, BTreeMap<String,String> /* path label → rev */); fn write(&self, file: &FileRef, old_rev: &str, text: String) -> Result<(), WriteError>; fn read(&self, file: &FileRef) -> Option<String>; fn log(&self, line: serde_json::Value); fn auto_lock_minutes(&self) -> u32; fn set_auto_lock_minutes(&self, m: u32) -> Result<(), String>; }`
  - `pub enum FileRef { Registry, Profile(String), Zones(String) }` with `fn label(&self) -> String` (`registry`, `profile:<name>`, `zones:<name>`)
  - `pub enum WriteError { Stale, Refused(String), Io(String) }`
  - `pub trait AuthVault { fn secret(&self) -> Option<Vec<u8>>; fn recovery_hashes(&self) -> Vec<String>; fn burn_recovery(&self, hash: &str) -> Result<(), String>; }`
  - `pub enum ApplyResult { Saved(usize), Invalid(Vec<domain::FieldError>), Stale(String) }`
  - `pub fn apply_changes(store: &impl SettingsStore, changes: &[domain::Change], revs: &BTreeMap<String,String>, who: &str, today: &str) -> ApplyResult`

- [ ] **Step 1: Failing tests** with an in-memory `SettingsStore`: `invalid_set_writes_nothing`, `valid_set_writes_each_file_once_and_logs_each_change`, `stale_rev_is_reported_and_nothing_written`, `fake_data_adds_confirmed_by_line` (who=`JWT`, today=`2026-12-10`).
- [ ] **Step 2–4:** fail → implement (group changes per file, edit in memory with Task 1 editors, validate all, then write) → `cargo test -q -p app` PASS.
- [ ] **Step 5:** commit `feat(settings): apply a change set all-or-nothing`.

### Task 4: Files (`adapters-fs::settings`)

**Files:** Create `crates/adapters-fs/src/settings.rs`; Modify `crates/adapters-fs/src/lib.rs`, `crates/adapters-fs/Cargo.toml` (sha2 via domain is enough)

**Interfaces:**
- Consumes: Task 3 ports.
- Produces: `pub struct FsSettings { pub data: PathBuf, pub uno: PathBuf }` implementing `SettingsStore`.

- [ ] **Step 1: Failing tests** (tempdir fixtures): `write_is_atomic_and_keeps_a_bak_and_mode`, `stale_rev_is_refused`, `names_cannot_leave_their_folder` (`..`, `a/b`, `.x`, and a `zones` that is a symlink to a file outside `<data>` → `Refused`), `missing_files_are_left_out_of_the_snapshot`, `hooks_read_edited_files` (after adding a forbidden path, run `python3 plugins/core/hooks/guard_zones.py`'s `load_zones` through `python3 -c` on the temp project and assert the path is listed; and `checks::profile_targets` returns the new Health host), `history_is_appended_as_json_lines`.
- [ ] **Step 2–4:** fail → implement → `cargo test -q -p adapters-fs` PASS.
- [ ] **Step 5:** commit `feat(settings): read and write the settings files`.

### Task 5: Secret vault and `--setup-auth`

**Files:** Create `crates/adapters-os/src/vault.rs`; Modify `crates/adapters-os/Cargo.toml` (keyring under `[target.'cfg(target_os = "macos")'.dependencies]`, getrandom, qrcode), `src/main.rs` (flags `--setup-auth`, `--uno DIR`, help text), `tests/cli.rs`

**Interfaces:**
- Produces: `pub struct OsVault { pub data: PathBuf }` implementing `AuthVault` plus `pub fn store_secret(&self, s: &[u8]) -> Result<(), String>` and `pub fn store_recovery(&self, hashes: &[String]) -> Result<(), String>`. macOS: Keychain service `uno-report`, account `totp`; else `<data>/.auth/totp` (0600, dir 0700). Recovery hashes always `<data>/.auth/recovery` (0600). Env `UNO_VAULT=file` forces the file backend (tests and Linux).
- `--setup-auth`: 20 random bytes; print QR (`qrcode` rendered with `Dense1x2` unicode) + the `otpauth://` URI + base32; read one code from stdin, verify with Task 2 (current or previous step), else exit 1 without storing; then store secret, print 10 recovery codes (10 chars from `ABCDEFGHJKMNPQRSTUVWXYZ23456789`, shown once) and store their sha256.

- [ ] **Step 1: Failing tests:** `file_vault_round_trip_and_modes` (UNO_VAULT=file, modes 0600/0700), `burn_recovery_removes_one`, cli test `setup_auth_refuses_a_wrong_code` (stdin `000000`, exit ≠ 0, no `.auth/totp`), `help_lists_setup_auth_and_uno`.
- [ ] **Step 2–4:** fail → implement → `cargo test -q -p adapters-os && cargo test -q --test cli` PASS. Ruling allowed: Keychain path is exercised by hand on the device (CI has no Keychain).
- [ ] **Step 5:** commit `feat(settings): pair Google Authenticator with --setup-auth`.

### Task 6: Auth state and `/api` routes (`adapters-web::server`)

**Files:** Create `crates/adapters-web/src/auth.rs`; Modify `crates/adapters-web/src/server.rs`, `crates/adapters-web/Cargo.toml`, `src/main.rs` (wire `FsSettings`, `OsVault`, token), `crates/adapters-web/tests/server.rs`

**Interfaces:**
- Consumes: Tasks 2–5.
- Produces:
  - `pub struct Auth { … }` with `pub fn new(now: fn() -> u64) -> Self`, `pub fn unlock(&self, vault: &impl AuthVault, code: &str, minutes: u32) -> Result<String /* cookie */, UnlockError>`, `pub fn valid(&self, cookie: &str) -> bool`, `pub fn lock(&self, cookie: &str)`, `pub fn remaining(&self, cookie: &str) -> Option<u64>`.
  - `pub enum UnlockError { NotSetUp, Wrong { left: u32 }, Paused { secs: u64 } }`
  - `Server` gains `pub settings: T: SettingsStore`, `pub vault: V: AuthVault`, `pub token: String`, `pub who: String` (git user.name, read once at start).
  - Routes: `GET /api/settings` → JSON `{snapshot, revs, unlocked, remaining, setup: bool, auto_lock}`; `POST /api/unlock {code}` → 200 + `Set-Cookie` / 401 `{left}` / 429 `{secs}` / 409 `not-set-up`; `POST /api/lock` → 204; `POST /api/settings {changes, revs, auto_lock?}` → 200 `{saved}` / 422 `{errors}` / 409 `{stale}` / 403.
  - After a save, signal the existing `changes` watch so live panes refresh.

- [ ] **Step 1: Failing tests** in `tests/server.rs` (fake clock, in-memory vault/store): `post_without_origin_token_or_json_is_403`, `post_with_foreign_origin_is_403`, `settings_without_cookie_is_403_and_after_lock_too`, `cookie_expires_after_auto_lock`, `unlock_accepts_current_and_previous_step_once`, `recovery_code_works_once`, `five_wrong_codes_pause_five_minutes`, `stale_rev_answers_409`, `invalid_change_answers_422_with_index`, `body_over_64kb_is_413`, `get_settings_works_locked_and_shows_no_secret`.
- [ ] **Step 2–4:** fail → implement → `cargo test -q -p adapters-web --test server` PASS.
- [ ] **Step 5:** commit `feat(settings): unlock, lock and save over the live server`.

### Task 7: The Settings tab (UI)

**Files:** Create `crates/adapters-web/src/settings_view.rs`; Modify `views.rs` (nav button `data-v="settings"`, remove the gear button and `settings_dialog`, render `settings_view` in a `#settings` view), `assets.rs` (CSS + JS), `panes.rs` if the view becomes a pane, `lib.rs`, `crates/adapters-web/tests/web.rs`, golden.

**Interfaces:**
- Consumes: `domain::Snapshot`, `PageMode`.
- Produces: `pub fn settings_view(s: Option<&domain::Snapshot>, mode: &PageMode, token: Option<&str>) -> String` — layout exactly as the canvas (artboards 1–7): lock bar, section menu (`data-sec` display|project|team|security), display rows (same `localStorage` keys as today: `uno-lang`, `uno-theme`, `uno-day`, `uno-night`, `uno-reload`, `uno-window`, `uno-start`, `uno-live`, `uno-srv`), project chips + three cards with the source file shown, team table (read-only in this release, note "แก้ได้ใน v0.5.53"), security card (paired?, recovery codes left, auto-lock), history (last 20). Every editable control has `data-file`, `data-project`, `data-field`; all `disabled` until unlocked. File mode: same view, read-only, line "แก้ได้เมื่อเปิดผ่าน uno-report --serve". The token goes in `<meta name="uno-token">` only in Live mode.
- JS: `unlock()` (dialog with one numeric input, `autocomplete="one-time-code"`), `lockNow()`, dirty tracking (orange outline, bottom bar "เปลี่ยน N ค่า…"), `review()` builds the confirm dialog from the dirty fields (old → new, file, effect text per field), `save()` POSTs `{changes, revs}` with `X-UNO-Token`, shows 422 errors under fields, on 409 reloads values and says why; timer text from `remaining`; type-to-confirm input for Data→fake and forbidden removals.

- [ ] **Step 1: Failing tests** in `tests/web.rs`: `settings_tab_replaces_the_gear_dialog` (no `id="settings"` dialog, nav has `data-v="settings"`), `file_mode_settings_are_read_only_and_say_how_to_edit`, `every_editable_control_names_its_file_and_field`, `live_mode_page_carries_a_token_meta_and_file_mode_does_not`, `display_keys_are_the_old_local_storage_keys`, `team_table_lists_twelve_members_read_only`.
- [ ] **Step 2–4:** fail → implement → `cargo test -q --workspace` PASS; regenerate golden (`UNO_GOLDEN_WRITE=1 cargo test -q --test golden golden_file_output_matches`).
- [ ] **Step 5:** Playwright check against `uno-report --serve` on the fixture data with `UNO_VAULT=file` and a known secret: unlock with a computed code, change alpha autonomy, confirm, see the file change and the live pane update; wrong code shows the error; 390 px no horizontal scroll; no JS errors. Screenshots light/dark/390.
- [ ] **Step 6:** commit `feat(settings): settings tab with unlock, review and save`.

### Task 8: Plugin guard, docs, release

**Files:** `plugins/core/hooks/guard_secrets.py` (+ `tests/test_hooks.py`), `tools/uno-report/ARCHITECTURE.md`, `CHANGELOG.md`, versions, manual (`~/UNO/data/manual.md`, `manual.th.md`, delivered separately).

- [ ] **Step 1: Failing test** `test_guard_secrets_blocks_uno_auth_folder`: Read/Bash on `~/UNO/data/.auth/totp` and `$HOME/UNO/data/.auth/recovery` → deny, from any project root.
- [ ] **Step 2–4:** fail → add an absolute deny for `<home>/UNO/data/.auth/**` → `python3 -m pytest -q tests/test_hooks.py` PASS.
- [ ] **Step 5:** ARCHITECTURE (new ports, write path, auth), CHANGELOG v0.5.52 (what, how to set up: `uno-report --setup-auth`, Keychain prompt after each `cargo install`), versions 0.5.52; full suites: `cargo test -q --workspace --no-fail-fast`, `python3 -m pytest -q`, `cargo clippy -q --workspace --all-targets`.
- [ ] **Step 6:** commit `chore(release): v0.5.52 settings page`.
