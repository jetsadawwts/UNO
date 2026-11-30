# Plan: uno-report follows the flow redesign (v0.5.39)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-30. Nothing has been implemented.
**Source:** the owner asked that the dashboard catch up with phases 1–5 ("ทุกข้อ ให้มันใช้ได้"). Today `tools/uno-report` reads only `audit.log`, `tasks.md`, heartbeats, `office.log` and server checks. Two things are missing:
- names for the hook rules added since v0.5.28;
- the ledger, which now holds each task's deliverables.

**Gate:** no file changes until the owner approves this plan.

## 1. Hook rule names (small)

`rule_names` in `adapters-web/src/html.rs` shows raw codes for every rule added in the redesign, and its `browser` entry never matches: the hook writes `browser-host`.

| Code | English | Thai |
|---|---|---|
| `lead-one-command` | Uno chained commands (guard_lead_bash) | Uno ต่อหลายคำสั่งในครั้งเดียว (guard_lead_bash) |
| `lead-read-only` | Uno ran a non-read command (guard_lead_bash) | Uno รันคำสั่งที่ไม่ใช่การอ่าน (guard_lead_bash) |
| `member-scope` | Member wrote outside its scope (guard_zones) | สมาชิกเขียนไฟล์นอกขอบเขต (guard_zones) |
| `preview-shell` | Server started from the shell (guard_danger) | เปิด server ด้วย shell (guard_danger) |
| `browser-host` | Out-of-scope site (guard_browser) | เว็บนอกขอบเขต (guard_browser), replacing the dead `browser` entry |
| `danger` | Asked the owner first (guard_danger) | ถามเจ้าของก่อนรัน (guard_danger) |

## 2. The ledger on the dashboard

**Read** (`adapters-fs`): for each project folder, `tasks/<task-id>/ledger.json`, the file `ledger.py` writes. Keep only `id`, `rule`, `status` and `reason` per item; evidence names and anything else are ignored. A file that does not parse is skipped, as with the other files. Ledger files join the change signature, so `--serve` refreshes when an item changes.

**Model** (`domain`): `Deliverable { task, id, rule, status, reason }` and `Project::deliverables`. The member's name comes from the rule id prefix (`gamma-ui` → Gamma), with the same names the Office tab uses.

**Show** (`adapters-web`, English and Thai like every other view):

| Where | What |
|---|---|
| Task tables (project view, "Tasks in progress" and "All tasks") | A new **Deliverables** column for tasks that have a ledger, e.g. `5/7 done · 1 no-preview · 1 dropped`. It is empty for tasks without a ledger (older tasks). |
| Project view, under "Tasks in progress" | **Open deliverables:** one row per item that is not `done` or `dropped` in a task that is not done. Columns: task, member, rule, status pill and reason in words (`no-preview` → "no preview to check", `owner-skipped` → "the owner said no"). |
| Tiles (overview and project) | **Deliverables needing attention:** the count of `conditionally-complete` and `incomplete` items in open tasks. |
| Office tab | No change. |

Statuses and reason codes get English and Thai names. Unknown codes show as written, as today.

## 3. Tests

| Suite | New cases |
|---|---|
| `adapters-fs` | ledger parsing: good file; broken file skipped; only id/rule/status/reason kept; ledger change changes the signature |
| `domain` | member from rule id; counts per task |
| `adapters-web` | rule names for all six codes; Deliverables column text; open-deliverables rows with reason words; tile count; no ledger → empty cell, no section |
| `tests/golden.rs` | fixtures `alpha` and `beta` get one ledger each (invented names). The golden page changes on purpose; regenerated with the command in `golden.rs` and the diff reviewed |
| `cargo test --locked --workspace` | all green |

## 4. Not changed

- What uno-report may do: it reads only, binds to 127.0.0.1 only, and never acts on what the browser sends.
- Evidence files (screenshots, reports) are not read or linked: they stay in the task folder.
- The Office tab and the server checks.
- The plugin, apart from the version number.

## 5. After

1. Version 0.5.39, CHANGELOG, `ARCHITECTURE.md` (the ledger in the read list), the manuals' dashboard section.
2. On the Mac: `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, then restart `uno-report --serve` if it runs.
