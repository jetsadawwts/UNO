# Manual with a side menu and jobs (v0.5.56) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The dashboard's Manual tab shows a left menu ("อยากทำอะไร?" jobs + 9 topics), one panel at a time, collapsed details, and search; both manuals are rewritten into that shape with no content lost.

**Architecture:** A new parser (`manual_doc.rs`) turns one Markdown manual into jobs and topics; `manual.rs` renders menu, panels and a narrow-screen `<select>` for each language; a small client script in `assets.rs` switches panels, filters, remembers the choice and survives live refresh. Content is two Markdown files outside the repo.

**Tech Stack:** Rust workspace `tools/uno-report` (pulldown-cmark 0.12, already a dependency), vanilla JS/CSS in `assets.rs`, Python for one content check.

**Spec:** `docs/superpowers/specs/2026-12-19-manual-tabs-design.md`

## Global Constraints

- Jobs section heading is exactly `อยากทำอะไร?` (TH) or `What do you want to do?` (EN).
- Ids come from a trailing `{#id}` on `##`/`###` headings, charset `[a-z0-9-]`; `{#id}` is not shown. Missing, invalid or duplicate id → positional id (`job-<n>` / `topic-<n>`, 1-based). Jobs and topics share one id namespace.
- A blockquote whose text starts with `⚠` gets `class="warn"`; others `class="note"`.
- Headings inside code fences are not headings.
- Raw HTML in the Markdown passes through unchanged (today's behaviour), including inside `<details>`.
- No new crate dependencies; no network from the Manual tab.
- Menu items are `<button>`s, min-height 44px; styles use existing CSS variables (`--bg --fg --muted --line --card --c1`).
- At ≤ 720 px wide the menu is hidden and a `<select class="man-sel">` (two `<optgroup>`s) is shown instead.
- Selected panel stored with the dashboard's existing helpers under key `manual` (`localStorage['uno-manual']`), shared across languages; added to the Settings reset list.
- First visit shows the first job (else the first topic).
- Every `<details>` in the manual carries `data-k="m-<lang>-<panel-id>-<n>"` so the live-refresh code reopens it.
- Version 0.5.56 in `plugins/core/.claude-plugin/plugin.json` and `[workspace.package]` of `tools/uno-report/Cargo.toml` (`tests/version.rs` checks they match).

## Review Focus

1. A `# …` line inside a code fence (the Thai manual has one under "อัปเดต UNO และ rollback") must stay in the code block, not start a section — Task 1 `fence_heading_is_not_a_heading`.
2. The inline SVG workflow diagram inside a `###` block renders whole inside `<details>` — Task 2 `raw_html_survives_in_details`.
3. Live refresh replaces the pane: the open panel, search text and open details must come back — Task 3 browser check, step "refresh".
4. Only one language file present → both languages show the same menu — Task 2 `one_language_fills_both`.
5. A job link to an unknown id, or duplicate ids → no panic, link dropped, positional id used — Task 1 `bad_ids_fall_back`.

---

### Task 1: Parser `manual_doc.rs`

**Files:**
- Create: `tools/uno-report/crates/adapters-web/src/manual_doc.rs`
- Modify: `tools/uno-report/crates/adapters-web/src/lib.rs` (add `mod manual_doc; pub use manual_doc::*;`)
- Test: unit tests in `manual_doc.rs` (`#[cfg(test)] mod tests`)

**Interfaces:**
- Produces:
```rust
pub struct ManualDoc { pub title: String, pub intro_html: String, pub jobs: Vec<Job>, pub topics: Vec<Topic>, pub structured: bool }
pub struct Job { pub id: String, pub title: String, pub body_html: String, pub link: Option<(String, String)> } // (target id, label)
pub struct Topic { pub id: String, pub title: String, pub short_html: String, pub details: Vec<(String, String)> } // (summary, body html)
pub fn parse_manual(md: &str) -> ManualDoc;
pub fn md_to_html(md: &str) -> String; // tables, tasklists, strikethrough; blockquote warn/note classes
```
- `structured` is false when the text has no `## ` heading; then only `title` and `intro_html` (the whole page) are used.

- [ ] **Step 1: Write failing tests** in `manual_doc.rs`:
  - `splits_jobs_and_topics`: input with `# T`, intro line, `## อยากทำอะไร?` holding `### ทำ task {#job-work}` (ordered list of 2, `> ⚠ x`, `→ [Local AI](#local-ai)`), then `## Local AI {#local-ai}` with a short line and `### A` / `### B` → `jobs.len()==1`, `jobs[0].id=="job-work"`, `jobs[0].title=="ทำ task"`, `jobs[0].link==Some(("local-ai".into(),"Local AI".into()))`, body contains `<ol>` and `class="warn"` and not `→`; `topics[0].id=="local-ai"`, `topics[0].details.len()==2`, `topics[0].details[0].0=="A"`; `intro_html` contains the intro line.
  - `english_jobs_heading`: `## What do you want to do?` is the jobs section.
  - `fence_heading_is_not_a_heading`: a topic whose `###` body has a ```` ``` ```` fence containing `# Ctrl+C` and `## x` → still 1 topic, 1 detail, detail html contains `# Ctrl+C`.
  - `bad_ids_fall_back`: two topics both `{#dup}` and one `{#Bad_Id}` → ids `dup`, `topic-2`, `topic-3`; a job linking `#nowhere` → `link==None`.
  - `no_level2_is_unstructured`: `# T\n\ntext` → `structured==false`, `intro_html` contains `text`.
  - `note_class`: `> plain` → `class="note"`.
- [ ] **Step 2:** `cargo test -p adapters-web manual_doc` → FAIL (module missing).
- [ ] **Step 3:** Implement. Approach: split lines while tracking fences (```` ``` ```` / `~~~` toggles); `# ` first heading → title; text before first `## ` → intro; ids parsed with a trailing `\s*\{#([a-z0-9-]+)\}$`; job link is the last non-blank line matching `^→ \[(.+)\]\(#([a-z0-9-]+)\)$`, kept only if the id is a topic or job id. `md_to_html` = today's `render_md` plus replacing `<blockquote>\n<p>⚠` with `<blockquote class="warn">\n<p>⚠` and other `<blockquote>` with `<blockquote class="note">`.
- [ ] **Step 4:** `cargo test -p adapters-web manual_doc` → PASS; `cargo clippy --workspace --all-targets` clean.
- [ ] **Step 5:** Commit `feat(manual): parse the manual into jobs and topics`.

### Task 2: Render menu and panels

**Files:**
- Modify: `tools/uno-report/crates/adapters-web/src/manual.rs`
- Test: `tools/uno-report/crates/adapters-web/tests/web.rs`

**Interfaces:**
- Consumes: Task 1 `parse_manual`, `md_to_html`, `ManualDoc`.
- Produces: `pub fn manual_html(m: &ManualText) -> String` (same signature). Markup per language inside `<div class="l-en">` / `<div class="l-th">`:
  - `<div class="man">` → header (`<h1>` title + intro) → `<div class="man-row">` → `<nav class="man-nav">` (`<input type="search" class="man-q">`, group label, `<button class="man-i" data-target="ID">TITLE</button>` per job, group label, same per topic) + `<select class="man-sel">` with `<optgroup>`s + `<div class="man-main">` with `<section class="man-p" data-panel="ID">` per job/topic.
  - Job panel: `<h2>`, body, then `<a class="man-go" href="#ID">→ LABEL</a>` when `link` is Some.
  - Topic panel: `<h2>`, short html, then `<details data-k="m-LANG-ID-N"><summary>S</summary><div class="man-d">BODY</div></details>`.
  - Group labels: TH `อยากทำอะไร?` / `หัวข้อทั้งหมด`, EN `What do you want to do?` / `All topics`. No jobs → only the topics group.
  - `structured==false` → today's output (`md_to_html` of the whole text). Missing-file message unchanged.

- [ ] **Step 1: Failing tests** in `web.rs`: `menu_lists_jobs_then_topics` (order of `data-target` values), `job_panel_has_link`, `topic_details_have_data_k` (`data-k="m-en-local-ai-1"`), `raw_html_survives_in_details` (an `<svg …><text>x</text></svg>` block inside `###` appears verbatim in the panel), `one_language_fills_both` (th None → both `l-en` and `l-th` contain the same `data-target`s), `unstructured_is_single_page` (no `man-row`). Keep the three existing manual tests passing.
- [ ] **Step 2:** `cargo test -p adapters-web --test web` → new tests FAIL.
- [ ] **Step 3:** Implement in `manual.rs`; escape titles and labels with `crate::html::esc`.
- [ ] **Step 4:** `cargo test --workspace` → only the golden test may differ; clippy clean.
- [ ] **Step 5:** Commit `feat(manual): side menu, panels and collapsed details`.

### Task 3: Client script, styles, live refresh

**Files:**
- Modify: `tools/uno-report/crates/adapters-web/src/assets.rs` (CSS near the `#manual` rules; JS; `LIVE_JS` `put`; Settings reset key list)
- Test: `tools/uno-report/crates/adapters-web/tests/web.rs`

**Interfaces:**
- Consumes: Task 2 class names and attributes.
- Produces: `window.unoManual = { show(id), keep() -> {id, q}, restore(state) }`.

- [ ] **Step 1: Failing tests** in `web.rs`: `page_has_manual_script` (page contains `unoManual` and `uno-` key `manual` in the reset list), `manual_css_has_narrow_rule` (`@media (max-width:720px)` hides `.man-nav` and shows `.man-sel`).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Implement:
  - CSS: two-column `.man-row` (nav 240px, main flexible, wraps), `.man-i` buttons ≥44px, active `aria-current` style with `--c1`, `.man-i.dim` muted, `blockquote.warn` / `.note` boxes, `.man-sel` hidden above 720px.
  - JS: one delegated listener on `#manual` for `[data-target]` clicks, `a[href^="#"]` whose target is a panel (preventDefault, show), `.man-sel` change and `.man-q` input (mirrored into the other language's input). `show(id)` sets `hidden` on every other `.man-p`, `aria-current` on the matching buttons, the select value, and stores `put('manual', id)`. Filter: case-insensitive `includes` of the whole query in each panel's `textContent`; adds/removes `dim` on its buttons. On load: `show(S('manual','') || first panel id)`.
  - `LIVE_JS` `put(el,h)`: when `el.id==='manual' && window.unoManual`, keep before `innerHTML`, restore after (details reopen through the existing `data-k` restore).
  - Add `'manual'` to the `s-reset` key list.
- [ ] **Step 4:** `cargo test --workspace` (golden aside) and clippy clean. Browser check in the cloud sandbox only, with a fixture home (never a real path), headless Chrome: click a job, a `→` link, a topic; type `429`; resize to 390px and use the select; **refresh**: trigger the live update path (serve mode, touch a fixture file) and confirm panel, search text and an open `<details>` persist; light/dark screenshots; no console errors. Remove the fixture.
- [ ] **Step 5:** Commit `feat(manual): switch panels, search, remember the choice`.

### Task 4: Rewrite both manuals and the fixtures

**Files:**
- Modify (outside repo): `/home/claude/manual/manual.md`, `/home/claude/manual/manual.th.md`
- Modify: `tools/uno-report/tests/fixtures/data/manual.md`, `manual.th.md`

**Interfaces:**
- Consumes: the conventions in Global Constraints; the section → topic table in the spec ("Calls made", item 1).

- [ ] **Step 1:** Save the current manuals as `/home/claude/manual/old/manual.md` and `manual.th.md` (unchanged copies).
- [ ] **Step 2:** Write both new manuals: `# คู่มือ UNO v0.5.56` / `# UNO manual v0.5.56`, version line, jobs section with these 7 jobs and ids: `job-work` ทำ task, `job-new` เริ่มงานใหม่, `job-local-on` เปิดใช้ Local AI, `job-local-down` Local AI ใช้ไม่ได้, `job-link` ลิงก์สองโปรเจกต์, `job-update` อัปเดต UNO, `job-429` เจอ 429; then topics with ids `start`, `commands`, `team`, `local-ai`, `links`, `dashboard`, `install`, `security`, `trouble`, in that order. Each topic: "ทำแบบนี้" ≤ 5 steps, warnings as `> ⚠`, then `###` blocks holding the moved text. Old `##` sections become `###`; old `###` become `####`. EN and TH: same ids, same order, same number of `###` per topic. Add to `install` a `### แก้คู่มือ` / `### Editing the manual` block describing the conventions.
- [ ] **Step 3: Check nothing was lost.** Run (both languages):
```bash
python3 - <<'EOF'
import re,sys
def body(p):
    out,fence=[],False
    for l in open(p,encoding='utf-8'):
        s=l.strip()
        if s.startswith(('```','~~~')): fence=not fence; out.append(s); continue
        if not s or (not fence and s.startswith('#')): continue
        out.append(s)
    return out
for o,n in [('old/manual.md','manual.md'),('old/manual.th.md','manual.th.md')]:
    new=set(body('/home/claude/manual/'+n)); miss=[l for l in body('/home/claude/manual/'+o) if l not in new]
    print(n,'missing',len(miss)); [print('  ',m[:120]) for m in miss[:20]]
EOF
```
Expected: `missing 0` for both, except lines the plan itself changes (the title line, the version line); list any other in the report with the reason.
- [ ] **Step 4:** Parse check: a test-only run of `parse_manual` over both files (temporary `#[test] #[ignore]` reading the paths, run with `-- --ignored`, then delete it) prints 7 jobs and 9 topics with matching ids in both languages.
- [ ] **Step 5:** Fixtures: short bilingual sample (2 jobs, 3 topics, one fence with `#`, one `> ⚠`), same ids in both. Commit the fixtures only: `test(manual): fixtures in the new manual format`.

### Task 5: Release v0.5.56

**Files:**
- Modify: `plugins/core/.claude-plugin/plugin.json`, `tools/uno-report/Cargo.toml` (+ `cargo update -w --offline`), `CHANGELOG.md`, `tools/uno-report/ARCHITECTURE.md` (Manual tab paragraph), `tools/uno-report/tests/golden/report.html`

- [ ] **Step 1:** Bump to 0.5.56; CHANGELOG entry (what changed for the reader; manuals must be copied to `~/UNO/data/`); ARCHITECTURE paragraph on `manual_doc.rs`.
- [ ] **Step 2:** `UNO_GOLDEN_WRITE=1 cargo test --test golden golden_file_output_matches`, then read the golden diff: only manual markup, CSS/JS and version lines change.
- [ ] **Step 3:** Full suites with real counts: `cargo test --workspace`, `cargo clippy --workspace --all-targets`, and every `tests/test_*.py` (test_hooks has 2 known cloud-only failures).
- [ ] **Step 4:** Commit `chore(release): v0.5.56 manual with side menu and jobs`.
