# Model Usage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dashboard แสดงโมเดลที่แต่ละสมาชิกใช้จริง, token ต่อโมเดล และเตือนเมื่อไม่ตรงกับที่ควรใช้

**Architecture:** `trace_tokens.py` เพิ่มช่อง `expected` (ค่า `model:` ของ agent ณ ตอนนั้น) ลง `tokens.log`; domain เก็บแต่ละบรรทัดแล้วตัดสินใน `finish()` เพราะบรรทัดของ Uno ใน session เดียวกันมักมาทีหลังสมาชิก; web แสดงใบเตือน ตาราง และกราฟ

**Tech Stack:** Python 3 (hook), Rust workspace `tools/uno-report`

**Spec:** `docs/superpowers/specs/2026-12-08-model-usage-design.md`

## Global Constraints

- เก็บแค่ชื่อโมเดล ไม่มีเงิน ไม่มีเนื้อหา prompt
- hook ต้องเงียบ, exit 0 เสมอ, ไม่ทำอะไรนอกโปรเจกต์ที่มี `.uno`
- ไม่มีข้อมูล → ไม่มีตาราง กราฟ หรือใบเตือน
- ข้อความบนหน้าเป็นสองภาษา ผ่าน `t(en, th)` เหมือนส่วนอื่น
- version `0.5.47` ใน `plugin.json`, `Cargo.toml`, `Cargo.lock` (crate ของ UNO)

## Review Focus

1. Uno เปลี่ยนโมเดลกลาง session (`/model`): สมาชิกที่ใช้โมเดลใดก็ได้ที่ Uno ใช้ใน session นั้นถือว่าตรง
2. ชื่อ agent มี `..` เช่น `core:../x`: ห้ามอ่านไฟล์นอก `agents/` → `expected` เป็น `""`
3. agent จาก plugin อื่น (`superpowers:x`, `general-purpose`): `expected` เป็น `""`
4. `model:` ในไฟล์ agent อยู่นอก frontmatter หรือมีเครื่องหมายคำพูด: อ่านเฉพาะ frontmatter และตัดเครื่องหมายคำพูด
5. บรรทัดเก่าใน `tokens.log` ที่ไม่มี `expected` หรือ `model` ว่าง: ไม่เตือน (ไม่ทราบ)

---

### Task 1: hook บันทึก `expected`

**Files:**
- Modify: `plugins/core/hooks/trace_tokens.py`
- Test: `tests/test_trace_tokens.py`

**Interfaces:**
- Produces: บรรทัด `tokens.log` มีช่อง `"expected": str` (ว่างได้) เสมอ

- [ ] **Step 1: เขียน test ที่ยังไม่ผ่าน** ในฟังก์ชันใหม่ `def plugin_copy(tmp, agents: dict) -> str` คัดลอก hook ไปที่ `tmp/plug/hooks/trace_tokens.py` และเขียน `tmp/plug/agents/<name>.md` แล้วคืน path ของ hook; ให้ `run()` รับ `hook=HOOK` เพิ่ม

```python
agents = {"developer": "---\nname: developer\nmodel: qwen3-coder:30b\n---\nbody\n",
          "doc-writer": "---\nname: doc-writer\n---\nmodel: opus in body only\n",
          "test-writer": "---\nname: test-writer\nmodel: \"inherit\"\n---\n",
          "architect": "---\nname: architect\nmodel: 'opus'\n---\n"}
# SubagentStop ต่อ agent type หนึ่งบรรทัด แล้วเช็ก row["expected"]
check("expected from frontmatter", exp("core:developer"), "qwen3-coder:30b")
check("model: outside frontmatter is ignored", exp("core:doc-writer"), "")
check("inherit counts as none", exp("core:test-writer"), "")
check("quotes are stripped", exp("core:architect"), "opus")
check("agent from another plugin", exp("superpowers:code-reviewer"), "")
check("no agent file", exp("core:missing"), "")
check("path traversal is refused", exp("core:..x"), "")
check("uno line has expected empty", uno_row["expected"], "")
```

- [ ] **Step 2:** รัน `python3 tests/test_trace_tokens.py` ต้องไม่ผ่านที่ case ใหม่ (`KeyError`/ค่าไม่ตรง)
- [ ] **Step 3:** เพิ่ม `def expected_model(agent_type: str) -> str` ใน `trace_tokens.py`
  - รับเฉพาะ `core:<id>` ที่ `id` ตรง `[a-z0-9-]{1,64}`; อ่าน `<โฟลเดอร์ของ hook>/../agents/<id>.md`
  - อ่านเฉพาะ frontmatter (ระหว่าง `---` บรรทัดแรกกับ `---` ถัดไป), หา `model:`, ตัด `"`/`'`, ค่า `inherit` → `""`, ค่าต้องผ่าน `SAFE_NAME` ไม่งั้น `""`
  - error ใดๆ → `""`; ใส่ `"expected"` ทุกบรรทัด (Uno = `""`)
- [ ] **Step 4:** รัน test ต้องผ่านทั้งหมด
- [ ] **Step 5:** commit `feat(trace_tokens): record the model each member should use`

### Task 2: domain ตัดสินว่าตรงไหม

**Files:**
- Create: `tools/uno-report/crates/domain/src/model_fit.rs` (ประกาศใน `lib.rs`)
- Modify: `crates/domain/src/event.rs` (`AuditRecord` เพิ่ม `model: String`, `expected: String`), `crates/adapters-fs/src/audit.rs` (อ่านสองช่องนี้), `crates/domain/src/project.rs`

**Interfaces:**
- Produces:
  - `pub enum Fit { Match, Mismatch, Unknown, Lead }`
  - `pub fn fit(model: &str, expected: &str, lead_models: &BTreeSet<String>) -> Fit`
  - `pub struct ModelRow { pub member: String, pub model: String, pub tokens: TokenUse, pub stops: usize, pub mismatches: usize, pub unknown: usize, pub lead: bool }`
  - `Project.models: Vec<ModelRow>` (เติมใน `finish()`, เรียงตาม `tokens.fresh()` มากไปน้อย), `Project::model_mismatches(&self) -> usize`

- [ ] **Step 1: test ที่ยังไม่ผ่าน** ใน `model_fit.rs`

```rust
let lead: BTreeSet<String> = ["claude-opus-5-5".into(), "claude-sonnet-5-5".into()].into();
assert_eq!(fit("", "opus", &lead), Fit::Unknown);
assert_eq!(fit("claude-opus-5-5", "opus", &lead), Fit::Match);          // alias
assert_eq!(fit("claude-haiku-5-5", "sonnet", &lead), Fit::Mismatch);
assert_eq!(fit("qwen3-coder:30b", "qwen3-coder:30b", &lead), Fit::Match); // exact
assert_eq!(fit("claude-opus-5-5", "qwen3.8:27b", &lead), Fit::Mismatch);
assert_eq!(fit("claude-sonnet-5-5", "", &lead), Fit::Match);              // any lead model (/model switch)
assert_eq!(fit("qwen3-coder:30b", "", &lead), Fit::Mismatch);
assert_eq!(fit("claude-opus-5-5", "", &BTreeSet::new()), Fit::Unknown);   // no Uno line
```
  ชื่อย่อ: `opus`, `sonnet`, `haiku`, `fable` (ไม่สนตัวพิมพ์) ตรงเมื่อ `model` มีคำนั้น; อื่นๆ ต้องเท่ากันทุกตัวอักษร

  และใน `project.rs` test `models_group_by_member_and_model_and_flag_mismatches`: session `s1` มี Uno `claude-opus-5-5`, `core:developer` model `qwen3.8:27b` expected `""` (มาก่อน Uno), `core:doc-writer` model `claude-opus-5-5` expected `""`; session `s2` มีแค่ `core:test-writer` → assert แถว Mu `mismatches == 1`, Theta `mismatches == 0 && unknown == 0`, Delta `unknown == 1`, Uno `lead == true`, `model_mismatches() == 1`, `recent` ว่าง, ยอด `tokens` เดิมไม่เปลี่ยน; และ `audit.rs` test: บรรทัดไม่มี `expected` → `""`
- [ ] **Step 2:** `cargo test -q -p domain -p adapters-fs` ต้องไม่ผ่าน (compile error ก่อน แล้ว assert)
- [ ] **Step 3:** ทำ `fit`, เก็บ `(session, who, model, expected, tokens)` ใน `apply` (ส่วน `action == "tokens"`), สร้าง `models` ใน `finish()`: Uno → `lead = true` ไม่ตัดสิน; สมาชิก → `fit(...)` ด้วยชุดโมเดลของ Uno ใน session เดียวกัน
- [ ] **Step 4:** `cargo test -q` ทั้ง workspace ต้องผ่าน
- [ ] **Step 5:** commit `feat(dashboard): group token use by member and model, flag mismatches`

### Task 3: หน้าเว็บ, fixture, ออกรุ่น

**Files:**
- Modify: `crates/adapters-web/src/views.rs`, `tests/fixtures/data/alpha/tokens.log`, `tests/golden/report.html`, `SECURITY.md`, `CHANGELOG.md`, `plugins/core/.claude-plugin/plugin.json`, `Cargo.toml`, `Cargo.lock`

**Interfaces:**
- Consumes: `Project.models`, `Project::model_mismatches()`

- [ ] **Step 1: test ที่ยังไม่ผ่าน** ใน `views.rs`
  - `model_table(&[&Project::default()]) == ""` และ `tiles_for` ไม่มี `Model mismatches` เมื่อเป็น 0
  - ด้วยโปรเจกต์ที่มี 1 mismatch: `tiles_for` มี `Model mismatches`, `model_table` มี `qwen3.8:27b`, `Mismatch`, `ไม่ตรง`, `token_charts` มี `Tokens by model`
  - ภาพรวมหลายโปรเจกต์: แถวสมาชิก+โมเดลเดียวกันรวมเป็นแถวเดียว
- [ ] **Step 2:** `cargo test -q -p adapters-web` ต้องไม่ผ่าน
- [ ] **Step 3:** ทำ
  - ใบ `tile("cpu"…, ("Model mismatches", "ใช้โมเดลไม่ตรง"))` เฉพาะเมื่อ > 0
  - `fn model_table(projects: &[&Project]) -> String`: หัวข้อ "Models by member / โมเดลแยกตามสมาชิก", คอลัมน์ สมาชิก · โมเดล · token (พัน) · สถานะ; สถานะ: `lead` → "Sets the session / ตั้งค่าของ session", `mismatches > 0` → "Mismatch / ไม่ตรง" (class เดียวกับสถานะเตือนที่มีอยู่), `unknown == stops` → "Unknown / ไม่ทราบ", อื่นๆ → "Match / ตรง"; วางต่อจาก `token_charts` ทั้งสองหน้า
  - `token_charts` เพิ่ม `hbars("cpu", ("Tokens by model (thousands)", "โทเคนแยกตามโมเดล (พัน)"), …)`; ถ้า icon `cpu` ไม่มี ใช้ icon ที่มีอยู่
- [ ] **Step 4:** fixture เพิ่มบรรทัด `core:developer` model `qwen3.8:27b` expected `"qwen3.8:27b"` ใน `s1` และ `core:doc-writer` อีกบรรทัด model `other` expected `""` (เป็น mismatch); `UNO_GOLDEN_WRITE=1 cargo test -q --test golden` แล้วดู diff ของ golden ว่าเพิ่มแค่ส่วนใหม่
- [ ] **Step 5:** `cargo test -q` ทั้ง workspace และ `python3 tests/test_trace_tokens.py` ต้องผ่าน
- [ ] **Step 6:** version 0.5.47, CHANGELOG (รวม "After updating": อัปเดต plugin, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, รีสตาร์ต `uno-report --serve`; บรรทัดเก่าก่อนรุ่นนี้เตือนได้แค่กรณีไม่ได้กำหนด `model:`), SECURITY.md (เก็บชื่อโมเดลที่ควรใช้เพิ่ม ไม่มีเนื้อหา); `cargo test -q --test version` ต้องผ่าน
- [ ] **Step 7:** commit `chore: v0.5.47 model usage on the dashboard`
