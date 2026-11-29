#!/usr/bin/env python3
"""PreToolUse hook for Bash: run UNO's own routing scripts without a permission prompt.

Allows a command only when it is exactly
    python3 "<this plugin>/scripts/route.py" <plain arguments>
or the same with ledger.py, where <this plugin> resolves to the plugin this hook belongs to and
the arguments hold no shell syntax (no ; & | ` $ < > or newlines, no quotes inside arguments).
Everything else gets no answer from this hook, so the other guards and the normal permission
rules decide. A deny from any other hook still wins. Never blocks on its own bug.
Added in v0.5.28 (flow redesign, phase 3, decision D2).
"""
import json
import os
import re
import shlex
import sys

SCRIPTS = ("route.py", "ledger.py")
SHELL_SYNTAX = re.compile(r"[;&|`$<>\n\r\\]")
PLAIN_ARG = re.compile(r"[A-Za-z0-9_./:@=,+-]+\Z")


def allowed(command, plugin_root):
    if not isinstance(command, str) or SHELL_SYNTAX.search(command):
        return False
    try:
        parts = shlex.split(command)
    except ValueError:
        return False
    if len(parts) < 2 or parts[0] != "python3":
        return False
    wanted = {os.path.realpath(os.path.join(plugin_root, "scripts", s)) for s in SCRIPTS}
    if os.path.realpath(parts[1]) not in wanted or not os.path.isfile(parts[1]):
        return False
    return all(PLAIN_ARG.match(a) for a in parts[2:])


def main():
    try:
        event = json.load(sys.stdin)
        if event.get("tool_name") != "Bash":
            return 0
        root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))  # plugins/core
        if allowed((event.get("tool_input") or {}).get("command"), root):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "allow",
                "permissionDecisionReason": "UNO: routing script from this plugin (route.py / ledger.py)",
            }}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
