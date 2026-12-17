# Subagent brief

Every subagent UNO starts gets these four parts. A brief missing any of them leads to duplicated work, wrong output, or a subagent wandering outside its task.

```
OBJECTIVE
One or two sentences: what to find or change, and why it matters for task <ID>.
In /core:work also: "Ledger item: L<n>" (or "-"), and the mode when the member has several.

OUTPUT FORMAT
Exactly what to return, e.g. "a list of file:line with one-line reason each",
"a unified diff plus the test command you ran and its result", "PASS/FAIL + findings table".

TOOLS AND SOURCES
Which tools to use and which to avoid, e.g. "read-only: Read, Grep, Glob, git log.
No edits. Do not run the app or touch real data."

BOUNDARIES
Files/folders in scope, what is out of scope, zones to respect, when to stop
(e.g. "stop after 20 files or when you find 3 call sites"), what to do if blocked.
```

Rules
- One subagent per independent piece of work. Do not split work that touches the same files.
- Prefer one agent when the work is sequential. Subagents cost several times more tokens.
- Subagents never merge, push to the default branch, or edit `.uno/zones`.

## Impact question (Beta, one per linked project)

Used by `/core:work` before the plan when `.uno/links.json` lists links. One brief per link, sent in parallel.

```
OBJECTIVE
Task <ID> (<title>) changes <one-line summary of the intended change and the files/APIs/data it touches here>.
Linked project: <other>, read-only worktree at <worktree> (pinned: <other>: origin/<default> @ <sha7>).
Answer both directions:
 1. Does this change break or affect anything in <other>? (callers, clients, shared types, schemas, routes, config keys, events, file formats that <other> uses from this project)
 2. Does this task need anything from <other> that does not exist there yet? (an endpoint, field, migration, version, flag)

OUTPUT FORMAT
RESULT: none | list | other side first
AFFECTED: one line per hit, `<path relative to the worktree>:<line> - why`, or "nothing"
NEEDED FIRST: what <other> must change before this task can work, or "nothing"
BREAKING: yes | no - yes when <other> stops working with the change as made
Say "none" only after you searched; list the terms you searched for.

TOOLS AND SOURCES
Read-only. Use Read on single files and Grep/Glob on NARROW subfolders of the worktree (for example <worktree>/src), never on the worktree root, and never Bash (no cd, rg, ls or git -C into the worktree). If a read is refused ("narrow the path or Read specific files") narrow the path or name files; do not look for another way. Search this project normally.

BOUNDARIES
Only <other>'s worktree and this project. The other side's forbidden/review files and secrets are not readable and not your business: if the answer depends on one, say "cannot check: <path>" in AFFECTED. Stop after 20 files or 3 distinct hits per subsystem. Never write anywhere in <other>; follow-up work is Uno's, not yours.
```

"other side first" means: the task cannot work, or would break <other>, until <other> changes first. Merely "<other> should adapt later" is `list`.
