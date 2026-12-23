# Screen Tests (v0.5.59) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** UNO runs click-and-type screen steps the owner approved in the plan, and never reports a pass for a screen nobody tested.

**Architecture:** A new script, `screen_steps.py`, parses a small step language from the approved plan and drives headless Chromium, reusing `doc_capture.py`'s host, profile and preview code. Both scripts write `screen.json`; `route.py` reads it at C4. Instructions, templates and the smoke test follow.

**Tech Stack:** Python 3 standard library, Playwright (already the capture dependency), GitHub Actions.

**Status:** waiting for the owner's own scenarios (spec, "Scenario ของงานนี้เอง"). Each row added there gets a test in the task that owns it before coding starts.

**Spec:** `docs/superpowers/specs/2026-12-23-screen-tests-design.md`

## Global Constraints

- Branch `feat/screen-tests` from `origin/main`; release `0.5.59` (plugin and `tools/uno-report` carry the same number).
- `doc_capture.py` keeps never acting: `case_never_acts` stays unchanged and passes.
- Steps run only from `.uno/plans/<task>.md` with a valid approval, and only with `- Data: fake` and `- Interact: allowed`.
- Never stored or printed: query values, typed text, request or response bodies, hosts.
- Script exit codes stay: `0` pass · `1` refused or failed · `3` bad input · `4` no browser.
- Hooks never crash a session: on their own error they allow, as today.
- New owner-facing text in English and Thai where the file already has both.

## Review Focus

1. A plan edited after approval: refuse, run nothing (Task 2).
2. `screen.json` from an older commit: counts as not done, not as a pass (Task 4).
3. A step whose button matches two elements: fail that step and say so, never click the first (Task 2).
4. An approved plan written before v0.5.59, with no `On screen:` line or `## Scenarios`: C4 reports it as undeclared, it does not crash or block (Task 4).
5. Fake test values in Thai and quotes inside a step: parsed exactly or refused with the line number (Task 1).

---

### Task 1: Scenarios and the step language

**Files:** Create `plugins/core/scripts/screen_plan.py`, `tests/test_screen_steps.py`

**Interfaces — Produces:**
- `Step(line: int, verb: str, args: tuple)` and `Flow(name: str, scenarios: list[str], steps: list[Step])` (named tuples); the heading is `### <name> (U1, S2)`
- `Scenario(id, side, who_or_where, event, expected, source, causes, by, reason)`: `side` is `user` (ids `U1`…, `source` is `bug T<n>`, `owner`, `guide` or `assumed`) or `system` (ids `S1`…, `causes` lists `U` ids or `—`), and `parse_scenarios(plan_text) -> list[Scenario] | None` (`None` = the section says `none: <reason>`); raises `PlanError`
- `check_coverage(scenarios, flows) -> list[str]`: one message per gap
- `critical(plan_text) -> tuple[bool, str] | None` from `- Critical:` in the plan header; `parse_invariants(plan_text) -> list[str]` from `## Invariants` (ids `I1`…, each with its guard's `file:line` and its test)
- `parse_flows(plan_text: str) -> list[Flow]`; raises `PlanError(line, why)`
- `screen_level(plan_text: str) -> str | None`: the value of `- On screen:` in `## Verification`: `none`, `smoke`, `steps` or `by-hand`; `None` when absent
- `safe_path(path: str) -> str`: `/chatbot?hn=1&usr=x` → `/chatbot?hn&usr`

**Grammar**, one numbered step per line, inside `### <name>` (a-z, 0-9, `-`) under `## Screen steps`:

| Step | Args |
|---|---|
| `open <path>` | path starts with `/`, may have a query, no `<` or `>` |
| `click <target>` | |
| `fill <target> with "<text>"` | |
| `select <target> option "<text>"` | |
| `press "<key>"` | `Enter`, `Escape`, `Tab`, `ArrowUp`, `ArrowDown` only |
| `wait <n>s` | 1 to 60 |
| `expect text "<text>"` / `expect no text "<text>"` | |
| `expect url has "<text>"` / `expect url without "<text>"` | |
| `expect request "<part>" <n> times` | requests since the last `open` |
| `expect last request "<part>" with "<field>"` / `without "<field>"` | looks in the request body |
| `shot <name>` | a-z, 0-9, `-` |

`<target>` is `button`, `link`, `label`, `placeholder`, `text` or `testid`, then `"<name>"`. Inside quotes `\"` is a quote and `\\` a backslash.

- [ ] **Step 1: Write failing tests**: `case_parse_every_verb`; `case_thai_and_escaped_quotes` (`fill label "ชื่อ" with "a \"b\""` → value `a "b"`); `case_bad_lines_name_the_line` for an unknown verb, a missing quote, `open http://x`, `open /a?hn=<fake>`, `press "Control+W"`, `wait 0s`, a flow with no `open` first, two flows with one name, and a flow with no `expect`; `case_screen_level` for the four values, a missing line, and `smoke + steps` (→ `PlanError`); `case_safe_path`.
  Scenarios: `case_scenarios_parse` (the spec's example, an `owner` row, `none: docs only`); `case_both_sides_required` (a missing side without `none: <reason>` is a gap); `case_causes_name_real_rows`; `case_unpaired_user_row_is_a_note` (a `U` row no `S` row can cause: listed as a note, not a gap); `case_empty_cell_is_refused`; `case_screen_row_needs_a_flow`; `case_flow_names_unknown_scenario`; `case_hand_needs_a_reason`; `case_critical_yes_needs_a_reason_and_an_invariant`; `case_invariant_needs_guard_and_test`; `case_bad_source_or_tested_by_names_the_line`.
- [ ] **Step 2: Run** `python3 tests/test_screen_steps.py` — expected: fails, no module `screen_plan`.
- [ ] **Step 3: Implement** with `re` only. Every flow must start with `open` and have at least one `expect`.
- [ ] **Step 4: Run** — expected: all pass.
- [ ] **Step 5: Commit** `feat(screens): step language for screen tests`

### Task 2: Run the steps

**Files:** Create `plugins/core/scripts/screen_steps.py`; modify `tests/test_screen_steps.py`

**Interfaces**
- Consumes: Task 1; from `doc_capture`: `settings`, `ensure_preview`, `stop_preview`, `host_ok`, `known_task`, `Refused`, `BadInput`; `plan_hash` and `approval_status` from `hooks/guard_plan.py` (import by path, not copied)
- Produces: CLI `screen_steps.py --task T63 [--flow <name>] [--viewport 1280] [--start]`; `write_result(root, task, part, data)` in `screen_plan.py`, which merges one part (`smoke` or `steps`) into `.uno/evidence/<task>/screen.json`:
  `{"version": 1, "smoke": {"result", "commit", "time", "reason", "pages"}, "steps": {"result", "commit", "time", "reason", "flows": [{"name", "scenarios", "result", "failed_step", "why"}]}}`; `result` is `pass`, `fail` or `not-done`

- [ ] **Step 1: Write failing tests**, using a local test page with a form, a duplicated button and a `fetch` POST:
  - `case_browser_flow_passes`: fill, click, `expect text`, `expect request … 1 times`, `expect last request … without "patient_info"`; exit 0; result `pass`; the shot exists as `steps-<flow>-<name>-1280.png` and is in `manifest.json`
  - `case_browser_failed_expect`: exit 1; `failed_step` is the step number; later flows still run; a shot `steps-<flow>-failed-1280.png` is saved
  - `case_browser_ambiguous_target`: two buttons with one name → that step fails with `why` = `2 elements match`
  - `case_browser_password_field_stops`: exit 1, `login-needed`, checked after every step
  - `case_browser_other_hosts_never_reached`: a `fetch` and a WebSocket to another host are blocked
  - `case_browser_no_values_stored`: the query value, the typed text and the body appear in no file under `evidence/` and not in the output
  - `case_not_approved_is_refused` and `case_edited_after_approval_is_refused`: exit 1, nothing opened
  - `case_interact_not_allowed`: exit 1; the message names the line to add
  - `case_no_playwright_exit_4`: result `not-done`, reason `no-browser`
- [ ] **Step 2: Run** — expected: the new cases fail.
- [ ] **Step 3: Implement.** One new browser context per flow; each step has 20 s, `expect` polls until then (counts of `0 times` and `no text` wait for network idle, at most 5 s, then check once). `route` for requests and `route_web_socket` for sockets use the same host rule. Downloads off, dialogs dismissed, service workers blocked.
- [ ] **Step 4: Run** — expected: all pass, none skipped. Every `S` row of the spec's own table is covered by a named case here or in Task 1, 3 or 4; add `case_browser_app_dies_mid_flow` (S6) and `case_two_tasks_do_not_mix` (S10).
- [ ] **Step 5: Commit** `feat(screens): run approved screen steps in headless Chromium`

### Task 3: Capture with a query, and a readiness check

**Files:** Modify `plugins/core/scripts/doc_capture.py`, `tests/test_capture.py`

**Interfaces — Produces:** `doc_capture.py --check` (no `--task`): prints one line per problem, then `READY: yes` or `READY: no`; exit 0, 1 or 4. `--smoke` writes the `smoke` part of `screen.json`, also when refused.

- [ ] **Step 1: Write failing tests**: `case_query_allowed_values_dropped` (`Main pages: /a?hn=TEST1` is captured; `manifest.json`, `screen.json` and output hold `/a?hn`, never `TEST1`; the image name has no value); `case_placeholder_page_says_so` (`/chatbot?hn=<fake>` → exit 3, message `still a placeholder`); `case_check_reports_each_problem` (no Playwright, `Data: none`, placeholder page, no `Run` in backticks: each named; a project with `URL: none` → `READY: yes`); `case_smoke_result_file` (HTTP 200 without console errors → `pass`; status 400 or above, or a page error → `fail`; refused → `not-done` with the reason).
- [ ] **Step 2: Run** `python3 tests/test_capture.py` — expected: the four new cases fail.
- [ ] **Step 3: Implement**, storing paths through `safe_path`.
- [ ] **Step 4: Run** — expected: all pass; `case_never_acts` unchanged.
- [ ] **Step 5: Commit** `feat(screens): pages with a query, readiness check, smoke result file`

### Task 4: Checkpoints and hooks

**Files:** Modify `plugins/core/scripts/route.py`, `plugins/core/scripts/ledger.py`, `plugins/core/hooks/allow_uno_scripts.py`; tests `tests/test_route.py`, `tests/test_hooks.py`

**Interfaces — Consumes:** `screen_level`, `parse_flows`, `screen.json`. **Produces:** `c4` output `close.screen`: `{"level", "result", "why"}`.

- [ ] **Step 1: Write failing tests**
  - C1: no `On screen:` line → exit 3 naming the line; `steps` without a valid `## Screen steps` → exit 3 with the line number; `by-hand` without a reason → exit 3; no `## Scenarios` section → exit 3; no `- Critical:` line → exit 3; `Critical: yes` without `## Invariants` → exit 3; each `check_coverage` gap is listed, exit 3
  - C4: the five rows of the spec's table; a pass from another commit → `why: "tested on another commit"`; no `On screen:` line → `result: "undeclared"`, `pass-with-reasons`; `level: steps` needs both parts to pass
  - C4 on a critical task: a scenario or invariant without a pass is `partial` and named; a missing `.uno/evidence/<task>/delta-mutation.md` → `blocked`
  - `ledger.py` accepts the reason `needs-hand-check`
  - Hook: `screen_steps.py` runs without a prompt for `core:test-writer` only; for Gamma, Theta and Uno it is not auto-allowed; `doc_capture.py --check` is allowed for Uno too
- [ ] **Step 2: Run** both test files — expected: the new cases fail.
- [ ] **Step 3: Implement.** `result: fail` goes into `close.blocked`; `not-done`, `undeclared` and `by-hand` go into `close.partial`.
- [ ] **Step 4: Run** all of `tests/test_*.py` — expected: all pass.
- [ ] **Step 5: Commit** `feat(screens): C1 asks for a screen level, C4 reads the result`

### Task 5: Instructions and templates

**Files:** Modify `skills/work/SKILL.md` (sections 0, 3, 6, 8), `skills/work/templates/plan.md`, `skills/onboard/SKILL.md`, `skills/onboard/templates/project-profile.md`, `agents/test-writer.md`, `agents/incident-scribe.md`, `agents/security-reviewer.md`, `agents/release-manager.md`, all under `plugins/core/`; tests `tests/test_agents.py`, `tests/test_skills.py`

- [ ] **Step 1: Write failing tests** that pin these texts:
  - `test-writer.md`: the verify reply starts with `CODE: PASS | FAIL`, `SCREEN: PASS | FAIL | NOT DONE — <reason> | NOT NEEDED`, then `VERIFY: PASS | FAIL | CODE ONLY`; `VERIFY: PASS` only when CODE is PASS and SCREEN is PASS or NOT NEEDED
  - `plan.md`: a `## Scenarios` table before the steps, with both sides, the columns of the spec and the question lists in a comment
  - `test-writer.md`: new `mode: scenarios`, used while planning: writes scenarios before any test, from both sides, with the spec's two tables and question lists. System side: from the code to change and its callers (Beta's answer), each row with `file:line`. User side: things a real user of this app does in a normal working day; sources in this order: the profile's users and critical flows, past bugs in `tasks.md` and incidents, the user guide, then its own thinking, marked `assumed`. It pairs the two sides, looks again at every row without a partner, orders rows by how often and how badly they hurt, and moves a user row to the system side when it cannot say who would meet it; its tests name the scenario id; the verify reply has one line per scenario, `U1: PASS | FAIL | NOT DONE — <reason>`
  - `work/SKILL.md` section 3: Delta's scenarios are in the plan before the steps; when Uno shows the plan it points at the `assumed` rows and asks the owner which ones really happen and what is missing; rows with source `owner` are removed only by the owner
  - `plan.md`: `- On screen: none | smoke | steps | by-hand — <reason>` and a `## Screen steps` section
  - `project-profile.md`: `- Interact: none` with a comment that only the owner sets `allowed`, after checking which backend the app talks to
  - `work/SKILL.md`: section 0 runs `doc_capture.py --check` for a project with a preview URL and stops with a joint decision when it says `READY: no`: fix it now, or go on with `by-hand`
  - `work/SKILL.md`, critical tasks: Delta and Epsilon (`mode: scenarios`) each write scenarios without seeing the other's; Uno merges them and marks the rows only one of them found; only the owner may set `Critical: no` on a task that touches patient choice or data, medicines, results, access or stored records
  - `test-writer.md`, `mode: mutation`: for each invariant, in a throwaway copy outside the repo, remove its guard and run its test: the test must fail; then a seeded run of at least 1,000 generated values on the function that holds the rule; report saved by Uno as `delta-mutation.md`
  - `security-reviewer.md`: `mode: scenarios`, privacy and wrong-person cases first
  - `incident-scribe.md`: the incident record names the scenario that was missed and its side, for the next plan that touches the same place
  - `release-manager.md`: the PR text has `## Tested` with the CODE and SCREEN lines first; condition 10 reads `close.screen`
- [ ] **Step 2: Run** both files — expected: the new cases fail.
- [ ] **Step 3: Write the texts.** Delta drafts the steps while planning, from the real labels in the code. For logic and UI tasks the level is `steps` unless the plan says why not. The final report to the owner starts with the CODE and SCREEN lines, then the scenarios.
- [ ] **Step 4: Run** — expected: all pass.
- [ ] **Step 5: Commit** `feat(screens): plans, verify and PRs say what was tested on screen`

### Task 6: No silent skips, docs and release

**Files:** Modify `tests/test_capture.py`, `tests/test_doc_check.py`, `tests/test_screen_steps.py`, `scripts/smoke_test.sh`, `scripts/make_sandbox.sh`, `.github/workflows/ci.yml`, `README.md`, `ONBOARDING.md`, `CHANGELOG.md`, the three version files; new copies of both manuals in `Claude outputs/screen-tests/`

- [ ] **Step 1: Write the failing check.** With `UNO_REQUIRE_BROWSER=1`, a missing browser makes the three browser test files exit 1 instead of skipping. Prove it by running each with a fake `playwright.py` that raises `ImportError`.
- [ ] **Step 2: Implement it**; `smoke_test.sh` and CI set the variable. CI installs a pinned Playwright and `python -m playwright install --with-deps chromium`. `make_sandbox.sh --web` gets `- Interact: allowed`, and its site a button for one flow.
- [ ] **Step 3: Docs.** CHANGELOG "After updating": update `core@uno`; run `doc_capture.py --check` in each web project; fix `Main pages`; the owner adds `- Interact: allowed` where the backend is a test one. Plans already approved keep working.
- [ ] **Step 4: Verify.** All Python tests with `UNO_REQUIRE_BROWSER=1`; clippy and Rust tests; then one real run in the sandbox: a flow that passes, and the same flow with a wrong `expect` that fails and blocks C4.
- [ ] **Step 5: Commit** `chore(release): v0.5.59 screen tests that click`, then a review of the whole branch, then hand over for the owner to push.

## After release: prove it on real work

In rbt-chatbot-app, a flow for T63 (patient link, send, plain link, send, no `patient_info`). It needs the owner's `- Interact: allowed`. The result decides what v0.5.60 shows on the dashboard.

## Rollback

Reinstall v0.5.58. Profiles and plans with the new lines still work there: the old version ignores them.
