# Team models (v0.5.53) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner pins a model per UNO member from the Settings page; Uno passes it, a hook enforces it, the dashboard compares against it.

**Architecture:** `~/UNO/data/team-models.json` becomes a fifth settings file in the v0.5.52 write path (domain editor + rules → `apply_changes` → `FsSettings`), shown as an editable table in the Team AI section. The plugin gets one shared reader (`scripts/team_models.py`), a PreToolUse hook (`guard_model.py`) and `expected_model` precedence in `trace_tokens.py`.

**Tech Stack:** Rust workspace `tools/uno-report`; Python 3 hooks/scripts in `plugins/core`.

**Spec:** `docs/superpowers/specs/2026-12-11-team-models-design.md` (and v0.5.52's `2026-12-10-settings-page-design.md` for the write path rules)

## Global Constraints

- File: `<passwd home>/UNO/data/team-models.json`, shape `{"version": 1, "members": {"<agent id>": "<value>"}}`; only pinned members appear; written with keys sorted, 2-space indent, trailing newline.
- Agent ids (exactly 12): architect, codebase-explorer, data-engineer, developer, devops-engineer, doc-writer, incident-scribe, intake-triager, release-manager, security-reviewer, test-writer, ui-designer.
- Values: `inherit|opus|sonnet|haiku`; the UI value `auto` means "remove the member from the file".
- Unreadable / unparseable / wrong-shape file ⇒ everyone is auto (never blocks work), and the dashboard shows a warning.
- Writes go through the v0.5.52 path unchanged: unlock + Origin + token + cookie, all-or-nothing, rev = sha256 of bytes, atomic O_NOFOLLOW writer, `.bak`, history line, default folders only.
- Hook rule: for `subagent_type` `core:<id>` with a pinned value v: v=`inherit` ⇒ allowed only when `model` is absent or `inherit`; v∈opus/sonnet/haiku ⇒ allowed only when `model` == v. Otherwise deny (exit 2) with an English + Thai reason naming the member (Greek name from agent.rs), the pinned value and the exact fix "call again with model: <v>" (or "without model" for inherit). Non-`core:` or unpinned ⇒ allow. Any error ⇒ allow (exit 0).
- The plugin locates the file via `pwd.getpwuid(os.getuid()).pw_dir`, never `$HOME`; functions take an explicit path so tests never touch the real home.
- `expected_model`: pinned value first (`inherit` ⇒ "" = Uno's model; alias ⇒ through `ANTHROPIC_DEFAULT_<ALIAS>_MODEL` when set), else today's rule.
- Version 0.5.53 in plugin.json, workspace Cargo.toml, Cargo.lock.

## Review Focus

1. A member pinned `inherit` while Superpowers passes `model: haiku` — denied with a message that makes Uno retry correctly (Task 4 test `inherit_pin_refuses_an_explicit_other_model`).
2. A hand-edited `team-models.json` with an unknown id, a bad value, or a non-object `members` — the reader ignores the bad entries (or the whole file when the shape is wrong) and never crashes the hook (Task 4 `bad_files_mean_auto`).
3. Saving "auto" for the last pinned member leaves `{"version": 1, "members": {}}`, not a deleted file (Task 1 `last_auto_keeps_an_empty_members_map`).
4. Rust and Python agree on the file: a file written by the Rust editor is read by `team_models.py` with the same values (Task 4 `rust_written_file_reads_the_same` via a fixture produced in Task 1).
5. Live update: after a save, the open settings page and the dashboard's model warnings reflect the new pins without a server restart (Task 3 browser check).

---

### Task 1: Domain editor and rules for team models

**Files:** Modify `crates/domain/src/settings.rs` (+ tests), `crates/domain/src/agent.rs` if a public id list helps.

**Interfaces — Produces:**
- `SettingFile::Team`; `Snapshot.team: BTreeMap<String, String>` (pinned only) and `Snapshot.team_error: bool`.
- `pub const MEMBER_IDS: [&str; 12]`.
- `pub fn read_team(text: &str) -> (BTreeMap<String, String>, bool /*error*/)` — invalid entries dropped; wrong shape ⇒ (empty, true).
- `pub fn edit_team(text: &str, id: &str, value: &str) -> Result<String, String>` — value `auto` removes; empty/missing text starts from `{"version":1,"members":{}}`; output canonical (sorted keys, 2-space indent, trailing newline).
- `validate` covers `SettingFile::Team`: field must be in `MEMBER_IDS`, new in `auto|inherit|opus|sonnet|haiku`, project must be empty.
- Write `tests/fixtures/team-models.json` (canonical output for `security-reviewer: opus`, `test-writer: sonnet`) for Task 4's parity test.

- [ ] Step 1: failing tests `team_edit_is_canonical_and_sorted`, `auto_removes_a_member`, `last_auto_keeps_an_empty_members_map`, `read_team_drops_bad_entries`, `read_team_flags_a_wrong_shape`, `team_rules_refuse_unknown_ids_and_values`.
- [ ] Step 2: `cargo test -q -p domain team` → FAIL. Step 3: implement (serde_json is NOT a domain dependency — hand-write the tiny JSON reader/writer, or add `serde_json` to domain with a ledgered ruling if hand-writing is unreasonable). Step 4: `cargo test -q --workspace` green, clippy clean. Step 5: commit `feat(team-models): editor and rules`.

### Task 2: Store and apply

**Files:** `crates/app/src/ports.rs`, `crates/app/src/settings.rs`, `crates/adapters-fs/src/settings.rs` (+ tests)

**Interfaces — Consumes:** Task 1. **Produces:** `FileRef::Team` (label `team`); `FsSettings` reads/writes `<data>/team-models.json` through the existing atomic writer; snapshot fills `team` / `team_error` and the `team` rev when the file exists; `apply_changes` groups Team changes into one write (missing file + changes ⇒ create it, mode 0600).

- [ ] Step 1: failing tests: `team_changes_write_one_file_with_bak_and_history`, `missing_team_file_is_created_on_first_pin`, `team_symlink_leaf_is_refused`, `corrupt_team_file_sets_team_error_and_is_not_overwritten_without_rev`.
- [ ] Steps 2–4: fail → implement → `cargo test -q --workspace` green, clippy clean. Step 5: commit `feat(team-models): read and write team-models.json`.

### Task 3: API and Team AI section

**Files:** `crates/adapters-web/src/api.rs`, `settings_view.rs`, `assets.rs`, `home.rs` (attention), `tests/server.rs`, `tests/web.rs`, golden.

**Interfaces — Consumes:** Tasks 1–2. **Produces:**
- `POST /api/settings` accepts `file: "team"`; GET `/api/settings` includes `snapshot.team` and `snapshot.team_error`.
- Team table: columns สมาชิก · หน้าที่ · การตั้ง (select `data-file="team" data-field="<id>"`, options อัตโนมัติ/ตามตัวหลัก/Opus/Sonnet/Haiku, disabled until unlocked) · ใช้จริง 7 วัน (existing data). Remove the "แก้ได้ใน v0.5.53" note. Confirm-dialog effect line: "มีผลกับการเรียกครั้งถัดไป (session ที่เปิดอยู่ใช้ได้ทันที)" / EN equivalent.
- `team_error` ⇒ a Settings-page warning and one dashboard "ต้องจัดการ" item (kind Model, project "UNO", text "team-models.json อ่านไม่ได้ ทุกคนใช้แบบอัตโนมัติ" / EN).

- [ ] Step 1: failing tests: `team_change_saves_over_api` (server), `team_table_has_a_select_per_member_disabled_when_locked`, `team_error_shows_a_warning` (web).
- [ ] Steps 2–4: fail → implement → `cargo test -q --workspace` green, clippy clean, golden regenerated and inspected.
- [ ] Step 5: browser check in the cloud sandbox only: the passwd home there is `/root`, so build `/root/UNO/data` (copy of tests/fixtures/data plus `.auth/totp` 0600 with a known base32 secret, Linux file backend) and `/root/UNO/uno/registry/projects.yaml`, run `uno-report --serve --port 8799` with the default folders, unlock with a computed code, pin Epsilon to opus, confirm, assert the file content, switch back to auto, screenshots light/dark/390 of the team section, no JS errors. Remove `/root/UNO` afterwards. Never do this on the owner's machine.
- [ ] Step 6: commit `feat(team-models): edit team models in the settings page`.

### Task 4: Plugin reader, hook, skill, expected model

**Files:** Create `plugins/core/scripts/team_models.py`, `plugins/core/hooks/guard_model.py`; modify `plugins/core/hooks/hooks.json` (PreToolUse `Task|Agent` → guard_model, before trace_agents is fine), `plugins/core/hooks/trace_tokens.py` (`expected_model`), `plugins/core/skills/work/SKILL.md`, `plugins/core/hooks/allow_uno_scripts.py` if scripts need allow-listing, tests `tests/test_hooks.py` / new `tests/test_team_models.py`, `tests/test_hooks_json.py` if it counts matchers.

**Interfaces — Produces:**
- `team_models.load(path) -> (dict, bool)`, `team_models.default_path() -> str` (pwd home), CLI `python3 team_models.py <id>` prints the value or `auto`.
- `guard_model.decide(event, pins) -> (allow: bool, reason: str)` + `main()`.
- `expected_model(agent_type)` precedence as in Global Constraints.
- SKILL.md: one short paragraph in the dispatch section: read the pin with the script before each member call; pinned ⇒ pass `model:` as the table says (inherit ⇒ omit); auto ⇒ today's rule (Superpowers' model choice kept).

- [ ] Step 1: failing tests: every row of the hook rule (allow/deny incl. `inherit_pin_refuses_an_explicit_other_model`), `non_core_and_unpinned_pass`, `bad_files_mean_auto`, `hook_errors_allow`, `deny_reason_names_member_value_and_fix_in_both_languages`, `expected_model_prefers_the_pin`, `rust_written_file_reads_the_same` (reads `tools/uno-report/tests/fixtures/team-models.json`), `cli_prints_auto_for_unpinned`.
- [ ] Steps 2–4: fail → implement → `python3 tests/test_hooks.py` (412/414 + new, same 2 known failures), the other Python test scripts run directly, all green.
- [ ] Step 5: commit `feat(team-models): enforce pinned models when Uno calls a member`.

### Task 5: Docs and release

**Files:** `CHANGELOG.md`, `tools/uno-report/ARCHITECTURE.md`, versions (plugin.json, Cargo.toml, Cargo.lock), manual working copies `/home/claude/manual/manual.md` and `manual.th.md`.

- [ ] Step 1: CHANGELOG v0.5.53 (what, the 5 values, hook behaviour, live effect, the Mu qwen pin note, same-user limit), ARCHITECTURE (fifth file, plugin reader/hook), manual Team AI subsection in both languages + guard table row for guard_model.
- [ ] Step 2: bump to 0.5.53; full suites (`cargo test -q --workspace --no-fail-fast`, clippy, Python scripts) with real counts.
- [ ] Step 3: commit `chore(release): v0.5.53 team models`.
