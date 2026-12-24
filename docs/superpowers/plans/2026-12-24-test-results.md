# Test Results on the Dashboard (v0.5.60) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner sees on the dashboard what was tested, what failed and what waits for him, and screen steps can compare a request field and pick between two buttons with the same name.

**Architecture:** `adapters-fs` reads the files UNO already writes (`evidence/T#/screen.json`, `delta-verify.md`, `hand-checks.md`, `plans/T#.md`) into a new pure `domain::testing` type; `adapters-web` shows it in a new project tab, two home items and one read-only image route. The step language grows in `screen_plan.py` / `screen_steps.py`. Two hooks stop refusing harmless commands.

**Tech Stack:** Rust (existing crates only), Python 3 standard library, Playwright (already used).

**Spec:** `docs/superpowers/specs/2026-12-24-test-results-design.md`

## Global Constraints

- Branch `feat/test-results` from `origin/main`; release `0.5.60` in `plugin.json`, `Cargo.toml`, `Cargo.lock`.
- No new dependency in Rust or Python. No token use added: only files that exist are read.
- The dashboard writes nothing and does not re-judge C4. Screen results come from `screen.json` only.
- Every text from a file goes through `esc`. Every new label in English and Thai (`t(en, th)`).
- The saved HTML file holds no image and no image link.
- Request values are never stored or printed, in results, errors or C1 output.
- Steps written for v0.5.59 parse to the same `steps_hash`, so results already recorded still count.
- Hooks: on their own error they allow, as today.

## Review Focus

1. A path trick on the image route (`..`, encoded dots, symlink, other extension) must give 404 (Task 5).
2. `screen.json` half-written or of the wrong shape while the page is live: "no screen result", never a crash (Task 3).
3. `rm -rf /`, `bash -c "rm -rf / x"` and `python3 -c "shutil.rmtree('..')"` stay blocked after the hook change (Task 2).
4. A page change that adds a third matching button: the step fails, it does not click by position (Task 1).
5. A live refresh while a task row is open and an image is shown: both stay (Task 5).

---

### Task 1: Screen steps compare a field and pick one of several

**Files:** Modify `plugins/core/scripts/screen_plan.py`, `plugins/core/scripts/screen_steps.py`, `plugins/core/skills/work/templates/plan.md`, `plugins/core/agents/test-writer.md` · Test `tests/test_screen_steps.py`

**Interfaces — produces:**
- Steps: `note` args `(request, field, name)`; `field-same` and `field-other` args `(request, field, name)`. `NAME = [a-z][a-z0-9-]{0,19}`.
- `click|fill|select <kind> "<name>" [<i> of <n>]`, `1 <= i <= n <= 9`; the args get `(i, n)` appended only when written.
- `screen_steps.field_value(body: str, query: str, field: str) -> str | None`: JSON at any depth (first match, breadth first), then urlencoded or multipart form, then query. Numbers and booleans as their JSON text; empty, null, object and list are `None`.

- [ ] **Step 1: failing tests**
  - `case_note_and_compare_parse`: the three lines in the spec parse; `same as` a name never noted earlier in that flow raises `PlanError` on its line; a flow whose only check is `note` is refused (it is not an `expect`).
  - `case_nth_parse`: `1 of 2` ok; `0 of 2`, `3 of 2`, `1 of 10`, `1 of` refused.
  - `case_old_steps_keep_their_hash`: `steps_hash` of the v0.5.59 fixture equals the literal computed at `b1cd5b0` (write it into the test first).
  - `case_field_value`: `{"a":{"thread_id":7}}` → `"7"`; form, multipart and query each give the value; `""`, `null`, missing → `None`.
  - `case_browser_same_room`: two sends with one id pass `same as`; after the page takes a new id `same as` fails, `not same as` passes; the id is in no output line, `screen.json` or `manifest.json`.
  - `case_browser_nth`: two "New" buttons, `2 of 2` clicks the second; with a third button the step fails with `3 elements match, not 2`; without `of` two matches still fail.
- [ ] **Step 2:** `UNO_REQUIRE_BROWSER=1 python3 tests/test_screen_steps.py` → the six new cases fail.
- [ ] **Step 3:** implement. Noted values live in the `Session` (one per flow) and survive `open`; `field-*` uses the last request whose URL has the text, after `settle()`. Failure texts: `the request has no such field`, `the value is not the noted one`, `the value is the noted one`.
- [ ] **Step 4:** the template and `test-writer.md` show both forms, and say to use `<i> of <n>` instead of `hand` when only the name repeats.
- [ ] **Step 5:** run again → all pass; `python3 tests/test_skills.py`, `test_agents.py`, `test_route.py` pass. Commit `feat(screens): compare a request field, and pick one of several same-named buttons`.

### Task 2: Two hooks stop refusing harmless commands

**Files:** Modify `plugins/core/hooks/guard_plan.py`, `plugins/core/hooks/guard_links.py` · Test `tests/test_hooks.py`, `tests/test_guard_links.py`

- [ ] **Step 1: failing tests**
  - guard_plan, allowed: `python3 -c "import json;print(json.load(open('.uno/evidence/T7/screen.json')))"`, `python3 -m json.tool .uno/evidence/T7/screen.json`, `cat .uno/evidence/T7/screen.json | python3 -c "import sys;print(len(sys.stdin.read()))"`.
  - guard_plan, blocked: `> screen.json`, `tee`, `cp x …/screen.json`, `mv`, `rm`, `sed -i`, `python3 -c "open('…/screen.json','w')"`, mode `"a"`, `write_text`, `json.dump(`, `os.remove`, `os.replace`, node `writeFileSync`, a heredoc to Python that names the file and has any of these.
  - guard_links with `CASE_FOLD = True`, allowed: `python3 -c 'print(4 / 2)'`, `node -e 'x = a / b'`, `echo a / b`, `printf '%s' 'a .. b'`, `tr '/' ' ' < notes.txt`.
  - guard_links, blocked with `CASE_FOLD` on and off as today: `rm -rf /`, `cp -r / /tmp/x`, `find / -delete`, `bash -c 'rm -rf / x'`, `python3 -c "import shutil; shutil.rmtree('..')"` after `cd .uno`, `python3 -c "import os; os.system('rm -rf / x')"`, `echo x > ../BR-API/f`, `git -C .. status` after `cd .uno`.
- [ ] **Step 2:** run both files → only the "allowed" cases fail.
- [ ] **Step 3: implement**
  - `guard_plan.bash_owner_only`: for `screen.json`, deny on a redirect to it, a `WRITE_CMDS` match, or a write marker in a command that runs an interpreter. The `Interact` rule does not change.
  - `guard_links._bash_find`: for the "holds a linked path" check only, skip the words of `echo`, `printf` and `tr`, and skip a lone `/` or `//` inside the `-c` / `-e` code of `python3`, `python` or `node` when it stands between two operands and the code has no `system`, `subprocess`, `exec`, `spawn`, `rmtree` or `popen`. Redirect targets, linked names and every other check stay.
- [ ] **Step 4:** both files pass, with the earlier 366 and 499 checks unchanged. Commit `fix(hooks): reading screen.json and a division sign are not writes`.

### Task 3: Read the results

**Files:** Create `crates/domain/src/testing.rs`, `crates/adapters-fs/src/testing.rs` · Modify `domain/src/{lib,project}.rs`, `app/src/{ports,dashboard}.rs`, `adapters-fs/src/{lib,store}.rs` · Fixtures `tests/fixtures/data/alpha/{evidence,plans}` (all under `tools/uno-report`)

**Interfaces — produces:**
```rust
pub enum Screen { Pass, Flaky, Fail, NotDone(String), NotNeeded(String), None }
pub enum Word { Pass, Fail, NotDone, NoResult }
pub struct Flow { pub name: String, pub scenarios: Vec<String>, pub result: Word, pub failed_step: Option<u32>, pub why: String }
pub struct Case { pub id: String, pub text: String, pub by_hand: bool, pub result: Word }
pub struct TestResult { pub task: String, pub time: String, pub commit: String, pub code: Option<(Word, String)>,
                        pub screen: Screen, pub flows: Vec<Flow>, pub cases: Vec<Case>, pub shots: Vec<String> }
impl TestResult { pub fn failed(&self) -> bool; pub fn waiting(&self) -> Vec<&str>; }
Project.tests: Vec<TestResult>   // newest first
adapters_fs::shot_ok(name: &str) -> bool
```

- [ ] **Step 1: failing tests** (names say the rule): `screen_json_pass_with_a_failed_flow_is_fail`, `failed_before_is_flaky`, `a_report_saying_screen_pass_without_screen_json_is_none`, `plan_level_none_is_not_needed`, `broken_or_odd_json_gives_none` (truncated, list, `flows: 5`, 2 MB file), `old_reports_give_no_code_word` (a BR-API style `VERIFY: PASS — …` only), `case_text_comes_from_the_plan_table` (Who + What happens, clipped to 160 characters), `hand_case_waits_until_hand_checks_answers`, `hand_answer_for_another_commit_still_waits`, `tasks_sort_newest_first`, `stamp_changes_with_each_file`, `shot_names` (`steps-a-1280.png` ok; `../x.png`, `a.svg`, `.png`, 200 characters refused).
- [ ] **Step 2:** `cargo test --workspace --locked` → the new tests fail to build, then fail.
- [ ] **Step 3:** implement. Folders named `T` + digits only; each file read up to 256 KB; `flows` decide over `result`; case words follow `route.py` (`PASS`, `FAIL`, `NOT DONE`, else no result); time from `screen.json`, else the report's modification time. A task with none of the evidence files gives no `TestResult`.
- [ ] **Step 4:** tests pass, clippy clean with `-D warnings`. Commit `feat(report): read test results`.

### Task 4: Show the results

**Files:** Create `crates/adapters-web/src/tests_tab.rs` · Modify `lib.rs`, `project_page.rs`, `home.rs`, `assets.rs` · Golden files

**Interfaces — consumes** `Project.tests`. **Produces** `tests_tab(p: &Project, i: usize, live: bool) -> String`; `AttnKind::Test` (after `Escalated`) and `AttnKind::Hand` (after `Deliverables`).

- [ ] **Step 1: failing tests**
  - `tab_sits_between_tasks_and_stats` with `role`, `aria-selected`, `tabindex` as the other tabs.
  - `three_numbers_count_tasks`: pass (`Pass`, `Flaky`), fail, no screen result; `NotNeeded` is in none of them and the page says how many.
  - `each_state_has_its_words` in both languages, exactly as in the spec's table.
  - `failed_flow_names_step_and_reason`; `commit_and_time_are_shown`; `empty_project_says_so`.
  - `file_text_is_escaped`: `<img onerror>` in a case, reason and flow name comes out as text.
  - `home_item_for_failed_and_waiting`: `T64: 2 of 3 screen flows failed`, `T61 waits for your check: U6`; a `done` or `dropped` task gives none; the item opens that project on the Tests tab.
- [ ] **Step 2–4:** fail, implement (rows are `<details data-k="t-T64">`, so the existing pane swap keeps them open), pass; update the golden files and read their diff.
- [ ] **Step 5:** commit `feat(report): test results tab and home items`.

### Task 5: Images, only while serving

**Files:** Modify `crates/adapters-web/src/server.rs`, `tests_tab.rs`, `assets.rs`, `src/main.rs` · Test `crates/adapters-web/tests/server.rs`, `tests/e2e_live.py`

**Interfaces:** `GET /shot/{project}/{task}/{name}` → `image/png`. `ProjectStore::shot(&self, project: &str, task: &str, name: &str) -> Option<Vec<u8>>`, default `None`.

- [ ] **Step 1: failing tests**
  - 200 with `image/png` and `Cross-Origin-Resource-Policy: same-origin` for a fixture image.
  - 404 for `..`, `%2e%2e`, `%2f`, an unknown project, `T1x`, a wrong extension, a file that is not PNG, a file over 10 MB, a symlink file, a symlinked `raw`.
  - 403 for a foreign `Host`, and for `Sec-Fetch-Site: cross-site` or `same-site`.
  - `saved_file_has_no_image_or_link`: `render_page` in file mode holds neither `/shot/` nor `<img`, only "9 images (open with --serve)".
  - e2e: open a row, open an image, rewrite `screen.json`: the row and the image stay open and the words change; Escape closes the image and gives focus back.
- [ ] **Step 2–4:** fail, implement (a `<dialog>` with Close, Previous, Next; the image loads when opened), pass, `python3 tools/uno-report/tests/e2e_live.py` passes.
- [ ] **Step 5:** commit `feat(report): open the screenshots while serving`.

### Task 6: Documents, release, whole-branch check

- [ ] `CHANGELOG.md` (v0.5.60, with the limits), `ARCHITECTURE.md`, `README.md`; both manuals in `Claude outputs/test-results/`; versions 0.5.60.
- [ ] All `tests/test_*.py` with `UNO_REQUIRE_BROWSER=1`, Rust workspace tests, clippy, `e2e_live.py`.
- [ ] Try it on a copy of the real `rbt-chatbot-app` data folder: T63 pass 4/4, T64 fail 1/3, T61 fail 3/6 with U6 waiting, T62 no screen result. Look at the page at 375 and 1280 px, light and dark.
- [ ] One fresh reviewer on the whole branch, one fix pass, then hand over for the owner to push.
