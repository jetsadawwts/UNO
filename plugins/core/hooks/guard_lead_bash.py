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


def read_only(cmd):
    """None when Uno may run `cmd`; else a short reason (the first word)."""
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return "an unreadable command"
    if not parts:
        return None
    head = parts[0]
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
            what = read_only(cmd)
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
        else:
            print(f"UNO: Uno's Bash is read-only; {what} changes or runs something. Brief the member who "
                  "owns it: Mu (branch, commit, push, PR, builds), Delta (tests and checks), Iota (infra), "
                  "Kappa (database). Read-only git, gh pr view/list, ls, cat, grep, find and route.py/"
                  "ledger.py/task_queue.py/archive_tasks.py, and links.py apply/remove, which ask you first, are fine.", file=sys.stderr)
        return 2
    except Exception:
        import hook_log
        hook_log.crashed("guard_lead_bash", event)
        return 0


if __name__ == "__main__":
    sys.exit(main())
