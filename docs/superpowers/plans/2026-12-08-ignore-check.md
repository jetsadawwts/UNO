# Ignore Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ให้ UNO ตรวจ `.gitignore` ตาม stack จริง ทั้งตอน `onboard` และ `new-project`

**Architecture:** แก้เฉพาะคำสั่งใน skill และ template ไม่มี script หรือ hook ใหม่ ยืนยันข้อความด้วย instruction test ใน `tests/test_skills.py`

**Tech Stack:** Markdown, Python (tests)

**Spec:** `docs/superpowers/specs/2026-12-08-ignore-check-design.md`

## Global Constraints

- ไม่มีรายการ stack ตายตัวในโค้ด
- ไม่มี hook บล็อก commit, script ใหม่ หรือการสแกนเนื้อไฟล์
- ไม่แก้ `.gitignore` ของทีมโดยไม่ผ่านการอนุมัติ
- repo นี้ห้ามมีชื่อบริษัทหรือโปรเจกต์จริง (`python3 scripts/check_no_company_data.py` ต้องผ่าน)
- version ใหม่ `0.5.45`
- ทำบน branch `feat/ignore-check`

## Review Focus

1. `.env` หรือ key ถูก track: รายงานแค่ path ห้ามเปิดอ่าน และบอกให้เปลี่ยน credential
2. ignore ส่วนตัว (global, `.git/info/exclude`) บังช่องว่าง: ตัดสิน pattern ที่ขาดจาก `.gitignore` ใน repo เท่านั้น
3. ไฟล์ของ UNO (`.uno`, `CLAUDE.md`, `.claude/settings.local.json`): ไม่นับเป็นปัญหา
4. โปรเจกต์ตั้งใจ commit `vendor/` หรือ `dist/`: ติด `[inferred]` และถามเจ้าของ
5. monorepo: อ่าน `.gitignore` ทุกระดับ และตรวจทุกแถวใน `## Stack`

---

### Task 1: ตรวจตอน onboard

**Files:**
- Modify: `plugins/core/skills/onboard/SKILL.md` (Phase 1 และ Phase 5)
- Modify: `plugins/core/skills/onboard/templates/project-profile.md` (หัวข้อใหม่ `## Ignore check` ก่อน `## Infra`)
- Test: `tests/test_skills.py`

**Interfaces:**
- Produces: หัวข้อ `## Ignore check` ใน profile มีสามบรรทัด `Tracked but ignored:`, `Tracked, should be ignored:`, `Missing patterns:`

- [ ] **Step 1: เขียน test ที่ยังไม่ผ่าน**

```python
def case_onboard_checks_ignore_by_stack():
    t = text(SKILLS / "onboard" / "SKILL.md")
    p1 = section(t, "Phase 1 — Discovery (read-only)")
    for must in ("git ls-files -ci --exclude-standard", "every row of `## Stack`", "every `.gitignore`",
                 "repository's own `.gitignore` files", "never open", "rotate",
                 "`.claude/settings.local.json`", "lock files", "[inferred]"):
        assert must in p1, f"onboard phase 1: missing {must!r}"
    assert "## Ignore check" in section(t, "Phase 5 — First tasks at L1")
    prof = text(SKILLS / "onboard" / "templates" / "project-profile.md")
    for must in ("## Ignore check", "Tracked but ignored:", "Tracked, should be ignored:", "Missing patterns:"):
        assert must in prof, f"profile: missing {must!r}"
```

- [ ] **Step 2:** รัน `python3 tests/test_skills.py` ต้องไม่ผ่านที่ case ใหม่
- [ ] **Step 3:** เพิ่มย่อหน้า `Ignore check:` ใน Phase 1 เป็นภาษาอังกฤษตามไฟล์เดิม
  - Uno รันเอง ทีละคำสั่ง: `git ls-files -ci --exclude-standard` และ `git ls-files`
  - ครอบคลุม Review Focus ทั้งห้าข้อ และห้ามเสนอให้ ignore lock files
- [ ] **Step 4:** เพิ่มหัวข้อใน template และเพิ่มใน Phase 5 ว่า ผลใน `## Ignore check` กลายเป็น task `proposed`
- [ ] **Step 5:** รัน `python3 tests/test_skills.py` ต้องผ่านทั้งหมด
- [ ] **Step 6:** `git add` สามไฟล์ แล้ว `git commit -m "feat(onboard): check ignore rules against the stack"`

### Task 2: `.gitignore` ในโปรเจกต์ใหม่

**Files:**
- Modify: `plugins/core/skills/new-project/SKILL.md` (Step 4 ข้อ 1)
- Test: `tests/test_skills.py`

- [ ] **Step 1: เขียน test ที่ยังไม่ผ่าน**

```python
def case_new_project_writes_gitignore_first():
    s4 = section(text(SKILLS / "new-project" / "SKILL.md"), "Step 4 — Scaffold")
    for must in ("`.gitignore` for the chosen stack", "before the first commit", "lock file"):
        assert must in s4, f"new-project step 4: missing {must!r}"
```

- [ ] **Step 2:** รัน test ต้องไม่ผ่านที่ case ใหม่
- [ ] **Step 3:** ต่อท้ายข้อ 1 ของ Step 4: Mu สร้าง `.gitignore` for the chosen stack before the first commit โดยคง lock file ของแอปไว้
- [ ] **Step 4:** รัน test ต้องผ่านทั้งหมด
- [ ] **Step 5:** `git commit -am "feat(new-project): write .gitignore before the first commit"`

### Task 3: version, เอกสาร, ทดลองจริง

**Files:**
- Modify: `plugins/core/.claude-plugin/plugin.json`, `tools/uno-report/Cargo.toml`, `tools/uno-report/Cargo.lock`, `CHANGELOG.md`, `ONBOARDING.md`
- Add: spec และ plan นี้

- [ ] **Step 1:** เปลี่ยน `0.5.44` เป็น `0.5.45` ในสามไฟล์ version (ใน lock เฉพาะ crate ของ UNO)
- [ ] **Step 2:** เขียน CHANGELOG รวมหัวข้อ "After updating": โปรเจกต์ที่ onboard แล้วต้องสั่ง `run the onboard ignore check` หนึ่งครั้ง และเพิ่มหนึ่งบรรทัดใน ONBOARDING
- [ ] **Step 3:** รัน `cargo test --manifest-path tools/uno-report/Cargo.toml --test version` ต้องผ่าน
- [ ] **Step 4:** รัน `python3 tests/test_skills.py`, `python3 tests/test_hooks.py`, `python3 scripts/check_no_company_data.py` ต้องผ่าน
- [ ] **Step 5:** `git add` ไฟล์ในงานนี้ แล้ว `git commit -m "chore: v0.5.45 ignore check"`
- [ ] **Step 6 (เจ้าของทำ):** ลอง `/core:onboard` กับ repo จำลองสอง stack (Node และ Python) ที่ track `.env` ปลอมกับ cache ไว้ รายงานต้องเจอทั้งสองอย่างโดยไม่เปิดอ่าน `.env`
