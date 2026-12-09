# Dashboard Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** หน้ารวม หน้าโครงการ และแท็บสถิติของ uno-report ตามแบบที่อนุมัติบน canvas

**Architecture:** ยังเป็น HTML ที่ server สร้างทั้งหมด และ JS สลับการแสดงผลเหมือนเดิม (`.view`, `.pview`, `showP`) งานแบ่งตามหน้าที่: `home.rs` (หน้ารวม), `project_page.rs` (หน้าโครงการ), `stats.rs` (แท็บสถิติ) ส่วน `views.rs` เก็บของที่ใช้ร่วม ชื่อ `overview(..)` และ `project_view(..)` คงไว้ เพราะ `panes.rs` (live update) เรียกตามชื่อนี้

**Tech Stack:** Rust workspace `tools/uno-report` (crate `adapters-web`), CSS/JS ใน `assets.rs`

**Spec:** `docs/superpowers/specs/2026-12-09-dashboard-redesign-design.md`
หน้าตา: canvas https://claude.ai/artifact/3ggDga1VD8xZjgjpd1mAbp แผ่น "แบบใหม่ทั้งหน้า" และ "หน้าโครงการ"

## Global Constraints

- ข้อความทุกจุดผ่าน `t(en, th)` และ `esc` ห้ามเอาข้อความจากข้อมูลใส่ HTML ตรงๆ
- สีมาจากตัวแปร CSS เดิม (`--bg --fg --muted --line --card --c1..--c6`) ทั้งธีมสว่างและมืด
- ใช้ได้ที่กว้าง 390 px: คอลัมน์ซ้อนกัน ตารางอยู่ในกล่อง `overflow-x:auto`
- แท็บออฟฟิศและคู่มือไม่เปลี่ยน; `#psel` ยังคงเป็นค่าโครงการที่เปิดอยู่ (ออฟฟิศและ live update ใช้) แต่ซ่อนจากผู้ใช้
- live update (`refresh()`) ต้องเติมแท็บสถิติด้วย และคืนค่าตัวกรอง แท็บในหน้าโครงการ และตัวกรองงานหลังรีเฟรช
- version `0.5.49`

## Review Focus

1. ชื่อโครงการมีช่องว่าง เครื่องหมายคำพูด หรือภาษาไทย: ตัวกรองต้องเลือกถูกโครงการ (ค่าใน `data-proj` ผ่าน `esc`, JS เทียบตรงตัว)
2. ยังไม่มีโครงการเลย (`projects` ว่าง): หน้ารวมแสดงข้อความว่าง ไม่มีส่วนที่พัง
3. โครงการที่จำไว้ใน localStorage ไม่มีแล้ว: กลับไปหน้ารวมและตัวกรอง "ทุกโครงการ"
4. "ต้องจัดการ" มีเกิน 8 รายการ: แสดง 8 และ "อีก N รายการ" ที่กางได้
5. ชื่องานหรือชื่อโมเดลยาวมาก: ตัดหรือขึ้นบรรทัดใหม่ ไม่ดันความกว้างหน้าเกินจอ

---

### Task 1: รายการ "ต้องจัดการ" และคิวรวม (ข้อมูล)

**Files:**
- Create: `crates/adapters-web/src/home.rs` (ประกาศใน `lib.rs`)

**Interfaces:**
- Produces:
  - `pub(crate) enum AttnKind { Escalated, Model, Deliverables, Approval }` (ลำดับนี้คือลำดับแสดง)
  - `pub(crate) struct Attn { pub kind: AttnKind, pub project: String, pub pid: String /* "p{i}" */, pub task: Option<String>, pub en: String, pub th: String }`
  - `pub(crate) fn attention(projects: &[Project]) -> Vec<Attn>`: งาน `escalated` (หนึ่งรายการต่องาน), `ModelRow` ที่ `mismatches > 0` และไม่ใช่ lead (หนึ่งรายการต่อแถว), งานที่ยังไม่ปิดซึ่งมีงานย่อยค้าง (`open_task_deliverables` ที่ `is_open`, หนึ่งรายการต่องาน พร้อมจำนวน), งาน `proposed` (หนึ่งรายการต่องาน); เรียงตาม kind แล้วชื่อโครงการ แล้วเลขงาน
  - `pub(crate) fn global_queue(projects: &[Project]) -> Vec<(usize, &QueueItem)>` (usize = index โครงการ) เรียงตาม group, effective, own (ว่าง = 2), ชื่อโครงการ, เลขงาน

- [ ] **Step 1: test** ใน `home.rs`
  - โครงการที่ไม่มีอะไรค้าง → `attention` ว่าง
  - ครบทั้ง 4 ชนิดในสองโครงการ → ลำดับ Escalated, Model, Deliverables, Approval; `pid` ถูก; ข้อความงานย่อยมีจำนวน ("2 subtasks not done" / "งานย่อย 2 รายการยังไม่เสร็จ")
  - แถว lead (Uno) ที่ไม่ตรงไม่ถูกนับ
  - `global_queue`: โครงการ b มี P1 ready, a มี P2 ready → b มาก่อน; ready ก่อน proposed ก่อน waiting
- [ ] **Step 2:** `cargo test -q -p adapters-web home` ต้องไม่ผ่าน
- [ ] **Step 3:** ทำตาม Interfaces
- [ ] **Step 4:** test ผ่าน
- [ ] **Step 5:** commit `feat(dashboard): attention items and the cross-project queue`

### Task 2: หน้ารวมใหม่

**Files:**
- Modify: `crates/adapters-web/src/home.rs`, `crates/adapters-web/src/views.rs` (`overview` เรียก `home::home_view`; ลบตารางสรุป ใบ 10 ใบ และกราฟออกจากหน้ารวม)

**Interfaces:**
- Consumes: `attention`, `global_queue`
- Produces: `pub(crate) fn home_view(projects: &[Project], sessions_known: bool) -> String`; ทุกส่วนที่กรองได้มี `data-proj="<ชื่อ>"` (หัวข้อมีหนึ่งชุดต่อโครงการและหนึ่งชุด `data-proj="*"`); ปุ่มตัวกรอง `<button class="chip" data-f="*">` และ `data-f="<ชื่อ>"`; การ์ดโครงการ `<a class="pcard" href="#" data-go="p{i}">`

- [ ] **Step 1: test** ใน `home.rs`
  - หัวข้อ: N = จำนวน `attention` ("3 things need you today" / "วันนี้มี 3 เรื่องต้องจัดการ"); N = 0 → "Nothing needs you" / "ไม่มีเรื่องต้องจัดการ"
  - ไม่มีโครงการ → มีข้อความ "No projects yet" / "ยังไม่มีโครงการ" และไม่มี `class="pcard"`
  - "ต้องจัดการ" มากกว่า 8 → แสดง 8 แถวแรกและ `<details>` "and 4 more" / "อีก 4 รายการ"
  - ตัวเลข 4 ตัว: "Done" / "งานเสร็จ" รูป `2 / 7`, "In progress", "Approved plans", "Tokens"
  - กิจกรรม 5 แถว และ `<details>` "See all" / "ดูทั้งหมด" ที่มีไม่เกิน 25
  - การ์ด: `data-go="p0"`, ชื่อผ่าน `esc` (ชื่อ `a "b" <c>` ไม่หลุดเป็น HTML), แถบความคืบหน้า, ถูกระงับ และตรวจความปลอดภัยอยู่ในการ์ด
  - ไม่มี "Project summary" และ "Charts — all projects" ในหน้ารวมแล้ว
- [ ] **Step 2:** ไม่ผ่าน
- [ ] **Step 3:** ทำ `home_view`; สถานะ session บนการ์ดใช้ข้อมูลเดียวกับที่ `activity_panel` ใช้; ลำดับและหน้าตาตาม canvas
- [ ] **Step 4:** `cargo test -q -p adapters-web` ผ่าน (แก้ assertion เก่าใน test ที่อ้างตารางสรุปหรือกราฟบนหน้ารวม ให้ชี้ไปที่ที่ใหม่ ห้ามลบทิ้งเฉยๆ)
- [ ] **Step 5:** commit `feat(dashboard): new overview — attention first, queue, four numbers, project cards`

### Task 3: หน้าโครงการใหม่

**Files:**
- Create: `crates/adapters-web/src/project_page.rs`
- Modify: `views.rs` (`project_view` เรียก `project_page::project_page`)

**Interfaces:**
- Consumes: `attention` (กรองเฉพาะโครงการนี้), `queue_section` ส่วนที่ใช้ร่วมหรือข้อมูล `p.queue`
- Produces: `pub(crate) fn project_page(p: &Project, sessions_known: bool) -> String`; ปุ่มกลับ `<button class="back" data-p="all">`; แท็บ `<button class="ptab" data-t="work">` / `data-t="stats"` กับกล่อง `data-tp="work"` / `data-tp="stats"`; ปุ่มกรองงาน `<button class="tf" data-tf="all|open|queue|closed">` และแถวงาน `<tr data-g="open|queue|closed">` (`ready`/`proposed` = queue; done/merged/dropped = closed; อื่นๆ = open)

- [ ] **Step 1: test**
  - มีชื่อ, ช่วงวันที่, "Done 2 of 6" / "เสร็จ 2 จาก 6"
  - ตัวเลข: In progress, Approved plans, Blocked, Security reviews
  - แถวงานครบทุกงาน แต่ละแถวมี `data-g` ถูกตามสถานะ
  - กล่อง `data-tp="stats"` มีกราฟเดิมของโครงการทั้งหมด (Task status, Blocked actions by rule, AI team usage, Approved plans, daily, tokens) และ `model_table`
  - "ต้องจัดการ" มีเฉพาะของโครงการนี้
- [ ] **Step 2:** ไม่ผ่าน
- [ ] **Step 3:** ทำ `project_page`; ส่วน `queue_section`, `task_table`, กราฟ ใช้ฟังก์ชันเดิม
- [ ] **Step 4:** test ผ่าน
- [ ] **Step 5:** commit `feat(dashboard): new project page with Tasks and Stats tabs`

### Task 4: แท็บสถิติ, ต่อเข้าหน้า, JS/CSS

**Files:**
- Create: `crates/adapters-web/src/stats.rs`
- Modify: `views.rs` (`dashboard()` เอา `.pbar` ออก, `#psel` ยังอยู่แต่ `hidden`), หน้าหลักที่สร้าง `<nav>` และ `<main>` (เพิ่ม `<button data-v="stats">` ต่อจากแดชบอร์ด และ `<div id="stats" class="view">`), `panes.rs` (เพิ่ม pane `stats`), `assets.rs` (CSS และ JS), `tests/golden/report.html`

**Interfaces:**
- Produces: `pub(crate) fn stats_view(projects: &[Project]) -> String`: บล็อก `data-proj="*"` (กราฟ 9 รูปและตารางโมเดลแบบเดิมของหน้ารวม) และหนึ่งบล็อกต่อโครงการ (`data-proj="<ชื่อ>"`)
- JS: `filter(name)` แสดงเฉพาะ `[data-proj="*"]` เมื่อ name = `*` ไม่เช่นนั้น `[data-proj=name]` ทั้งใน `#dash` และ `#stats` (หัวข้อหน้ารวมใช้ชุดของโครงการนั้น), ปุ่ม `.chip` เรียก `filter`, จำใน localStorage `uno-filter`, ค่าที่ไม่มีแล้วกลับเป็น `*`; `.pcard` เรียก `showP(data-go)`; `.back` เรียก `showP('all')`; `.ptab` สลับ `data-tp`; `.tf` ซ่อนแถวที่ `data-g` ไม่ตรง; `refresh()` เติม `stats` ด้วย และ `restore()` คืนค่าตัวกรอง แท็บ และตัวกรองงาน

- [ ] **Step 1: test**
  - `render_page`: มี `data-v="stats"`, `id="stats"`, ไม่มี `class="pbar"`, `#psel` มี `hidden`
  - `stats_view`: บล็อก `*` มีครบ 9 หัวข้อกราฟเดิมและ "Models by member" เมื่อมีข้อมูล; มีหนึ่งบล็อกต่อโครงการ
  - `panes`: มี key `stats`; test `pane_ids_are_psel_all_projects_manual` ปรับให้รวม `stats`
  - JS มี `uno-filter`, `function filter(`, และ `refresh` เติม `'stats'`
- [ ] **Step 2:** ไม่ผ่าน
- [ ] **Step 3:** ทำตาม Interfaces; CSS: กริดสองคอลัมน์ `flex: 999 1 560px` กับ `1 1 320px`, การ์ด `border-radius: 14px`, ชิป, แท็บ; จาก canvas
- [ ] **Step 4:** `UNO_GOLDEN_WRITE=1 cargo test -q --test golden`, แล้ว `cargo test -q --workspace` ผ่าน
- [ ] **Step 5:** screenshot หน้า golden ด้วย Playwright: หน้ารวม (สว่าง, มืด, กว้าง 390), หน้าโครงการ alpha, แท็บสถิติ; ดูด้วยตาว่าไม่มีอะไรล้น ทับกัน หรือหาย และกดชิป alpha ใน headless แล้วหัวข้อเปลี่ยน
- [ ] **Step 6:** commit `feat(dashboard): Stats tab, project filter chips, wiring and styles`

### Task 5: ออกรุ่น

**Files:** `plugins/core/.claude-plugin/plugin.json`, `tools/uno-report/Cargo.toml`, `Cargo.lock`, `CHANGELOG.md`, `crates/adapters-web/src/manual.rs` หรือคู่มือถ้ายังอ้าง dropdown หรือตารางสรุป

- [ ] **Step 1:** version 0.5.49 สามไฟล์; `cargo test -q --test version` ผ่าน
- [ ] **Step 2:** CHANGELOG: เปลี่ยนอะไร, ตาราง "ย้ายไปไหน" จาก spec, "After updating": อัปเดต plugin, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, รีสตาร์ต `uno-report --serve`
- [ ] **Step 3:** รันทุกชุด (`tests/test_*.py`, `cargo test -q --workspace`, `scripts/check_no_company_data.py`)
- [ ] **Step 4:** commit `chore: v0.5.49 dashboard redesign`
