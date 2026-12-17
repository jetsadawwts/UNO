# Linked projects (v0.5.54) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Two onboarded projects in separate repos can be linked; each session can read (never write) the other repo within that repo's own zones, `/core:work` checks cross-project impact before planning and hands follow-up work to the other side as a `proposed` task, and the queue/dashboard show cross-project waits.

**Architecture:** One plugin library `scripts/links.py` owns the link data (registry `linked:` lines, both projects' `.claude/settings.local.json`, the per-project cache `.uno/links.json`, read-only worktrees of the other side). A new PreToolUse hook `guard_links.py` enforces write/read rules for every linked root using only the cache. Cross-project dependencies are written `<project>:T<n>` in `depends_on`; the Python queue and the Rust dashboard both learn that form from one shared fixture. Skills (`link` new; `work`, `onboard` changed) call the scripts.

**Tech Stack:** Python 3 (plugin hooks/scripts, stdlib only); Rust workspace `tools/uno-report`.

**Spec:** `docs/superpowers/specs/2026-12-16-linked-projects-design.md` (approved 2026-12-16). Builds on v0.5.53 (`docs/superpowers/plans/2026-12-11-team-models.md`) — start from a branch that contains v0.5.53.

## Global Constraints

- Registry line: `linked: [a, b]` (flow list, names sorted, no quotes), one line inside the project's entry, placed after `onboarding:`; absent or `[]` = no links. Every link appears on both entries. Comments and all other lines are kept byte-for-byte.
- Project root = the entry's `path:` when present, else `~/UNO/projects/<name>`; data folder = `~/UNO/data/<name>` (the `.uno` link target). Home is `pwd.getpwuid(os.getuid()).pw_dir`, never `$HOME`; every function takes explicit paths so tests never touch the real home.
- `/core:link` writes into each project's `.claude/settings.local.json`: `permissions.additionalDirectories += [<other root>]` and `permissions.deny += ["Edit(<other root>/**)", "Write(<other root>/**)", "MultiEdit(<other root>/**)", "NotebookEdit(<other root>/**)"]`. Removal removes exactly those strings and nothing else. Existing keys and order are kept; output is 2-space JSON with a trailing newline.
- Cache `<data>/links.json`: `{"version": 1, "links": [{"name": "<other>", "root": "<abs root>", "data": "<abs data>", "tier": "open|internal|sensitive", "worktree": "<abs data>/linked-worktrees/<other>"}]}` sorted by name. Missing/unreadable cache = no links (hook adds no checks, no registry read).
- Hook rules (paths resolved with `os.path.realpath` first), for a path under any linked `root`, `data` or `worktree`:
  - write (Edit/Write/MultiEdit/NotebookEdit; Bash where `guard_plan.writes_files(cmd)` is true and any word from `guard_secrets.candidates` resolves under a linked path) → deny always;
  - read (Read/Grep/Glob/NotebookRead; Bash words that resolve to a path, using `guard_secrets.candidates`) → deny if it matches the other side's `.uno/zones` `[forbidden]`, or `[review]` when that side's tier is `sensitive`, or the other side's `Read(...)` deny rules;
  - under the other side's `data` folder → only `tasks.md` and `project-profile.md` may be read.
  - Deny = exit 2, stderr English then Thai: `UNO: '<path>' belongs to linked project <name> (<rule>). Its own rules apply here; read-only.` / `UNO: '<path>' เป็นของโปรเจ็ตที่ลิงก์ <name> (<rule>) ใช้กฎของฝั่งนั้น อ่านได้อย่างเดียว`. Every deny is appended to this project's `.uno/audit.log` with `"rule": "linked"`. Any internal error → allow (exit 0).
- Cross-project dependency token: `<project>:T<n>` (project name `[a-z0-9][a-z0-9-]*`). It is not a local dependency. Status comes from `<data of that project>/tasks.md`; `done`/`merged` = finished; unknown project/task or unreadable file = waiting with reason `missing`.
- `link_task.py` row: status `proposed`, priority `P2` (or `P1` with `--breaking`), `depends_on` `<from-project>:T<n>`, Notes start with `from <from-project> T<n>` and list the changes and `file:line` hits; written only through `tasks.md`'s table, next free `T<n>`.
- Read-only worktree path: `<data>/linked-worktrees/<other>`, detached at `origin/<default>` after `git fetch origin <default>`; offline → local `<default>` with the note `not fetched (offline)`. The plan records `<other>: origin/<default> @ <sha7>`.
- Unlinked projects: no behaviour change, no new prompts, all existing tests pass unchanged.
- Version 0.5.54 in plugin.json, workspace Cargo.toml, Cargo.lock.

## Review Focus

1. A symlink inside the current repo that points into the other repo's forbidden folder — the hook resolves it and denies (Task 2 `symlink_into_linked_forbidden_is_denied`).
2. Bash that reads the other side through a relative path or `$HOME` spelling (`cat ../web-portal/.env`, `rg x $HOME/UNO/projects/web-portal/secrets`) — denied the same as Read (Task 2 `bash_relative_and_home_paths_are_checked`).
3. A cross-project id next to a local one in one cell (`T2, his-api:T5`) — T2 stays a local dependency, `his-api:T5` does not become a local `T5` (Task 3 fixture case `mixed local and cross deps`).
4. A hand-edited registry where only one side lists the link — `links.py check` reports it and `/core:link` repairs it to both sides; the hook trusts only the cache, so the half-link does not open the other repo (Task 1 `one_sided_link_is_reported_and_repaired`).
5. Running `/core:link` twice, or `--remove` on a pair that was never linked — no duplicate lines or deny entries, and removal leaves owner-added deny rules alone (Task 1 `link_is_idempotent`, `remove_keeps_owner_rules`).

---

### Task 1: Link library and `/core:link`

**Files:** Create `plugins/core/scripts/links.py`, `plugins/core/skills/link/SKILL.md`, `tests/test_links.py`; modify `plugins/core/hooks/allow_uno_scripts.py` (allow `links.py`), `registry/projects.example.yaml` (one commented `linked:` example).

**Interfaces — Produces:**
- `read_links(registry_text) -> dict[str, list[str]]`; `set_linked(registry_text, project, names: list[str]) -> str` (one-line edit, raises `ValueError` on a missing project).
- `project_paths(registry_text, name, home) -> (root, data, tier)`.
- `merge_settings(text_or_empty, other_root) -> str`, `strip_settings(text, other_root) -> str`.
- `write_cache(data_dir, entries)`; `load_cache(data_dir) -> list[dict]` (bad file → `[]`).
- CLI: `links.py plan <a> <b>` (prints every change, writes nothing), `links.py apply <a> <b>`, `links.py remove <a> <b>`, `links.py check` (lists one-sided links and stale caches). All refuse self-links, unknown projects, and projects whose `onboarding` is not `done`.
- SKILL.md `link`: run `plan`, show it, wait for the owner's yes, run `apply`/`remove`, tell the owner to open new sessions in both projects.

- [ ] Step 1: failing tests `set_linked_edits_one_line_and_keeps_comments`, `link_writes_both_entries_settings_and_caches`, `link_is_idempotent`, `remove_keeps_owner_rules`, `refuses_self_unknown_and_not_onboarded`, `one_sided_link_is_reported_and_repaired`, `path_key_overrides_default_root`, `plan_writes_nothing` — all on a temp home with two fake projects.
- [ ] Step 2: `python3 tests/test_links.py` → FAIL (module missing).
- [ ] Step 3: implement (line editor in Python, ruling: the Rust editor is not callable from the plugin; it follows the same "edit one line, keep comments" rule).
- [ ] Step 4: `python3 tests/test_links.py` and `python3 tests/test_hooks.py` → new tests pass, hooks 412/414 with the same 2 known failures.
- [ ] Step 5: commit `feat(links): /core:link records a two-way link in registry, settings and cache`.

### Task 2: `guard_links.py`

**Files:** Create `plugins/core/hooks/guard_links.py`; modify `plugins/core/hooks/hooks.json` (add guard_links to the `Edit|Write|MultiEdit|NotebookEdit`, `Bash` and `Read|Grep|Glob|NotebookRead` PreToolUse groups, after guard_zones / guard_secrets), `tests/test_hooks.py` (or new `tests/test_guard_links.py`), `tests/test_hooks_json.py` if it counts entries.

**Interfaces — Consumes:** `links.load_cache`, `guard_secrets.candidates`, `guard_zones.load_zones`/`matches`, `guard_plan.writes_files` (import; do not copy). **Produces:** `decide(event, project_root, cache) -> str | None` (reason or None) + `main()`.

- [ ] Step 1: failing tests: `edit_write_multiedit_notebook_into_linked_root_denied`, `bash_write_into_linked_root_denied`, `read_linked_forbidden_denied`, `read_linked_review_denied_only_when_sensitive`, `read_linked_read_deny_rule_denied`, `read_linked_normal_file_allowed`, `linked_data_only_tasks_and_profile_readable`, `worktree_is_covered`, `symlink_into_linked_forbidden_is_denied`, `bash_relative_and_home_paths_are_checked`, `no_cache_means_no_change` (run the existing guard tests' events through and compare), `errors_allow`, `deny_is_audited_with_rule_linked`, `reason_is_english_then_thai`.
- [ ] Step 2: run → FAIL. Step 3: implement. Step 4: all Python test scripts green except the 2 known failures.
- [ ] Step 5: commit `feat(links): guard_links keeps a linked repo read-only and honours its zones`.

### Task 3: Cross-project dependencies and `link_task.py`

**Files:** Create `plugins/core/scripts/link_task.py`, `tests/test_link_task.py`; modify `plugins/core/scripts/task_queue.py`, `tests/fixtures/task_queue_cases.json` (shared with Rust), `tools/uno-report/crates/adapters-fs/src/tasks.rs`, `crates/domain/src/queue.rs`, `crates/domain` Task type (add `cross_deps: Vec<(String, String)>`), the adapters-fs loader that builds projects (resolve cross status from the other project's `tasks.md`), Rust tests that read the fixture.

**Interfaces — Produces:**
- Python `parse` returns `deps` (local only) and `cross` (`[("his-api", "T5")]`); `queue(tasks, cross_status)` where `cross_status(project, tid) -> "done" | "open" | "missing"`; waiting reason text `waits for his-api T5`.
- CLI `task_queue.py --data-root <dir>` resolves other projects' `tasks.md` under it (default: pwd home `UNO/data`).
- `link_task.py add --to <project> --from <project>:T<n> --title "..." [--breaking] [--change "..."]... [--hit file:line]...` prints the new id; refuses when the two are not linked (cache), when `tasks.md` has no task table, or when an identical `from` row already exists (prints the existing id, exit 0).
- Rust: same parse and grouping; `QueueItem.waits` shows `his-api T5`.

- [ ] Step 1: add fixture cases `cross dep done`, `cross dep open waits`, `cross dep missing waits`, `mixed local and cross deps`; failing Python tests for them plus `link_task_adds_a_proposed_row_queue_can_read`, `link_task_is_idempotent_per_source`, `link_task_refuses_unlinked`; failing Rust test reading the new cases.
- [ ] Step 2: `python3 tests/test_link_task.py`, `python3 plugins/core/scripts/task_queue.py` tests, `cargo test -q --workspace` → FAIL on the new cases only.
- [ ] Step 3: implement in Python and Rust (the cross token is matched before `DEP_ID` and removed from the cell, so `his-api:T5` never yields a local `T5`).
- [ ] Step 4: all Python suites and `cargo test -q --workspace`, clippy clean.
- [ ] Step 5: commit `feat(links): cross-project depends_on and link_task.py`.

### Task 4: Impact check in `/core:work`, worktrees, onboard question

**Files:** Modify `plugins/core/scripts/links.py` (add `worktree`), `plugins/core/skills/work/SKILL.md`, `plugins/core/skills/work/templates/plan.md`, `plugins/core/skills/work/references/subagent-brief.md` (Beta impact brief), `plugins/core/skills/onboard/SKILL.md`, `plugins/core/skills/release/SKILL.md` (Zeta: release pairing note), `tests/test_links.py`.

**Interfaces — Consumes:** Task 1 cache, Task 3 `link_task.py`. **Produces:**
- `links.py worktree <other>` (run in the current project): creates or updates the detached worktree at the cache's `worktree` path, prints `<other>: origin/<default> @ <sha7>` or `<other>: <default> @ <sha7> (not fetched: offline)`; never touches the other repo's checked-out branch or working tree.
- work SKILL.md, before the plan in both modes: if `.uno/links.json` lists links, run `links.py worktree <other>` per link and send Beta one impact question per link (both directions, wording in subagent-brief.md), in parallel; put the results under the plan section **ผลกระทบข้ามโปรเจ็ต / Cross-project impact** (none / list / other side first). "Other side first" ⇒ stop before code, run `link_task.py add` for the other side, set this task's `depends_on` to that id, ask the owner whether to wait or do the independent part. At handover: impact ⇒ Alpha runs `link_task.py add` per affected project; Zeta's PR text states the safe merge order when a change breaks existing use.
- plan.md template: the new section with the `origin/<default> @ <sha7>` line per link.
- onboard SKILL.md: after the profile summary, one question "Does this project work with another onboarded project?"; yes ⇒ offer `/core:link` (still confirmed there).

- [ ] Step 1: failing tests `worktree_detaches_at_origin_default`, `worktree_offline_uses_local_default_and_says_so`, `worktree_leaves_the_other_checkout_alone`, `worktree_updates_in_place_on_second_run` (temp bare repo + clone pair).
- [ ] Step 2: run → FAIL. Step 3: implement `worktree`; edit the skills and template. Step 4: Python suites green; `python3 tests/test_agents.py` (skill/agent lint) green.
- [ ] Step 5: commit `feat(links): impact check before planning and hand-off to the linked project`.

### Task 5: Dashboard and Settings page

**Files:** `crates/domain/src/settings.rs` (`RegistryEntry.linked: Vec<String>`; `read_registry` fills it; `validate` refuses `field: "linked"`), `crates/adapters-web/src/home.rs` (project card line, task origin), `settings_view.rs` (registry card shows links read-only with the command), `project_page.rs` (task origin), tests in `tests/web.rs`, golden.

**Interfaces — Consumes:** Task 3 cross deps. **Produces:**
- Project card: `ทำงานร่วมกับ web-portal, auth-service` / `Works with …` when the registry lists links.
- Task rows whose Notes start with `from <p> T<n>`: badge `จาก his-api T5` / `from his-api T5`; such `proposed` rows appear in "ต้องจัดการ" like any proposed task.
- Waiting rows show `รอ his-api T5` / `waits for his-api T5`.
- Settings registry card: `ลิงก์: web-portal · แก้ด้วย /core:link` (no input).

- [ ] Step 1: failing tests `card_lists_linked_projects`, `task_from_other_project_shows_origin`, `waiting_on_other_project_is_named`, `settings_shows_links_read_only`, `linked_field_cannot_be_saved`.
- [ ] Steps 2–4: fail → implement → `cargo test -q --workspace` green, clippy clean, golden regenerated and inspected.
- [ ] Step 5: browser check in the cloud sandbox only (same `/root/UNO` setup as v0.5.53 Task 3, two linked fixture projects): card line, origin badge, waiting text, settings read-only line; light/dark/390 screenshots; no JS errors; remove `/root/UNO` afterwards.
- [ ] Step 6: commit `feat(links): show links, origins and cross-project waits`.

### Task 6: Docs and release

**Files:** `CHANGELOG.md`, `tools/uno-report/ARCHITECTURE.md`, `ONBOARDING.md` (linking section), versions (plugin.json, Cargo.toml, Cargo.lock), manual working copies `/home/claude/manual/manual.md` and `manual.th.md`.

- [ ] Step 1: CHANGELOG v0.5.54 (what links do and do not do, `/core:link`, read-only rule and zones, impact check, `link_task`, `<project>:T<n>`, new sessions needed after linking), ARCHITECTURE (links.py, guard_links, cross deps in both queues), manual sections in both languages + guard table row for guard_links.
- [ ] Step 2: bump to 0.5.54; full suites (`cargo test -q --workspace --no-fail-fast`, clippy, every Python test script) with real counts.
- [ ] Step 3: commit `chore(release): v0.5.54 linked projects`.
