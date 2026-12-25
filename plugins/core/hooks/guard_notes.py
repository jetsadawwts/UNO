#!/usr/bin/env python3
"""PreToolUse hook (v0.6.0): `.uno/NOTES.md` stays short, is written by Uno only, and holds nothing private.

The patterns know common shapes only (ID, HN, phone, keys, passwords); a name is not caught. Never blocks on its own bug.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))


def result_of(path, tool_input):
    """The file's text after this edit."""
    if isinstance(tool_input.get("content"), str):
        return tool_input["content"]
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        text = ""
    for e in tool_input.get("edits") or [tool_input]:
        a, b = e.get("old_string") or "", e.get("new_string") or ""
        text = text.replace(a, b, -1 if e.get("replace_all") else 1) if a else text + b
    return text


def refuse(event):
    params = event.get("tool_input") or {}
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    target = params.get("file_path") or ""
    notes = os.path.realpath(os.path.join(root, ".uno", "NOTES.md"))
    if not target or os.path.realpath(os.path.join(root, target)) != notes:
        return None
    if event.get("agent_id"):
        return "UNO: only Uno writes NOTES.md. Put it in your reply as `LEARNED: …`."
    import notes as n
    text = result_of(notes, params)
    what = n.private(text)
    if what:
        return f"UNO: this looks like {what}. NOTES.md is loaded into every session; write it without the value."
    if len(text.encode()) > n.LIMIT and len(text.encode()) >= (os.path.getsize(notes) if os.path.exists(notes) else 0):
        return f"UNO: NOTES.md would be over {n.LIMIT} bytes. Run `notes.py archive` first, then write less."
    return None


def main():
    event = None
    try:
        event = json.load(sys.stdin)
        why = refuse(event)
        if why:
            import hook_log
            hook_log.refused(event, "notes")
            print(why, file=sys.stderr)
            return 2
    except Exception:
        import hook_log
        hook_log.crashed("guard_notes", event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
