#!/usr/bin/env python3
"""Shared by the hooks (v0.5.63): put a crash of a hook, or a refusal, in the project's `.uno/audit.log`.

UNO's hooks never stop work because of their own bug: on an error they let the call through. Until v0.5.63 nobody
could see that a guard was not working. `crashed` writes one line, `"action": "hook-error"`, with the error's type and
place (`TypeError at guard_infra.py:117`). The error's message is left out: it can hold a path, a command or patient data.
Imported only when there is something to write. Nothing here may raise.
"""
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TAIL = 65536  # how far back the same crash of the same session is looked for


def version():
    try:
        with open(os.path.join(HERE, "..", ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            return str(json.load(fh).get("version") or "")[:20]
    except Exception:
        return ""


def _entry(event):
    """-> (path of audit.log or None, the fields every line has)."""
    event = event if isinstance(event, dict) else {}
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    uno = os.path.join(root, ".uno")
    kind = event.get("agent_type")
    name = kind[:64] if event.get("agent_id") and isinstance(kind, str) and kind else "uno"
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "session": event.get("session_id"),
             "name": name, "tool": event.get("tool_name")}
    return os.path.join(uno, "audit.log") if os.path.isdir(uno) else None, entry


def _append(path, entry):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def refused(event, rule, reason=""):
    """One `blocked` line for a refusal; the command itself is not written. `reason` holds words of UNO only."""
    try:
        path, entry = _entry(event)
        if path:
            _append(path, {**entry, "action": "blocked", "rule": rule, **({"reason": reason} if reason else {})})
    except Exception:
        pass


def crashed(hook, event):
    """Call inside `except`. The same crash is written once per session: a broken hook runs at every call."""
    try:
        kind, _, tb = sys.exc_info()
        path, entry = _entry(event)
        if not path or kind is None:
            return
        place = ""
        while tb:  # the deepest line in UNO's own code
            name = tb.tb_frame.f_code.co_filename
            if os.path.dirname(os.path.dirname(os.path.abspath(name))) == os.path.dirname(HERE):
                place = f" at {os.path.basename(name)}:{tb.tb_lineno}"
            tb = tb.tb_next
        reason = f"{kind.__name__}{place}"
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                fh.seek(max(0, os.path.getsize(path) - TAIL))
                for line in fh.read().decode("utf-8", "replace").splitlines():
                    if '"hook-error"' not in line:
                        continue
                    try:
                        old = json.loads(line)
                    except ValueError:
                        continue
                    if (old.get("session"), old.get("rule"), old.get("reason")) == (entry["session"], hook, reason):
                        return
        _append(path, {**entry, "action": "hook-error", "rule": hook, "reason": reason, "version": version()})
    except Exception:
        pass
