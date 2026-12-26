# UNO project playbook (v0.5.56)

UNO is **JWT's personal tool**, not shared with the team. Its files live on this machine only: the plugin in `~/UNO/uno`, and per project `.uno/`, `CLAUDE.md` and `.claude/settings.local.json`, all kept out of shared repos through `.git/info/exclude`. Project data lives in `~/UNO/data/<project>/` (linked into each project as `.uno`): back it up locally, never push it. Review is `self` by default (you review your own PRs, guided by the `review: careful | quick` label); a repo that requires another approver is set to `second-reviewer`.

UNO is the **org layer**: which project, how risky, what agents may touch, how much autonomy. How a single task is coded is delegated to the [Superpowers](https://github.com/obra/superpowers) skills when they are installed; without them `/core:work` falls back to a built-in Plan → Act → Verify → Reflect loop.

The nine skills, by situation:

| Situation | Skill | First gate |
|---|---|---|
| Many existing projects, where to start? | `/core:portfolio-scan` | CTO confirms registry |
| One existing project | `/core:onboard` | owner approves project profile |
| Brand-new project | `/core:new-project` | CTO approves intent |
| A request, idea or bug report | `/core:intake` | owner changes a proposed task to `ready` |
| Do a task in an onboarded project | `/core:work <task-id>` | owner marks the task `ready` in `.uno/tasks.md`, then types `approve <task-id>` |
| Restructure code in an onboarded project | `/core:refactor` | Tech Lead approves ADR; characterization tests merged |
| Merged work is ready to ship | `/core:release` | owner reviews the release file, then tags and deploys |
| Users report a production problem | `/core:incident` | owner confirms the cause and sets the fix task to `ready` |
| Two onboarded projects work together | `/core:link <a> <b>` | owner says yes to the plan, then Claude Code's permission prompt |

The rest of this file covers legacy onboarding, the dashboard, linked projects and Local AI. See each skill's `SKILL.md` for the others.

## Flow

```
portfolio-scan  →  registry (human)  →  onboard, per project, wave by wave
                                          0 registry check
                                          1 discovery (read-only)
                                          2 human review gate   ← stop until approved
                                          3 setup PR (CLAUDE.md, zones, settings)
                                          4 baseline
                                          5 first L1 tasks → .uno/tasks.md
                                                       ↓
                                    /core:work T1, T2, …  (one branch + one PR per task)
                                       small mode: plan → change → verify → PR
                                       full mode:  brainstorm → plan → worktree → subagents
                                                   → 2-stage review → verify → PR
                                                       ↓
                                    human reviews PR (security-reviewer verdict for review zones)
                                                       ↓
                       /core:release (owner tags, deploys)  →  /core:incident if users report a problem
```

Around this flow:

- **Intake:** `/core:intake "<request>"` writes a spec to `.uno/specs/` and adds `proposed` tasks; you set one to `ready`.
- **Model per member (v0.5.53):** in the dashboard, Settings → Team, pick Auto, inherit, Opus, Sonnet or Haiku for each of the 12 members (Google Authenticator unlock needed; set it up once with `uno-report --setup-auth`). The `guard_model` hook enforces the pin on every member call, so a save applies to the next call. Pins are in `~/UNO/data/team-models.json`.
- **Local AI (v0.5.55):** in the same place a member can be put on an Ollama model (`<Name> (<model>)`) with a Claude fallback. Do the "Local AI" setup below first; the change applies the next time you start `uno`.
- **Linked projects (v0.5.54):** when a project works with another one, `/core:link` makes each side able to read (never write) the other. `/core:work` then checks cross-project impact before planning.

### The short way: `/core:go` (v0.6.0, on trial next to `/core:work`)

```
Uno: one-page plan (goal, measure, stop) → you: approve T7 → Worker(s): test, build → a new Worker: verify
  → Advisor: reviews the whole branch once → close.py passes → Uno: draft PR → you merge
```
3 calls for a small task, 5 for a normal one, 6–8 for a critical one. `.uno/NOTES.md` is loaded when a session starts, resumes or was compacted. A task stays on the way it was started with. Design: `docs/superpowers/specs/2026-12-26-simple-flow-design.md`.

## Loops

| Loop | Runs | Stop condition | Human decides |
|---|---|---|---|
| Task | each `/core:work` | acceptance check passes, or 3 failed attempts → `escalated` | merge |
| Project | after each merge | backlog empty or baseline target met | which tasks become `ready`; L1 → L2 after 2 sprints without escalations |
| Portfolio | monthly `/core:portfolio-scan` | — | registry: tier, wave, autonomy |
| Org | after each project onboarding | — | fold `Corrections` and `UNO gaps` into the skills; tag a release |

## Files

| Path | What |
|---|---|
| `plugins/core/skills/portfolio-scan/` | scans a folder of repos → `.uno/inventory.md` with suggested tier and wave |
| `plugins/core/skills/onboard/` | per-project onboarding skill + templates |
| `plugins/core/skills/new-project/` | greenfield flow + templates: intent, ADR, CLAUDE.md, settings (internal / sensitive) |
| `plugins/core/skills/intake/` | request → spec → proposed tasks (Beta, Alpha; Lambda for an ADR); spec template |
| `plugins/core/skills/release/` | Zeta collects merged PRs into `.uno/releases/<version>.md`; the owner tags and deploys |
| `plugins/core/skills/incident/` | Eta writes `.uno/incidents/` and proposes a fix task and a regression test |
| `plugins/core/skills/link/` | `/core:link`: link or unlink two projects through `scripts/links.py` |
| `plugins/core/skills/work/` | run one task: mode choice, branch rules, Superpowers mapping, `tasks.md` template, subagent brief |
| `plugins/core/skills/refactor/` | behaviour-preserving refactor flow + ADR and plan templates |
| `plugins/core/skills/work/references/team.md` | team roster: Uno + Alpha…Mu, their codes, jobs and status (Uno plans and delegates; Mu writes the code) |
| `plugins/core/agents/security-reviewer.md` | **Epsilon** — read-only subagent: patient data, secrets, auth review of a diff |
| `plugins/core/agents/ui-designer.md` | **Gamma** — UI design for any project: frontend-design for direction, design intent match/refresh/new, accessibility baseline, extra rules for `sensitive` tier |
| `plugins/core/hooks/guard_zones.py` | blocks agent edits in forbidden zones and, since v0.5.22, Uno's own edits outside UNO's files (it delegates); logs every edit to `.uno/audit.log` with who made it (`uno` or the member's agent type) |
| `plugins/core/hooks/trace_heartbeat.py` | keeps what each session and, since v0.5.22, each subagent is doing now in `.uno/heartbeat/<session>.json` and `<session>.<agent_id>.json` (time, session id, state, tool and agent names, task id from the branch name, plugin version; no commands, paths or content), for the dashboard's team activity; since v0.5.22 also appends each subagent's start, tools and stop to `.uno/office.log` (names only) for the Office tab's hand-off timeline |
| `plugins/core/hooks/trace_agents.py` | records every skill and subagent call (UNO, Superpowers, Gamma, Epsilon) to `.uno/audit.log`, so you can see afterwards which flow a task followed |
| `plugins/core/hooks/guard_git.py` | blocks commit/merge on the default branch, pushes to it, and plain force push |
| `plugins/core/hooks/guard_plan.py` | no code edit without a plan the owner approved; package installs only if listed under the plan's Dependencies |
| `plugins/core/hooks/guard_secrets.py` | blocks Bash reads of files the `Read(...)` deny rules protect, and any read of `~/UNO/data/.auth` |
| `plugins/core/hooks/guard_infra.py`, `guard_danger.py`, `guard_browser.py` | infrastructure only on local targets; deletes keep a copy in `.uno/trash/` and system paths are blocked; browsers open only local and approved preview hosts |
| `plugins/core/hooks/guard_lead_bash.py` | Uno runs one plain read-only command per call |
| `plugins/core/hooks/guard_model.py` | enforces the model pinned per member in `team-models.json` (and the Local AI rules) on every `Task` / `Agent` call |
| `plugins/core/hooks/guard_links.py` | linked repos are read-only here and keep their own zones |
| `plugins/core/hooks/trace_tokens.py`, `trace_session.py` | token counts per stop to `.uno/tokens.log` (numbers only); session start and end to `audit.log` |
| `plugins/core/hooks/hook_log.py` | shared by the hooks (v0.5.63): one `hook-error` line in `audit.log` when a hook crashes (type and place only), and `guard_plan`'s refusals in Bash; the dashboard shows both |
| `plugins/core/hooks/hint_session.py` | tells the owner, not the model, when a chat passes 150k tokens and every 100k after that (v0.5.64) |
| `plugins/core/hooks/approve_on_prompt.py`, `allow_uno_scripts.py` | records `approve <task-id>` from the owner's chat message (with the backend); auto-allows UNO's own scripts when run in the exact allowed form (never `links.py apply` or `remove`) |
| `plugins/core/hooks/hooks.json`, `member_scopes.json` | which hook runs on which event; which member may write what |
| `plugins/core/scripts/` | `route.py`, `ledger.py`, `task_queue.py`, `archive_tasks.py`, `doc_capture.py`, `screen_plan.py`, `screen_steps.py`, `doc_check.py`, `team_models.py`, `local_ai.py`, `links.py`, `link_task.py` (helpers `uno_routing.py`) |
| `scripts/` | `approve_plan.py`, `check_no_company_data.py`, `acceptance_report.py`, `smoke_test.sh`, `make_sandbox.sh` |
| `tools/uno-report/` | the dashboard and manual (`uno-report --serve`): see its `ARCHITECTURE.md` and `SECURITY.md` |
| `docs/local-ai/litellm.example.yaml` | example LiteLLM config for Local AI |
| `registry/projects.example.yaml` | shape of the project registry (tier, wave, owner, autonomy) |

## Week-by-week

| When | Do | Who decides |
|---|---|---|
| Week 1 | Run `portfolio-scan`, fill `registry/projects.yaml` | CTO |
| Week 2–3 | Onboard 1–2 wave-1 projects end to end; note what the skill got wrong | Project owners |
| Week 4 | Fix the onboard skill and templates from those lessons; tag a UNO release | Platform owner |
| Week 5+ | Wave 2 (sensitive), one project at a time; Security joins the review gate | CTO + Security |
| Ongoing | Wave 3 only when work arrives on that project | — |

## Usage

```
/core:portfolio-scan ~/work/projects
/core:onboard            # run inside one project
/core:work T3            # run one task from .uno/tasks.md
approve T3                                         # type in chat to approve the plan UNO shows (owner only)
/core:intake "users want IPD report as PDF"       # request → spec → proposed tasks
/core:release                                      # release notes + rollback; you tag and deploy
/core:incident "Thai text broken in PDF at site A" # incident record → fix + test tasks
/core:link web-portal his-api                      # two projects read (never write) each other
/core:link --remove web-portal his-api             # unlink
uno-report --serve                                 # dashboard + manual at http://localhost:8765 (this Mac only)
uno-report --setup-auth                            # once, in Terminal: pair Google Authenticator for Settings
```

## Tiers (every kind of project)

| Tier | Use for | Extra rules on top of the always-on guards |
|---|---|---|
| `open` | your own or open-source code, no company or personal data | none; L3 allowed; UNO files may be committed if the repo is yours |
| `internal` | company or client code without personal data | UNO files stay local; risk-based review label; up to L3 |
| `sensitive` | personal or regulated data: health, identity, finance, HR, children | Epsilon on every PR; UI tasks count as review zone; always `review: careful`; max L2 |

**Always-on guards, every tier** (10 `guard_*` hooks): secrets cannot be read (`.env`, `*.ini`, `*.pem`, `*.key`, credentials), installs ask first, `guard_zones`, `guard_git`, `guard_plan`, `guard_infra`, `guard_danger`, `guard_browser`, `guard_lead_bash`, `guard_model`, `guard_links` (only when a project is linked), `trace_agents`, third-party plugins listed in `THIRD_PARTY.md`, and this repo refuses commits that carry company or personal data (`scripts/check_no_company_data.py`).

Project-specific display rules (e.g. how a hospital number or an amount must look) live in that project's `.uno/project-profile.md`, not in the skills.

## Install, update and rollback

**After cloning or `git init`:** run `git config core.hooksPath .githooks` once so the data check runs on every commit.

**Install once:** from GitHub, at user scope (the commands are under "One installed UNO for daily use" below). Superpowers is installed separately from its own marketplace; note its version in `CHANGELOG.md` when you test with it.

**Nothing updates by itself.** Claude Code uses the copy made at install time. A change in `~/UNO/uno` reaches your sessions only when it is committed and pushed and you run `claude plugin marketplace update uno && claude plugin update core@uno`. Read `CHANGELOG.md` before you do.

**Versioning:** `~/UNO/uno` is a private git repo. Every change bumps `plugins/core/.claude-plugin/plugin.json`, adds a `CHANGELOG.md` entry, and gets a tag `vX.Y.Z`.

**Rollback:** as in "One installed UNO for daily use": `git revert <commit>` in `~/UNO/uno`, push, then update the plugin. To test an older tag without touching the installed plugin, `git checkout vX.Y.Z` and start `claude --plugin-dir ~/UNO/uno/plugins/core`. Project files (`.uno/`) are not touched by a rollback.

**Third-party plugins (Superpowers, frontend-design):** check in `/plugin` whether their marketplace auto-updates; turn it off if you want to update only on purpose. To roll one back, uninstall and reinstall the version you noted, if its marketplace offers it.

## Dashboard and manual (v0.5.56)

`uno-report --serve` shows a local page at `http://localhost:8765` (this Mac only; install with `cargo install --path ~/UNO/uno/tools/uno-report --force --locked`). Tabs: Dashboard (needs-you list, queue across projects, project cards; a linked project shows "Works with ..."), Office, Manual and Settings. After a plugin or dashboard update, reinstall it and restart `uno-report --serve`.

The **Manual** tab has a side menu. On top is "What do you want to do?": seven common jobs, each with numbered steps and a link to its topic. Below are nine topics (Getting started, Commands, AI team, Local AI, Linked projects, Dashboard, Install & update, Security, Troubleshooting); one panel shows at a time, and the longer parts open with ▸. The search box dims menu items that do not match (Thai works). The open item and open sections survive a live refresh and are remembered in the browser. On a narrow screen (720 px or less) the menu becomes one drop-down. The text comes from `~/UNO/data/manual.md` and `manual.th.md`: `## What do you want to do?` (`## อยากทำอะไร?`) holds the jobs (`### Name {#job-id}`); every other `## Title {#id}` is a topic; ids use `a-z0-9-` and are the same in both files.

**Settings** shows everything without a login. Changing anything (projects, Preview hosts, zones, team models, Local AI fallback, auto-lock) needs the Google Authenticator unlock. Each save keeps a `.bak` of the old file and one line in `~/UNO/data/settings-history.log`. The Manual and Settings tabs make no network calls; see `tools/uno-report/SECURITY.md`.

## Linking projects (v0.5.54)

Two onboarded projects in separate repos can be linked, for example a portal and the API it calls.

1. Onboard both (`/core:onboard`). At the end of discovery it asks whether the project works with another one.
2. In Claude Code run `/core:link <a> <b>`. It shows the plan (the `linked:` lines in the registry, `.claude/settings.local.json` in both projects, the `.uno/links.json` caches) and waits for your yes; then `links.py apply` shows Claude Code's permission prompt, which is the real approval.
3. **Open new sessions in both projects.** Settings are read when a session starts.

What it gives: each session can read the other repo, within that repo's own zones (its `[forbidden]` files, secrets and `.git` stay closed; its `[review]` files are readable at every tier; `ls` (without -R) and one-level Glob can list its folders, but `ls -R`, `find`, deeper Glob and Grep on a folder that holds forbidden files or `.git` are still denied, so look at a subfolder such as `src/`; of its data folder only `tasks.md` and `project-profile.md`). Neither side can write to the other (one deny rule `Edit(//<root>/**)` per linked root in `.claude/settings.local.json`; it covers Write, MultiEdit and NotebookEdit too). If you linked before and Claude Code warns about deny rules that never match, re-run `/core:link <a> <b>` to drop the three old ones. `/core:work` checks cross-project impact before planning and can hand a follow-up to the other side as a `proposed` task (`link_task.py`), linked by `depends_on: <project>:T<n>`.

How to read a linked repo: Read for single files, Grep/Glob on narrow subfolders (for example `src/`). In Bash, a command that names a linked path may only be read-only (`cat head tail less more grep egrep fgrep rg ls wc file stat diff cmp find`, piped into `head tail wc sort uniq cut tr less more`); anything else in the same command, any redirect into it, and any command run from inside it (`cd` into it, `git -C`) is denied as a write. Over-denials such as `cp ../linked/README ./x`, `git diff --no-index ../linked/…` or `timeout 5 cat ../linked/x`: use the Read tool. The link record (`.uno/links.json`, `.uno/linked-worktrees/`, the `.uno` link) can only be changed through `/core:link`. The read-only worktree used by `/core:work` runs none of the other repo's git hooks or filters. Remove a link with `/core:link --remove <a> <b>`; `python3 .../links.py check` lists one-sided links and stale caches.

## Known limits

- Patient-data detection is keyword based; treat it as a hint.
- `guard_zones` covers Claude's file edit tools. A shell command can still write files, so also deny risky shell commands in `.claude/settings.local.json` permissions for every project.
- The scanner reads source only up to 512 KB per file and skips vendored folders and top-level folders listed in `.gitignore`.
- The onboard ignore check (v0.5.46) reports; it does not block commits and does not scan file contents for secrets. Use a secret scanner for that.
- `guard_git` reads simple command shapes. Aliases, scripts or `sh -c "..."` can get around it; branch protection on the remote is the real control.
- `ui-designer` preloads Anthropic's `frontend-design` skill via `skills:` and reports `loaded` / `not loaded`. Plugin agents preloading skills has had bugs in some Claude Code versions; check the report line. The skill is used only if it is installed (`/plugin install frontend-design@claude-plugins-official`). Enable it per project.
- `guard_model` (v0.5.53) and the Team pins are enforced by a hook on the Agent tool; an agent running as you can still edit `team-models.json` directly. The dashboard shows a member on the wrong model as a Needs-you item.
- The dashboard serves this Mac only (127.0.0.1). Settings can be changed only when the data and plugin folders are the default `~/UNO/data` and `~/UNO/uno`; otherwise it stays read-only.
- `guard_links` (v0.5.54) cannot see a path a program builds at run time, or scripts that read beyond their arguments; a path in a shell variable, `$(...)`, `eval` or a `bash -c` string is seen only where it is spelled out. Wrappers (`timeout`, `nice`, `env`, `sudo`, …) are not unwrapped, so they are denied next to a linked path. It is a second layer next to the deny rules `/core:link` writes.
- Superpowers is a third-party project; its skill names may change. `/core:work` falls back to the built-in loop if a skill is missing.

## One installed UNO for daily use

Since v0.5.40, real work uses only the `core@uno` plugin installed from GitHub, in Terminal and in the Claude app's Code tab alike. Edits in `~/UNO/uno` reach real work only after they are committed (tests pass), pushed and the plugin is updated.

```bash
# once (user scope)
claude plugin marketplace add https://<github-user>@github.com/jetsadawwts/UNO.git   # your GitHub user, so the keychain picks the right account
claude plugin install core@uno
# daily
cd ~/UNO/projects/<project> && claude          # or the Claude app: Code tab, open the project folder
# move to a new release (after it is committed and pushed)
claude plugin marketplace update uno && claude plugin update core@uno
# roll back: git revert <commit> in ~/UNO/uno, push, then update the plugin as above
```
`approve_plan.py` and the data folder paths do not change. The old `~/UNO/uno-stable` worktree is no longer used.

## Local AI (v0.5.55)

In the normal `uno` command you can put chosen team members on a model that runs on your own Ollama server, shown as `<Name> (<ollama model>)` (for example `Elysium (qwen4:35b-a3b)`). A LiteLLM gateway on this Mac sits between Claude Code and both Anthropic and Ollama, and a launcher script runs before `claude` on every `uno`. The separate Ollama command of earlier versions is gone; the move is described in the v0.5.55 entry of `CHANGELOG.md`.

**Risk, in plain words.** The Ollama server (`http://<your-ollama-host>:11434` below) stays on public HTTP: no VPN, no IP limit, no TLS. Anyone who knows the address can use the server, and everything sent to it is unencrypted, including the code and prompts that go to Local AI members. Ollama's API has no login, so anyone who knows the address can also replace or delete the models on it (for example put a model with a hostile system prompt under the same name), and anyone on the network path can change the answers in transit. Local AI members can edit files and run commands on this Mac, so treat their output as untrusted code: that is why Zeta forces careful review when a Local AI member changed files (condition 11). Keep the address private (it is not in this repo), and do not give Local AI members work you would not send over an open line.

**What stays local, and what does not.** Only the members you pick in Settings → Team send their model calls to Ollama. Uno itself and every other member still call Anthropic, so your code is still sent to Anthropic. Local AI does not make a session private.

**Install** (once, on the Mac that runs `uno`):
```bash
pipx install 'litellm[proxy]'
pipx inject litellm a2a-sdk          # fixes "TypeError: NoneType takes no arguments" at start-up
mkdir -p ~/UNO/litellm && cd ~/UNO/litellm
(umask 077; printf 'sk-%s\n' "$(openssl rand -hex 24)" > master.key)   # master key: a private file, never pasted anywhere
cp ~/UNO/uno/docs/local-ai/litellm.example.yaml ~/UNO/litellm/config.yaml   # then edit it for your models
OLLAMA_BASE=http://<your-ollama-host>:11434 LITELLM_MASTER_KEY="$(cat ~/UNO/litellm/master.key)" \
  litellm --config ~/UNO/litellm/config.yaml --host 127.0.0.1 --port 4000
```
Each `model_name` in the config is a codename UNO shows and stores (`local:<Name>`); it must not start with `claude` and must not be `opus`, `sonnet` or `haiku`. Set `supports_function_calling: true` only for models that passed the tool test below. "ERROR" lines about the UI path at start-up are harmless.

**The `uno` function** (replaces the old shell functions in `~/.zshrc`; delete the old Ollama function and its `export` line, see `CHANGELOG.md`):
```bash
uno() {
  local p e
  p="$(python3 -c 'import json,os; e=json.load(open(os.path.expanduser("~/.claude/plugins/installed_plugins.json")))["plugins"]["core@uno"]; print(e[0]["installPath"])')"
  e="$(python3 "$p/scripts/local_ai.py" launch)"
  ( eval "$e"; claude "$@" )
}
export UNO_LOCAL_AI_URL=http://127.0.0.1:4000
```
With `UNO_LOCAL_AI_URL` unset, nothing is probed; the models from Settings are still loaded (v0.5.61), and if an earlier `uno` start used Local AI, the launcher puts the other agent files back to their original model. So to turn Local AI off, remove the `export UNO_LOCAL_AI_URL` line, open a new terminal and start `uno` once.

**What the launcher does on each `uno`** (`plugins/core/scripts/local_ai.py launch`):
- Reads the master key from `~/UNO/litellm/master.key`. It must be a regular file owned by you, mode 0600, not a symlink; otherwise Local AI counts as down and it warns. The launcher never writes the key to a log, the state file or its warnings. It is in the session's environment (`ANTHROPIC_CUSTOM_HEADERS`), so every tool, hook and MCP process of a `uno` session can read it: do not run `env` or print the environment in a `uno` session.
- Probes `<url>/health/liveliness`, then `<url>/model/info` (2 seconds each) with the key and writes `~/UNO/data/local-ai-state.json` (up or down, the models, their tool support).
- Rewrites only the `model:` line of the installed plugin's agent files. A member set to Opus, Sonnet or Haiku in Settings → Team gets that alias, also when Local AI is off (v0.5.61), and is named in one more export, `UNO_TEAM_PINS`, so the `guard_model` hook accepts a call without `model`. A Local AI member gets its Local AI name when LiteLLM is up and the fallback when it is down (Settings → Team picks the fallback: Sonnet by default, Opus, Haiku or the main model); members on Auto or inherit get their original line back. When LiteLLM is up but a pinned model is not in its list (renamed or removed in `config.yaml`) or cannot use tools, that member gets the fallback too, with one warning that names the member and the model. On any error it restores the originals, warns and still starts `uno`.
- When up, prints three exports: `ANTHROPIC_BASE_URL`, `ANTHROPIC_CUSTOM_HEADERS` (the key header) and `CLAUDE_CODE_MAX_CONTEXT_TOKENS` (`context_tokens` in `team-models.json`, default 65536, range 16384 to 262144).
- In a `uno` session through Local AI, Uno calls Local AI members without `model:`. The agent files are shared by every session, so in any other session (the Claude app's Code tab, a plain `claude`) Uno passes the fallback alias and the `guard_model` hook requires it; pinned members then run on the fallback. Each plan carries a `- Local AI: ...` line. A plan approved in such a session records `backend:local-ai`; the dashboard does not count that as a local approval.

**Models tested on 17 Dec 2026** (read a file, write an upper-case copy):

| Name | Model | Result |
| --- | --- | --- |
| Transcendence | `gemma4:26b` | Usable |
| Elysium | `qwen4:35b-a3b` | Usable |
| Genesis | `deepseek-r1:32b` | Listed, not selectable: wrote tool calls as text and reported done with no file |
| Aether | `llama3.3:70b-instruct-q2_K` | Listed, not selectable: over 3 minutes |

If Ollama is down while LiteLLM is up, LiteLLM's own fallback answers with Claude Sonnet. A pinned name that LiteLLM no longer lists has no fallback entry there, so the launcher writes UNO's fallback for it instead (see above).

**Testing a change before it is pushed.** The launcher edits only the installed plugin copy. A session started with `claude --plugin-dir ~/UNO/uno/plugins/core` gets the exports but not the Local AI model pins, so Local AI members run on their original models there.

**Troubleshooting:** `TypeError: NoneType takes no arguments` at LiteLLM start means `pipx inject litellm a2a-sdk` is missing. "Config file not found" means the config is not at `~/UNO/litellm/config.yaml`. A "Local AI unavailable" warning at `uno` start means LiteLLM is not running, `UNO_LOCAL_AI_URL` is wrong, or the key file is missing or not mode 0600.

**After updating anything:** `sh ~/UNO/uno/scripts/smoke_test.sh ~/UNO/projects/<project> local-ai`.
