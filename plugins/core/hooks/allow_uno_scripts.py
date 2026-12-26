#!/usr/bin/env python3
"""PreToolUse hook for Bash: run UNO's own routing scripts without a permission prompt.

Allows a command only when it is exactly
    python3 "<this plugin>/scripts/route.py" <plain arguments>
or the same with ledger.py or task_queue.py (v0.5.48, read-only) or team_models.py (v0.5.53, read-only) or links.py
(v0.5.54: `plan`, `check` and `worktree <name>`; never `apply`/`remove`, never --home/--registry. `worktree` does a
network `git fetch origin <default>` in the linked repo (fetch refs only, with its hooks and filters off) and checks out
a detached read-only worktree in our own data folder) or link_task.py (v0.5.54, only `add`, exact flags, never --home;
it only adds or extends a `proposed` row in the linked project's tasks.md) or archive_tasks.py (v0.5.64, no
arguments but --dry-run: it moves closed tasks of this project to tasks-archive.md) or close.py / notes.py (v0.6.0: they
read the project and write only the review patch, go-close.json and the notes in .uno), where <this plugin> resolves to the plugin
this hook belongs to and
the arguments hold no shell syntax (no ; & | ` $ < > or newlines, no quotes inside arguments).
Everything else gets no answer from this hook, so the other guards and the normal permission
rules decide. A deny from any other hook still wins. Never blocks on its own bug.
Added in v0.5.28 (flow redesign, phase 3, decision D2). Since v0.5.32 the capture scripts
doc_capture.py and doc_check.py are allowed the same way, but only for the members who capture
screens: Delta (test-writer), Gamma (ui-designer) and Theta (doc-writer), by `agent_type`. Uno and
every other member get no answer for them. Since v0.5.59 screen_steps.py is allowed for Delta only, and
`doc_capture.py --check`, which opens no page, for everyone.
"""
import json
import os
import re
import shlex
import sys

SCRIPTS = ("route.py", "ledger.py", "task_queue.py", "team_models.py", "links.py", "link_task.py", "archive_tasks.py", "close.py", "notes.py")
CAPTURE_SCRIPTS = ("doc_capture.py", "doc_check.py")
CAPTURE_MEMBERS = {"test-writer", "ui-designer", "doc-writer", "worker"}
STEP_SCRIPTS = ("screen_steps.py",)  # clicks through the owner-approved steps of a plan (v0.5.59)
STEP_MEMBERS = {"test-writer", "worker"}
SHELL_SYNTAX = re.compile(r"[;&|`$<>\n\r\\]")
PLAIN_ARG = re.compile(r"[A-Za-z0-9_./:@=,+-]+\Z")


PROJECT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
SOURCE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}:T[0-9]+\Z")
# A free-text value for link_task.py: spaces and Thai are fine, but nothing the shell would expand (glob, brace, ~, quotes,
# history) and nothing that looks like a flag, so a value can never become --home.
TEXT_VALUE = re.compile(r"[^\x00-\x1f*?\[\]{}()!~#'\"\\$`&|;<>-][^\x00-\x1f*?\[\]{}()!~#'\"\\$`&|;<>]*\Z")


def links_args_ok(args):
    """links.py: only `plan [--remove] <a> <b>`, `check` and `worktree <name>`, with no --home/--registry (they would
    point it at another registry). `apply` and `remove` write settings, so they are never auto-allowed:
    Claude Code's own permission prompt is the owner's yes."""
    if args == ["check"]:
        return True
    if len(args) == 2 and args[0] == "worktree":
        return bool(PROJECT_NAME.match(args[1]))
    if len(args) >= 3 and args[0] == "plan":
        rest = [a for a in args[1:] if a != "--remove"]
        return len(rest) == 2 and len(args) - len(rest) <= 2 and all(PROJECT_NAME.match(a) for a in rest)
    return False


def links_change_ok(command, plugin_root):
    """Exactly `python3 <this plugin>/scripts/links.py apply|remove <a> <b>`: two project names, no flags, no shell
    syntax. This is NOT an auto-allow (allowed() still refuses apply/remove, so Claude Code's permission prompt is the
    owner's yes); guard_lead_bash uses it only so Uno's read-only Bash lets the command reach that prompt."""
    if not isinstance(command, str) or SHELL_SYNTAX.search(command):
        return False
    try:
        parts = shlex.split(command)
    except ValueError:
        return False
    if len(parts) != 5 or parts[0] != "python3" or parts[2] not in ("apply", "remove"):
        return False
    wanted = os.path.realpath(os.path.join(plugin_root, "scripts", "links.py"))
    if os.path.realpath(parts[1]) != wanted or not os.path.isfile(parts[1]):
        return False
    return all(PROJECT_NAME.match(a) for a in parts[3:])


def link_task_args_ok(args):
    """link_task.py: only `add` with the exact flags --to --from --title (required) and --breaking --change --hit.
    No --home (it would point the write at another data folder), no abbreviations, no globbable values."""
    if not args or args[0] != "add":
        return False
    seen, i, rest = set(), 1, args
    while i < len(rest):
        flag = rest[i]
        if flag == "--breaking":
            i += 1
            continue
        if flag not in ("--to", "--from", "--title", "--change", "--hit") or i + 1 >= len(rest):
            return False
        value = rest[i + 1]
        if flag == "--to" and not PROJECT_NAME.match(value):
            return False
        if flag == "--from" and not SOURCE_ID.match(value):
            return False
        if flag in ("--title", "--change", "--hit") and not TEXT_VALUE.match(value):
            return False
        if flag in ("--to", "--from", "--title") and flag in seen:
            return False
        seen.add(flag)
        i += 2
    return {"--to", "--from", "--title"} <= seen


def allowed(command, plugin_root, member=None):
    """member: the subagent type without the plugin prefix (e.g. "ui-designer"), or None for Uno."""
    if not isinstance(command, str) or SHELL_SYNTAX.search(command):
        return False
    try:
        parts = shlex.split(command)
    except ValueError:
        return False
    if len(parts) < 2 or parts[0] != "python3":
        return False
    names = SCRIPTS + (CAPTURE_SCRIPTS if member in CAPTURE_MEMBERS else ()) + (STEP_SCRIPTS if member in STEP_MEMBERS else ())
    if parts[2:] == ["--check"]:
        names += ("doc_capture.py",)
    wanted = {os.path.realpath(os.path.join(plugin_root, "scripts", s)) for s in names}
    if os.path.realpath(parts[1]) not in wanted or not os.path.isfile(parts[1]):
        return False
    if os.path.basename(parts[1]) == "link_task.py":
        return link_task_args_ok(parts[2:])
    if not all(PLAIN_ARG.match(a) for a in parts[2:]):
        return False
    if os.path.basename(parts[1]) == "archive_tasks.py":
        return parts[2:] in ([], ["--dry-run"])  # only this project's own tasks.md
    if os.path.basename(parts[1]) == "links.py":
        return links_args_ok(parts[2:])
    return True


def main():
    event = None
    try:
        event = json.load(sys.stdin)
        if event.get("tool_name") != "Bash":
            return 0
        root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))  # plugins/core
        member = None
        if event.get("agent_id") and isinstance(event.get("agent_type"), str):
            member = event["agent_type"].split(":")[-1]
        if allowed((event.get("tool_input") or {}).get("command"), root, member):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "allow",
                "permissionDecisionReason": "UNO: script from this plugin (route.py, ledger.py, task_queue.py, links.py, link_task.py add, archive_tasks.py; capture for Delta, Gamma, Theta)",
            }}))
    except Exception:
        import hook_log
        hook_log.crashed("allow_uno_scripts", event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
