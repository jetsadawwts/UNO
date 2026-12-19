# Manual with a side menu and "What do you want to do?" (v0.5.56)

Status: approach D approved by JWT on 2026-12-19 (Claude Design canvas "คู่มือ UNO แบบแท็บ", artboard D).

## Why

The manual (`~/UNO/data/manual.md`, `manual.th.md`) is one 747-line page in the dashboard's Manual tab. JWT opens it when he has something to do or hits a problem, and has to scroll and guess where things are. He wants it easy to read, with a menu to click topics.

## Goals

- The Manual tab shows a left menu with two groups:
  1. **อยากทำอะไร? / What do you want to do?** — 6–8 common jobs. Clicking one shows numbered steps with ready-to-copy commands, an optional note, and a link to the full topic.
  2. **หัวข้อทั้งหมด / All topics** — 9 topics: เริ่มต้น, คำสั่ง, ทีม AI, Local AI, ลิงก์โปรเจกต์, Dashboard, ติดตั้ง/อัปเดต, ความปลอดภัย, แก้ปัญหา.
- Each topic opens with a short "ทำแบบนี้" part (≤ 5 numbered steps, short warnings). Everything else in the topic sits in collapsed sections (▸) the reader opens when needed.
- A search box dims menu items whose text does not contain the words typed.
- One item shows at a time. The menu stacks above the content on a narrow screen.
- The dashboard's light and dark themes apply (existing CSS variables).

## Non-goals

- No new data source: the manual stays two Markdown files in `~/UNO/data/`.
- No editing the manual in the dashboard.
- No change to other dashboard tabs.

## Anti-goals

- Losing content. Every fact in today's manual stays, moved into a collapsed section if it is not in the short part.
- The English and Thai manuals drifting apart in structure.
- A manual that does not follow the new conventions rendering as nothing: it must still show.

## Approaches considered

- **A. Left menu of topics only.** Fast to switch; you must know which topic holds the answer.
- **B. Home page of 9 cards, then a topic page.** Clear overview; one extra click every time.
- **C. Left menu of jobs ("what do you want to do").** Matches how the manual is used; long explanations need another home.
- **D. A + C (chosen).** Jobs on top for speed, all topics below for depth. Chosen by JWT.

## Design

### Markdown conventions (the manual's source format)

- `# ` line: the title (shown above the menu with the version line under it).
- A `## ` section whose heading is exactly `อยากทำอะไร?` (TH) or `What do you want to do?` (EN) is the **jobs** section. Each `### ` inside it is one job: its body is an ordered list (the steps), optional `> ` blockquote (the note), and a final line `→ [<topic name>](#<topic-id>)` (the full-topic link).
- Every other `## ` section is a **topic**. Its body up to the first `### ` is the short part, always shown. Each `### ` subsection becomes a collapsed `<details>` block with the `###` text as its summary.
- A blockquote starting with `⚠` renders as a warning box; any other blockquote as a note box.
- Topic ids: a stable ASCII slug given in the heading as `## Local AI {#local-ai}`; the same id in both languages, so links and the remembered selection work across languages. A heading without `{#id}` gets a slug from its position (`topic-3`).
- Code fences are never split: headings inside fences are not headings.

### Dashboard rendering (`tools/uno-report`, Manual tab)

- `manual.rs` parses each language into: title, version line, jobs (title, steps HTML, note HTML, link id), topics (id, title, short-part HTML, list of (summary, body HTML)). It renders the menu, one panel per job and per topic, and a search box.
- Fallback: no jobs section → only the topics group; no `## ` at all → today's single page.
- Panels carry `data-panel="<id>"`; menu buttons `data-target`. Client script in `assets.rs` shows one panel, marks the active button (`aria-current`), filters by search, and remembers the selection in `localStorage` (wrapped in try/catch). The pane is replaced on live refresh (`put(...)` of `manual`), so the script reapplies the selection and search after each refresh.
- Raw HTML in the Markdown keeps today's behaviour (the files are the owner's own).
- Styles use the existing CSS variables, so dark mode works; menu items are real `<button>`s, ≥44 px tall.

### Content

- Both manuals are rewritten into the 9 topics plus the jobs section. Order inside each topic: "ทำแบบนี้", warnings, then `###` details. Every current paragraph, table row and command block is kept.
- Jobs (both languages): ทำ task, เริ่มงานใหม่, เปิดใช้ Local AI, Local AI ใช้ไม่ได้, ลิงก์สองโปรเจกต์, อัปเดต UNO, เจอ 429. JWT can change the list later by editing the file.
- The manuals live outside the repo; the test fixtures `tools/uno-report/tests/fixtures/data/manual*.md` are updated to the new conventions (short sample, not the full manual).

### Release

- v0.5.56: version bump, CHANGELOG, the manual's own "how to update the manual" note, golden file regenerated.

## Left to the builder

- Exact parsing approach (pulldown-cmark events or a heading splitter that respects fences).
- Search matching details (case-insensitive substring over title + body text is enough).
- How the version line is found (the first paragraph after `# `).

## Calls made after the builder check (Claude's, for JWT to check)

1. **Section → topic map** (today's `##` sections; each becomes a `###` collapsed block unless marked "short part"):

| Topic | From today's sections |
|---|---|
| เริ่มต้น / Getting started | Daily use in 5 steps (short part), Workflow (diagram), Overview, Daily work in detail and its `###` |
| คำสั่ง / Commands | Commands table (short part), each How-to-use `###` per command |
| ทีม AI / AI team | The AI team, Team AI models (from Dashboard), UI work |
| Local AI | Local AI (v0.5.55), "uno with Local AI" |
| ลิงก์โปรเจกต์ / Linked projects | Linked projects |
| Dashboard | Dashboard, Layout, Settings tab, Office tab |
| ติดตั้ง/อัปเดต / Install & update | First-time setup, Bringing a project into UNO, Updating UNO and rollback, Where data lives |
| ความปลอดภัย / Security | Security, Three levels of commands |
| แก้ปัญหา / Troubleshooting | Troubleshooting table, Requests/releases/incidents, Limits and what has not been tested |

2. **Both manuals**: Claude writes both; same ids, same order, same blocks. Thai keeps its own wording (not a word-for-word translation). They stay outside the repo and are delivered to `~/UNO/data/` as now.
3. **Raw HTML** (the workflow SVG) is passed through untouched, also inside `<details>`; the diagram sits in เริ่มต้น › Workflow.
4. **Jobs**: steps may hold inline code and code fences (no copy button in this version); the note follows the `⚠` rule; a missing or unknown link shows no link line. `[text](#id)` links anywhere switch to that panel (delegated click handler).
5. **Ids**: `{#id}` is stripped from the shown heading; `[a-z0-9-]`; jobs use the same syntax (`### ทำ task {#job-work}`); a duplicate or missing id falls back to a positional id. Topic ids and job ids share one namespace.
6. **Search**: case-insensitive substring of the whole typed text (no word split, so Thai works) over the title and all text of the panel, collapsed parts included (text taken from the rendered panel on the client). Non-matching items dim; matching `<details>` are not auto-opened.
7. **Refresh**: one delegated handler on the pane; after each `put`, the script reapplies the selected panel (from `localStorage`, shared across languages), the search text and the open `<details>` (by index). First visit: the first job.
8. **Narrow screens** (≤ 720 px): the menu becomes one `<select>` above the content (both groups as `<optgroup>`), so content starts near the top.
9. **Fallback**: content before the first `##` is shown above the menu; a short part is never truncated; no warnings for broken conventions.
10. **Tests**: parser unit tests for fences with `##`, `{#id}` stripping and duplicates, no jobs section, no `##`, raw HTML in details; web tests for the menu, panels and both languages; golden regenerated; bilingual fixtures with matching ids.
