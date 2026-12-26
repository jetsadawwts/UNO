#!/usr/bin/env python3
"""PreToolUse hook for Bash: Uno runs one plain command per call.

Applies only in onboarded projects (`.uno/zones` exists) and only to the main session (Uno);
subagents are not affected. Blocks, outside single quotes: `;` `&` (so `&&`, `&`) `|` (so `||`,
pipes) `>` `<` (redirects), a newline, backticks or `$(` (also inside double quotes), and a
leading `VAR=value` assignment. Chained or scripted commands make Claude Code ask the owner even
when each part is allowed, and phase 4 of the flow redesign makes Uno's Bash read-only.
Since v0.5.31 (phase 4) Uno's Bash is also read-only: only the commands in `read_only()` pass
(read-only git and gh, ls/cat/head/tail/wc/grep/find, pwd/date, and this plugin's route.py/ledger.py/task_queue.py/archive_tasks.py).
Also passes `python3 <this plugin>/scripts/links.py apply|remove <a> <b>` (exactly two project names, no flags;
`allow_uno_scripts.links_change_ok`): it is not auto-allowed, so Claude Code's permission prompt, the owner's real yes,
still appears.
`UNO_LEAD_BASH=allow` turns this off. Logs the rule, never the command. Never blocks on its own bug.
Added in v0.5.29 (dry-run fix 7).
"""
import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone

ASSIGN = re.compile(r"\s*[A-Za-z_][A-Za-z0-9_]*=")


def shell_syntax(cmd):
    """The first piece of shell syntax outside single quotes, or None."""
    quote = None
    i = 0
    while i < len(cmd):
        c = cmd[i]
        if quote == "'":
            if c == "'":
                quote = None
        elif c == "\\" and quote != "'":
            i += 2
            continue
        elif c == "`" or cmd.startswith("$(", i):
            return "command substitution"
        elif quote == '"':
            if c == '"':
                quote = None
        elif c in "'\"":
            quote = c
        elif c in ";&|<>":
            return {";": "';'", "&": "'&'", "|": "a pipe or '||'", "<": "a redirect", ">": "a redirect"}[c]
        elif c in "\n\r":
            return "a second line"
        i += 1
    if ASSIGN.match(cmd):
        return "a variable assignment"
    return None


GIT_READ = {"status", "log", "diff", "show", "rev-parse", "ls-files", "ls-tree", "symbolic-ref",
            "merge-base", "blame", "describe"}
GH_PR_READ = {"view", "list", "checks", "diff"}
SHELL_READ = {"ls", "cat", "head", "tail", "wc", "grep", "pwd", "date", "find"}
FIND_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
BRANCH_QUERY = {"--contains", "--no-contains", "--merged", "--no-merged", "--points-at"}
BRANCH_FLAGS = {"--list", "-l", "--show-current", "-a", "-r", "-v", "-vv", "--all", "--remotes"}


BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}\Z")


def go_step(parts, root):
    """v0.6.0: what Uno itself runs in /core:go, so that no helper is started for it. None = fine, "" = not such a
    command, else why not. A branch only for an approved go plan; a push and a draft PR only when close.py passed the
    last commit. The default branch, a force push and a merge stay out (guard_git and the settings refuse them too)."""
    if parts == ["git", "fetch", "origin"]:
        return None
    switch, push = parts[:2] == ["git", "switch"], parts[:2] == ["git", "push"]
    pr = parts[:3] == ["gh", "pr", "create"]
    if not (switch or push or pr):
        return ""
    import guard_git
    import guard_plan
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "scripts"))
    import go_plan
    default = guard_git.default_branch(root)
    if switch:
        rest = parts[2:]
        name = rest[1] if len(rest) == 4 and rest[0] == "-c" else rest[0] if len(rest) == 1 else ""
        if len(rest) == 4 and rest[2:] != ["--no-track", f"origin/{default}"]:
            return f"use `git switch -c <type>/<task>-<name> --no-track origin/{default}`"
    else:
        name = guard_plan.branch(root)
    m = guard_plan.TASK_RE.search(name) if BRANCH.match(name) and name != default else None
    if not m:
        return "" if switch and name != default else "the branch carries no task id"
    task = m.group(1).upper()
    plan = os.path.join(root, ".uno", "plans", f"{task}.md")
    status = guard_plan.approval_status(plan)
    if status == "missing" or not go_plan.is_go(open(plan, encoding="utf-8").read()):
        return ""  # a task of /core:work: Mu does this
    if status:
        return f"the plan for {task} is {status}"
    if switch:
        return "commit or remove the changed files first" if guard_git.git(root, "status", "--porcelain", "--untracked-files=no") else None
    if push and parts[2:] != ["-u", "origin", name]:
        return f"use `git push -u origin {name}`"
    if pr:
        flags = parts[3:]
        opts = dict(zip(flags[1::2], flags[2::2]))
        body = os.path.realpath(os.path.join(root, opts.get("--body-file", "")))
        if flags[:1] != ["--draft"] or len(flags) != 7 or set(opts) != {"--base", "--title", "--body-file"} or opts["--base"] != default \
                or not guard_plan.inside(body, os.path.join(root, ".uno", "evidence", task)):
            return f"use `gh pr create --draft --base {default} --title \"…\" --body-file .uno/evidence/{task}/pr.md`"
    try:
        with open(os.path.join(root, ".uno", "evidence", task, "go-close.json"), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        doc = {}
    if doc.get("commit") != guard_git.git(root, "rev-parse", "HEAD") or doc.get("result") not in ("pass", "pass-with-reasons"):
        return f"close.py has not passed the last commit: run `close.py close --task {task}`"
    return None


def read_only(cmd, root=None):
    """None when Uno may run `cmd`; else a short reason (the first word)."""
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return "an unreadable command"
    if not parts:
        return None
    head = parts[0]
    if root:
        own = go_step(parts, root)
        if own is None:
            return None
        if own:
            return "GO:" + own
    if head == "git":
        sub = parts[1] if len(parts) > 1 else ""
        if sub == "-C":
            return "`git -C` (you are in the project already)"
        if sub in GIT_READ:
            if sub == "diff":
                for a in parts[2:]:
                    if a.startswith("--output") and not a.split("=", 1)[-1].startswith(".uno/tasks/"):
                        return "`git diff --output` outside .uno/tasks/"
            return None
        if sub == "branch":
            rest = parts[2:]
            if len(rest) == 2 and rest[0] in BRANCH_QUERY and not rest[1].startswith("-"):
                return None  # e.g. git branch --contains <sha> (v0.5.38)
            flags = [a for a in parts[2:] if a.startswith("-")]
            names = [a for a in parts[2:] if not a.startswith("-")]
            if all(f in BRANCH_FLAGS for f in flags) and (not names or "--list" in flags or "-l" in flags):
                return None
        if sub == "remote" and parts[2:3] in (["get-url"], ["-v"]):
            return None
        return f"`git {sub}`"
    if head == "gh":
        if parts[1:2] == ["pr"] and len(parts) > 2 and parts[2] in GH_PR_READ:
            return None
        return f"`gh {' '.join(parts[1:3])}`"
    if head in SHELL_READ:
        if head == "find" and any(a in FIND_ACTIONS for a in parts[1:]):
            return "`find` with an action"
        return None
    if head == "python3":
        try:
            sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
            from allow_uno_scripts import allowed, links_change_ok
            root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
            if allowed(cmd, root) or links_change_ok(cmd, root):
                return None
        except Exception:
            pass
    return f"`{head}`"


def project_root(event):
    return os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()


def main():
    event = None
    try:
        event = json.load(sys.stdin)
        if event.get("tool_name") != "Bash" or event.get("agent_id"):
            return 0
        if os.environ.get("UNO_LEAD_BASH", "") == "allow":
            return 0
        root = project_root(event)
        if not os.path.isfile(os.path.join(root, ".uno", "zones")):
            return 0
        cmd = (event.get("tool_input") or {}).get("command") or ""
        why = shell_syntax(cmd)
        rule = "lead-one-command"
        if not why:
            what = read_only(cmd, root)
            if not what:
                return 0
            rule = "lead-read-only"
        try:
            with open(os.path.join(root, ".uno", "audit.log"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                     "session": event.get("session_id"), "name": "uno", "tool": "Bash",
                                     "action": "blocked", "rule": rule}) + "\n")
        except OSError:
            pass
        if rule == "lead-one-command":
            print(f"UNO: Uno runs one plain command per Bash call; this one has {why}. Split it into "
                  "separate calls, read long output with the Read or Grep tools, and leave anything "
                  "scripted to a member (Mu, Delta).", file=sys.stderr)
        elif what.startswith("GO:"):
            print(f"UNO: not yet: {what[3:]}.", file=sys.stderr)
        else:
            print(f"UNO: Uno's Bash is read-only; {what} changes or runs something. Brief the member who "
                  "owns it: Mu (branch, commit, push, PR, builds), Delta (tests and checks), Iota (infra), "
                  "Kappa (database). Read-only git, gh pr view/list, ls, cat, grep, find and route.py/"
                  "ledger.py/task_queue.py/archive_tasks.py/close.py/notes.py, and links.py apply/remove, which ask you first, are fine.", file=sys.stderr)
        return 2
    except Exception:
        import hook_log
        hook_log.crashed("guard_lead_bash", event)
        return 0


if __name__ == "__main__":
    sys.exit(main())
