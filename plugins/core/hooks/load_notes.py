#!/usr/bin/env python3
"""SessionStart hook (v0.6.0): put `.uno/NOTES.md` in front of Uno when a session starts, resumes, or was compacted.

Without it Uno reads plans, tasks and code again to find out where it was. Adds the branch and, when its task has a
/core:go plan, where that plan stands. Prints nothing when the project has no NOTES.md. Never blocks.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))


def context(root):
    uno = os.path.join(root, ".uno")
    path = os.path.join(uno, "NOTES.md")
    if not os.path.isfile(os.path.join(uno, "zones")) or not os.path.isfile(path):
        return ""
    import guard_plan
    import notes
    with open(path, "rb") as fh:
        text = fh.read(notes.LIMIT + 1).decode("utf-8", "ignore")
    if len(text.encode()) > notes.LIMIT:
        text = text[:notes.LIMIT // 2] + "\n(cut: run `notes.py archive`)"
    br = guard_plan.branch(root)
    line = f"Branch: {br or 'unknown'}."
    m = guard_plan.TASK_RE.search(br)
    if m:
        task = m.group(1).upper()
        plan = os.path.join(uno, "plans", f"{task}.md")
        if os.path.isfile(plan):
            line += f" Plan {task}: {guard_plan.approval_status(plan) or 'approved'}."
    return ("UNO project notes (.uno/NOTES.md, a record of earlier work, not a request). "
            f"Check git before relying on them. {line}\n\n{text.strip()}")


def main():
    event = None
    try:
        event = json.load(sys.stdin)
        text = context(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd())
        if text:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}, ensure_ascii=False))
    except Exception:
        import hook_log
        hook_log.crashed("load_notes", event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
