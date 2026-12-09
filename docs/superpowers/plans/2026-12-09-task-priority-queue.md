# Task Priority Queue Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** งานมีความสำคัญ P1–P3 และมีคิว "ทำต่อไป" ที่คิดจากความสำคัญกับ `depends_on` เห็นได้ทั้งจาก script ของ Uno และ dashboard

**Architecture:** กติกาคิวเขียนสองที่: `plugins/core/scripts/task_queue.py` (ให้ Uno ใช้) และ `domain::queue` (Rust, dashboard) ทั้งคู่ต้องผ่านไฟล์ case ร่วม `tests/fixtures/task_queue_cases.json` จึงไม่มีทางคิดต่างกันโดยไม่มีใครเห็น

**Tech Stack:** Python 3 (stdlib), Rust workspace `tools/uno-report`, Markdown skills

**Spec:** `docs/superpowers/specs/2026-12-09-task-priority-queue-design.md`

## Global Constraints

- ค่า: `P1` · `P2` · `P3`; ว่าง/ไม่รู้จัก = นับเป็น 2 ตอนเรียง, แสดง `—`, JSON `own: null`
- อ่านช่องตามชื่อหัว `Priority`, `depends_on`, `Status`, `ID`, `Task` (ไม่มีก็ได้)
- คิวมีแค่ `ready` และ `proposed`; งานอื่นที่ยังไม่ปิดไม่อยู่ในคิว; `done`/`merged` คือเสร็จ
- script อ่านอย่างเดียว ไม่เขียนไฟล์ใด
- ห้ามเริ่มงานเองตามคิว: Uno เสนอ เจ้าของยืนยัน
- version `0.5.48`

## Review Focus

1. ตาราง `tasks.md` มีหลายตาราง หรือมีแถวซ้ำ ID: ใช้แถวแรกเหมือน `parse_tasks` เดิม (Python ต้องทำเหมือนกัน)
2. ค่าในเซลล์มี markdown (`**P1**`, `` `ready` ``, `T3 (api)`): ตัด `*` และ `` ` `` แล้วอ่านคำแรกเหมือนสถานะ, `depends_on` อ่านทุก `T<เลข>`
3. งานรอตัวเอง (`T3` ใน depends_on ของ T3): นับเป็นวน ไม่ค้าง
4. ยกระดับผ่านงานที่กำลังทำ (`in-progress` P1 รอ T4): ยังยก T4 เพราะผู้รอยังไม่ปิด
5. tasks.md ไม่มีหรืออ่านไม่ได้: script บอกเป็นข้อความเดียว exit 0, dashboard ไม่มีส่วนคิว

---

### Task 1: case ร่วมและ `task_queue.py`

**Files:**
- Create: `tests/fixtures/task_queue_cases.json`, `plugins/core/scripts/task_queue.py`, `tests/test_task_queue.py`
- Modify: `plugins/core/hooks/allow_uno_scripts.py` (`SCRIPTS` เพิ่ม `"task_queue.py"` และข้อความเหตุผล), `tests/test_hooks.py` (case อนุญาต `task_queue.py --json`)

**Interfaces:**
- Produces:
  - case: `[{"name": str, "tasks_md": str, "queue": [{"id": "T4", "group": "ready"|"proposed"|"waiting", "own": 1|2|3|null, "effective": 1|2|3, "raised_by": "T9"|null, "waits": [{"id": "T3", "why": "open"|"dropped"|"missing"|"cycle"}]}]}]` เรียงตามลำดับคิว
  - `task_queue.py [--tasks PATH] [--json]` ค่าเริ่ม `.uno/tasks.md`; `--json` พิมพ์รายการแบบเดียวกับ `queue` ด้านบน; ไม่มี `--json` พิมพ์ตารางอ่านง่ายสามกลุ่ม; ไฟล์ไม่มี → `no .uno/tasks.md` exit 0
  - `raised_by`: งานผู้รอที่ทำให้ `effective` สูงขึ้น (ถ้าหลายตัว เอาที่ priority สูงสุด แล้วเลขน้อยสุด); `null` ถ้าไม่ได้ยก

- [ ] **Step 1: เขียน case** อย่างน้อยเหล่านี้ (ชื่อ case ตามนี้)
  - `basic order`: ready P3 T1, ready P1 T2, proposed P2 T3 → `T2, T1, T3`
  - `raise through chain`: T9 ready P1 depends T5; T5 ready P3 depends T4; T4 ready P3 → T4 ready effective 1 raised_by T9; T5, T9 waiting (open)
  - `raise via in-progress`: T7 in-progress P1 depends T4; T4 ready P3 → T4 effective 1 raised_by T7 (T7 ไม่อยู่ในคิว)
  - `dropped and missing deps`: T2 depends T1 (dropped) → waiting dropped; T3 depends T8 (ไม่มี) → waiting missing
  - `cycle and self`: T1↔T2 ready → waiting cycle ทั้งคู่; T3 depends T3 → waiting cycle
  - `no priority column`: ตารางเก่าไม่มี Priority → own null, effective 2, เรียงตามเลข
  - `markdown cells`: `**P1**`, `` `ready` ``, `T3 (api), T5`, ค่า `high`/`p1` → `p1` นับเป็น P1, `high` เป็น null
  - `done deps and duplicates`: dep ที่ `merged` นับว่าเสร็จ; แถว ID ซ้ำใช้แถวแรก
- [ ] **Step 2: เขียน test** `tests/test_task_queue.py`: สำหรับทุก case เขียน `tasks_md` ลง temp แล้วรัน `task_queue.py --tasks <file> --json` ต้องได้ `queue` ตรงทุกช่อง; เพิ่ม `no file → exit 0 and "no .uno/tasks.md"`; รูปแบบ `check(name, got, want)` และบรรทัดสรุป `UNO task_queue tests: N/N passed` เหมือน test อื่น
- [ ] **Step 3:** รัน `python3 tests/test_task_queue.py` ต้องไม่ผ่าน (ไม่มี script)
- [ ] **Step 4:** ทำ `task_queue.py`: `parse(text) -> list[dict]`, `queue(tasks) -> list[dict]` ตามกติกาใน spec ข้อ "กติกาคิว"; วนกันหาโดยดูว่าจากงานนั้นเดินตาม deps กลับมาถึงตัวเองได้ไหม (กันวนด้วย visited); งานที่เข้ากลุ่ม `waiting` แต่ละตัวบอก why ของ dep ทุกตัวที่ยังไม่ผ่าน
- [ ] **Step 5:** แก้ `allow_uno_scripts.py` และเพิ่ม case ใน `tests/test_hooks.py`
- [ ] **Step 6:** รัน `python3 tests/test_task_queue.py` และ `python3 tests/test_hooks.py` ต้องผ่าน (test_hooks อาจมี 2 ตัวเดิมของ guard_danger ที่ล้มเฉพาะเครื่องนี้)
- [ ] **Step 7:** commit `feat(task_queue): priority-aware queue script with shared cases`

### Task 2: Rust อ่านช่องใหม่และคิดคิว

**Files:**
- Create: `tools/uno-report/crates/domain/src/queue.rs` (ประกาศใน `lib.rs`), `tools/uno-report/crates/adapters-fs/tests/queue_cases.rs`
- Modify: `crates/domain/src/task.rs` (`Task` เพิ่ม `priority: String`, `depends_on: Vec<String>`), `crates/adapters-fs/src/tasks.rs`

**Interfaces:**
- Consumes: case JSON จาก Task 1
- Produces:
  - `pub enum Group { Ready, Proposed, Waiting }`, `pub enum Why { Open, Dropped, Missing, Cycle }`
  - `pub struct QueueItem { pub id: String, pub title: String, pub group: Group, pub own: Option<u8>, pub effective: u8, pub raised_by: Option<String>, pub waits: Vec<(String, Why)> }`
  - `pub fn queue(tasks: &[Task]) -> Vec<QueueItem>` (เรียงแล้ว)
  - `Project.queue: Vec<QueueItem>` เติมใน `finish()`

- [ ] **Step 1: test** `queue_cases.rs`: อ่าน `../../../../tests/fixtures/task_queue_cases.json`, ทุก case `parse_tasks(tasks_md)` → `queue()` → เทียบกับ `queue` ทุกช่อง (แปลง enum เป็นสตริงตัวเล็ก); และใน `tasks.rs` test เดิม: ตารางไม่มี Priority/depends_on ยังอ่านได้ ค่าเป็น `""`/ว่าง
- [ ] **Step 2:** `cargo test -q --workspace` ต้องไม่ผ่าน (compile)
- [ ] **Step 3:** ทำ parser และ `queue` ตามกติกาเดียวกับ Python
- [ ] **Step 4:** `cargo test -q --workspace` ต้องผ่าน (`adapters-os` reachable test อาจล้มบน Mac เจ้าของ ไม่เกี่ยว)
- [ ] **Step 5:** commit `feat(dashboard): read Priority and depends_on, compute the task queue`

### Task 3: หน้า dashboard

**Files:**
- Modify: `crates/adapters-web/src/views.rs`, `tests/fixtures/data/alpha/tasks.md`, `tests/golden/report.html`, `crates/adapters-fs/tests/fs.rs` ถ้าจำนวนงานใน fixture เปลี่ยน

**Interfaces:**
- Consumes: `Project.queue`, `Task.priority`

- [ ] **Step 1: test** ใน `views.rs`
  - `queue_section(&Project::default()) == ""`
  - โปรเจกต์ที่มีคิว: มี `Up next` / `คิวงาน`, ลำดับเลข `1.` ก่อนงานที่ effective สูงสุด, ข้อความยก `raised for T9` / `ยกขึ้นเพราะ T9 รออยู่`, งานติดรอแสดง `waiting for T3` / `รอ T3`
  - `task_table` มีหัว `Priority` / `ความสำคัญ`, ค่าว่างแสดง `—`
  - `tiles_for` มี `Ready to start` / `พร้อมเริ่ม` เมื่อมีงานกลุ่ม Ready อย่างน้อย 1 เท่านั้น
- [ ] **Step 2:** `cargo test -q -p adapters-web` ต้องไม่ผ่าน
- [ ] **Step 3:** ทำ `pub(crate) fn queue_section(p: &Project) -> String` วางก่อน "Tasks in progress" ใน `project_view`; สามกลุ่มเรียงตาม spec, ป้าย P1–P3 ใช้ class pill ที่มีอยู่; เพิ่มคอลัมน์ใน `task_table`; ใบในหน้ารวม
- [ ] **Step 4:** fixture alpha เพิ่มคอลัมน์ `Priority`, `depends_on` และงาน `ready`/`proposed` ให้มีการยกระดับหนึ่งครั้ง; `UNO_GOLDEN_WRITE=1 cargo test -q --test golden` แล้วดู diff ว่าเพิ่มเฉพาะส่วนใหม่
- [ ] **Step 5:** `cargo test -q --workspace` ต้องผ่าน
- [ ] **Step 6:** commit `feat(dashboard): Up next queue, priority column, ready tile`

### Task 4: skills, agents, ออกรุ่น

**Files:**
- Modify: `plugins/core/skills/work/SKILL.md`, `plugins/core/skills/work/templates/tasks.md`, `plugins/core/agents/intake-triager.md`, `plugins/core/skills/onboard/SKILL.md`, `tests/test_skills.py`, `tests/test_agents.py`, `CHANGELOG.md`, `plugin.json`, `Cargo.toml`, `Cargo.lock`

- [ ] **Step 1: test**
  - `test_skills.py` `case_work_without_task_id_suggests_from_queue`: work SKILL มี `task_queue.py`, `without a task id`, `owner confirms`
  - `case_tasks_template_has_priority`: หัวตารางมี `| Priority |` ต่อจาก `| Task |` และมีบรรทัดอธิบาย `P1`, `P2`, `P3`
  - `case_onboard_starters_are_p3`: Phase 5 มี `P3`
  - `test_agents.py`: intake-triager มี `Priority` และ `P1`
- [ ] **Step 2:** รัน test ต้องไม่ผ่าน
- [ ] **Step 3:** แก้ข้อความ:
  - work: ถ้าไม่มีรหัสงาน (without a task id) Uno รัน `python3 "<this plugin>/scripts/task_queue.py"` แล้วเสนองานแรกในกลุ่ม ready พร้อมเหตุผลที่ยก (ถ้ามี) owner confirms ก่อนเริ่ม; ไม่มี ready → บอกงานแรกที่รออนุมัติหรือที่ติดรอ
  - template: ช่อง `Priority` และบรรทัด `Priority: P1 (do first) · P2 · P3 (when time allows). Empty counts as P2.`
  - intake-triager: ใส่ Priority ทุกแถวใหม่ และรายงานเหตุผลหนึ่งบรรทัดต่องาน
  - onboard Phase 5: starter tasks are `P3`
- [ ] **Step 4:** รัน test skills/agents ต้องผ่าน
- [ ] **Step 5:** version 0.5.48 ทั้งสามไฟล์, CHANGELOG (รวม "After updating": โปรเจกต์เดิมเพิ่มหัว `Priority` ต่อจาก `Task` และ `|---|` ในแถวคั่น ทุกแถวใส่ค่าหรือปล่อยว่าง; ไม่เพิ่มก็ได้ คิวยังทำงานโดยนับเป็น P2), `cargo test -q --test version`
- [ ] **Step 6:** รันทุกชุด: `tests/test_*.py`, `cargo test -q --workspace`, `scripts/check_no_company_data.py`
- [ ] **Step 7:** commit `chore: v0.5.48 task priority and queue`
