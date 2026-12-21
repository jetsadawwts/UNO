# Linked read access Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a session in a linked project can read the other repo's `[review]` files at any tier and list its folders by name, without any new way to read secrets or write.

**Architecture:** two small changes in `plugins/core/hooks/guard_links.py`: (1) drop the "review denied when sensitive" branch of `_read_rule`; (2) add a names-only path in `_read_hit` that skips the full folder walk for `ls`, `find` and the Glob tool under a link's `root`, checking instead whether a probe file directly inside that folder would be denied. Everything else (write rules, `.git`, forbidden, data folder, content-reading folder walks) is unchanged.

**Tech Stack:** Python 3 (stdlib only), the existing self-contained test script `tests/test_guard_links.py`.

**Spec:** `docs/superpowers/specs/2026-12-21-linked-read-access-design.md`

**Rev note (after final review):** Task 2's names-only set was narrowed to `ls` without -R and one-level Glob patterns (`find`, `ls -R`, `**` stay walked), and the walk dedup key now includes `names_only`; see spec rev 3 and the extra tests under "final review" in `tests/test_guard_links.py`.

## Global Constraints
- Run tests with `python3 tests/test_guard_links.py`; the output ends `UNO guard_links tests: N/N passed`, exit 0. The suite builds temp projects only; nothing outside the temp folder is touched.
- Python stdlib only; keep the "unlinked project = one `stat`, no imports" fast path in `main()` untouched.
- Any internal error still allows the call (exit 0); deny messages stay English line then Thai line.
- Do not change `.claude/settings.local.json` handling, `links.py`, or the registry. `tier` stays parsed and cached.
- Other suites must still pass: `python3 tests/test_hooks.py`, `tests/test_hooks_json.py`, `tests/test_links.py`, `tests/test_link_task.py` (two known failures in test_hooks: `danger: trash older than 30 days pruned`, `danger: rm a.txt kept a copy`; they also fail on main).
- Commits are local only; no push, no PR, unless the owner asks.

## Review Focus
- `ls`/Glob of a folder that is itself forbidden or inside one (`secrets/`, `chatbot/`) must stay denied; only descendants' presence stops mattering.
- A symlink in our own project pointing at a linked forbidden folder, listed with `ls`: still denied (the real path is what is checked).
- macOS case variants (`../Web-Portal`, `../WEB-PORTAL/.GIT`): allowed/denied exactly as the case-folded rules say.
- Content readers on the same folder (Grep tool, `grep -r`, `rg`, `diff -r`, `cat`) stay denied when forbidden files or `.git` are inside.
- `find ... -exec cat {} \;` and `ls ... | xargs cat` are not names-only and stay denied.
- A linked folder with more than `WALK_LIMIT` entries: `ls` passes (no walk), Grep still reports "too large".

---

### Task 1: `[review]` readable at every tier

**Files:**
- Modify: `plugins/core/hooks/guard_links.py` (`_read_rule`, docstring lines 10–16)
- Test: `tests/test_guard_links.py`

**Interfaces:**
- Consumes: `_read_rule(path, link, memo) -> str | None` (unchanged signature)
- Produces: same function; it no longer returns a "review zone ..., sensitive project" reason

- [ ] **Step 1: Flip the existing tests to the new expectation (they fail first)**
  In `tests/test_guard_links.py` change these assertions: line 143 `"review read denied when sensitive"` → label `"review read allowed when sensitive"`, want `False`; line 144 `"review bash read denied when sensitive"` → `"... allowed ..."`, want `False`; line 159 `"Grep on src denied when sensitive (src/billing is review)"` → `"Grep on src allowed when sensitive"`, want `False`; lines 418–430 the case-variant review check: `"Read review zone case variant (sensitive)"` must be expected allowed, so remove it from the denied loop and add `check("D allow (case-fold): review zone case variant (sensitive)", denied(read("Read", os.path.join(other, "SRC", "Billing", "x.py")), sens), False)`; line 514 `"missing tier treated as sensitive"` → `check("missing tier: review read allowed", denied(read("Read", billing), [{k: v for k, v in entry.items() if k != "tier"}]), False)`.
  Add after line 145:
  ```python
  check("forbidden still denied when sensitive", denied(read("Read", os.path.join(other, "secrets", "k.txt")), sens), True)
  check("Read deny rule still denied when sensitive", denied(read("Read", os.path.join(other, "config", "private.yml")), sens), True)
  check("review write still denied when sensitive", denied(edit("Edit", billing), sens), True)
  ```
- [ ] **Step 2: Run to verify it fails**
  Run: `python3 tests/test_guard_links.py`
  Expected: FAIL lines for the five flipped checks, nothing else.
- [ ] **Step 3: In `_read_rule`, delete the `if link["tier"] == "sensitive": for pattern in zones["review"]: ...` block** (the lines returning `f"review zone {pattern}, sensitive project"`). Update the module docstring bullet that says "or [review] when its tier is sensitive" to say review zones are readable.
- [ ] **Step 4: Run to verify it passes**
  Run: `python3 tests/test_guard_links.py`
  Expected: `UNO guard_links tests: N/N passed`.
- [ ] **Step 5: Commit**
  ```bash
  git add -- plugins/core/hooks/guard_links.py tests/test_guard_links.py
  git commit -m "fix(links): review zones of a linked project are readable at every tier" -- plugins/core/hooks/guard_links.py tests/test_guard_links.py
  ```

### Task 2: names-only folder listing (N1)

**Files:**
- Modify: `plugins/core/hooks/guard_links.py` (`_read_hit`, `_bash_find`, `_find`, new `_names_only`; docstring on folder reads)
- Test: `tests/test_guard_links.py`

**Interfaces:**
- Consumes: `_read_rule`, `_owner`, `_walk_rule`, `_command` (unchanged)
- Produces: `_names_only(words: list[str]) -> bool` (True when the segment's command, via `_command(words)`, is `ls` or `find`); `_read_hit(shown, path, follow, recursive, ctx, names_only=False)` gains the keyword argument `names_only`

- [ ] **Step 1: Write the failing tests** in the folder-read area (after line 165) of `tests/test_guard_links.py`:
  ```python
  # N1: names-only listing of a linked folder (rev 2 of the linked read access design)
  write(os.path.join(other, "chatbot", "index.html"), "x\n")
  glob_root = {"tool_name": "Glob", "tool_input": {"path": other, "pattern": "**/*"}}
  check("N1 Glob root **/* allowed (names only)", d(glob_root), None)
  for cmd in ("ls ../web-portal", "ls -R ../web-portal", "find ../web-portal -name '*.py'"):
      check(f"N1 names-only allowed: {cmd!r}", d(bash(cmd)), None)
  for cmd in ("ls ../web-portal/secrets", "ls ../web-portal/.git", "ls -R ../web-portal/.git"):
      check(f"N1 listing a forbidden folder still denied: {cmd!r}", denied(bash(cmd)), True)
  check("N1 symlink to forbidden folder: ls still denied", denied(bash("ls sneaky")), True)
  for cmd in ("grep -rn x ../web-portal", "rg x ../web-portal", "diff -r ../web-portal ../web-portal",
              "find ../web-portal -exec cat {} \\;", "ls ../web-portal | xargs cat"):
      check(f"N1 content readers still denied: {cmd!r}", denied(bash(cmd)), True)
  check("N1 Grep root still denied (holds forbidden files)", denied(read("Grep", other)), True)
  check("N1 own worktree listing unchanged (holds forbidden files)", denied(bash("ls .uno/linked-worktrees/web-portal")), True)
  ```
  Also change line 163 `"Glob root **/* denied"` to expect `False` (it is the same call as `glob_root`; delete the old line instead of keeping both).
  Add a case-fold block next to the existing forced-`CASE_FOLD` section (line ~412): `ls ../Web-Portal` allowed, `ls ../WEB-PORTAL/.GIT` denied, `ls ../Web-Portal/SECRETS` denied.
  Add a size case: create more than `G.WALK_LIMIT` files is slow, so call `G.decide(...)` with `limit=3` (the 4th parameter of `decide`) and assert `ls ../web-portal` allowed while `Grep` on `other/docs` with `limit=3` is denied (docs has 5 files).
- [ ] **Step 2: Run to verify it fails**
  Run: `python3 tests/test_guard_links.py`
  Expected: FAIL for the N1 "allowed" checks (they are still denied today); the "still denied" checks already pass.
- [ ] **Step 3: Implement.** Add `_names_only(words)`. Give `_read_hit` the `names_only=False` keyword. In `_read_hit`, in the branch that walks a directory (`is_dir and (link or holder or ...)`): when `names_only` is true, `link` is set, `"root"` contains the path (`_under(path, link["root"])`) and the path is not under `link["data"]` or `link["worktree"]`, return `None` if `_read_rule(os.path.join(path, "_probe"), link, ctx["memo"])` is falsy, else `(shown, link["name"], rule, True)`; every other case keeps the existing walk. Pass `names_only=_names_only(words)` at the call near line 579 and `names_only=(tool == "Glob")` at the call near line 679 (`_find`); leave the call near line 588 unchanged. Update the docstring paragraph on "Folder reads are walked" to describe names-only listing.
- [ ] **Step 4: Run to verify it passes**
  Run: `python3 tests/test_guard_links.py`
  Expected: `UNO guard_links tests: N/N passed`. If a test other than the ones listed in this task and Task 1 fails, stop and investigate; do not edit it to pass.
- [ ] **Step 5: Run the neighbouring suites**
  Run: `for t in test_hooks test_hooks_json test_links test_link_task; do python3 tests/$t.py | tail -1; done`
  Expected: all pass except the two known `test_hooks` failures.
- [ ] **Step 6: Commit**
  ```bash
  git add -- plugins/core/hooks/guard_links.py tests/test_guard_links.py
  git commit -m "feat(links): ls, find and Glob list a linked repo's folders without walking them" -- plugins/core/hooks/guard_links.py tests/test_guard_links.py
  ```

### Task 3: documentation, changelog, release number

**Files:**
- Modify: `docs/superpowers/specs/2026-12-16-linked-projects-design.md` (lines 48 and 85: add a one-line note "replaced by 2026-12-21-linked-read-access-design.md"), `CHANGELOG.md` (new entry on top, next patch after v0.5.56, same style as the existing entries; do not edit older entries), `tools/uno-report/ARCHITECTURE.md` (line 75), `ONBOARDING.md` (line 163), the manual sources for the "Linked projects" topic in both languages (find them with `grep -rln "sensitive" --include=manual*.md . | grep -v "Claude outputs"`), `plugins/core/.claude-plugin/plugin.json` and `tools/uno-report/Cargo.toml` (version bump to the new patch)
- Test: `tests/test_skills.py`, `tests/test_hooks_json.py` (they read plugin files; run them)

**Interfaces:**
- Consumes: the behaviour from Tasks 1–2
- Produces: docs that say review zones are readable and folder listings work; no code

- [ ] **Step 1:** In each doc, replace the statement that a linked project's `[review]` files are denied "when sensitive" with: review files are readable; forbidden, deny-rule files and `.git` are not. Add one sentence: `ls`, `find` and Glob can list a linked repo's folders; Grep and `grep -r` on a folder that holds forbidden files or `.git` is still denied, so search a subfolder such as `src/`.
- [ ] **Step 2:** CHANGELOG entry: what changed, why (linked sessions were blocked on every read), what to do after updating (nothing: hooks load from the plugin; restart sessions).
- [ ] **Step 3:** Bump the version in the two files named above; run `grep -rn "0\.5\.56" --include=*.json --include=*.toml . | grep -v "node_modules\|target"` and confirm no stale copy remains.
- [ ] **Step 4: Run** `python3 tests/test_skills.py | tail -1; python3 tests/test_hooks_json.py | tail -1` Expected: pass.
- [ ] **Step 5: Commit**
  ```bash
  git add -- CHANGELOG.md ONBOARDING.md tools/uno-report/ARCHITECTURE.md tools/uno-report/Cargo.toml plugins/core/.claude-plugin/plugin.json docs/superpowers/specs/2026-12-16-linked-projects-design.md
  git commit -m "docs(links): review zones readable, folders listable; bump to the next patch"
  ```
  (add the manual files to the same commit by path.)

### Task 4: verify against the real pair

**Files:** none changed (a throwaway script in `/tmp`)

- [ ] **Step 1:** Build a cache from the real `~/UNO/data/backend-api/links.json` (tier `sensitive`) and call `guard_links.decide()` for backend-api as the project, the same way `/tmp/sim/sim.py` did earlier in this investigation (patch `guard_zones.load_zones` only if running where `.uno` symlinks do not resolve; on the owner's Mac no patch is needed).
- [ ] **Step 2:** Expected results on `frontend-app`: Read `src/utils/Api.ts` ALLOW; Read `package.json` ALLOW; Read `.env.production` DENY; Read `.git/config` DENY; Grep `src` ALLOW; Grep root DENY (holds `.env.production`); Glob `*` on root ALLOW; `ls <root>` ALLOW; `ls <root>/.git` DENY; `ls <root>/chatbot` DENY.
- [ ] **Step 3:** Report the table to the owner. If any row differs, stop and report; do not adjust rules to match.
