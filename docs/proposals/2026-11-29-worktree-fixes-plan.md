# Plan: worktree fixes after the first capture dry run (v0.5.33)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-29. Nothing has been implemented.
**Source:** the dry run of `/core:work T1` in the web sandbox on 2026-11-29 (full mode, so Mu set up a worktree).
**Gate:** no file changes until the owner approves this plan.

## What the dry run showed

| # | Problem | Cause |
|---|---|---|
| 1 | Mu could not commit in the worktree: "you are on the default branch 'main'" | Every UNO hook takes the project root from `CLAUDE_PROJECT_DIR`, the session's main folder. `guard_git` read that folder's branch (`main`), not the worktree's. |
| 2 | **Worse, found while checking 1:** edits in the worktree skip `guard_zones` entirely | `guard_zones` treats any path outside the main folder as "outside the project" and allows it. In a sibling worktree (`../<repo>-T1/`) the forbidden zones, Uno's edit limit and the member write scopes do not apply. `guard_plan`, `guard_secrets` and `guard_infra` have the same root. |
| 3 | AFTER screenshots and verify would show the old page | The preview server runs in the main folder, which stays on the base commit; the change is in the worktree. |
| 4 | `doc_capture.py` would stop with `no .uno/tasks/T1/` in the worktree | `.uno` is an untracked link, so `git worktree add` does not create it. |
| 5 | The run used plugin 0.5.31, and Uno improvised a path into the UNO source tree for `doc_check.py` | The plugin was not updated before the session started. Nothing told Uno or the owner which version was running. |

## Decision for the owner

**D1. Full mode works in the project folder on the task branch, with no worktree.** (Recommended.)

- Same as small mode: Mu runs `git switch -c <branch> --no-track origin/<default>` in the project folder.
- Mu first checks that the folder is clean (`git status --porcelain` shows nothing). If it is not clean, Mu stops and returns the list; Uno asks the owner. Mu never stashes or discards changes on its own.
- One task per project folder at a time. That is how UNO is used today: one Uno session per project.
- Problems 1–4 go away, because every hook, `route.py`, `.uno` and the preview server already work in the project folder.

**Not recommended: make every hook worktree-aware.** Each of the 12 hooks, `route.py`, `ledger.py`, the `.uno` link and the preview would need to find "the worktree this command or file belongs to". That is a large change to the safety layer, and any hook that misses one case reopens problem 2.

## The fixes

| # | Fix | Files |
|---|---|---|
| 1 | Mu `setup`: no worktree in full mode; the clean-folder check above; returns `WORKTREE: none` always (the field stays, for older reports). `/core:work`: the full-mode row says "Mu setup (branch)"; the superpowers worktree skill is no longer named. | `agents/developer.md`, `work/SKILL.md` |
| 2 | **`guard_git` blocks `git worktree add`** in onboarded projects, with the message "UNO works in the project folder: use `git switch -c`". This also catches the superpowers worktree skill. `UNO_WORKTREE=allow` turns it off for a session. | `hooks/guard_git.py` |
| 3 | **`guard_zones` closes the hole for existing worktrees:** a file outside the project folder that lies inside another worktree of the same repo (`git worktree list`) is checked against that worktree's root with the same rules (zones, Uno's limit, member scopes). Other outside paths stay as today. | `hooks/guard_zones.py` |
| 4 | **Plugin version in the plan:** `/core:work` reads `<plugin>/.claude-plugin/plugin.json` and writes `UNO release: <version>` at the top of the plan. If a script or rule the plan needs is not in the installed plugin, Uno stops and asks the owner to update; it never runs UNO scripts from another folder. | `work/SKILL.md`, `templates/plan.md` |
| 5 | Manuals, CHANGELOG, version 0.5.33 | |

Problems 3 and 4 need no code: with D1 the preview server and `.uno` are in the folder where the change is.

## Not changed

- Small mode (it already works in the project folder).
- The other hooks. They keep `CLAUDE_PROJECT_DIR`; with no worktrees that root is right.
- `doc_capture.py` and `doc_check.py`.
- `tools:` lines.

## Tests

| Suite | New cases |
|---|---|
| `test_hooks.py` | `git worktree add` blocked (plain, with `-b`, after `cd x &&`), `git worktree list` allowed, `UNO_WORKTREE=allow`; `guard_zones` in a real second worktree: a forbidden-zone edit blocked, a member out-of-scope edit blocked, Uno's edit blocked, an allowed edit passes; a path outside the project and not a worktree is still allowed |
| `test_agents.py` | Mu setup: no `git worktree add`, has the clean check and "never stash" |
| `test_skills.py` | full mode without worktree; `UNO release:` in the plan; "never runs UNO scripts from another folder" |

## Dry run after v0.5.33

1. Update `core@uno`, restart, and check that `/plugin` shows 0.5.33.
2. `sh make_sandbox.sh --reset --web`, then serve `site/` on port 8000 in a second terminal.
3. `/core:work T1`.

**Expect:**

- The plan header says `UNO release: 0.5.33`.
- Mu switches branches in the project folder.
- Gamma captures BEFORE (design mode) and AFTER; Theta captures with `--assets` and `doc_check` passes; Delta's verify uses `--smoke`.
- `manifest.json` and `raw/*.png` in `.uno/evidence/T1/`.
- No browser call and no write command by Uno in `audit.log`.
