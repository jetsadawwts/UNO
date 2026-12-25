# UNO changelog

Newest first. Each entry: what changed, why, and what to do after updating.

## v0.6.0 — 2026-12-26
**A short way to do a task, `/core:go`: Uno, Workers and one Advisor instead of twelve members. It is on trial; `/core:work` stays as it was.**
- **Why:** in rbt-chatbot-app Uno itself used about 56% of the tokens, one task took 14 to 35 helper calls, and plans ran to 1,600–4,200 words.
- **The flow:** a one-page plan (Goal, Measure, Stop) that you approve; Workers with a fresh context for each step; a new Worker verifies; the Advisor reviews the whole branch once; `close.py` checks; Uno pushes the task branch and opens a draft PR. You merge. The target is 3 to 8 calls; that is not measured yet.
- **`core:worker`** does one job, with a short guide for its kind (code, test, verify, ui, docs, infra, db). **`core:advisor`** has no tool to change or run anything.
- **`## Files` is a promise:** with a `/core:go` plan a hook refuses an edit to any other file.
- **`close.py`** blocks unless the plan is the approved one, only planned files changed, a Worker who changed nothing verified the last commit, the Advisor reviewed that commit, and, for a critical task, scenarios, invariants and `Safe because` hold. The reports are saved by a hook from the helpers' own words. It also counts failed rounds and tokens and says when to stop and ask you.
- **`.uno/NOTES.md`** is loaded when a session starts, resumes or was compacted. 8 KB at most; the rest goes to `notes-archive.md`. Known shapes of IDs, HNs, phone numbers, keys and passwords are refused; a name is not recognised.
- **New for Uno, only in `/core:go`:** creates the branch, pushes it and opens the draft PR, but only for an approved plan and only after `close.py` passed that commit; edits rows in `tasks.md`. `git fetch origin` is allowed everywhere. Never the default branch, a force push or a merge.
- **Settings > AI team** has a model setting for Worker and Advisor. In the Office they are listed as helpers, without a desk.
- **Limits:** the hooks read commands by pattern and are not a sandbox: a shell command inside the approved task can still change a file outside the list, and `close.py` then blocks the push. Not used on a real task yet. `/core:improve` comes in v0.6.1.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, update `core@uno`, restart `uno-report --serve`, and open a new `uno`. Going back: revert the PR and update again; tasks, plans and notes stay.

## v0.5.66 — 2026-12-26
**Fixes from the first trouble report (PocketNurse, an iOS app): fewer wrong refusals before a plan is approved, and Gamma can build iOS and Android screens.**
- **`plan-gate` and temp folders:** before approval a member may write only to `.uno/` and temp folders, but the rule knew only `/tmp`. On macOS Claude Code works in `/private/tmp/…` and `$TMPDIR` is under `/var/folders`, so a probe there was refused. It also took `>` inside quotes (`'=>'`, `awk '$1 > 5'`) and heredoc text for a write. Words are now read as the shell reads them; links and `..` are followed, so a temp path that leads into the project is still a write.
- **The log says what wrote** (`writes files with cp`), without the command. Until now `plan-gate` lines from Bash gave no reason, so the 5 in the report could not be checked one by one.
- **Gamma may edit `*.xib`, `*.storyboard`, `*.xcassets/` and Android `res/layout*/`, `res/drawable*/`; Delta `*Tests/`, `*Tests.swift` and `androidTest/`.** In the report Gamma tried one `.xib` five times, and the plan had to change so that Mu could make the edit. Swift and Kotlin files stay with Mu, because they mix screen and logic; a project can add single files in `.uno/member-scopes.json`. The routing rules know the same files, so C1 names Gamma for them.
- **`trace_heartbeat` crash:** two hooks cleaned up old files at the same moment, and the second found one gone. No guard was affected. The dashboard no longer says "unchecked" for hooks that only record.
- **Limits:** `cd` into a temp folder followed by a relative path still counts as a write; use the full path.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, update `core@uno`, and open a new `uno`.

## v0.5.65 — 2026-12-25
**Five ways of working from pstack: say why a change is safe and prove it, show a fault before fixing it, and stop repeating a fix that rests on a wrong idea.**
The ideas come from pstack 0.15.51 by Lauren Tan (`cursor/plugins`, MIT): `blast-radius`, `interrogate`, `principle-attack-the-premise`, `principle-prove-it-works` and `principle-test-behavior-not-implementation`. The rules here are written for UNO; no pstack file is included and it does not need to be installed.
- **Beta, `mode: impact`:** for a critical task or a `review` zone, Beta looks for what a name search does not show (data shapes across a border, values left in storage, order and timing, what a library really does), and names the one fact the change is safe because of.
- **`## Safe because` in critical plans:** `- Fact:` and `- Proof:`. You see both first when you approve. Delta runs the proof in the same `verify` call. C4 blocks without `SAFE: PASS` for the last commit; you can accept it unproven in chat, and the PR is then `review: careful`. If the proof shows the fact is not true, nobody can wave it through.
- **Lambda:** a `must` finding names how to show it, and Delta runs that (`mode: prove`) before Mu gets it. What was not shown goes to you, not back to Mu. A risk to personal data, security or saved records is never dropped for lack of proof.
- **Mu:** after two failed tries on the same check, tests what both fixes took for granted before a third.
- **Delta:** tests what a user of the code can see, not how it is built inside.
- **`tokens.log` records the task and the plugin version** of each stop, so releases can be compared per task.
- **Limits:** only `Safe because` is checked by a script; the other four are instructions. Critical tasks use more tokens for the impact question and the proof. Plans approved before this version close as before.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` (the versions must match), update `core@uno`, and open a new `uno`.

## v0.5.64 — 2026-12-25
**UNO uses fewer tokens: a short task list, a short way for documentation, and a hint when the chat is long.**
- **Why:** in rbt-chatbot-app (10–25 Dec) Uno itself used about 56% of the tokens, weighted by kind, and one session that ran over several tasks about 62%. `tasks.md` was 148 KB, 79% of it closed work, and Alpha read it on every call.
- **Closed tasks leave `tasks.md`:** `archive_tasks.py` runs at the start of `/core:work` and `/core:intake` and moves done and dropped rows, and Done log entries after the newest five, to `tasks-archive.md` in the same folder. The dashboard, the queue, dependencies and links between projects read both files, so no count changes. It writes nothing if a task would be lost. A line under the title keeps the last id used.
- **Mode `docs`:** when every file is documentation, only Theta, Mu and Epsilon work on it; Delta, Lambda and Zeta are left out. You still approve the plan and merge. `route.py` refuses it for code, for a `review` or `forbidden` zone, for a Critical task and for files that instruct agents (`CLAUDE.md`, `SKILL.md`, dot folders).
- **A hint for long chats:** at 150k tokens, and every 100k after that, you see one line that suggests a new `uno` when the task is done. The model does not get the line. Uno's final report ends with the same advice.
- **Limits:** how much this saves is not measured yet. Closed files of a task (`plans/`, `evidence/`) stay where they are. A link made before this version works the same; the other project may read `tasks-archive.md` too.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` **before** the first `/core:work`, or the old dashboard will not count the moved tasks. Then update `core@uno`, restart `uno-report --serve`, and open a new `uno`.

## v0.5.63 — 2026-12-25
**The dashboard tells you when UNO's own hooks refuse too much or break.**
- **Why:** the last two problems (the model message, and 25 refusals by `guard_links`) were in the logs, but nothing told the owner. He had to notice them and send a picture.
- **"Needs attention" has two new items:** one rule refused 5 or more calls in 7 days, or a hook of UNO crashed. A click opens the project's Stats tab at **What UNO's hooks stopped**: rule, times, who, latest reason.
- **Copy the report for Claude:** a button on that card. The report has no commands, and quoted words are cut from the reasons, because both can hold patient data. The full lines stay in `~/UNO/data/<project>/audit.log`.
- **Hook crashes are no longer silent:** on its own bug a hook still lets the call through, but now writes one `hook-error` line to `audit.log` with the error's type and place, once per session.
- **Refusals by `guard_plan` in Bash are now logged** (writing without an approved plan, an install that is not in the plan, a record only a script or the owner writes). They were shown to the member but written nowhere, so "Blocked" will go up.
- **An update clears the list:** only refusals of the newest version used in the project count, so what a release fixed does not stay.
- **Limits:** old log lines name no version, so the list starts empty and fills from the first session on v0.5.63. A hook that cannot start at all (a syntax error, no `python3`) cannot write its own line. This covers UNO, not the errors of your apps.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, update `core@uno`, restart `uno-report --serve`, and open a new `uno`.

## v0.5.62 — 2026-12-25
**The guard for linked projects no longer refuses harmless commands.**
- **Why:** in rbt-chatbot-app (linked to BR-API) `guard_links` refused 25 calls in two days, and most were harmless. Members had to try again another way, which cost time and tokens.
- **Searching `.uno`:** once a task had looked at the other project, every search of the whole `.uno` was refused because of a `.git` in our read-only copy of it. That `.git` is a one-line pointer file that git writes, with no config and no token, so it may now be read. A real `.git` folder, and a `.git` file anywhere else, stay closed. The search is still refused when the copy holds a forbidden file.
- **`git status -- .uno`** and other plain read-only git commands (`diff`, `log`, `show`, `ls-files`, `grep`, `blame`, `shortlog`) may name `.uno`. Git does not follow that link. With `-C`, `-c`, `--output` or `--no-index` they are refused as before.
- **A slash that is text:** on macOS a lone `/` is the folder that holds every project. It is now taken as text inside a `sed`, `awk`, `grep` or `git` pattern, as the delimiter of `cut`, `awk`, `sort` or `paste`, and in code or a heredoc when it is a division, a comment, a closing tag or an argument like `split('/')`. This closes the limit noted in v0.5.60.
- **Still refused:** `rm -rf /`, `find /`, `os.listdir('/')`, code that starts programs, a command that names a shell or `xargs`, and every write to a linked project. Searching all of `/` or `~/UNO` is still refused; three of the 25 were that.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` (the versions must match), update `core@uno`, and open a new `uno`.

## v0.5.61 — 2026-12-24
**A member's model is set once, in Settings: `uno` loads it at the start, and Uno no longer has to repeat it on every call.**
- **Why:** the setting was enforced by a hook but applied by nobody. Uno had to read it and pass `model:` itself, and only `/core:work` told it to, so `/core:intake` and other skills showed an error ("The owner pinned Beta … call again with model: opus") before every first call.
- **What changed:** the `uno` launcher (`local_ai.py launch`) writes `model: <opus|sonnet|haiku>` from `team-models.json` into the installed plugin's agent files at every start, with or without Local AI, and names those members in `UNO_TEAM_PINS`. Claude Code then runs a call without `model` on that model. Your shell function does not change.
- **`guard_model.py`:** a call without `model` passes when both `UNO_TEAM_PINS` and the agent file say what Settings says now. A wrong model is still denied. `/core:work` tells Uno to leave `model` out.
- **When you can still see the message once:** in a session not started with `uno` (plain `claude`, the Code tab), or when you change a model while a session is open. Uno then calls again with the right model; a new `uno` start loads the change.
- **Why not let the hook fill it in:** it works (tried on the owner's Mac), but in auto mode Claude Code can refuse a call that a hook changed.
- **Back to Auto:** the next `uno` start restores the member's own file. Only the `model:` line ever changes.
- **After updating:** update `core@uno`, run `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` (the versions must match), and open a new `uno`.

## v0.5.60 — 2026-12-24
**The dashboard shows what was tested, what failed and what waits for you, and screen steps can compare a value and pick between two buttons with the same name.** Spec: `docs/superpowers/specs/2026-12-24-test-results-design.md`, plan: `docs/superpowers/plans/2026-12-24-test-results.md`.
- **Why:** results of v0.5.59 were only in files, so nobody saw them. Real use (rbt-chatbot-app T61, T64) also showed that a script could not prove "same chat", that two buttons named alike made a case `hand`, and that two hooks refused harmless commands.
- **Tests tab** on each project page, between Tasks and Stats: how many tasks passed, failed or are incomplete, then every task newest first. Open one for its scenarios (words from the plan), its screen flows with the failed step, and its pictures. "Passed" needs the code and the screens to pass on the same commit. The screen result, and each `screen` scenario, comes from `screen.json`, never from a report alone. A pass from another commit does not count; a recorded failure is never hidden. The tab does not judge C4 again.
- **Home page:** a failed test and an unanswered `hand` check of a task that is not closed are in "Needs attention"; a click opens that task in the Tests tab.
- **Pictures** open in the page only while `uno-report --serve` runs. The saved HTML file says how many there are and holds none, and no link to them. The new address `/shot/…` answers this page only, reads nothing outside `evidence/<task>/raw/`, and follows no links.
- **Screen steps, compare:** `note last request "…" field "thread_id" as room`, then `expect last request "…" field "thread_id" same as room` (or `not same as`). It fails when the app sent no new request after the note. The value stays in memory for that flow; it is never printed or stored.
- **Screen steps, same name:** `click button "New chat" 1 of 2` (also `fill` and `select`). It fails when the page does not show exactly that many.
- **Hooks:** `guard_plan` lets one plain `python3 -c`, `python3 -m json.tool` or `node -e` read `screen.json`, also behind a `cat |`; every other command that could write it stays blocked. `guard_links` no longer takes a division sign in `python3 -c` / `node -e` code, or text for `echo`, `printf` and `tr` in a command that only shows things, for a folder that holds a linked project.
- **Limits:** tasks tested before v0.5.59 show "No screen result". Scenario texts are in the plan's language. A step edited after the test under the same flow name still shows the old result here; C4 does notice it. A division sign in a heredoc is still refused while projects are linked. The screens tab shows results; it cannot start a test.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, update `core@uno`, restart `uno-report --serve` and sessions, and copy both manuals from `Claude outputs/test-results/` to `~/UNO/data/`. Plans and results of v0.5.59 keep working.

## v0.5.59 — 2026-12-23
**UNO tests screens by clicking again, plans start from real situations, and no report says "pass" for a screen nobody tested.** Spec: `docs/superpowers/specs/2026-12-23-screen-tests-design.md`, plan: `docs/superpowers/plans/2026-12-23-screen-tests.md`.
- **Why:** until 28 Nov 2026 screens were tested by hand-driving the built-in browser. v0.5.31 took the browser from Uno and v0.5.32 gave members a capture script that never clicks, so flows that need clicking stopped being tested. On top of that an old profile's `Main pages` could not be opened, a Mac without Playwright was noticed by nobody, and `VERIFY: PASS` was allowed with the screens not done.
- **Scenarios first (`## Scenarios` in every plan):** a user side (who is doing what, what happens, what they must see, and where it comes from: `bug T<n>`, `owner`, `guide` or `assumed`) and a system side (`file:line`, what can go wrong, which user row it leads to). Delta writes them in the new `mode: scenarios`; you see them with the plan and add your own. C1 refuses a plan without them (or `none: <reason>`).
- **Critical tasks (`- Critical: yes — <reason>`):** which patient or person is shown, health, medicine or money data, access, saved records. They also need `## Invariants` with a guard in the code, a second set of scenarios from Epsilon, and proof that each test fails when its guard is removed (Delta `mode: mutation`, `delta-mutation.md`). C4 blocks without the proof.
- **Screen steps (`screen_steps.py`, new):** open, fill, click, select, press, wait, expect text / address / requests, and screenshots, written in the plan and approved with it. It refuses a plan that is not approved or changed after approval, a profile without `- Data: fake` **and** `- Interact: allowed`, other hosts (requests and WebSockets), login pages, and a name that matches two elements. Typed text, query values, bodies and hosts are never stored. Delta only.
- **`screen.json`:** both scripts write what really happened to `.uno/evidence/<task>/`. C4 reads it, only for the last commit: a failed screen blocks, one that was not tested makes the PR `review: careful`, whatever the report says.
- **What a pass cannot come from:** C4 blocks when the plan is not the one you approved or cannot be read; results and reports count only for the last commit and for exactly the steps in the plan; a failure stays on record until the code or the steps change, and a pass after it is `flaky`. Comments, code fences and a second section of the same name cannot hide steps. Only you can set `- Interact: allowed`, and only the scripts write `screen.json` (`guard_plan.py` blocks both for Uno and members, in edits and in ordinary shell commands; a script written to get around it is not caught).
- **Reports:** Delta's verify, the PR (`## Tested`) and Uno's last message start with `CODE:` and `SCREEN:` lines, then one line per scenario. `VERIFY: PASS` needs both; otherwise `CODE ONLY`. What you test by hand counts only when you say so in chat (`hand-checks.md`).
- **`doc_capture.py`:** still never clicks. `Main pages` may carry a query with fake values (`/chatbot?hn=TEST001`); only the names are stored. `--check` says whether the machine and profile are ready; `/core:work` runs it before planning.
- **No silent skips:** with `UNO_REQUIRE_BROWSER=1` (set in the smoke test and CI) a missing browser fails the tests. CI now installs Chromium.
- **Limits:** no iOS apps, no login, no file upload or download, no real AI answers: those are `hand` scenarios. The browser itself refuses to look up any host but localhost and `Allowed hosts`; a page that waits for an answer longer than the step's time limit fails instead of passing. About 5 % more tokens for a task without screens, 10 % for a web task and 20–30 % for a critical one (estimate, not measured).
- **After updating:** update `core@uno` and restart sessions. In each web project run `python3 ~/UNO/uno/plugins/core/scripts/doc_capture.py --check` and fix what it prints. Add `- Interact: allowed` to `## Preview` only where you have checked that the app, its proxy and its config talk to a test backend. Plans already approved keep working; C4 marks their screens `undeclared` (careful).

### Also in this release
- **CI:** `.github/workflows/ci.yml` runs every `tests/test_*.py`, clippy and the Rust tests on each pull request and push to `main` (Linux, Rust pinned to 1.97.0, read-only, no secrets). Not covered: the macOS Keychain code, the checks that need Playwright (they skip), the `e2e_*.py` scripts and the company-data check (still in `.githooks/pre-commit`). Plan: `docs/superpowers/plans/2026-12-22-ci.md`.
- **`tests/test_hooks.py`** no longer builds its fake project under `/tmp`, where `guard_danger` keeps no backups on purpose; two checks failed on Linux because of it.

## v0.5.58 — 2026-12-22
**The dashboard names the Claude version behind Opus / Sonnet / Haiku, and flags a member that runs an older one than the others.** Spec: `docs/superpowers/specs/2026-12-22-model-version-design.md`, plan: `docs/superpowers/plans/2026-12-22-model-version.md`.
- **Why:** the Team selects hold aliases only, so nothing said which version a member really ran on, and a member left on an older version still showed "Match".
- **Settings → Team:** each alias shows the version it last ran on in any project, for example `Opus (ล่าสุดที่ใช้ / last used: 5.6)`; an alias nobody has used keeps its plain name. The Local AI fallback select does the same. What is saved in `team-models.json` does not change.
- **Older version:** a new state in the "Used" column, and a Needs-you item per project on the dashboard. A member is flagged when its latest run used an older version than the one the others used last, and they had started on that version before this run. A member idle since then is not flagged. After a deliberate step back to an older version, the first member to run may be flagged until another one runs. When the latest run was a mismatch, only the mismatch is shown; an older mismatch in the log does not hide this state.
- **Limits:** if the others try a new version, step back and later move to it again, a member idle since before the second move can be flagged until its next run. A member's run inside Uno's very first turn on a new version is not flagged until its next run. It knows only what `tokens.log` holds, so a whole team on an old version is not flagged (the number in the select still shows it). Names that are not `claude-<family>-<major>[-<minor>]` are not compared.
- **No change** to hooks, `tokens.log` or any saved file; no new dependency.
- **After updating:** copy `manual.md` and `manual.th.md` from `Claude outputs/model-version/` to `~/UNO/data/`, run `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` and restart `uno-report --serve`.

## v0.5.57 — 2026-12-21
**Linked projects can read each other: a linked repo's `[review]` files are readable at every tier, and `ls` and one-level Glob can list its folders.** Spec: `docs/superpowers/specs/2026-12-21-linked-read-access-design.md`, plan: `docs/superpowers/plans/2026-12-21-linked-read-access.md`.
- **Why:** sessions of linked projects were blocked on almost every read of the other repo: a `sensitive` link hid its `[review]` files (`Api.ts`, `src/api/**`, `package.json`), and any folder read was refused when the folder held `.git` or a forbidden file, so even `ls` of the root failed.
- **What changed (`guard_links.py`):** `[review]` is no longer denied when the linked project's tier is `sensitive` (tier no longer affects reads of a link). `ls` without -R and the Glob tool with a one-level pattern (no `/`, no `**`) on a folder under a linked root are not walked; they are denied only when the folder itself is protected (`.git`, `secrets/`, a forbidden folder). `ls -R`, `find` and deeper Glob patterns are still walked, because they would list names inside forbidden folders. Unchanged: `[forbidden]` files, `Read(...)` deny files, `.git`, the data-folder rule, every write, Bash default-deny, and content readers (Grep, `grep -r`, `rg`, `diff -r`) on a folder that holds forbidden files or `.git`, so search a subfolder such as `src/`.
- **Costs and limits:** a secret kept in a `[review]` file is now readable by the linked side (keep secrets in `[forbidden]`); a one-level listing shows the names of forbidden files in that folder, not their contents, and those names could be fed to a later command that names no linked path (a known limit of the hook); `ls` of a folder that holds several linked repos (such as `~/UNO`) is still refused.
- **Tests:** guard_links 366/366; test_hooks 477/477, hooks.json 35/35, links 114/114, link_task 42/42.
- **After updating:** the hook runs from the installed plugin, so update `core@uno` to the release that carries this change and open a new session.

## v0.5.56 — 2026-12-19
**The manual tab has a side menu: "What do you want to do?" jobs on top, then nine topics, one panel at a time.** Spec: `docs/superpowers/specs/2026-12-19-manual-tabs-design.md`.
- **Jobs:** seven common jobs (run a task, start something new, turn on Local AI, Local AI not working, link two projects, update UNO, seeing 429). Each shows numbered steps, a note, and a link to its full topic.
- **Topics:** Getting started, Commands, AI team, Local AI, Linked projects, Dashboard, Install & update, Security, Troubleshooting. Each opens with a short "do this" part; everything else is in sections you open (▸). No text was removed: the old sections moved into those sections.
- **Search** dims menu items whose text does not contain what you type (Thai works: it matches the whole text, no word split). The open item, the search and open sections survive a live refresh; the choice is remembered (`uno-manual`, cleared by Settings › Reset).
- **Narrow screens** (≤ 720 px): the menu becomes one drop-down above the content.
- **Writing the manual:** `## อยากทำอะไร?` / `## What do you want to do?` holds jobs (`### Name {#job-id}`, steps, optional `> ⚠` note, last line `→ [Topic](#id)`); every other `## Title {#id}` is a topic; ids `a-z0-9-`, the same in both files. A manual with no `##` still shows as one page.
- **After updating:** copy the new `manual.md` and `manual.th.md` to `~/UNO/data/`, then `cargo install --path ~/UNO/uno/tools/uno-report --force` and restart `uno-report --serve`.

## v0.5.55 — 2026-12-19
**Local AI: put chosen team members on your own Ollama models from the normal `uno` command, with a Claude fallback. `uno-local` is removed.** Spec: `docs/superpowers/specs/2026-12-16-local-ai-design.md`, plan: `docs/superpowers/plans/2026-12-16-local-ai.md`.
- **How it works:** a LiteLLM gateway on your Mac sits between Claude Code and both Anthropic and Ollama. `scripts/local_ai.py launch` runs before `claude` on every `uno`, but only when `UNO_LOCAL_AI_URL` is set (unset = no probe; if an earlier start used Local AI it puts every agent file back to its original model, so turning Local AI off really turns it off). It reads the LiteLLM master key from `~/UNO/litellm/master.key` (a regular file you own, mode 0600, not a symlink; otherwise Local AI counts as down and it warns), probes `<url>/health/liveliness` and `<url>/model/info` (2 s) with the key, writes `~/UNO/data/local-ai-state.json`, and rewrites only the `model:` line of the installed plugin's agent files: a Local AI member gets its Local AI name when LiteLLM is up and the fallback when it is down, or when its model is not in LiteLLM's list or cannot use tools (one warning names the member and model); everyone else gets the original line back. Originals are kept in `~/UNO/data/local-ai-originals.json`. When up it prints three exports for the `uno` function: `ANTHROPIC_BASE_URL`, `ANTHROPIC_CUSTOM_HEADERS` (the master-key header) and `CLAUDE_CODE_MAX_CONTEXT_TOKENS` (`context_tokens` in `team-models.json`, default 65536, range 16384 to 262144). The launcher never writes the key to a log, the state file or stderr; it is in the session's environment (`ANTHROPIC_CUSTOM_HEADERS`), so the session's tools and hooks can read it (do not run `env` in a `uno` session). On any error it restores the originals, warns and `uno` still starts.
- **Settings → Team:** each member's select also lists `<Name> (<ollama model>)` for every model LiteLLM reports (saved as `local:<Name>`). A model that cannot use tools is shown but cannot be chosen (the server refuses it). A saved model that is missing from the latest list stays selected with a note. New select: "If Local AI is unavailable, use" Sonnet (default) / Opus / Haiku / the main model. A status line shows Local AI working / unavailable / not set up. Team changes take effect the next time you start `uno`. `team-models.json` is now version 2 (`local_fallback`, `context_tokens`); version 1 files still read, and every write is version 2.
- **Uno and plans:** in a session through Local AI, Uno calls a Local AI member without `model:` (the hook `guard_model.py` denies a call that passes one: "call again without model"). In any other session (Code tab, plain `claude`) the shared agent file may still name a Local AI model, so Uno passes the fallback alias and the hook requires it (`team_models.py --session` tells Uno which session it is in). `opus`, `sonnet` and `haiku` cannot be Local AI names. Plans get a `- Local AI: <member> (<Name>), ...` line (or `none`). A plan approved in a Local AI session records `backend:local-ai`; Zeta does not force careful review for that alone and the dashboard does not count it as a local approval. Zeta's careful-review condition 11: the plan's `Local AI:` line lists a member that changed files in the task. The dashboard compares a Local AI member against `<Name>` while Local AI is up and against the fallback while it is down.
- **Tested models (17 Dec 2026):** Transcendence (`gemma4:26b`) and Elysium (`qwen4:35b-a3b`) are usable; Genesis (`deepseek-r1:32b`, wrote tool calls as text) and Aether (`llama3.3:70b-instruct-q2_K`, over 3 minutes) are listed but not selectable. Example config: `docs/local-ai/litellm.example.yaml`.
- **Risk, kept as the owner chose:** the owner's Ollama server stays on public HTTP (no VPN, no IP limit, no TLS; the address is not in this repo). Anyone who knows the address can use it, and the traffic, including code and prompts sent to Local AI members, is unencrypted. Ollama's API has no login, so anyone who knows the address can also replace or delete the models, and answers can be altered in transit; Local AI members can edit files and run commands, so their output is untrusted code (Zeta's condition 11 forces careful review). **Privacy:** Uno itself and every member not pinned to Local AI still send code to Anthropic.
- **Removed:** `uno-local`, `UNO_LOCAL_URL`, `UNO_LOCAL_MODEL`, the `ANTHROPIC_MODEL` / `ANTHROPIC_DEFAULT_*_MODEL` settings the old function used, and the smoke test's `local` mode (now `local-ai`, which sends the key header to curl on stdin: LiteLLM up, one Ollama model answers through it, and a real `claude -p` session through LiteLLM loads the hooks).
- **Testing before a push:** the launcher edits only the installed plugin copy, so a session started with `claude --plugin-dir ...` gets the exports but not the Local AI model pins.
- **Install notes:** `pipx install 'litellm[proxy]'`, then `pipx inject litellm a2a-sdk` (fixes `TypeError: NoneType takes no arguments`); create the master key with `umask 077`; "Config file not found" means the config was not copied to `~/UNO/litellm/config.yaml`; ERROR lines about the UI path at start-up are harmless.
- **Tests:** Rust workspace 345; Python hooks 475/477 (the same 2 known failures as before, `danger: trash older than 30 days pruned` and `danger: rm a.txt kept a copy`), local_ai 263/263, team_models 213/213, trace_tokens 28/28, guard_links 332/332, links 114/114, link_task 42/42, hooks.json 35/35, task_queue 27/27, route 39/39, skills 25/25, agents 20/20, capture 23/23, acceptance 9/9, data_check 9/9, doc_check 7/7; clippy clean.
- **After updating:**
  1. In `~/.zshrc` replace `uno` and `uno-local` with the new `uno` function (manual, First-time setup step 2), delete `uno-local` and the `UNO_LOCAL_URL` / `UNO_LOCAL_MODEL` lines, add `export UNO_LOCAL_AI_URL=http://127.0.0.1:4000`, then `source ~/.zshrc`. `~/.claude-local` can be deleted by hand.
  2. Install LiteLLM and create the config and master key (ONBOARDING, "Local AI"), start it, then start `uno`.
  3. Update the `core` plugin, reinstall the dashboard (`cargo install --path ~/UNO/uno/tools/uno-report --force --locked`), restart `uno-report --serve`. Nothing changes until `UNO_LOCAL_AI_URL` is set.

## v0.5.54 — 2026-12-17
**Linked projects: two onboarded projects in separate repos can read (never write) each other, check cross-project impact before planning, and hand work across as a task.** Spec: `docs/superpowers/specs/2026-12-16-linked-projects-design.md`, plan: `docs/superpowers/plans/2026-12-16-linked-projects.md`.
- **What a link does:** each side's session can read the other project's repo, inside that repo's own rules. It does not let either side write there, does not merge the two projects' tasks, plans or approvals, and is not transitive (A–B and A–C do not link B–C). Unlinked projects behave exactly as before: no new prompts, no new checks.
- **`/core:link <a> <b>` and `/core:link --remove <a> <b>`** (new skill, script `scripts/links.py`). Both projects must be in the registry with `onboarding: done` (to remove, being in the registry is enough; removal also works when a project is no longer onboarded or its folder is gone). `links.py plan [--remove]` shows every change and writes nothing; you say yes; then `links.py apply` / `remove` runs. It records the link in four places: the `linked: [a, b]` line of both registry entries (after `onboarding:`, names sorted; comments and other lines kept byte-for-byte), both projects' `.claude/settings.local.json`, and the cache `.uno/links.json` of both. In `settings.local.json` it adds the other root to `permissions.additionalDirectories` and the one deny rule `Edit(//<root>/**)` (Claude Code's absolute form, with `//`; an `Edit` rule covers Write, MultiEdit and NotebookEdit too, and Claude Code warns about separate rules for them, so none are written); removal takes out that rule and the three old `Write` / `MultiEdit` / `NotebookEdit` rules for that root, and leaves rules you added by hand. **If you linked a pair with an earlier build of this version, re-run `/core:link <a> <b>` on it: apply drops the three old rules and leaves exactly one `Edit(//<root>/**)`.** Apply writes the caches, then the registry, then settings; remove writes settings first, so a half-finished run never leaves a deny rule missing while a link still shows. Running twice changes nothing; a one-sided link (hand-edited registry) is reported by `links.py check` and repaired on both sides by `apply`.
- **Prompts:** `links.py apply` and `remove` always show Claude Code's permission prompt (never auto-allowed), and your approval of that prompt is the real yes. `plan [--remove]`, `check` and `worktree <name>` run without a prompt, and so does `link_task.py add` (exact flags only; it only adds, or extends the Notes of, a `proposed` row in the linked project's `tasks.md`).
- **Hook `guard_links.py` (PreToolUse; the only read layer for linked repos, no native Read denies are written).** It reads only this project's `.uno/links.json` (no cache = no checks). For a linked root, data folder or read-only worktree, paths are resolved with `realpath` first (a symlink into the other repo does not hide it; on macOS paths are compared case-insensitively, so `../Web-Portal` is the same repo as `../web-portal`): every write is denied (Edit / Write / MultiEdit / NotebookEdit, and in Bash see the default-deny rule below); reads of the other side's `[forbidden]` files, its `[review]` files when its tier is `sensitive`, its secret / `Read(...)` deny files and anything inside its `.git` (its config may hold tokens) are denied; in the other side's data folder only `tasks.md` and `project-profile.md` can be read. A zones file that exists but cannot be read closes reads for that link. Every deny exits 2 with an English then Thai message and is appended to `.uno/audit.log` with `"rule": "linked"`; any internal error allows the call.
- **Bash is default-deny around a linked repo.** The command is read the way the shell reads it: quotes and backslashes removed (`../we""b`, `../w\eb`), braces expanded (`../{web,x}`), `#` not taken as a comment, redirects parsed (`>`, `>>`, `>|`, `2>`, `&>`, `&>>`, `>&`, `<>`). When **any** word of the command lands in a linked root, data folder or worktree, **every** part of the command (the whole pipeline and `&&` / `;` chain) must be a read-only command: `cat head tail less more grep egrep fgrep rg ls wc file stat diff cmp find`, or a pure consumer `head tail wc sort uniq cut tr less more`, without a flag that writes or runs a program (`rg --pre`, `find -exec/-delete/-fls/-fprint…`, `file -C`, `sort -o`, a second `uniq` file, `less -o`). Everything else is denied as a write: `mkdir`, `ln`, `rsync`, `dd`, `git commit/reset/clean`, `npm install`, `find … | xargs rm`, `cat …/x.sh | sh`, `ls … | while read …`. A redirect into a linked path is a write whatever the command. A command whose run folder (`cd` / `pushd`, `-C`, `--chdir`, `--directory`, `--git-dir`, `--work-tree`, `GIT_DIR=`, `GIT_WORK_TREE=`, or the cwd) is inside a linked path is denied, except a plain `cd` / `pushd` / `popd` (so `cd /tmp` from inside it still works). A command that cannot be read (unbalanced quotes) and names a linked folder, or a word that names the linked folder but cannot be resolved (`${X}/web-portal/…`, `$(…)`), is denied. Your own project's commands are not affected.
- **The link record is protected.** Edit / Write / MultiEdit / NotebookEdit, redirects and any Bash command that is not read-only are denied on `.uno/links.json`, `.uno/linked-worktrees/`, the data folder itself and the `.uno` link (`rm`, `ln -sfn`, `mv` of `.uno`). Only `links.py` writes them. With no links but a `links.json` left (after `--remove`), only this protection applies; with no `links.json` the hook does one file check and nothing else.
- **Folder reads are walked.** Grep/Glob with a `path`, Read of a folder and Bash folder words that are inside a linked path (or hold one) are walked and denied if any protected file is under them (a linked `.git` counts), or when the folder has more than 20000 entries ("too large"). Your own `.uno` is not walked (`ls .uno` works) except its `linked-worktrees/`: a recursive read of `.uno` (Grep, `grep -r`, `rg`, `ls -R`) walks the worktrees and is denied while they hold protected files. So on a linked repo: use Read for single files and Grep/Glob on narrow subfolders (for example `src/`); in Bash only plain read-only commands with paths, never `cd` into it.
- **Known limits (also listed in the hook):** a path a program builds at run time (`python -c "open('../web-' + 'portal/.env')"`), and scripts or programs that read beyond the arguments they are given, are not seen; a path in a shell variable, `$(...)`, `eval` or a `bash -c` string is seen only where it is spelled out. The Grep and Glob tools are assumed not to follow symlinked folders. The hook trusts only the cache, so a half-link in the registry does not open anything. **Over-denials (use the Read tool instead):** `cp ../linked/README ./x`, `git diff --no-index ../linked/…`, and any wrapper such as `timeout 5 cat ../linked/x` (timeout, nice, env, sudo, command, nohup, stdbuf, ionice are not unwrapped).
- **Impact check in `/core:work`:** when the project has links, before planning Uno runs `links.py worktree <other>`. It keeps a detached, read-only worktree at `~/UNO/data/<project>/linked-worktrees/<other>`, after `git fetch origin <default>`; offline it uses the local default branch (also one with a slash, such as `release/1.0`) and says so: `<other>: <default> @ <sha7> (not fetched: offline)`. The plan records `<other>: origin/<default> @ <sha7>`. It writes only fetch refs and worktree metadata in the other repo's `.git` and never touches its checkout or branch. Every git call runs with the other repo's hooks off (`core.hooksPath=/dev/null`), fsmonitor off, Git LFS smudging off and, for the checkout, every filter driver defined in any git config (the other repo's, yours, the system's) emptied, so nothing from the other repo runs on this machine (its committed `.gitattributes` can still ask for git's built-in conversions such as line endings, which run no program). It works from any subfolder of the project (it finds the first `.uno` upward), and refuses, touching nothing, when something else (a plain folder, another repo) is at the worktree path. Beta answers one impact question per link, both directions, with `file:line` from the worktree, under **Cross-project impact** in the plan (a plan section only for projects with links). If the other side must change first, work stops before any code.
- **Hand-off with `link_task.py`:** `link_task.py add --to <p> --from <own>:T<n> --title "..." [--breaking] [--change "..."] [--hit file:line]` writes one `proposed` row into the other project's `tasks.md` (P2; P1 with `--breaking`), with `depends_on` `<own>:T<n>` and Notes that start `from <own> T<n>`. `--from` must be the session's own project. It is idempotent per source: a second run prints the existing id and only adds the `--change` / `--hit` texts that row does not list yet. It holds a lock (`tasks.md.lock`) while it writes, so parallel hand-offs never lose a row. It needs the `Task`, `depends_on` and `Notes` columns, and refuses when the two projects are not linked. Uno (not Alpha) runs it at hand-over; you approve the new task in the other project as usual.
- **Cross-project dependencies:** `depends_on` may hold `<project>:T<n>` (for example `his-api:T5`, also next to local ids as in `T2, his-api:T5`). It is never read as a local task. It is finished when that task in `<data of that project>/tasks.md` is `done` or `merged`; an unknown project or task or an unreadable file means waiting, reason `missing`. `scripts/task_queue.py` and the dashboard read it the same way (one shared fixture).
- **Dashboard:** a project card shows "Works with …" / "ทำงานร่วมกับ …"; a task that came from another project has the badge "from his-api T5" / "จาก his-api T5"; a task that waits shows "waits for his-api T5" / "รอ his-api T5". Settings shows a project's links read-only ("edit with /core:link") and refuses to save `linked`.
- **`/core:onboard`** now asks, after the profile summary, whether the project works with another onboarded project and offers `/core:link`.
- **`/core:link` apply/remove now reach Claude Code's permission prompt instead of being blocked by guard_lead_bash** (exactly `links.py apply|remove <a> <b>` from this plugin, two project names, no flags; still never auto-allowed).
- **Project names** may contain upper-case letters and `_` (`[A-Za-z0-9][A-Za-z0-9_-]*`, up to 64 characters, no dots or slashes, matched case-sensitively: `BR-API` and `br-api` are two names), in `links.py`, `link_task.py`, the auto-allow hook, `<project>:T<n>` dependencies and the dashboard.
- **Tests:** Rust workspace 324; Python hooks 442/444 (the 2 failures, `danger: trash older than 30 days pruned` and `danger: rm a.txt kept a copy`, also fail on main), guard_links 332/332, links 98/98, link_task 37/37, hooks.json 35/35, team_models 69/69, task_queue 25/25, trace_tokens 28/28, route 39, skills 25, agents 20, capture 23, acceptance 9, data_check 9, doc_check 7; clippy `-D warnings` clean.
- **After updating:** update the `core` plugin, reinstall the dashboard (`cargo install --path ~/UNO/uno/tools/uno-report --force --locked`), restart `uno-report --serve`. Nothing changes until you run `/core:link`. **After linking, open new sessions in both projects** (Claude Code reads settings at session start).

## v0.5.53 — 2026-12-16
**Team models: pin a model per UNO member from the Settings page.** Spec: `docs/superpowers/specs/2026-12-11-team-models-design.md`.
- **What it does:** in **Settings → Team** each of the 12 members (everyone but Uno) has a select with five values: **Auto** (no pin, as before), **inherit** (the member runs on Uno's model), **Opus**, **Sonnet**, **Haiku**. Disabled until you unlock; saved through the v0.5.52 write path (confirm, all-or-nothing, atomic write, `.bak`, history line). The table is Member · Role · Model setting · Used (models seen, with Match / Mismatch / Not used yet).
- **The file:** `~/UNO/data/team-models.json` (home from the user database, never `$HOME`), `{"version": 1, "members": {"<agent id>": "<value>"}}`, only pinned members listed, keys sorted. A missing or empty file means everyone is Auto; the first pin creates it (0600); setting the last member to Auto leaves `{"version": 1, "members": {}}`. A wrong-shape or unreadable file means everyone is Auto (work is never blocked), with a warning on the Settings page and one "Needs you" item on the dashboard telling you to fix or delete the file by hand. A file whose top-level `version` is present and not 1 (written by a newer uno-report) is shown read-only: the selects stay locked, the page says "newer version; update uno-report", the page refuses to edit it so an older binary never downgrades it, and the Python reader treats it as no pins plus an error flag. The file is also watched, so a hand edit or corruption reaches the open page and the dashboard without a restart; the Python reader never raises, even on deeply nested JSON. Unknown ids and bad values inside a good file are ignored.
- **Hook `guard_model.py` (PreToolUse, Task / Agent):** for `core:<member>` with a pin, an alias (opus, sonnet, haiku) needs the call's `model` to equal it; `inherit` means leave `model` out (the Agent tool takes only an alias, never `inherit`): an absent or empty `model` passes (the literal `inherit` is tolerated), any alias is denied with "call again without model". A wrong call is denied (exit 2) with an English and Thai message that names the member and the fix, and the denial goes to `.uno/audit.log`. Unpinned members, non-`core:` agents and any error in the hook are allowed. New `scripts/team_models.py` (the one reader, also a CLI that prints the pin or `auto`); `skills/work/SKILL.md` tells Uno to read it before each member call. The other skills (intake, onboard and so on) do not, so their first call to a pinned member may be denied once and Uno retries with the right model.
- **Dashboard comparison:** `trace_tokens.expected_model` follows Claude Code's own order: 1. your alias pin (through `ANTHROPIC_DEFAULT_<ALIAS>_MODEL` when set; an `inherit` pin skips this step), 2. the agent file's `model:`, 3. `CLAUDE_CODE_SUBAGENT_MODEL`, 4. Uno's model.
- **Live effect:** a save applies to the next member call without restarting Claude Code, and the open Settings page and the dashboard's model warnings update without restarting `uno-report --serve`.
- **Mu note:** Mu (developer) no longer has a `model:` line in its agent file (v0.5.51 pinned `qwen4:35b-a3b` there; that pin made Mu fail under plain `uno` whenever Uno passed no model). Pin Mu in Settings instead; local models come with Local AI (v0.5.55). So so `inherit` means Uno's model for every member. Under `uno-local` Mu still runs on the session's local model; under `uno` it runs on Uno's model unless you pin it. Pinning Mu to a Claude alias sends that member's code to Anthropic.
- **Known limit:** a program running as your user (including an agent) can edit `team-models.json` directly, like the other settings files; saves from the page are in `settings-history.log`.
- **Tests:** Rust workspace 314; Python hooks 413/415 (the 2 failures, `danger: trash older than 30 days pruned` and `danger: rm a.txt kept a copy`, also fail on main), hooks.json 32/32, team_models 69/69, trace_tokens 28/28, route 39, skills 25, agents 20, capture 23, task_queue 19, acceptance 9, data_check 9, doc_check 7; clippy clean.
- **After updating:** update the `core` plugin, reinstall the dashboard (`cargo install --path ~/UNO/uno/tools/uno-report --force --locked`), restart `uno-report --serve`. Nothing changes until you pin a member.

## v0.5.52 — 2026-12-10
**A Settings tab: change UNO's own settings from the dashboard, behind Google Authenticator.** Spec: `docs/superpowers/specs/2026-12-10-settings-page-design.md`.
- **What it does:** a new **Settings** tab with four sections. **Display** (language, theme, reload, team window, start page, live interval, server checks): kept in the browser, **no unlock needed**. **Projects** (per project: registry entry in `registry/projects.yaml`, `## Preview` and allowed hosts in `project-profile.md`, zones in `.uno/zones`): editable after unlock. **Team** (models per member): read-only until v0.5.53. **Security** (pairing, recovery codes left, auto-lock 5 / 10 / 30 min, the last 20 history lines). Changes are listed old → new in "Review and save" and written only after you confirm; a save is all-or-nothing and refuses a file that changed on disk since the page read it.
- **Rules it enforces:** a `sensitive` project is L1 or L2, never L3; allowed hosts and Health accept test hosts only (`localhost`, `127.0.0.1`, `*.localhost`, `*.test`, or a name with `dev`, `test`, `qa`, `uat`, `staging`, `sandbox`, `preview`), listed without notes (no `( ) < >`) and split on commas and spaces exactly as `guard_browser.py` reads them, so every saved token is a host the browser guard will allow, or the whole value is `none`; zones are read like `guard_zones.py` (trimmed lines, `[ Forbidden ]` headers, repeated sections merged); `Data: fake` needs the project name typed; removing a path from `[forbidden]` needs the path typed; `.uno/zones` and `.uno/audit.log` can never leave `[forbidden]`.
- **How to set up (once):** in a real Terminal (not inside Claude Code) run `uno-report --setup-auth`, scan the QR code with Google Authenticator, type the first code, and **keep the 10 recovery codes** (shown once, each works once). The pairing always goes to your own vault, `<home>/UNO/data/.auth` with home from the user database (Keychain items `uno-report` on macOS); `--data` does not move it. Re-pairing needs the old pairing; the Terminal check is only a speed bump. If only the secret is missing while recovery hashes or the unlock state remain, `--setup-auth` refuses until you remove by hand the Keychain items `uno-report` and the folder `~/UNO/data/.auth` (on macOS both; elsewhere the folder). Lost phone and every code: delete them by hand and run `--setup-auth` again.
- **Security:** every POST must pass Host, `Origin` (this page only), the per-run `X-UNO-Token`, `Content-Type: application/json` and a session cookie (`HttpOnly`, `SameSite=Strict`); body limit 64 KB. A 6-digit code is accepted once. 5 wrong codes pause unlocking for 5 minutes, each next pause doubles, up to 24 h; the count and the pause live in `~/UNO/data/.auth/state.json` under a file lock, shared by every `uno-report` and kept across restarts. The state is signed (HMAC-SHA256 with a key derived from the authenticator secret); a missing, damaged, edited or foreign state counts as a 24 h pause that only a recovery code gets through (and that rewrites a fresh signed state), and `--setup-auth` writes a fresh signed state. Known limit: a program running as you can put back an old genuine copy. During a pause 6-digit codes are not checked, but a valid recovery code still unlocks (and is used up). Unlock and save work only when `--data` and `--uno` are the default `~/UNO/data` and `~/UNO/uno`; on other folders the Settings tab is read-only and the API answers 403 `not-default-folders`. Writes never follow a link: temp files have random names and are created with `O_EXCL|O_NOFOLLOW` and the source file's mode, and a settings file that is itself a link is refused. Writes are limited to the listed files (registry, each project's `## Preview` and zones, `settings.json`, the history log); before each write the old file is kept as `<file>.bak`, and every change is appended to `~/UNO/data/settings-history.log` (never a code). The `core` plugin's `guard_secrets.py` now denies `~/UNO/data/.auth/**` to the Read tool, Grep, Glob and Bash in every project (it also expands `$HOME` and `${HOME}` in shell commands).
- **New flags:** `uno-report --setup-auth` (pair, then exit) and `uno-report --uno DIR` (the UNO plugin folder that holds the registry; default `~/UNO/uno`).
- **Keychain note (macOS):** the secret lives in the Keychain item `uno-report`. After each `cargo install` macOS may ask once whether the new `uno-report` may read it: choose **Always Allow**.
- **File backend warning:** off macOS the secret and the recovery hashes are plain files in `~/UNO/data/.auth/` (mode 0600); `UNO_VAULT` is no longer read. Anything that runs as you can read it; the Keychain is stronger, use it when you can.
- **A file-mode page now carries settings values:** `uno-report.html` (written without `--serve`) contains registry, allowed hosts, Health and zones values for every project, read-only. Treat it like the rest of the page: never publish or share it.
- **Tests:** Rust workspace 290 (new: settings rules, TOTP, `apply_changes`, `FsSettings`, vault, unlock and API checks, Settings view; the final review fixes add the default-folders gate, the shared pause state, the re-pair refusal, host and zones parity with the hooks, link-safe writes and save error reporting); Python hooks 412/414 (new: `test_guard_secrets_blocks_uno_auth_folder`; the 2 failures, `danger: trash older than 30 days pruned` and `danger: rm a.txt kept a copy`, also fail on the unchanged v0.5.49 tree in this environment), hooks.json 31/31, route 39, skills 25, agents 20, capture 23, task_queue 19, trace_tokens 28, acceptance 9, data_check 9, doc_check 7; clippy clean.
- **After updating:** update the `core` plugin, reinstall the dashboard (`cargo install --path ~/UNO/uno/tools/uno-report --force --locked`), restart `uno-report --serve`, then run `uno-report --setup-auth` once in a Terminal.

## v0.5.51 — 2026-12-16
**Mu moves to `qwen4:35b-a3b`.** `plugins/core/agents/developer.md` now pins `model: qwen4:35b-a3b` (was `qwen3.8:27b`). v0.5.50 (the Settings tab) is on its own branch and not part of this release.
- **After updating:** make sure the session's backend serves `qwen4:35b-a3b` (`ollama pull` it on the Ollama server), then update the `core` plugin. No dashboard reinstall is needed.

## v0.5.49 — 2026-12-09
**A new dashboard: open it and see what needs you first.** Spec: `docs/superpowers/specs/2026-12-09-dashboard-redesign-design.md`, plan: `docs/superpowers/plans/2026-12-09-dashboard-redesign.md`, approved look: the "UNO Dashboard redesign" canvas.
- **Overview:** a headline with how many things need you ("3 things need you today"), project filter chips (all projects or one, remembered), then **Needs attention** (escalated tasks, members on the wrong model, open tasks with unfinished subtasks, tasks waiting for approval; the first 8, the rest folded), **Up next** (one queue across projects, same order as `task_queue.py`), four numbers (done, in progress, approved plans, tokens with cache share), the 5 latest events with "See all" (25), and one card per project (live session status, open sessions, progress bar, done / in progress / blocked / security reviews, last activity). A card opens the project page.
- **Project page:** "← All projects", name, live status, dates, progress, the live team panel, then a **Tasks** tab (needs attention, the project's queue, four numbers, recent activity, every task with All / Not closed / In queue / Closed filters, open deliverables) and a **Stats** tab (all the project's charts and the models table).
- **Stats tab** in the top bar: every chart that was on the overview (task status, tasks by project, daily activity, approved plans, AI team usage, blocked actions, tokens by member, day and model) and the models table, for all projects or the one picked with the same chips.
- **Moved, not removed:** the 10 tiles → four numbers (with a small line under them: approvals with a local model, owner confirmations, file edits and how many in the review zone), Needs attention and the project cards; the project summary table → project cards; team activity → card status and the project page; charts → Stats tab; the project dropdown → filter chips (`#psel` stays, hidden, for Office and live updates).
- **Phones:** every page fits 390 px; wide tables (open deliverables, models, blocked rules × project) scroll inside their box. The old overview was 701 px wide there.
- **Review fixes:** project chips and blocks are keyed `p0`, `p1`… (a project named `*` or two with the same name no longer clash); a saved filter for a project that is gone shows all projects without forgetting the choice; open "and N more" / "See all" lists stay open across live updates by key; Needs attention on a project page is plain text (no link back to the same page); tabs and filter buttons carry `aria-selected` / `aria-pressed`, the chips are labelled in both languages, and ←/→ switch the project tabs; a single project's headline no longer says "1 of 1 projects"; a session on older hooks shows up in Needs attention ("hooks v0.5.x, restart that session") and project cards show live session lines; the project Stats tab reuses the charts from the Stats view instead of a second copy (page about 9% smaller); old `.pbar` and `tr.go` styles removed. The task-status chart shows done and merged as one "Completed" slice (it showed two with the same name) and names `open` tasks ("Open" / "เปิดอยู่"); "and N more" / "See all" sit right under their list (no empty gap).
- **Tests:** Rust workspace 185 (new: `home.rs`, `project_page.rs`, `stats.rs`, page wiring; old tile and table tests now check the same facts in their new places); golden page regenerated; screenshots checked in light, dark and at 390 px.
- **After updating:** update the `core` plugin, reinstall the dashboard (`cargo install --path ~/UNO/uno/tools/uno-report --force --locked`) and restart `uno-report --serve`, then reload the page.

## v0.5.48 — 2026-12-09
**Task priority and an "Up next" queue: which task to do first.** Spec: `docs/superpowers/specs/2026-12-09-task-priority-queue-design.md`, plan: `docs/superpowers/plans/2026-12-09-task-priority-queue.md`.
- **`tasks.md` gets a `Priority` column** right after `Task`: `P1` (do first) · `P2` · `P3` (when time allows). Empty or anything else counts as P2 and shows as "—". Alpha proposes it for every new task with a one-line reason; onboarding's starter tasks are `P3`; the owner confirms it when moving a task to `ready`.
- **The queue** lists only `ready` and `proposed` tasks, in three groups: Ready to start (nothing left to wait for) → Waiting for your approval (`proposed`) → Blocked (a `depends_on` task is not done, was dropped, does not exist, or they wait on each other). Inside a group: effective priority, own priority, task number.
- **Raised priority:** a task takes the best priority of every open task waiting on it, directly or through others. A P3 task that a P1 task waits on is placed in the queue as P1; its priority pill still shows its own P3, and the reason column says "raised for T9 (P1)".
- **New read-only script `task_queue.py`** prints the queue (`--json` for machines). Uno may run it like `route.py` and `ledger.py`. `/core:work` without a task id now proposes the first ready task from it; the owner confirms before anything starts.
- **Dashboard:** an "Up next" section on each project page (numbered, with the reason), a Priority column in the task table, and a "Ready to start" tile when there is at least one.
- **Reading `tasks.md`:** a closed (`done`, `merged`, `dropped`) task's old `depends_on` never makes a cycle; `t2` in `depends_on` counts as `T2`; ids are `T` + ASCII digits; a repeated header name uses its first column; `*` and backticks are dropped anywhere in Status and Priority cells, so `` `Ready` (owner ok) `` reads as `ready` (this also fixes status counts elsewhere on the dashboard); `T01` and `T1` are ordered by their text when everything else ties. A missing file named with `--tasks` is named in the message.
- **One set of rules, two places:** the script and the dashboard both pass `tests/fixtures/task_queue_cases.json`, so they cannot drift apart unnoticed.
- **Tests:** `tests/test_task_queue.py` 19/19, hooks (`guard_lead_bash` allows `task_queue.py`, refuses it with a redirect), skills 25/25, agents 20/20, Rust workspace 162.
- **After updating:** update the `core` plugin, reinstall the dashboard (`cargo install --path ~/UNO/uno/tools/uno-report --force --locked`) and restart `uno-report --serve`. Existing projects keep working without changes (every task counts as P2, ordered by `depends_on` and number). To set priorities, add `Priority` to the header of `.uno/tasks.md` right after `Task`, add one `---|` to the separator row, and put `P1`, `P2`, `P3` or nothing in each row — or ask Alpha to do it.

## v0.5.47 — 2026-12-08
**The dashboard shows which model each member used, and flags a wrong one.** Spec: `docs/superpowers/specs/2026-12-08-model-usage-design.md`, plan: `docs/superpowers/plans/2026-12-08-model-usage.md`.
- **`trace_tokens.py`** adds `expected` to each `tokens.log` line: the `model:` in the frontmatter of the member's agent file in this plugin (`agents/<id>.md`). Empty for Uno, for `inherit`, for agents of other plugins and for unsafe names; only names matching `[a-z0-9-]` are read, so no file outside `agents/` is opened.
- **Rule:** only UNO's own members (`core:`) are judged; agents of other plugins and Claude Code's built-in agents show "Unknown". A member with a pinned `model:` must use it (`opus`, `sonnet`, `haiku`, `fable` match any model name containing them, or the model `ANTHROPIC_DEFAULT_<ALIAS>_MODEL` maps them to; anything else must be equal). A member without one must use `CLAUDE_CODE_SUBAGENT_MODEL` when that is set, else a model Uno used in the same session (several if Uno switched with `/model`). Not enough to judge (no model name, or no pin and no Uno line in that session) → "Unknown", never a warning. Uno is not judged.
- **Dashboard:** a "Model mismatches" tile (only when there is one), a "Models by member" table (member · model · tokens · Match / Mismatch / Unknown / Sets the session) and a "Tokens by model" chart, on the overview and each project.
- **Limits:** lines written before this version have no `expected`, so only members without a pinned model can be flagged there. A member that fails before using any token (for example a model name the backend does not know) leaves no line and is not shown.
- **Tests:** `tests/test_trace_tokens.py` 28/28; Rust workspace (model rule, grouping, parser, views; golden page regenerated with two new fixture lines).
- **After updating:** update the `core` plugin, then `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, restart `uno-report --serve` and reload the page.

## v0.5.46 — 2026-12-08
**Onboarding checks what Git keeps out, for any stack.** Spec: `docs/superpowers/specs/2026-12-08-ignore-check-design.md`, plan: `docs/superpowers/plans/2026-12-08-ignore-check.md`.
- **`/core:onboard` Phase 1** checks ignore rules against every row of `## Stack`, with no fixed list per language: files tracked although ignored (`git ls-files -ci --exclude-per-directory=.gitignore`, so this machine's personal ignores do not hide or add anything), tracked files that should not be in Git, and patterns missing from the repo's own `.gitignore` files. A possible secret file is named by path only, never opened; the owner is told to rotate its secret, and it goes into Phase 2's top risks. A `git rm --cached` task warns that teammates lose the file on their next pull. Lock files stay in Git; folders some projects commit on purpose (`vendor/`, `dist/`) are asked about, not flagged.
- **Profile template** gets `## Ignore check`. Phase 5 turns each finding into a `proposed` task; the team's `.gitignore` changes only through the owner.
- **`/core:new-project`** writes a `.gitignore` for the chosen stack before the first commit.
- **Not included:** no hook blocks a commit, and file contents are not scanned for secrets.
- **Tests:** `tests/test_skills.py` 22/22.
- **After updating:** update the `core` plugin. In each project onboarded before this version, ask once: "run the onboard ignore check".

## v0.5.45 — 2026-12-02
**Mu runs on the local model.** Mu's agent definition (`plugins/core/agents/developer.md`) now pins `model: qwen3.8:27b`, so every dispatch of `core:developer` — Superpowers' implementer or the built-in loop — runs on that model while Uno, Delta, Lambda and the other members keep the session model.
- **Not changed:** the Superpowers skills themselves (brainstorming, writing-plans, reviews) still run on the session model, as before.
- **After updating:** update the `core` plugin so Mu's new model line is active, and make sure the session's backend accepts the model id `qwen3.8:27b`.

## v0.5.44 — 2026-12-01
**The dashboard counts tokens.** Plan: `docs/proposals/2026-12-01-token-usage-dashboard-plan.md`. Numbers only, no money.
- **New hook `trace_tokens.py`** (Stop and SubagentStop): reads the new part of the session transcript and appends one line of numbers to `.uno/tokens.log`: time, session, member (`uno` or the agent type), model, input, output, cache read, cache write. A message written twice in the transcript is counted once. It never stores a prompt, answer, command or path, prints nothing, exits 0, and records nothing when the transcript has no usage numbers.
- **Dashboard:** a "Tokens used" tile (input + cache write + output; the note shows how much of the input the cache served) and charts "Tokens by member" and "Tokens by day" (thousands) on the overview and each project. Without data there is no tile and no chart.
- **Limits:** only sessions run on this machine; a session started before the hook was installed counts from its next stop (its whole transcript); `tokens.log` keeps the newest 5,000 lines.
- **Not verified:** the transcript field names (`usage.input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`) come from documentation, not from a real transcript; the owner's step-0 check is still pending. If they differ the hook records nothing and the tile stays away.
- **Tests:** `tests/test_trace_tokens.py` 16/16; Rust tests (domain, parser, views, store; golden page regenerated with a `tokens.log` fixture).
- **After updating:** update the `core` plugin so the hook is active, then `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, restart `uno-report --serve` and reload the page.

## v0.5.43 — 2026-11-30
**Back to the grey-background Office floor.** The owner chose the original picture again (the one with the long dining table, massage chair and foosball place, grey around the building).
- `assets/office/floor.webp`, `layout.json` and the places in the page script are as in v0.5.41; the v0.5.42 picture (city view, glass meeting room) is no longer used. Its notes stay below for the record.
- Kept from v0.5.42: `tests/e2e_office.py` also fails when fewer than 3 people walk during the run (a frozen page: with exactly as many places as members nobody could move).
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, then restart `uno-report --serve` if it runs and reload the page.

## v0.5.42 — 2026-11-30
**New Office floor picture** (city view, glass meeting room, no desks). Plan: `docs/proposals/2026-11-30-office-new-floor-plan.md`.
- **`assets/office/floor.webp`** is the owner's new picture (1024 × 1024, 187 KB). Its lounge wall touched the meeting room, so nobody could enter the lounge; the wall's left end, a bookshelf and a plant were painted out with floor and a small end cap added, so the lounge is open again (see `assets/office/README.md`).
- **`layout.json`:** the meeting room is a blocked area; routes and places were redrawn around it. Gone: the long dining table (a small table with two chairs is left), the massage chair, the foosball place and the small fridge. New: two places at the lounge entrance and two on the open floor, 15 places for 12 members (with exactly 12 places everyone was taken and nobody could walk anywhere). The lounge wall is drawn over people behind it like the other furniture. 15 places for 12 members.
- **Tests:** 152 Rust tests (route and body tests on the new layout; the golden page regenerated for the new layout and script); `tests/e2e_office.py` 4/4 on three 30 s runs; it now also fails when fewer than 3 people walk during the run (it would have caught the frozen page).
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, then restart `uno-report --serve` if it runs and reload the page.

## v0.5.41 — 2026-11-30
**Office tab: nobody walks through furniture or stands on top of someone else.** Plan: `docs/proposals/2026-11-30-office-walking-fixes-plan.md` (fix 1 changed to occluders with the owner's approval).
- **Furniture in front of people (occluders).** Furniture painted into the floor (fridge, dining table and chairs, bar, sofa, arcade, foosball, massage chair, shelf, bean bags, the kitchen bench and the left end of the lounge wall) is listed under `occluders` in `layout.json`. The page draws a clipped copy of the floor over each one at its depth, so someone standing behind it is hidden behind it instead of drawn on top.
- **One person per place.** New places: a second bar stool, a third dining seat, a second sofa seat and a second bean bag. When every place is taken, a person stays where they are and tries again 2 s later; nobody falls back to the bar any more (4 people used to stand on the same pixel there).
- **Passing each other.** A walker waits while someone is standing or walking just ahead, gives up after 1.5 s and then passes; everyone walks 4 px to one side of the route (left or right by member).
- **Faint people explained.** While someone is out of sight in the restroom, the kitchen or the server room, their tag says where ("in the restroom"). With a project chip picked, a note next to the chips says "Faded: working for another project".
- **Tests:** 152 Rust tests (+1): `walkers_bodies_do_not_overlap_furniture_in_front_of_them` checks a walker's whole body along every route and that every occluder is a blocked area. New `tests/e2e_office.py` (by hand, needs Python Playwright) watches the Office tab and fails on a script error, two people standing on each other for 2 s, or someone standing inside a wall; it fails on v0.5.40 (the bar) and passes on v0.5.41. The golden page was regenerated (Office script and layout only).
- **Manuals:** Office section: occluders, places, passing, the "in the …" tag, faded people and the Office test.
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, then restart `uno-report --serve` if it runs and reload the page.

## v0.5.40 — 2026-11-30
**One UNO for Terminal and the Claude app.** Real work now uses only the installed `core@uno` plugin (from GitHub), in Terminal and in the Claude app's Code tab alike. The `~/UNO/uno-stable` copy is no longer used: it was still on an old tag, so Terminal sessions ran an older UNO than the app.
- **`scripts/smoke_test.sh`:**
  - Checks that the installed `core@uno` has the repo's version (the newest folder in `~/.claude/plugins/cache/uno/core/`), instead of `uno-stable` being on a tag.
  - The real-session check runs `claude` with the installed plugin (no `--plugin-dir`).
  - The Ollama check loads the installed plugin by path, as `uno-local` does.
  - The installed plugin is read from `~/.claude/plugins/installed_plugins.json`, not guessed from the newest cache folder: an older version's folder can be touched later while sessions still use it (found on the first run).
- **Manuals:** setup, the `uno` command, data locations, releasing, updating and rollback now describe the single source. New shell functions: `uno() { claude "$@"; }`, and `uno-local` with `--plugin-dir` set to the newest installed plugin.
- **After updating:**
  1. Replace `uno`/`uno-local` in `~/.zshrc` (see the manual, First-time setup step 2), then run `source ~/.zshrc`.
  2. `claude plugin marketplace update uno && claude plugin update core@uno`.
  3. `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`.
  4. Later: `git -C ~/UNO/uno worktree remove ~/UNO/uno-stable`.

## v0.5.39 — 2026-11-30
**uno-report follows the flow redesign.** Plan: `docs/proposals/2026-11-30-uno-report-flow-redesign-plan.md`.
- **Hook rule names** in English and Thai for the rules added since v0.5.28: `lead-one-command`, `lead-read-only`, `member-scope`, `preview-shell`, `danger`, and `browser-host`. The old `browser` entry never matched what the hook writes.
- **The ledger on the dashboard.** uno-report now reads `tasks/<task-id>/ledger.json` (id, rule, status and reason only; evidence is not read). A ledger change refreshes `--serve`.
  - Task tables get a **Deliverables** column, e.g. `1/4 done · no preview to check: 1 · dropped: 1`.
  - The project view lists **Open deliverables**: member, rule, status, and the reason in words.
  - A tile **Deliverables to look at** counts partly or not done items in open tasks. It is shown only when a project has ledgers.
- **Tests:** 151 Rust tests (+11), including ledger parsing, the signature, rule names and the views. The golden page was regenerated deliberately for the new fixture ledgers, and `tests/golden.rs` now documents how to regenerate it (`UNO_GOLDEN_WRITE=1`).
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, then restart `uno-report --serve` if it runs.

## v0.5.38 — 2026-11-30
**Fixes from the phase 5 runs** (every H criterion passed; owner chose to fix these before sign-off). Plan: `docs/proposals/2026-11-30-phase-5-findings-fixes-plan.md`.
- **`route.py`:** a `BEFORE:` line no longer makes a "UI design" section count as filled, so a plan whose UI design is `none` no longer routes to Gamma.
- **Preview `Run` must be in backticks:** `doc_capture.py --start` runs only a backticked command; free text or `none` → `no-preview` with "put the exact command in backticks". `guard_danger` matches only the backticked command too.
- **`guard_lead_bash`:** Uno may run `git branch --contains/--no-contains/--merged/--no-merged/--points-at <commit>` (read-only). Creating, renaming and deleting branches stay blocked.
- **Handover report:** `/core:work` §8 checks that `mu-handover.md` exists after Mu's handover, and saves it otherwise (`saved by Uno:`).
- **Done log format** stated in Alpha's backlog mode: newest entry first, 7-character commit ids. Uno's brief no longer restates it.
- **Theta dates a document** (`As of <date>`) and never types the app's version number; it says where the app shows it.
- **`acceptance_report.py`** counts only audit events inside the task's window (its own files, 5 minutes before the first one and 2 after the last one) and prints the window. It takes the end time from the last file when `mu-handover.md` is missing, and lists members whose report is not in the evidence folder. Run 3 recounted: 10 member calls, 0 blocks, 6 minutes.
- **Tests:** hooks 409, route 39, capture 23, agents 19, skills 20, acceptance 9.
- **After updating:** update `core@uno` and restart sessions. In each project profile, make sure `## Preview` → `Run` is the exact command in backticks, or `none`.

## v0.5.37 — 2026-11-30
**Preview control, and a refusal is final.** Plan: `docs/proposals/2026-11-30-preview-and-refusal-fixes-plan.md` (decision D1: A). Found in phase 5 run 2:
- members started the preview server themselves;
- after the owner answered No, a later command without `curl` reached the same result without a prompt;
- two of the three reports did not say so.
Changes:
- **A refusal is final** (all 12 agents and `/core:work`). If the owner says No or a hook blocks a command, nobody reaches the same result another way. The member reports it with `REFUSED: …` and reason `owner-skipped` or `blocked-by-zone`. Uno never re-briefs a retry.
- **`doc_capture.py --start`** is the one way to start a preview. It runs the profile's `Run` command, waits up to 60 s for the URL, captures, and stops what it started even on error. The manifest says `"preview": "already running"` or `"started by doc_capture"`. Without `--start`, a preview that is not running is `no-preview`. Delta, Gamma and Theta use it.
- **`guard_danger.py` blocks starting a server from the shell,** for Uno and every member: the profile's `Run` text, `http.server`, `runserver`, `npm`/`yarn`/`pnpm` `dev`/`start`/`serve`/`preview`, `vite`, `next dev`, `flask run`, `uvicorn`, `gunicorn`, `rails s` and similar. Logged as `preview-shell`. `UNO_PREVIEW_SHELL=allow` turns it off for a session.
- **Epsilon's verdict is defined by the findings table:** `PASS` only with no findings, `PASS WITH NOTES` with any finding, `BLOCK` for a must-fix. (Run 1b gave `PASS` with a note, so the label flipped.)
- **Members with Bash** run UNO's plugin scripts as one plain command per call, never start a server, and never check a page with `curl`.
- **`acceptance_report.py`** prints active time (gaps under 10 min) beside wall-clock time.
- **`make_sandbox.sh --web --no-preview`:** `Run: none`, for the H6 run. With `--web` alone the profile's `Run` is the static server, and members start it with `--start`: no second terminal.
- **Tests:** hooks 399, capture 22, agents 18, skills 19, acceptance 9.
- **After updating:** update `core@uno` and restart sessions. In existing projects, check that the profile's `## Preview` → `Run` is the exact command (in backticks) or `none`.

## v0.5.36 — 2026-11-30
**Phase 5, validation and acceptance (part 1: tools).** Plan: `docs/proposals/2026-11-30-phase-5-validation-plan.md`.
- **`tests/test_acceptance.py`** (new) checks the acceptance criteria code can check alone:
  - **H1:** 12 fixture changes are routed to exactly the expected roles.
  - **H2:** a mixed UI + migration + docs task names Gamma, Kappa, Delta, Epsilon, Lambda and Theta, and no one else.
  - **H3:** no member has the `Agent`/`Task` tool.
  - **H7:** no member has a browser tool, and `doc_capture.py` never acts.
  - **H8:** no duplicate dispatch.
  - **H10:** only the two approval paths write `Approved-by`, no code merges, tags, releases or deploys, and the settings templates deny `gh pr merge`, `gh pr ready`, `gh release` and `docker push`.
  `smoke_test.sh` runs it.
- **`scripts/acceptance_report.py`** (new, read-only) checks one finished task: H4 screenshots (files and sha256), H5 the HTML guide (`doc_check`), H6 fallback items (never `done`, reason in `pr.md`), H9 ledger evidence, H5b no edits by Uno outside UNO's files, and H3 call counts, plus metrics. It prints Markdown with counts, ids and names only.
- **D1 (option A):** after a read-only member returns, Uno runs `git status --porcelain`; any change stops the task with a PLAN CHANGE naming the member.
- **`docs/proposals/2026-11-30-phase-5-acceptance.md`:** the report template the owner signs.
- **Tests:** acceptance 8, skills 18.
- **After updating:** update `core@uno` and restart sessions. Then the three runs in the plan, each followed by `python3 ~/UNO/uno/scripts/acceptance_report.py --project <project folder> --task <task-id>`.

## v0.5.35 — 2026-11-30
**Fixes from the third sandbox run** (v0.5.34 passed: 6 items done, 1 dropped, `review: quick`). Plan: `docs/proposals/2026-11-30-third-dry-run-fixes-plan.md`.
- **The plan lists all of a user document's files:** `<doc>.md` (source), `<doc>.html`, and `<User docs>/assets/<doc>/*.png`. (The run turned Theta's Markdown and images into a PLAN CHANGE.)
- **`doc_capture.py` works before approval:** a task is accepted when `.uno/tasks/<task>/` exists or `.uno/tasks.md` has its row, so Gamma's BEFORE capture in `design` mode no longer stops with exit 3.
- **`route.py` no longer raises dropped items:** at C2, C3 and C4 a rule whose ledger items are all `dropped` is skipped as `dropped in the approved plan`.
- **`guard_plan` self-approval check:** one plain read-only command that mentions `Approved-by` (`grep`, `cat`, `head`, `tail`, `wc`, `git log/show/diff`) is allowed; anything that can write, or has shell syntax, is still blocked, and `approve_plan` always is. Its messages now say the owner approves with the `approve <task-id>` chat message.
- **`doc_check.py` warns** when `<doc>.md` was changed after `<doc>.html` (a warning only; the exit code is unchanged). Theta regenerates the HTML whenever the Markdown changes.
- **Tests:** hooks 371, route 38, capture 17, doc_check 7, agents 16, skills 17.
- **After updating:** update `core@uno` and restart sessions.

## v0.5.34 — 2026-11-30
**Fixes from the capture dry run** (v0.5.33 run passed phase 4). Plan: `docs/proposals/2026-11-29-capture-dry-run-fixes-plan.md`. Instructions only; no script or hook changed.
- **Not-needed items are closed right after approval.** For every Deliverables row the approved plan marks as not needed, Uno sets the ledger item `dropped` (`out-of-scope`, `--plan-change-approved`): the plan's approval is the owner's. An optional item still open at C4 is listed in the PR as `open (optional)`. (The dry run left the ADR item `open`.)
- **One naming pattern for screenshots,** given in each brief: Gamma `<screen>-before` / `<screen>-after`, Delta `<screen>-verify`, Theta `<doc>-<step>` with `--assets`.
- **BEFORE is captured in Gamma's `design` mode,** so the owner sees the current screens before approving. The proposal and the plan's "UI design" list the BEFORE names; `build` captures AFTER (and BEFORE only if `design` had none).
- **Uno checks the evidence folder after every return.** A report a member forgot to save is saved by Uno under the member's name, unchanged, with a `saved by Uno: <file>` line in `decisions.md`. (The dry run had no step-1 reports.)
- **Tests:** agents 15, skills 16.
- **After updating:** update `core@uno` and restart sessions.

## v0.5.33 — 2026-11-29
**Worktree fixes** from the first capture dry run. Plan: `docs/proposals/2026-11-29-worktree-fixes-plan.md` (decision D1).
- **Full mode works in the project folder, with no worktree.** Mu `setup` creates the task branch with `git switch -c … --no-track origin/<default>` in both modes. It first checks that the folder is clean (`git status --porcelain`); otherwise it stops and returns the list, and never stashes or discards changes. `/core:work` tells Uno to skip any worktree step the Superpowers skills suggest.
  Why: every UNO hook, `.uno` and the preview apply only in the project folder. In a worktree, `guard_git` read the main folder's branch and blocked Mu's commits, the preview showed the old page, and `.uno` was missing.
- **Security fix in `guard_zones`:** edits to files in another worktree of the same repo were treated as "outside the project" and skipped the forbidden zones, Uno's edit limit and the member scopes. They are now checked against that worktree's root with the same rules.
- **`guard_git` blocks `git worktree add`** in onboarded projects (also when a Superpowers skill tries it). `UNO_WORKTREE=allow` turns this off for a session. `git worktree list` and `prune` still work.
- **The plan names the installed release:** `/core:work` writes `UNO release: <version>` from the plugin's `plugin.json` at the top of the plan. If something the task needs is missing from the installed plugin, Uno stops and asks for an update; it never runs UNO scripts from another folder.
- **Tests:** hooks 360 (+13: `worktree add` blocked and allowed cases, zone, scope and Uno checks inside a real second worktree), agents 14, skills 15.
- **After updating:** update `core@uno`, restart sessions, and check that `/plugin` shows 0.5.33. A task left in a worktree from an earlier run: commit or copy its changes in the project folder on the task branch, then `git worktree remove <path>`.

## v0.5.32 — 2026-11-29
**Phase 4, part 2 (capture)** of the flow redesign. Plan: `docs/proposals/2026-11-29-phase-4-tool-permissions-plan.md`. Members now capture screens themselves; Uno only routes.
- **`plugins/core/scripts/doc_capture.py`** (new): headless Chromium through Playwright. It looks and never acts.
  - Opens only when the profile's `## Preview` says `Data: fake`, and only `localhost` or the `Allowed hosts`. Requests from the page to any other host are aborted; a redirect to another host is refused.
  - Never clicks, types or submits. A page with a password field stops the run with `login-needed`.
  - Saves `.uno/evidence/<task>/raw/<name>-<viewport>.png` and `manifest.json` (file, URL path, viewport, HTTP status, console errors, sha256, time). No host or full URL is stored; console text has URLs removed.
  - `--smoke` captures every `Main pages` entry; `--assets <doc>` also copies the images to `<User docs>/assets/<doc>/` for Theta.
  - Exit codes: `0` captured, `1` refused (`no-preview`, `login-needed`), `3` bad input, `4` no Playwright or no Chromium (`no-browser`).
- **`plugins/core/scripts/doc_check.py`** (new): checks Theta's HTML: well-formed, viewport meta, one `h1` and heading order, `alt` and existing relative images, nothing loaded from the internet, relative links and anchors resolve, no local paths, no e-mail addresses (except example domains), 13-digit IDs, secret-like tokens, IP addresses or URLs to real hosts; with Playwright, no horizontal scroll at 375, 768 and 1280 px. Exit `0` pass, `1` fail, `2` pass without the layout check, `3` bad input.
- **`allow_uno_scripts.py`** runs both scripts without a prompt for Delta, Gamma and Theta only (by `agent_type`). Uno's read-only Bash still blocks them.
- **Instructions:**
  - `/core:work`: the temporary screenshot exception is removed. Uno puts the capture and check commands in the briefs and passes the reason codes into the ledger.
  - Delta `verify` captures the smoke and acceptance pages; steps that need clicks go to the project's e2e tests or are listed as not checked.
  - Gamma captures BEFORE/AFTER; Theta captures user-doc images with `--assets` and runs `doc_check`.
  - The profile template's `## Preview` comment names `doc_capture.py`; the `Login` line says capture never signs in.
- **`scripts/make_sandbox.sh --web`**: a static site in `site/` with a fake-data preview, and T1 "add a footer showing the version" for the capture dry run. `--reset` and `--web` may come in any order.
- **Tests:** hooks 347 (+22: capture scripts per member, Uno blocked), new `test_capture.py` (16) and `test_doc_check.py` (6; browser cases skip without Chromium), agents 13, skills 14. `smoke_test.sh` runs the two new suites.
- **After updating:**
  - Update `core@uno` and restart sessions.
  - Install Playwright once on the Mac (not in any project): `python3 -m pip install --user playwright` then `python3 -m playwright install chromium`. Without it capture reports `no-browser` and the screens item is `conditionally-complete`.

## v0.5.31 — 2026-11-29
**Phase 4, part 1 (enforcement)** of the flow redesign. Plan: `docs/proposals/2026-11-29-phase-4-tool-permissions-plan.md`. Hooks now enforce what the instructions said.
- **Member write scopes** (`guard_zones.py` with the new `hooks/member_scopes.json`, read by `agent_type`). Each member may write only its own kind of file:
  - **Delta:** test files.
  - **Gamma:** UI files.
  - **Theta:** docs, plus the profile's `User docs` folder.
  - **Iota:** infra and CI.
  - **Kappa:** migrations, schema, models and seeds.
  - **Lambda:** ADRs.
  - **Mu:** everything except `.claude/` and `CLAUDE.md`.
  - **Alpha, Eta, Zeta, Beta, Epsilon:** nothing in the repo.

  How the check works:
  - `.uno/` is UNO's own data (a link outside the repo) and is not scope-checked.
  - Forbidden zones and the plan gate still come first.
  - A project may add globs per member in `.uno/member-scopes.json` (add-only; paths that escape the repo are ignored).
  - Agent types not listed (other plugins) are not checked.
  - `UNO_MEMBER_SCOPES=off` turns it off.
  - A block is logged by rule and member, never by content.
- **Uno's Bash is read-only** in onboarded projects (`guard_lead_bash.py`).
  - **Allowed:**
    - git: `status`, `log`, `diff` (and `--output=` only into `.uno/tasks/`), `show`, `rev-parse`, `ls-files`, `ls-tree`, `branch --list`/`--show-current`, `remote get-url`, `symbolic-ref`, `merge-base`, `blame`, `describe`
    - gh: `gh pr view`, `list`, `checks`, `diff`
    - shell: `ls`, `cat`, `head`, `tail`, `wc`, `grep`, `find` (without `-delete`/`-exec`), `pwd`, `date`
    - routing: this plugin's `route.py`/`ledger.py`
  - **Blocked:** everything else, including `git -C`. The message names the member to brief. Subagents are not affected; `UNO_LEAD_BASH=allow` turns it off.
- **No browser for Uno** in onboarded projects (`guard_browser.py`). Members still browse the fake-data preview under the same host rules. `UNO_LEAD_BROWSER=allow` turns it off. Until v0.5.32 adds member capture, the on-screen check is `conditionally-complete — no-browser`.
- **Settings templates** (`new-project/templates/settings.*.json`) allow the read-only commands Uno uses, so they run without a prompt: `git ls-files`, `git symbolic-ref`, `git remote get-url`, `git blame`, `git describe`, `head`, `tail`, `pwd`, `date`.
- **Instructions:**
  - `/core:work` names Uno's read-only list and the scopes, and says never `git -C`.
  - Every agent names its write scope.
- **Tests:** hooks 325 (+71: two cases per member scope, the read-only list both ways, browser for Uno). Agents 12, skills 14.
- **After updating:**
  - Update `core@uno` and restart sessions.
  - **Existing projects:** add these lines to the `allow` list in each project's `.claude/settings.local.json` (new projects get them from the template):
    ```
    "Bash(git ls-files:*)", "Bash(git symbolic-ref:*)", "Bash(git remote get-url:*)", "Bash(git blame:*)",
    "Bash(git describe:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(pwd)", "Bash(date)"
    ```
  - If a member is blocked for a file it should own in a project, add the glob in that project's `.uno/member-scopes.json`.

## v0.5.30 — 2026-11-29
Fixes from the second dry run of `/core:work T1` (all 7 earlier fixes confirmed there).
1. **`route.py` no longer re-dispatches finished work.**
   - C2 skips a rule whose items are all `done` (`already done`), unless the registry marks it `repeat: per-step`. Only `delta-tests` is marked: Delta reviews every step.
   - C4 dispatches nobody; it only checks.
   - C3 still dispatches a done member when a HANDOFF asks for new in-plan work.
2. **Mu's branch has no upstream:** `git switch -c <branch> --no-track origin/<default>` (and `worktree add --no-track`). The push always names `origin <branch>`, so a bare `git push` can never aim at the default branch.
3. **Lambda and Epsilon review a real diff.** Before the branch review, Uno runs `git diff --output=.uno/tasks/<task-id>/branch.diff <base>..HEAD`. That is one plain command with no redirect. Before, Lambda had no shell and read the files at HEAD.
4. **Repo-relative paths:** every agent writes `src/cli.py:12`, never `/Users/…`, in replies, blocks and reports.
5. **Non-GitHub origin:** Mu reports `PR: not opened — origin is not a GitHub host` and the `git log` range to review instead.
6. **Review label condition 10 (owner decision A):** a skipped on-screen check does not count when the profile says `URL: none` (no screens) and Delta's verify passed the acceptance check.
- **Tests:** route 37, skills 13, agents 11.
- **After updating:** update `core@uno` and restart sessions. No hook change, no `tools:` change.

## v0.5.29 — 2026-11-29
Fixes for the 7 problems the phase 3 dry run showed (plan: `docs/proposals/2026-11-29-dry-run-fixes-plan.md`).
1. **`route.py c1` no longer calls Gamma for "UI design: none (…)".** A plan section is empty when every line starts with "none" (any case), such as `none (CLI, no screens)` or `None — command line only`. "Intent: none of the old colours" still counts as filled.
2. **The sandbox runs its tests.** `make_sandbox.sh` adds `tests/__init__.py`, and the profile's test command is `python3 -m unittest discover -s tests -q` (or pytest). Before, `unittest -q` found 0 tests and still printed OK.
3. **Delta's ledger item closes only at verify.** The registry gets `done_when: verify` on `delta-tests`. `ledger.py` refuses `done` without an evidence name containing `verify`, and refuses an early `conditionally-complete`/`incomplete` unless the reason is `owner-skipped`. `/core:work` keeps the item `in-progress` through tests and step reviews.
4. **Evidence must exist.** `ledger.py` accepts an evidence name only if the file is in `.uno/evidence/<task-id>/` or in the repo, or the name is `reply`.
5. **Notes no longer void the approval.** Decisions that leave the plan unchanged go to `.uno/tasks/<task-id>/decisions.md`. Examples: an optional review comment not applied; "no change" on a plan_change already decided. Only decisions that change the plan go into the plan, and then need re-approval as before. No hook change.
6. **Reports in `.uno/evidence/`:**
   - Members that can write (Mu, Delta's default mode, Gamma build, Iota, Kappa, Theta) save their own report as `.uno/evidence/<task-id>/<member>-<mode>.md`. That is the only place in `.uno/` they may write.
   - For read-only members (Beta, Epsilon, Delta review/verify, Lambda review), Uno saves the report as sent. `/core:work` names this as record keeping, not hands-on work.
   - No `tools:` change.
7. **New hook `guard_lead_bash.py`** (PreToolUse, Bash), active only for Uno (the main session) in onboarded projects:
   - Blocks `;`, `&`, `&&`, `|`, `||`, redirects, a second line, `$( )`/backticks, and a leading `VAR=` assignment, so Uno runs one plain command per call. Quoted text is fine.
   - Subagents are not affected, and `UNO_LEAD_BASH=allow` turns it off.
   - Logs the rule, never the command.
   - Phase 4 extends it to make Uno's Bash read-only.
- **Commit messages:** in the dry run Mu followed the plan's `feat: T1 …` instead of its own rule `feat(T1): …`. The plan template and `/core:work` now give the one format, and Mu's instruction has an example and keeps its format even when a plan spells it differently.
- **Tests:**
  - `test_route.py`: 36 (none variants, evidence must exist, Delta closes at verify).
  - `test_skills.py`: 11.
  - `test_agents.py`: 10.
  - `test_hooks.py`: 254 (20 new for `guard_lead_bash`).
  - `test_hooks_json.py`: checks that every hook entry has `type: command`.
- **After updating:**
  - Update `core@uno` and restart sessions.
  - Rebuild the sandbox with `sh ~/UNO/uno/scripts/make_sandbox.sh --reset` before another dry run.

## v0.5.28 — 2026-11-29
- **Uno only orchestrates (phase 3 of the flow redesign; plan: `docs/proposals/2026-11-29-phase-3-orchestration-plan.md`).** `/core:work` is rewritten around `route.py` and the ledger:
  - C1 while planning (the plan gets a **Deliverables** section).
  - `ledger.py init` after `approve T#`.
  - Every brief carries its ledger id.
  - C2 after each step commit, and C3 on members' HANDOFF lines. A `plan_change` stops for the owner, as before.
  - C4 before the PR: exit 1 blocks the PR; exit 2 opens it with the gaps listed and `review: careful`.
- **Hands-on work moves off Uno:**

  | Member | New mode | Takes over |
  |---|---|---|
  | Mu (`developer`) | `setup`, step, `handover` | creates the task branch (or worktree); **commits each step itself**, including files other members changed (`commit only`); pushes and opens the draft PR |
  | Delta | `verify` | the final checks: acceptance check, then build/test/lint of every touched Stack part against the baseline |
  | Zeta | `pr` | writes `.uno/evidence/<task-id>/pr-title.txt` and `pr.md`, and picks the review label. The 10 conditions moved here from `work/SKILL.md`. |
  | Alpha | `backlog` | updates the task row and writes the Done log entry after a merge |

  `refactor` and `new-project` follow the same split. `release` and `incident` are unchanged.
- **One temporary exception, named in the skill:** until phase 4 gives members a browser, Uno takes the screenshots for the on-screen check and hands the file names to Delta, Gamma and Theta, who judge them.
- **Routing scripts moved into the plugin:** `plugins/core/scripts/` holds `route.py`, `ledger.py` and `uno_routing.py`, so project sessions run the released version.
- **New hook `allow_uno_scripts.py`** (PreToolUse, Bash) lets exactly `python3 "<this plugin>/scripts/route.py|ledger.py" <plain arguments>` run without a permission prompt. It refuses `;`, `|`, `$( )`, redirects, newlines, any other script or path, `python3 -c`, and interpreter options. Other hooks still apply, and a deny from any of them wins.
- **Other instruction changes:**
  - Plan template: Deliverables section; steps name who does each; Delta runs Verification.
  - `team.md`: Uno is "orchestrates only".
  - `subagent-brief.md`: the brief carries `Ledger item: L<n>`.
- **Tests:**
  - New `tests/test_skills.py` (9 cases): checkpoints and their order; no hands-on instruction for Uno; label rules live with Zeta; the screenshot exception is temporary; refactor and new-project use Mu and Zeta.
  - `test_agents.py`: `ownership_moved`.
  - `test_hooks.py`: 15 cases for the new hook.
  - The smoke test runs `test_skills.py`.
- **`scripts/make_sandbox.sh`** builds a local dry-run project: `~/UNO/sandbox/uno-sandbox` with a bare local origin, `~/UNO/data/uno-sandbox`, and task T1 `--version`. Checklist: `docs/proposals/2026-11-29-phase-3-dry-run.md`.
- **Commit data check:** the sandbox's registry name (`uno-sandbox`, UNO's own) is no longer treated as a company term; one new test in `tests/test_data_check.py`.
- **Manuals** (`~/UNO/data/manual.md`, `manual.th.md`): `/core:work`, daily work, review label, team table and workflow diagram describe the new flow.
- **After updating:**
  - Update `core@uno` and restart Claude Code sessions.
  - The first `/core:work` in a project creates `.uno/tasks/<task-id>/` (route output, ledger) and `.uno/evidence/<task-id>/` (PR text, screenshots).
  - `uno-report` changed only its version number.

## v0.5.27 — 2026-11-29
- **Agent instructions (phase 2 of the flow redesign; plan: `docs/proposals/2026-11-29-phase-2-agent-instructions-plan.md`).** Every member's instructions now have:
  - `## Responsibility` with the same seven lines (owns, notices when called, does without asking, must deliver, evidence kept, reports to Uno, stops and asks), written with **today's** ownership: Uno still commits, pushes and opens PRs until phase 3 moves that to Mu, Delta, Zeta and Alpha together with the skills.
  - `## Hand-offs and deliverables`, and HANDOFF + DELIVERABLES at the end of every return format (both modes for Gamma, Delta and Lambda), in the shape `route.py c3` and `ledger.py` read. Nothing reads them yet; Uno sees them in the reply.
- **Theta** classifies documents by reader: user-facing → HTML (Markdown source), developer → Markdown; writes user docs to the profile's `User docs` folder (else the project's own, else `docs/user-guide/` with an `index.html`); HTML self-contained with relative links, viewport, one `h1`, `alt` on every image. Theta cannot capture screens before phase 4, so a user doc that needs images is reported `conditionally-complete — no-browser`, never `done`. Stale docs outside the plan go to NEEDS DECISION.
- **Gamma** screenshot rules: fake-data preview and allowed hosts only, stop at a login screen (`login-needed`), never real data, files `<screen>-before|after-<viewport>.png` in `.uno/evidence/<task-id>/`, `HANDOFF Theta` when UI text or flow changed.
- **Delta** never judges the quality of its own tests in review mode; **Lambda**'s branch review now includes test quality.
- Kappa's and Iota's instructions said application code is Uno's; now Mu's.
- **Onboarding:** the profile template gets `- User docs:` under `## Preview`, and `/core:onboard` fills it.
- `tests/test_agents.py` (9 cases: the seven headings, both blocks in every return format, examples that parse with `route.py`/`ledger.py`, no hand-off to Uno or to oneself, Theta's and Gamma's rules, the template line, and every agent's `tools:` line unchanged); the smoke test runs it. No tool, hook or skill flow changed.
- **After updating:** update `core@uno` and restart Claude Code sessions; add `- User docs:` to existing project profiles when you want Theta to use a folder other than `docs/user-guide/`.

## v0.5.26 — 2026-11-29
- **Routing machinery (phase 1 of the flow redesign, `docs/proposals/2026-11-29-agent-operational-flow.md`; plan: `docs/proposals/2026-11-29-phase-1-core-workflow-plan.md`).** Nothing calls it yet: Uno, the skills, the agents and the hooks work exactly as in v0.5.25. Phase 3 wires it into `/core:work`.
  - `plugins/core/skills/work/references/responsibilities.yaml`: the registry of who owns which kind of change (13 rules, 12 members; Uno owns none). Explained in `routing.md` next to it, whose table must match the YAML.
  - `scripts/route.py`: answers checkpoints C1 (plan), C2 (after a step), C3 (members' HANDOFF lines), C4 (before the PR; exit 0 pass, 2 pass with reasons, 1 blocked). Reads only, prints sorted JSON without file names, never dispatches work that the approved plan does not list (that becomes a plan change for the owner), never dispatches the same deliverable twice. Projects may add globs in `.uno/responsibilities.yaml`, never remove rules or add owners.
  - `scripts/ledger.py`: one record per deliverable in `.uno/tasks/<T#>/ledger.json` with allowed status moves, evidence names (no paths) and reason codes (no free text); never stores prompts, answers, commands or file lists. Atomic writes.
  - `tests/test_route.py` (33 cases: the registry, 12 fixture diffs, duplicates, scope, C3, C4, ledger rules, bad input, missing PyYAML); the smoke test runs it.
- **First outside dependency: PyYAML**, used only by `route.py`, `ledger.py` and their test; hooks stay standard library only, so a missing PyYAML never blocks an edit or a commit.
- `tools/uno-report`: version number only.
- **After updating:** `python3 -c "import yaml"` must work (else `python3 -m pip install --user pyyaml`); update `core@uno`; `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` is optional (version number only).

## v0.5.25 — 2026-11-29
- **Office: nobody walks through furniture.** The walking routes, the wander spots and the areas nobody may cross (walls, kitchen, server room, bar counter, dining table and chairs, fridge, lounge furniture, every desk's footprint) now live in `tools/uno-report/assets/office/layout.json` (`walk`, `blocked`, `desk_footprint`). Routes were redrawn: the aisles run behind the chairs, the kitchen and lounge are entered through their real openings, spots stand next to things instead of on them, and Uno reaches the front rows through the aisles. A Rust test fails when a plain walking edge crosses a blocked area or a desk, or when a seat, spot or Uno's chair cannot be reached. Short edges for sitting down, doors and Uno's chair are marked and allowed. Limits: a few gaps are very tight (by the fridge, the front row's end), and row 1's chairs back onto the bar stools, so people brush them.
- **Server room: Iota checks a server that does not answer.** With `uno-report --serve`, every minute uno-report tries a TCP connection (5 s) to each host in a project's `project-profile.md` → `## Preview`: the `- Health:` line when present (any URL or host, localhost allowed), else `- Allowed hosts:` (this machine left out). Nothing is sent or read. Results go to `<project>/server-checks.json` (host, up/down, since, last check), rewritten only on a change, so the page updates live. When a host does not answer, Iota walks into the server room, the project's chip turns red and Needs you shows "Server · host · no answer since hh:mm (could be the network or VPN)". Settings → Server checks hides it; `--no-server-checks` stops the checks. SECURITY.md updated: these are the first outgoing connections uno-report makes. Tested: profile parsing, host/port, a real listener up and down, the file round trip, and e2e (closed port → Needs you item and Iota in the server room).
- **The onboard template** gets an optional `- Health:` line under `## Preview`.
- **Commit data check: no false alarm on `none`.** `scripts/check_no_company_data.py` took every `name`/`repo`/`owner` value in `registry/projects.yaml` as a forbidden term, so `repo: none` made CSS such as `background:none` fail the commit. Placeholder values (`none`, `null`, `n/a`, `tbd`, `todo`, `unknown`, `local`) are now skipped; two new tests in `tests/test_data_check.py`.
- **Manual** (`~/UNO/data/manual.md`, `manual.th.md`, not in this repo): team of 13 with Mu and Uno delegating, who reviews, and a new "Office tab" section (who sits, chips, Needs you, hand-offs, walking routes, server room).
- **After updating:** `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` and start `uno-report --serve` again; update `core@uno` for the template and the data-check fix.

## v0.5.24 — 2026-11-29
- **Office: many projects.** A row of project chips sits above the summary cards: "All projects" and one chip per project with how many things need you (red when one is an error); projects with nothing are dimmed, and past 10 projects only those with something to look at or activity in the last 24 hours show, the rest behind "Others". Picking a chip filters the summary cards, Needs you and Hand-offs, dims members working for other projects in the scene, and is shared with the Dashboard's project picker (pick on either tab, the other follows).
  - **Needs you** is grouped by project, most urgent group first (error → waiting for you → finished turn → escalated → in review → proposed); the first two groups open, the rest folded with a count; projects with nothing are listed on one line.
  - **Hand-offs from Uno** are grouped by project, newest group first and open, each showing 3 with "+N more"; the page now gets the newest 8 hand-offs of every project instead of the newest 20 overall, so a busy project no longer pushes the others out.
  - Open and folded groups are remembered in the browser. New `ofc-data` entries: one per project (picker id, name, latest event). Tested in Rust, the golden page and a new e2e check (chip filters both panels and the picker).
- **New looks for Uno and Epsilon** (rows 1 and 6 of `people.webp`; same roles, desks and codes): Uno has curly black hair, a light-blue denim jacket over a white t-shirt and khaki trousers (was a yellow polo); Epsilon has messy light-brown hair, a lime-green vest and a grey shirt (was a security uniform with a cap).
- **After updating:** only the dashboard changed (plus the version number in the plugin): stop `uno-report --serve`, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, start it again.

## v0.5.23 — 2026-11-28
- **Mu has a desk in the Office.** 12 workstations: Mu's (`desk12.webp`, `chair12.webp`) is the fourth desk of the front row, built on the same desk body as the others (Kappa's) with Mu's own items (rubber duck, orange mug, notebook, pen cup) so size and colour match; `people.webp` gets a 13th row (Mu, orange flannel shirt). Art made with an AI image tool from prompts written for UNO, like the rest. Mu now sits, walks and gets hand-off lines like every member instead of showing only on cards.
- **Lambda has a new look:** short black bob, round glasses and a white lab coat, replacing the older man in a brown jacket (row 12 of `people.webp`; same role, desk and code).
- **Rows evenly spaced.** The front row (Theta, Iota, Kappa, Mu) moved 30 px left and 6 px up, so the three rows step back by the same distance; seats and walking routes follow the desks (`layout.json`).
- **A relaxed office: members sit only when called.** A member walks to their desk when Uno hands them work and sits there while working (a heartbeat line from the last 30 minutes); the rest of the time they take a break around the office and keep walking between spots (3–8 s stops instead of 14–32 s, so it never looks frozen). Uno stays in his glass office while any Claude Code session with UNO is open (the dashboard's open-session rule); offline he takes a break too. The summary card shows "Free" (taking a break) or "Offline" instead of "Away". New `ofc-data` entry: the number of open sessions. Where people go on a break is decoration and the page says so.
- **Uno walks out to hand off work.** For each hand-off Uno gets up, leaves the glass office through its door, walks to the member's desk (by a new aisle along the right ends of the rows), the hand-off line plays there and the member shows "new task" without leaving the desk, then Uno walks back. Several hand-offs play one after another; the timeline on the side stays real time.
- **After updating:** only the dashboard changed (plus the version number in the plugin): stop `uno-report --serve`, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, start it again. Updating the plugin is optional.

## v0.5.22 — 2026-11-28
- **New Office tab on the dashboard** (Dashboard · Office · Manual): UNO's team in a pixel-art office floor (open office, Uno's glass office, server room, restroom, kitchen and dining table, lounge with arcade and foosball).
  - **Summary cards:** working, needs you (waiting for you or stopped by an error), away. **Team list** with role and status; pick a member to see what they do now and where they are. **Needs you** list. **Hand-offs from Uno**: the latest agent calls in `audit.log` (Uno → member, description). **Stage bar** for the task in a live line, from its status in `tasks.md` (proposed → ready → in progress → in review → done); hidden when the task is not in `tasks.md`.
  - **Scene:** each member whose newest heartbeat (any project) is at most 30 minutes old sits at their own workstation with an icon for what they do (command, edit, read, hand-off, working, waiting for you, error, turn finished) and the task id. Others are away and walk to lounge spots; where they go is decoration, not data, and the page says so. A new hand-off draws a line from Uno and the member walks to Uno's door, then back. "Uno's room" zooms into the glass office; "Show names" labels everyone. Follows language and the light / dark / auto theme; reduced motion moves people without walking.
  - **Art:** `tools/uno-report/assets/office/` (floor, 11 workstations split into chair and desk, Uno's desk front, a 12-row character sheet, `layout.json`), ~500 KB of WebP embedded in the binary and page; nothing is loaded from outside. Generated with an AI image tool from prompts written for UNO; see the folder's README. The golden test replaces the art with `<OFFICE-ART>`. New live pane `ofc-data`.
- **One heartbeat per team member.** `trace_heartbeat.py` now writes a subagent's state to `.uno/heartbeat/<session>.<agent_id>.json` (main thread, Uno, stays in `<session>.json`), so several members show as working at once and each one leaves the desk as soon as it stops. New hook events SubagentStart (creates the file) and SubagentStop (removes it); the main thread's PostToolUse of a waited-for Agent call also removes it (not a background launch), and SessionEnd removes them all. Uno calling the Agent tool now shows as Uno handing off. Still names only: no prompts, answers, commands or paths (tested). Without `agent_id` in hook input (older Claude Code) subagent work falls back to the old single file.
  - **Hand-off line:** opening the page replays hand-offs from the last 10 minutes (up to 3), the line stays ~8 s, and the member card shows the last task from Uno.
- **Hand-off timeline.** Each hand-off from Uno is one card: started, how many reads, commands, edits and other tools, then done (with time and minutes), working, or outcome unknown (session ended or quiet for 30 minutes). The steps come from `.uno/office.log`, new: `trace_heartbeat.py` appends one line per subagent start, tool, stop and returned answer (time, session id, agent id, agent type, step, tool name; no prompts, answers, commands or paths; newest 1,000 lines kept past 1 MB; tested). A call is matched to the member's start only when it is the one open call of that member in that session within 2 minutes; otherwise, and for calls made before this version, the card shows the headline only ("no work record").
- **Needs you** now also lists Uno's finished turns from the last 30 minutes ("finished a turn, waiting for your reply"; it cannot tell a plan waiting for approval from a plain answer, since content is not stored) and tasks only a person can move on, from `tasks.md`: escalated (needs your decision), in-review (review or merge), proposed (approval). Order: errors, waiting for you, finished turns, escalated, in review, proposed. The summary card counts them all.
- **Uno plans and delegates; new member Mu writes the code.** The log showed only Uno because no member wrote application code: Uno wrote small changes itself and Superpowers' unnamed `general-purpose` subagents wrote the rest.
  - **Mu (`developer`)**, new agent `plugins/core/agents/developer.md`: application code for one approved plan step at a time, makes Delta's tests pass, runs the Stack checks, never edits Delta's tests or `.uno/`, never commits. Uno commits each step. Roster in `skills/work/references/team.md` (13 members: Uno, Alpha to Mu; reserved names now start at Nu).
  - **`guard_zones` holds Uno to it:** in an onboarded project the main thread may edit only `.uno/`, `CLAUDE.md`, `.claude/settings.local.json`, `docs/intent.md`, `docs/spec.md` and `docs/refactor/`; anything else is blocked (rule `lead-delegates`) with a message naming who should do it. Members are told apart by the `agent_id` Claude Code sends for subagent calls. `UNO_LEAD_EDITS=allow` in the environment turns the rule off.
  - **Reviews by members:** Delta (`test-writer`) and Lambda (`architect`) get a read-only `review` mode. With Superpowers (7.0.2) `subagent-driven-development` keeps its flow, with UNO members in its dispatches: implementer → Mu, task reviewer (spec + quality) → Delta, final whole-branch review → Lambda. Without Superpowers the built-in loop is the same: Mu acts, Delta reviews each step, Lambda the branch. 3 failed review rounds → escalated. `/core:refactor` and `/core:new-project` (scaffold) delegate code the same way.
  - **Logs name who did it:** every guard (`guard_zones`, `guard_git`, `guard_plan`, `guard_secrets`, `guard_browser`, `guard_infra`, `guard_danger`) now writes `name` on its `audit.log` line: the agent type for a member, `uno` for the main thread (names only). The dashboard feed shows "Mu: edited src/a.ts" or "Uno: blocked: …"; older lines carry no name and show no one.
  - **Office:** Mu has no workstation or sprite yet in this version; it appears on cards and in hand-offs only (desk added in v0.5.23).
- **Limits:** first step of `docs/superpowers/specs/2026-11-27-office-view-design.md` (still a draft). SubagentStart/SubagentStop were not checked in Cowork; if they do not arrive, a member still shows while it uses tools and leaves when the Agent call returns (background agents stay until they go quiet for 30 minutes). No replies from members are recorded, so there is no conversation view. Walks can pass close behind chairs. The lead rule needs `agent_id` in hook input: on an older Claude Code without it, Mu's edits would be blocked too (set `UNO_LEAD_EDITS=allow` until updating). Small tasks now take more time and tokens: Mu, Delta and Lambda each run. A member in review mode is read-only by instruction, not by hook.
- **After updating:** in Claude Code `/plugin marketplace update uno`, update `core@uno`, and restart open Claude Code sessions (new hook events); then stop `uno-report --serve`, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, and start it again.

## v0.5.21 — 2026-11-27
- **The dashboard shows versions.** It was not possible to tell which update was running.
  - The header shows `dashboard v0.5.21`, the version of the running `uno-report`; `uno-report --version` (`-V`) prints it.
  - Each live line on the team activity card ends with `hook v0.5.21`: the plugin version of the hook that session is running (`trace_heartbeat.py` reads it from its own `plugin.json` and adds `version` to the heartbeat). When it differs from the dashboard's it is highlighted with "differs from dashboard".
  - `uno-report` now has the same version as the plugin (was always 0.1.0). To release, change both `plugins/core/.claude-plugin/plugin.json` and `[workspace.package]` in `tools/uno-report/Cargo.toml`, then run `cargo update -w --offline` there for `Cargo.lock`; `tests/version.rs` fails when the two numbers differ.
- **Limits:** the hook version appears only on live lines. Sessions on v0.5.20 hooks show a line without it; older hooks send no live line. It is not read from the installed-plugin list (`claude plugin list` shows that).
- **After updating:** in Claude Code `/plugin marketplace update uno`, update `core@uno`, and restart open Claude Code sessions; then stop `uno-report --serve`, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, and start it again.

## v0.5.20 — 2026-11-27
- **The team activity card shows what each session is doing now, with the task id.** v0.5.19 showed the last tool, at most once a minute. The card now has one line per open session, for example `T38 · Uno: running Bash · 12 s`, with the states running a tool, working (between tools), waiting for you, turn finished and stopped by an error; the duration counts up in the browser.
  - `trace_heartbeat.py` now runs on UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, PermissionRequest, Notification, Stop, StopFailure and SessionEnd, and writes on every state change (no throttle). It prints nothing and exits 0, so it never decides a permission or blocks a tool.
  - The task id comes from the branch name (same rule as the plan guard, e.g. `fix/T38-x`); the hook runs `git rev-parse --abbrev-ref HEAD` on UserPromptSubmit and PreToolUse. Only the id is stored — never the branch name, commands, paths, prompts or messages.
  - SessionEnd removes the session's heartbeat file. Counts, the feed and the 30-minute open-session rule are unchanged.
- **Limits:** Claude Code documents no event for a user interrupt, and a blocked or denied tool may send no closing event, so a line can keep its last state until the next event (it is hidden after 30 minutes). PermissionRequest may fire without a dialog, briefly showing "waiting for you". Parallel tools and subagents in one session share one line (the last event wins). A branch with no task id shows none; a finished task's branch keeps showing its id. Each tool call now starts the hook twice.
- **Checked in Cowork** with a temporary probe: UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, PermissionRequest, Notification (permission_prompt) and Stop arrived. Not verified there: user interrupt, Notification idle_prompt, StopFailure, SessionEnd.
- **After updating:** in Claude Code `/plugin marketplace update uno`, update `core@uno`, and restart open Claude Code sessions; then stop `uno-report --serve`, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, and start it again.

## v0.5.19 — 2026-11-27
- **The team activity card now follows the work.** It took its time and Working state from the newest `audit.log` line of any kind but its text from the newest listed event, so a short session that only opened and closed showed "Working", "12 min ago" and an hour-old agent task. Reading, running commands and editing `.uno/` files (plans, specs, tasks) logged nothing, so a busy session also looked closed after 30 minutes.
  - Card text, time and Working state now come from the same activity; session start and end are not activity, and a project with no open session never shows Working.
  - New hook `trace_heartbeat.py` (PreToolUse, every tool): at most once a minute per session it overwrites `.uno/heartbeat/<session>.json` with time, session id, tool name and agent id — no commands, paths or content, nothing added to `audit.log`; files older than a day are removed. `uno-report` uses it to count open sessions and to show lines such as `Beta: used Grep`. Heartbeats change no dashboard count.
  - Limit: a session that calls no tool for 30 minutes still counts as closed, and the card can lag the latest tool by up to a minute.
- **After updating:** in Claude Code `/plugin marketplace update uno`, update `core@uno`, and restart open Claude Code sessions (the new hook runs in sessions started afterwards); then stop `uno-report --serve`, `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, and start it again.

## v0.5.18 — 2026-11-27
- **Hooks now work when the plugin folder's path has a space.** Every command in `hooks.json` used `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/<hook>.py` without quotes. Claude Code in the Terminal installs plugins under `~/.claude/plugins/…` (no space), but the Claude app's local agent mode loads the plugin under `~/Library/Application Support/Claude/…`: the shell split the path, `python3` exited 2, and every hook — all eight guards included — failed there (Claude Code treats exit 2 as a block). The path is now quoted (`python3 "${CLAUDE_PLUGIN_ROOT}/hooks/<hook>.py"`), and so is the scanner path in `/core:portfolio-scan`. New `tests/test_hooks_json.py` runs every `hooks.json` command through a shell with the plugin under a folder named `Application Support` (12 cases); it runs in pre-commit.
- **After updating:** `/plugin marketplace update uno` and update `core@uno` in Claude Code; in the Claude app, reload or re-add the UNO plugin so it picks up 0.5.18. Until then do not rely on UNO's guards inside the Claude app.

## v0.5.17 — 2026-11-27
- **uno-report no longer looks at other processes, and launchd no longer restarts it.** CleanMyMac flagged the v0.5.15 binary as an infostealer: an unsigned-looking binary that starts at login, restarts itself when stopped, lists every process with `lsof`/`ps` and watches files in the home folder matches that pattern. An audit of the source and all 90 dependencies found no network client, no access to Keychain, browsers or credentials, and no commands other than `date` and `open` besides the removed `lsof`/`ps`. Changes:
  - Open sessions are now counted from UNO's own hook events: new hook `trace_session.py` (SessionStart / SessionEnd) writes `session-start` / `session-end` to `audit.log`; a session with no event for 30 minutes counts as closed. `lsof`/`ps` are gone.
  - `launchd/com.uno.report.plist` keeps `RunAtLoad` but drops `KeepAlive`; starting at login stays optional, and the manual now suggests running `uno-report --serve` in a Terminal tab.
  - The socket limit no longer uses `fetch_update` (deprecated in newer Rust).
  - Hook tests: 155 (new `trace_session` cases).
- **After updating:** in Claude Code `/plugin marketplace update uno` and update `core@uno` (the new hook runs in sessions started afterwards), then `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`, and scan `~/.cargo/bin/uno-report` with CleanMyMac before starting it.

## v0.5.16 — 2026-11-27
- **`uno-report` needs Rust 1.91 or newer, and installs with `--locked`.** Since v0.5.13–0.5.15 its dependencies need a newer Rust than some machines have (`clap` 4.6 uses edition 2024, `notify-types` 2.3 needs 1.91); on Rust 1.84 `cargo install` stopped with ``feature `edition2024` is required``. `tools/uno-report` now declares `rust-version = "1.91"` (on Rust 1.85–1.90 cargo now says which version is needed), and every install command uses `--locked` so the dependency versions that passed the tests are the ones built.
- **After updating:** `rustc --version` (must be 1.91+; if not: `rustup update stable`, or `brew upgrade rust` for a Homebrew Rust) → `launchctl unload ~/Library/LaunchAgents/com.uno.report.plist` → `cargo install --path ~/UNO/uno/tools/uno-report --force --locked` → `launchctl load ~/Library/LaunchAgents/com.uno.report.plist`.

## v0.5.15 — 2026-11-27
- **Live dashboard updates in under a second, only the part that changed (R2).** `uno-report --serve` now watches `~/UNO/data` (FSEvents) and re-checks open sessions every 5 s; changes go to the page over a WebSocket (`/ws`) as the changed panes only (overview, each project, project picker, manual), swapped in place without losing the selected project or language. If the socket drops the page polls `/version` as before and reconnects by itself; the header shows Live / Polling / Disconnected. Server: tokio + axum, still 127.0.0.1 only, Host checked on every route, foreign `Origin` refused on `/ws`, at most 8 live pages, GET only. File mode (`--open`, `--watch`) is unchanged except that its page no longer carries the polling script. Tests: 86 Rust tests plus `tools/uno-report/tests/e2e_live.py` (7 browser checks).
- **After updating:** `launchctl unload ~/Library/LaunchAgents/com.uno.report.plist` → `cargo install --path ~/UNO/uno/tools/uno-report --force` → `launchctl load ~/Library/LaunchAgents/com.uno.report.plist`. Same flags, same plist.

## v0.5.14 — 2026-11-26
- **Data check: `Cargo.lock` checksums no longer look like ID numbers.** A sha256 `checksum = "<64 hex>"` line in a `Cargo.lock` can hold 13 digits in a row, which the 13-digit ID rule flagged, forcing `--no-verify` on every dependency change. Only those exact lines in files named `Cargo.lock` skip the ID and secret-string rules; company/project terms and e-mail addresses are still checked on them, and every other line and file is checked as before. New `tests/test_data_check.py` (6 cases) runs in pre-commit after the hook tests.

## v0.5.13 — 2026-11-26
- **`uno-report` is now a Ports & Adapters workspace (R1).** `tools/uno-report` splits into `domain` (counting rules), `app` (ports and use cases), `adapters-fs`, `adapters-os`, `adapters-web`, `adapters-file`, and the root CLI; Cargo enforces that the core does no I/O and adapters do not depend on each other (`tools/uno-report/ARCHITECTURE.md`). Command line parsing uses `clap`. **No visible change:** a golden test proves the page and `--help` are byte-identical to v0.5.12; 60 tests in total. Also fixes a crash when an audit record has no full date (`time` missing or shorter than a day). Prepares R2 (real-time updates) and R3 (settings, config, logging).
- **After updating:** `launchctl unload ~/Library/LaunchAgents/com.uno.report.plist` → `cargo install --path ~/UNO/uno/tools/uno-report --force` → `launchctl load ~/Library/LaunchAgents/com.uno.report.plist`. Same flags, same plist.

## v0.5.12 — 2026-11-26
- **`uno-report` live dashboard:** `--serve [--port N]` runs it on http://localhost:8765 (127.0.0.1 only, Host header checked, GET only) and updates the page in place within seconds when `~/UNO/data` or open sessions change; `--watch N` regenerates the file every N minutes. `tools/uno-report/launchd/com.uno.report.plist` starts `--serve` at login (log: `/tmp/uno-report.log`).
- **Dashboard:** settings menu (language, theme and day/night hours, page reload, team-activity window, start page, live interval; stored in the browser), team activity per project (open Claude Code sessions, latest audit event), six overview charts, per-project views, EN/TH manual (`manual.md`, `manual.th.md`).
- **After updating:** `launchctl unload ~/Library/LaunchAgents/com.uno.report.plist` (if loaded) → `cargo install --path ~/UNO/uno/tools/uno-report --force` → copy the plist to `~/Library/LaunchAgents/` and `launchctl load` it.

## v0.5.11 — 2026-11-26
- **`uno-report` (Rust, `tools/uno-report`):** builds one local HTML file with a Dashboard and the manual. Reads every project in `~/UNO/data` (`audit.log`, `tasks.md` Status column) and `~/UNO/data/manual.md`; writes `~/UNO/data/uno-report.html`. Dashboard: tasks done/open/dropped, plan approvals (and how many by a local model), Epsilon reviews, guard blocks by rule, owner prompts, agents used, activity per day, open tasks. No network, no external scripts; light and dark. Install: `cargo install --path ~/UNO/uno/tools/uno-report`, run: `uno-report --open`.

## v0.5.10 — 2026-11-26
- **New guard `guard_danger` (Bash): deleting is fine when it can be undone.** Inside the project, destructive commands run without a prompt after the hook keeps a way back in `.uno/recovery.md`: files about to be deleted, discarded or cleaned are copied to `.uno/trash/<time>/`; branches, stashes, HEAD and remote refs about to move are recorded by sha with the restore command. Build caches, node_modules, /tmp and .uno are not copied. The owner is asked only for commands that reach outside the project (files outside it — copied to the trash first when they fit —, sudo, brew or global package removal, pip uninstall, OS settings and services, chmod/chown -R outside), data no snapshot holds (SQL DROP/TRUNCATE/DELETE, migration reset), shred, unpublishing packages, `git clean -x`, and anything too big to snapshot (200 MB). Trash folders older than 30 days are removed on the next snapshot; `recovery.md` keeps the history.
- **New guard `guard_secrets` (Bash):** blocks shell commands that read a file the `Read(...)` deny rules protect (`cat`, `grep`, `head`, `python -c`, `git show HEAD:path`, globs like `public/*.ini`). Read deny rules alone only stop the Read tool. Patterns come from `.claude/settings*.json` plus a built-in list (.env, *.ini, *.pem, *.key, kubeconfig, tfstate, tfvars, ~/.aws, ~/.kube, ~/.ssh). Git exclusions (`':!**/config.ini'`) and example files (`.env.example`) pass. Not caught: a recursive search with no file named (`grep -r KEY .`). With this guard, auto mode is safe to leave on.
- Fewer permission prompts: `/core:work` runs one plain command per Bash call (no chains, variable assignments, pipes into sed/sort, or redirects to scratch files), since any of these makes Claude Code ask even when each part is allowed.
- Settings templates allow `npx tsc --noEmit`, `npx eslint` and `echo`.
- Hook tests: 148 cases.

## v0.5.9 — 2026-11-24
- Settings templates drop `Write(...)` rules: Claude Code 2.1.3xx applies `Edit(...)` rules to Write too and warns that Write rules never match. Remove them from each project's `.claude/settings.local.json`.

## v0.5.8 — 2026-11-24
- **One approval per task:** settings templates set `defaultMode: acceptEdits`, so Claude Code no longer asks before each file edit. The owner's `approve T<n>` on the plan is the confirmation; `guard_plan`/`guard_zones` still block edits without an approved plan or in forbidden zones, and the deny list still applies. Review every change in the draft PR.
- After updating: add `"defaultMode": "acceptEdits"` under `permissions` in each project's `.claude/settings.local.json`.

## v0.5.7 — 2026-11-24
- **Language-agnostic dependency rule at commit time:** `guard_git` blocks a commit that changes any dependency manifest or lock file (package.json, Cargo.toml, pyproject.toml, requirements*.txt, composer.json, go.mod, pom.xml, build.gradle(.kts), libs.versions.toml, Gemfile, pubspec.yaml, Podfile, Package.swift, mix.exs, *.csproj, vcpkg.json, CMakeLists.txt, build.sbt and more) while the approved plan's Dependencies says none — whatever tool made the change.
- Install commands also gated for Flutter/Dart, Deno, Expo, Elixir, Swift; settings allow build/test for Maven, Gradle, Flutter, Dart, Swift, Ruby, Elixir, Deno.
- **Works for any language, not only Node.** New profile table `## Stack` (one row per part: language, install-from-lock, build, test, lint, run). `/core:work` verify and Delta use each part's own commands.
- **Dependency gate covers every ecosystem:** npm/pnpm/yarn/bun, pip/uv/poetry/pipenv/conda, cargo, composer, go, gem/bundle, dotnet. Installs from a lock or requirements file (`npm ci`, `composer install`, `pip install -r`, `uv sync`, `cargo build`) stay allowed; adding a package must be in the approved plan. Python `name==1.2`, composer `vendor/pkg:^1`, cargo/go `name@version` are matched by name. (`cargo add` used to bypass the gate.)
- Settings templates allow read/test/build commands for Rust, Python, PHP, Go, .NET and Next.js.
- `/core:refactor`: "Moving to another language or framework" — ADR with reason and options, boundary tests that run on old and new, strangler one piece per task, cut-over release with rollback to the last old build.
- **Team of 12.** Iota (`devops-engineer`): Docker, compose, Kubernetes, Helm, Terraform, CI/CD — validates locally, hands the owner exact commands for shared systems. Kappa (`data-engineer`): schema, reversible migrations (up/down/up on a local DB), queries, backfills; sensitive columns named. Lambda (`architect`): ADRs with options, trade-offs, rollout and task breakdown for changes bigger than one task; called by intake, refactor and work. Reserved names: Mu to Psi; Pi, Sigma, Omega last.
- **Infrastructure guard (`guard_infra`):** agents may build, lint, render and dry-run Docker, Kubernetes, Helm, Terraform and Kafka, and change only local targets. Blocked: kubectl/helm writes to any context not listed under the profile's `## Infra` → `Local clusters`; `terraform`/`tofu`/`pulumi` apply, destroy, import; `docker push`/`login`; cloud CLIs that write (aws, gcloud, az…, S3/GCS writes); Kafka topic/config/ACL/offset changes; deleting Docker volumes. Settings deny reading kubeconfig, tfstate, tfvars, `~/.aws`, `~/.docker/config.json`.
- Zones template puts Dockerfiles, compose files, k8s/helm/charts, Terraform, CI pipelines and Kafka config in `review`; kubeconfig, `*secret*.yaml`, tfstate and tfvars in `forbidden`. Helm `Chart.yaml`/`Chart.lock` and `.terraform.lock.hcl` count as dependency files.
- Profile gets an `## Infra` section (container build, local clusters, local services, shared systems never touched).
- Hook tests: 106 cases.
- After updating: add a `## Stack` table to each project's profile; add the new allow rules to each `.claude/settings.local.json` if you want fewer prompts.

## v0.5.6 — 2026-11-24
- **UNO can look at the running app — only on fake data.** New profile section `## Preview` (run command, URL, allowed hosts, `Data: none | fake`, who confirmed). `/core:work` step 3b drives the built-in browser for UI checks, BEFORE/AFTER screenshots (`.uno/designs/<task>/`) and user-guide images; without `Data: fake` it skips and says so.
- **`guard_browser` hook:** any browser tool (built-in browser, Claude in Chrome, Playwright MCP) may open only localhost and the profile's allowed hosts, and only when `Data: fake`. Protects against a remembered login being used on production when test and real accounts are the same.
- **On-screen check by kind of change:** any change to app code gets at least a smoke check (app starts, main pages load, no console errors); logic, UI and export changes also run the acceptance steps on screen (UI adds screenshots, export opens the file). No fake-data preview → skipped, said in the PR, and `review: careful` (condition 10). Profile gets `- Main pages:`; the plan's Verification names the level.
- The owner signs in by hand; UNO never types or stores passwords.
- Hook tests: 65 cases.
- After updating: add a `## Preview` section to each project's profile; keep `Data: none` until you confirm the data is fake.

## v0.5.5 — 2026-11-24
- **Theta (`doc-writer`) joins the team.** Writes and updates README, user guides, deploy/operations guides and developer docs inside an approved plan; edits documentation files only; every command, path and setting it documents must be confirmed in the repo (anything unconfirmed is left out and reported); fake data only in examples.
- `/core:work`: documentation tasks go to Theta; a code task that changes what users or operators do ends with a plan step for Theta to update the affected docs.
- `/core:release`: proposes a `docs` task for Theta when a release changes user- or operator-facing behaviour and the docs were not updated.
- After updating: nothing to migrate.

## v0.5.4 — 2026-11-24
- **Smoke test proves the hooks load, without calling any model.** It sends `uno-smoke <nonce>`; the `approve_on_prompt` hook logs the nonce and blocks the prompt before it reaches the model. The old check passed whenever the model's answer mentioned "T99", and with a local model it waited on a slow model call.
- Local check: Ollama reachable, model present, `/v1/messages` answers (180 s limit), then the same hook proof. Each Claude Code call is limited to 60 s (portable `perl alarm`, macOS has no `timeout`).
- After updating: nothing to migrate.

## v0.5.3 — 2026-11-24
- Plugin and marketplace descriptions match what UNO does now (shown in `/plugin`).
- Recommended install source is the GitHub repo (`/plugin marketplace add https://<user>@github.com/<user>/UNO.git`), so only pushed releases reach project sessions.
- **Which model did the work is recorded.** Plan approval by chat adds `backend:` (anthropic or the host of `ANTHROPIC_BASE_URL`) and `model:` to the `Approved-by:` line and to the audit log; the Done log copies them. Terminal approvals record `backend:unknown`.
- **Work done with a non-Anthropic model is always `review: careful`** (condition 9), so the owner reads the diff in full.
- **`scripts/smoke_test.sh <project> [local]`** after updating Claude Code, Ollama or UNO: hook tests, `uno-stable` on a tag, `.uno` link, and a real `claude -p "approve T99"` per backend to prove the hooks load. Set `UNO_LOCAL_URL` for the local check.
- ONBOARDING: "Local models (Ollama)" — `uno` / `uno-local` shell functions, separate history with `CLAUDE_CONFIG_DIR`, never `--continue` across backends.
- After updating: nothing to migrate.

## v0.5.2 — 2026-11-24
- **Works in Auto mode.** Package installs are no longer an `ask` prompt; `guard_plan` lets an install through only if every package is listed under the approved plan's "Dependencies", blocks unlisted ones as a plan change, blocks installs outside a task or before approval, and blocks chained install commands. `npm install` / `npm ci` from the lock file stay allowed.
- **`/core:work` opens draft PRs with `gh`** when it is signed in (else writes the PR text for the owner), and marks merged PRs `done` at the start of the next run. `git fetch` only, never `git pull`, in a task.
- Settings templates deny risky `gh` actions (merge, close, review, ready, api write methods, repo, release, secret, variable, workflow, auth) and `git pull`; allow `gh pr create/view/list/edit/checks/diff`.
- Hooks (plan gate, git guard, zones, self-approval block) enforce in every permission mode, including Auto.
- **Shell writes need an approved plan too.** `guard_plan` blocks `sed -i`, redirection into project files, `tee`, `cp`, `mv`, `rm`, `touch`, `git apply`, `patch`, `git restore` before the plan is approved or outside a task branch (writes to `.uno/`, `/tmp`, `/dev/null` stay allowed).
- **Hook regression tests:** `tests/test_hooks.py` (52 cases: git guard, plan gate, self-approval, prompt approval, installs, shell writes). The pre-commit hook runs it after the data check; a failing test blocks the commit.
- **Stable copy for daily use:** run project sessions from `~/UNO/uno-stable` (a git worktree checked out at a release tag), not from the working copy in `~/UNO/uno`, so uncommitted UNO edits never reach real work. See ONBOARDING "Install, update, rollback".

## v0.5.1 — 2026-11-23
Fixes from the first real run (T7):
- **Approve by typing `approve T7`** (or `อนุมัติ T7`) in chat. New `UserPromptSubmit` hook `approve_on_prompt` reacts only to human prompts, so an agent cannot approve. The agent tried to run `approve_plan.py` itself; `guard_plan` now blocks any Bash call that mentions `approve_plan` or `Approved-by`.
- **A plan cannot be approved with missing sections** (Goal, UI design, Dependencies, Files to change, Steps, Verification, Rollback) — checked by both the prompt hook and `approve_plan.py`.
- **Plans use facts from the repo now**: base sha from `origin/<default>` after fetch, tier and review from the profile, counts measured on that base (the T7 plan reused a stale base, branch and tier).
- Skill names its template path and lists the sections as a fallback; prefers allowed commands over `node -e` / `python -c`.
- Project sessions may read `~/UNO/uno` but not edit or write it (settings templates use `<home>`).
- After updating: in each onboarded project's `.claude/settings.local.json` add `Read(//<home>/UNO/uno/**)` to allow and `Edit(…)`, `Write(…)` of the same path to deny; remove any deny rule naming `approve_plan`.

## v0.5.0 — 2026-11-23
- **Full team of 8.** New agents: Alpha (`intake-triager`), Beta (`codebase-explorer`, read only), Delta (`test-writer`, test files only), Zeta (`release-manager`, `.uno/releases/` only, never tags or deploys), Eta (`incident-scribe`, `.uno/` only, never touches servers).
- **New skills close the SDLC loop:** `/core:intake` (request → spec in `.uno/specs/` → proposed tasks), `/core:release` (merged PRs → `.uno/releases/<version>.md` with deploy and rollback; owner tags and deploys), `/core:incident` (report → `.uno/incidents/` → proposed fix and regression test).
- `/core:work` calls Beta before planning and Delta for planned tests. Team roster in `references/team.md` shows what each member may edit.
- Not yet used on a real task: Alpha, Beta, Delta, Zeta, Eta.
- After updating: nothing to migrate.

## v0.4.3 — 2026-11-23
- **Plan gate on every task.** New hook `guard_plan`: no edit outside `.uno/` until `.uno/plans/<task-id>.md` is approved by the owner and unchanged since. The branch must carry the task id (`fix/T7-slug`).
- **Owner-only approval:** `scripts/approve_plan.py <task-id>` appends `Approved-by: <name> <time> sha256:<hash>`; run it with `!` inside Claude Code or in a terminal. Agents cannot write that line; changing the plan voids it.
- **UI is designed in the plan:** Gamma runs in `design` mode (read only) while the plan is written; its DESIGN PROPOSAL goes into the plan's "UI design" section, so the owner approves design and code together. After approval Gamma runs in `build` mode and stays inside that design.
- **The approved plan is the go-ahead.** `/core:work` runs end to end and stops only for decisions the plan did not make: plan approval, outside the plan, escalation. Anything that affects the plan (files, steps, packages, design, approach, acceptance, risk, rollback) is brought to the owner as a joint decision with options and a recommendation, then written into the plan and re-approved. Only details that leave the plan unchanged (names, test layout, fixing errors the change caused) are decided alone. Package installs still ask every time.
- **Fewer permission prompts:** settings templates `allow` read-only and task-branch commands (git status/diff/log/switch/cherry-pick/add/commit/push, gh pr, npm lint/test/build, tsc, vitest). `guard_git` and `guard_plan` still block the unsafe ones.
- Plan template `work/templates/plan.md` with rollback point, one commit per step and a rollback section.
- Known limit: edits made through Bash (redirection, `sed -i`) bypass the gate; `/core:work` forbids them and the audit log shows Bash commands.
- After updating: add the `allow` list from `settings.<tier>.json` to each onboarded project's `.claude/settings.local.json`. Tasks already in progress need a plan approved before the next edit.

## v0.4.2 — 2026-11-19
- **`guard_git` blocks checkout/switch to old branches** whose tree still tracks `.uno/` or `CLAUDE.md` while those are symlinks; the message tells the agent to cherry-pick onto a fresh branch. `/core:work` states the same rule.
- **No permission prompt for `.uno`:** settings templates add `additionalDirectories: ["<uno-data-dir>"]`; onboarding fills in the absolute `~/UNO/data/<project>` path.
- `THIRD_PARTY.md`: Ponytail listed under evaluation with its checks.
- After updating: add `"additionalDirectories": ["/Users/<you>/UNO/data/<project>"]` under `permissions` in each onboarded project's `.claude/settings.local.json`.

## v0.4.1 — 2026-11-18
- **Owner reviews alone by default.** New profile field `Review: self | second-reviewer`; onboarding proposes it from the repo's branch protection. PRs get `review: careful` (with which of 8 conditions apply) or `review: quick`.
- **UI and logic in one task.** Gamma is a step inside full mode; split a task only when it is too big to review (~300 lines or more than one screen/flow).
- **Project data in `~/UNO/data/<project>/`**, linked as `.uno`; `.git/info/exclude` uses `.uno` (no slash) so the symlink is ignored. Back it up locally; never push it.
- **Done log is a summary pointing to git** (branch, PR, merge commit); `/core:work` reads only the last 5 entries.
- Data check also blocks `.DS_Store` and `Thumbs.db`.
- After updating: for each onboarded project, move `.uno/` into `~/UNO/data/<project>/`, replace it with the symlink, change `.uno/` to `.uno` in `.git/info/exclude`, and add `Review: self` (or `second-reviewer`) to the profile header.

## v0.4.0 — 2026-11-17
- **Tiers work for any kind of project:** `open` · `internal` · `sensitive` replace `standard` · `clinical`. Hospital rules become one example of `sensitive`; project-specific display rules move to `.uno/project-profile.md`.
- **Always-on guards in every tier:** secrets unreadable, installs ask first (`settings.internal.json`, `settings.sensitive.json` replace the old templates).
- **Data check for this repo:** `.githooks/pre-commit` blocks commits carrying project names from the registry, extra terms from `.forbidden-terms`, foreign e-mails, 13-digit IDs or secret-like strings.
- `THIRD_PARTY.md`: review checklist and list of external plugins/skills.
- Scanner detects personal data beyond health (passport, tax ID, salary, card, bank account, employee ID).
- After updating: change `tier: clinical` → `sensitive` and `standard` → `internal` (or `open`) in `registry/projects.yaml`; run `git config core.hooksPath .githooks`.

## v0.3.0 — 2026-11-15
- **Personal mode is the default.** Onboarding no longer opens a setup PR. UNO files (`.uno/`, `CLAUDE.md`, `.claude/settings.local.json`) stay local through `.git/info/exclude`.
- Settings templates hold only `permissions`; no marketplace entries in projects.
- Install/update/rollback section in `ONBOARDING.md`.
- After updating: run the migration for projects onboarded with v0.1–v0.2 (move `.claude/settings.json` UNO entries to `settings.local.json`, exclude UNO files, remove them from shared branches).

## v0.2.3 — 2026-11-15
- Gamma (`ui-designer`) works for any project: design intent `match` / `refresh` / `new`, accessibility baseline, extra rules only for `clinical`.
- UI tasks that need logic are split into a logic task, then a UI task (`depends_on`).

## v0.2.2 — 2026-11-15
- `trace_agents` hook logs every skill and subagent call to `.uno/audit.log`.
- Gamma preloads `frontend-design` via `skills:` and reports `loaded` / `not loaded`.

## v0.2.1 — 2026-11-15
- Gamma (`ui-designer`) added; team roster Uno, Alpha…Eta in `references/team.md`, reserved names Theta, Iota, Kappa, Lambda.

## v0.2.0 — 2026-11-15
- `/core:work` with small/full modes and Superpowers mapping; `.uno/tasks.md`; Epsilon (`security-reviewer`); `guard_git` hook; scanner skips gitignored build output.

## v0.1.0 — 2026-11-14
- First release: portfolio-scan, onboard, new-project, refactor, `guard_zones` hook.
