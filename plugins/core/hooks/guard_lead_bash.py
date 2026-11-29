#!/usr/bin/env python3
"""PreToolUse hook for Bash: Uno runs one plain command per call.

Applies only in onboarded projects (`.uno/zones` exists) and only to the main session (Uno);
subagents are not affected. Blocks, outside single quotes: `;` `&` (so `&&`, `&`) `|` (so `||`,
pipes) `>` `<` (redirects), a newline, backticks or `$(` (also inside double quotes), and a
leading `VAR=value` assignment. Chained or scripted commands make Claude Code ask the owner even
when each part is allowed, and phase 4 of the flow redesign makes Uno's Bash read-only.
`UNO_LEAD_BASH=allow` turns this off. Logs the rule, never the command. Never blocks on its own bug.
Added in v0.5.29 (dry-run fix 7).
"""
import json
import os
import re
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


def project_root(event):
    return os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()


def main():
    try:
        event = json.load(sys.stdin)
        if event.get("tool_name") != "Bash" or event.get("agent_id"):
            return 0
        if os.environ.get("UNO_LEAD_BASH", "") == "allow":
            return 0
        root = project_root(event)
        if not os.path.isfile(os.path.join(root, ".uno", "zones")):
            return 0
        why = shell_syntax((event.get("tool_input") or {}).get("command") or "")
        if not why:
            return 0
        try:
            with open(os.path.join(root, ".uno", "audit.log"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                     "session": event.get("session_id"), "name": "uno", "tool": "Bash",
                                     "action": "blocked", "rule": "lead-one-command"}) + "\n")
        except OSError:
            pass
        print(f"UNO: Uno runs one plain command per Bash call; this one has {why}. Split it into "
              "separate calls, read long output with the Read or Grep tools, and leave anything "
              "scripted to a member (Mu, Delta).", file=sys.stderr)
        return 2
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main())
