# Phase 4 plan: tool permission alignment

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-11-29. Nothing has been implemented.
**Parent:** `docs/proposals/2026-11-29-agent-operational-flow.md` revision 6, sections D (tool entitlements), E (Theta) and G (phase 4). Phases 1–3 shipped as v0.5.26–v0.5.28. The dry-run fixes shipped as v0.5.29–v0.5.30.
**Gate:** no file changes until the owner approves this plan.

---

## 1. Goal and acceptance check

Instructions alone are not enough: the hooks must enforce what each member may do, and the members who check screens must be able to capture them themselves.

1. **Uno's Bash is read-only**, enforced by a hook in onboarded projects.
2. **Every member writes only inside its own scope**, enforced by `guard_zones` from `agent_type`.
3. **Delta, Gamma and Theta capture screens themselves** with Playwright, from the fake-data preview only. Uno's temporary screenshot exception is removed.
4. **Theta's HTML is checked by a validator** (`doc_check.py`), not by hand.
5. **The read-only commands Uno uses are in the settings templates**, so they run without a prompt.

**Done when:**

- Hook tests cover every scope, allowed and blocked, for every member. The same goes for Uno's read-only Bash list and the capture script's host rules.
- `doc_check.py` and `doc_capture.py` have their own tests.
- Every older suite passes.
- A dry run of a **UI task** on a web sandbox passes:
  - Gamma and Delta capture BEFORE/AFTER.
  - Theta writes an HTML user doc with screenshots, and `doc_check` passes.
  - Uno takes no screenshot and runs no write command.

## 2. Decisions for the owner

**D1. How members get a browser: Playwright through a script (D.3b).**

- **Recommended:** members run `plugins/core/scripts/doc_capture.py`, a Python Playwright script with headless Chromium. It does not need the desktop app, so it works in Claude Code CLI and Cowork alike.
- **Not now:** giving subagents the app's browser tools by name (D.3a). That is unproven per surface and would change `tools:` lines.
- **You install once, outside any project repo:**
  ```
  python3 -m pip install --user playwright
  python3 -m playwright install chromium
  ```
  Members never install anything. Without Playwright, capture returns `no-browser` and the item is `conditionally-complete`, as today.

**D2. What capture may do: look, never act.** `doc_capture.py`:

- **opens** a list of URL paths (with viewports `375`, `768`, `1280` as asked);
- **waits for load and records:** the screenshot, console errors and the HTTP status;
- **writes** `raw/<name>.png` and `manifest.json` (sha256, URL path, viewport, time) to `.uno/evidence/<task-id>/`.

**What it refuses:**

- It opens only when the profile's `## Preview` says `Data: fake`, and only `localhost` or the `Allowed hosts`.
- It never clicks, types or submits.
- If a page shows a password field, it stops with `login-needed`.

**What it means for Delta:** Delta's on-screen *steps* (click through a flow) stay with the project's own e2e tests (`npx playwright test`, already allowed) when the project has them. Otherwise Delta reports which steps were not checked. Clicking flows through the capture script is **not** in this phase.

**D3. Member write scopes are an allow-list, kept in a JSON file the hooks read** (`plugins/core/hooks/member_scopes.json`). Hooks stay standard library, so the file is not YAML.

| Member | May write | Plus |
|---|---|---|
| Mu (developer) | everything in the repo except `.uno/**`, `.claude/**`, `CLAUDE.md` | `.uno/evidence/**` |
| Delta (test-writer) | test files: `tests/**`, `test/**`, `**/__tests__/**`, `*_test.*`, `*.test.*`, `*.spec.*`, `test_*.py`, `conftest.py` | `.uno/evidence/**` |
| Gamma (ui-designer) | UI files: the registry's `gamma-ui` globs | `.uno/evidence/**` |
| Theta (doc-writer) | `README*`, `docs/**`, `*.md`/`*.mdx` outside `.uno/`, `CHANGELOG*`, the profile's `User docs` folder | `.uno/evidence/**` |
| Iota (devops-engineer) | infra files: the registry's `iota-infra` globs plus `.dockerignore`, `charts/**`, `kustomization*`, `Jenkinsfile` | `.uno/evidence/**` |
| Kappa (data-engineer) | `migrations/**`, `*.sql`, `**/schema.*`, `**/models/**`, `**/seeds/**` | `.uno/evidence/**` |
| Lambda (architect) | `docs/adr/**` (or the project's ADR folder) | `.uno/**` notes |
| Alpha, Eta | `.uno/**` (specs, tasks, incidents) | — |
| Zeta | `.uno/releases/**`, `.uno/evidence/**` | — |
| Beta, Epsilon | nothing (they have no write tools either) | — |

Rules that apply on top of the table:

- **Per-project additions:** a project may add globs in `.uno/member-scopes.json` (add-only, like the routing override). Example: Gamma's `web/views/**`.
- **Order of checks:** forbidden zones and the plan gate still apply first. The scope check comes after them.
- **Turning it off:** `UNO_MEMBER_SCOPES=off` turns the check off.
- **Logging:** a blocked write is logged with the member and the rule, never the content.

**D4. Uno's Bash is read-only (extends `guard_lead_bash.py`).** In onboarded projects the main session may run only:

- **git:** `git status`, `log`, `diff` (with `--output=` only into `.uno/tasks/`), `show`, `rev-parse`, `ls-files`, `ls-tree`, `branch --list`, `symbolic-ref`, `remote get-url`, `merge-base`
- **gh:** `gh pr view`, `list`, `checks`, `diff`
- **shell:** `ls`, `cat`, `head`, `tail`, `wc`, `grep`, `find` (without `-delete`, `-exec` or `-ok`), `pwd`, `date`
- **routing:** `python3 "<plugin>/scripts/route.py|ledger.py" …`

Everything else is blocked with a message naming the member to delegate to. `UNO_LEAD_BASH=allow` still turns it off.

**D5. Uno has no browser in onboarded projects.** `guard_browser` blocks browser tools for the main session there. A login screen stops the member, and the owner signs in by hand. `UNO_LEAD_BROWSER=allow` turns this off for a session where you want Uno to browse on purpose.

**D6. Two releases instead of one** (recommended). Each is reviewable on its own:

- **v0.5.31, enforcement:** D3 scopes, D4 read-only Bash, D5 no browser for Uno, settings templates.
- **v0.5.32, capture:**
  - D1/D2 `doc_capture.py` and `doc_check.py`, and the work/agent instruction changes.
  - The Uno screenshot exception is removed.
  - The web sandbox and its dry run.

## 3. v0.5.31: enforcement

| # | Change | Files |
|---|---|---|
| 1 | Scope check by `agent_type` after the forbidden-zone and plan checks | `hooks/guard_zones.py`, new `hooks/member_scopes.json` |
| 2 | Uno's read-only Bash allow-list | `hooks/guard_lead_bash.py` |
| 3 | Browser tools blocked for the main session in onboarded projects | `hooks/guard_browser.py` |
| 4 | Settings templates gain the read-only commands Uno uses: `git ls-files`, `git symbolic-ref`, `git remote get-url`, `git merge-base`, `git branch --list`, and `ls`/`cat`/`head`/`wc`/`grep`/`find`/`pwd`. `/core:work`: never `git -C` inside the project. | `new-project/templates/settings.*.json`, `work/SKILL.md` |
| 5 | Agents: one line each naming their scope (it matches the hook) | 12 agents |
| 6 | Tests | `test_hooks.py`, `test_agents.py`, `test_skills.py` |

**Existing projects:** their `.claude/settings.local.json` keeps the old allow-list. I'll write the lines to add in CHANGELOG, and `/core:onboard` uses the new templates for new projects. Nothing edits your existing project settings automatically.

## 4. v0.5.32: capture

| # | Change | Files |
|---|---|---|
| 1 | `doc_capture.py` (D2): profile and host checks, password-field stop, manifest, exit codes `0` ok / `1` refused / `3` bad input / `4` no Playwright | `plugins/core/scripts/doc_capture.py` |
| 2 | `doc_check.py`, per proposal §E step 6:<br>• well-formed, one `h1`, heading order<br>• every `img` exists and has `alt`<br>• relative links and anchors resolve<br>• no absolute local paths<br>• no secrets, IPs or real hostnames (reuses the data-check patterns)<br>• viewport meta tag<br>• with Playwright: no horizontal scroll at 375, 768 and 1280 | `plugins/core/scripts/doc_check.py` |
| 3 | `allow_uno_scripts.py` also allows these two scripts, for Delta, Gamma and Theta only (by `agent_type`) | hook |
| 4 | Delta `verify`: smoke and screens with `doc_capture`. Gamma: BEFORE/AFTER with it. Theta: captures for user docs, then `doc_check`. | 3 agents |
| 5 | `/core:work` §6: the temporary exception is removed; members capture, and Uno only routes | `work/SKILL.md`, `test_skills.py` |
| 6 | `make_sandbox.sh --web`: a tiny static site served by `python3 -m http.server`, profile `Data: fake`, and task T1 "add a footer showing the version" (UI + docs) | `scripts/make_sandbox.sh` |
| 7 | Manuals and CHANGELOG | |

## 5. Tests

| Suite | New cases |
|---|---|
| `test_hooks.py` | **Scopes:** each member, one allowed and one blocked path; project add-only file; `UNO_MEMBER_SCOPES=off`.<br>**Uno Bash:** each read-only command allowed; `git commit`, `git push`, `npm test`, `python3 x.py`, `rm` and `find -delete` blocked; `git diff --output` only into `.uno/tasks/`.<br>**Browser:** main session blocked, member allowed, escape hatch.<br>**Capture scripts:** allowed only for the three members. |
| `test_capture.py` (new) | Host and `Data: fake` checks; refuses non-local hosts; manifest shape. With Playwright installed (this container has it): a real capture of a local test page, the password-field stop, console errors recorded. |
| `test_doc_check.py` (new) | A good page passes; each rule fails on its own bad fixture |
| `test_agents.py`, `test_skills.py` | scope lines; the exception is gone; capture instructions |

## 6. Dry run (after v0.5.32)

1. `sh make_sandbox.sh --reset --web`
2. `python3 -m http.server` in the sandbox, in a second terminal
3. `/core:work T1`

**Expect:**

- Gamma's design is in the plan.
- After approval, Gamma builds the footer and captures BEFORE/AFTER.
- Theta writes `docs/user-guide/index.html` with a screenshot, and `doc_check` passes.
- Delta's `verify` runs the smoke check with `doc_capture`.
- Uno never opens the browser and runs no write command. Any attempt shows up as a block in `audit.log`.
- The ledger is closed with evidence for every item.

## 7. Risks

| Risk | Handling |
|---|---|
| A scope blocks a legitimate write (e.g. Gamma needs a UI file outside the globs) | The block names the member and the rule. The owner adds the glob to `.uno/member-scopes.json`, or the plan routes the step to Mu. `UNO_MEMBER_SCOPES=off` is the escape hatch. |
| Uno's read-only list misses a harmless command it needs | The block message names it. We add it to the list in a patch release. `UNO_LEAD_BASH=allow` for the session meanwhile. |
| Playwright not installed or broken after a Python upgrade | Capture returns exit `4` → `conditionally-complete — no-browser`. Nothing else breaks. |
| A screenshot shows real data | Capture runs only with `Data: fake`. Epsilon checks the images before the PR, as the proposal says. |
| Existing projects keep old settings | The CHANGELOG lists the lines to add. Nothing is edited automatically. |

## 8. What the owner approves

1. D1: Playwright through `doc_capture.py`. You install it once.
2. D2: capture looks and never acts; click-through steps stay with project e2e tests.
3. D3: the scope table, the JSON file and the per-project add-only file.
4. D4: Uno's read-only command list.
5. D5: no browser for Uno in onboarded projects.
6. D6: two releases (v0.5.31 enforcement, v0.5.32 capture).
