---
name: release
description: Prepare a release for an onboarded UNO project — Zeta (release-manager) collects merged PRs since the last tag and writes release notes, deploy steps and a rollback plan to .uno/releases/. The owner tags and deploys. Use when the user says "prepare a release", "what's in the next release", "/core:release".
---

# Release: merged work → release file → owner deploys

UNO never tags, pushes tags or deploys. This skill only writes `.uno/releases/<version>.md`.

1. `git fetch origin --tags`, then call Zeta (`release-manager`) with the default branch and the profile's deploy notes (`.uno/project-profile.md` §3).
2. Show Zeta's summary: version, changes, flags, what a redeploy would not undo.
3. **Stop for the owner**: they review the file, then tag and deploy themselves. If any flag needs a decision (a merge without Epsilon PASS, an irreversible step), present it as a joint decision with options.
4. If the release changes what users or operators do (screens, commands, settings, deploy steps) and the docs were not updated in those tasks, propose a `docs` task in `.uno/tasks.md` (status `proposed`) for Theta (`doc-writer`), listing the docs to update and the release file as its source.
5. After the owner reports the deploy, add `Deployed: <date, where>` to the release file.

If `.uno/links.json` lists links, tell Zeta to check the merged PRs and tasks for cross-project impact (a PR text with a merge order, `depends_on` entries like `<project>:T<n>`, tasks created for the other side by `link_task.py`). Zeta adds a short "Pairing" note to the release file: which linked project must be released first or together, and which follow-up task ids it waits for. Only read what is already in this project's own `.uno/`; the other project is released from its own session.

Template: `templates/release.md`.
