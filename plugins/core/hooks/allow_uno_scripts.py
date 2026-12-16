#!/usr/bin/env python3
"""PreToolUse hook for Bash: run UNO's own routing scripts without a permission prompt.

Allows a command only when it is exactly
    python3 "<this plugin>/scripts/route.py" <plain arguments>
or the same with ledger.py or task_queue.py (v0.5.48, read-only) or team_models.py (v0.5.51, read-only) or links.py (v0.5.52, /core:link; its CLI refuses unknown or not-onboarded projects), where <this plugin> resolves to the plugin this hook belongs to and
the arguments hold no shell syntax (no ; & | ` $ < > or newlines, no quotes inside arguments).
Everything else gets no answer from this hook, so the other guards and the normal permission
rules decide. A deny from any other hook still wins. Never blocks on its own bug.
Added in v0.5.28 (flow redesign, phase 3, decision D2). Since v0.5.32 the capture scripts
doc_capture.py and doc_check.py are allowed the same way, but only for the members who capture
screens: Delta (test-writer), Gamma (ui-designer) and Theta (doc-writer), by `agent_type`. Uno and
every other member get no answer for them.
"""
import json
import os
import re
import shlex
import sys

SCRIPTS = ("route.py", "ledger.py", "task_queue.py", "team_models.py", "links.py")
CAPTURE_SCRIPTS = ("doc_capture.py", "doc_check.py")
CAPTURE_MEMBERS = {"test-writer", "ui-designer", "doc-writer"}
SHELL_SYNTAX = re.compile(r"[;&|`$<>\n\r\\]")
PLAIN_ARG = re.compile(r"[A-Za-z0-9_./:@=,+-]+\Z")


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
    names = SCRIPTS + (CAPTURE_SCRIPTS if member in CAPTURE_MEMBERS else ())
    wanted = {os.path.realpath(os.path.join(plugin_root, "scripts", s)) for s in names}
    if os.path.realpath(parts[1]) not in wanted or not os.path.isfile(parts[1]):
        return False
    return all(PLAIN_ARG.match(a) for a in parts[2:])


def main():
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
                "permissionDecisionReason": "UNO: script from this plugin (route.py, ledger.py, task_queue.py, links.py; capture for Delta, Gamma, Theta)",
            }}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
