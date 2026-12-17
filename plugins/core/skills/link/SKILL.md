---
name: link
description: Link two onboarded UNO projects that live in separate repos (or remove a link) — records the link in the registry, both projects' .claude/settings.local.json and the .uno/links.json cache, so each session can read (never write) the other repo. Use when the user says "link these projects", "web-portal works with his-api", "/core:link a b" or "/core:link --remove a b".
---

# Link: two onboarded projects → one two-way, read-only link

Usage: `/core:link <a> <b>` or `/core:link --remove <a> <b>` (order does not matter). To link, both projects must be in the registry with `onboarding: done` (to remove, being in the registry is enough); a project cannot link to itself. A link is a pair; it is not transitive (A–B and A–C do not link B–C).

`links.py` is in this plugin's `scripts/` folder, two levels up from this skill's base directory: `<plugin>` = the base directory without `/skills/link`. Run it exactly as `python3 "<plugin>/scripts/links.py" …`, one plain command per Bash call (no pipes, redirects or `;`). `plan` and `check` run without a prompt; `apply` and `remove` show a permission prompt. It finds the registry (`~/UNO/uno/registry/projects.yaml`) and each project's root and data folder by itself.

1. **Plan.** Run `python3 "<plugin>/scripts/links.py" plan <a> <b>` (for `--remove`, run `plan --remove <a> <b>`). It writes nothing and prints every change: the `linked:` line of both registry entries, the `additionalDirectories` entry and 1 write deny (Edit, which covers every editing tool) in both `.claude/settings.local.json`, and both `.uno/links.json` caches. If it refuses (unknown project, not onboarded, self-link), relay the reason and stop; offer `/core:onboard` for a project that is not onboarded. Removal needs only that both names are in the registry.
2. **Show and wait.** Show the plan to the owner in plain words: what each side will be able to read (the other repo, within that repo's own zones) and that neither side can write to the other. Mention that `linked:` also changes the registry in the UNO repo. **Stop for the owner's yes.** If `links.py check` has reported a one-sided link between these two, say that applying repairs it on both sides.
3. **Apply.** On yes, run `python3 "<plugin>/scripts/links.py" apply <a> <b>` (or `remove <a> <b>`). These two are not on UNO's auto-allow list on purpose: Claude Code shows its normal permission prompt, and the owner's approval of that prompt is the real yes. If the owner declines the prompt, stop. Running it twice changes nothing the second time. Removal takes out only the entries this command added; rules the owner added by hand stay.
4. **Tell the owner:** open new sessions in both projects, because settings are read at session start. Link files stay outside the shared repos (`.claude/settings.local.json` and `.uno` are already excluded). `python3 "<plugin>/scripts/links.py" check` lists one-sided links and stale caches at any time.

Never edit the registry, `settings.local.json` or `.uno/links.json` for a link by hand or with another tool: `links.py` keeps all three in step.
