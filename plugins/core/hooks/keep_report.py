#!/usr/bin/env python3
"""SubagentStop hook (v0.6.0): save the reports `/core:go` closes on, as the Worker or the Advisor wrote them.

A report starts with `REPORT: <kind> <task>`. Kept in .uno/evidence/<task>/: `go-verify.md` (Worker only) and
`go-facts.md`, `go-plan.md`, `go-review.md` (Advisor only). The first line names the helper, so close.py can see that the
one who verified changed nothing. Nobody else writes these files (guard_plan), so Uno cannot report for a helper.
Also one line in go-log.jsonl per verify and review, to count the rounds. Never blocks.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.realpath(__file__))
KINDS = {"core:worker": ("verify",), "core:advisor": ("facts", "plan", "review")}
FIRST = re.compile(r"^[ *`#]*REPORT:[ *`]*(\w+)\s+(T\d+)\b", re.M)
FAILED = re.compile(r"^[ \t*`-]*(?:[USI]\d{1,3}|CODE|MEASURE|SAFE)[`*]*:[ \t`*]*(?:FAIL|MISSED)\b|^[ *`-]*VERDICT[`*]*:[ `*]*BLOCK\b", re.M)
COMMIT = re.compile(r"^[ \t*`-]*(?:COMMIT|REVIEWED)[`*]*:[ \t`*]*([0-9a-f]{7,40})\b", re.M)
SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
MAX = 60_000


def last_words(event):
    """The helper's final message: from the event, or from the end of its transcript."""
    text = event.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    path = event.get("agent_transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return ""
    with open(path, "rb") as fh:
        fh.seek(max(0, os.path.getsize(path) - 2_000_000))
        lines = fh.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        content = (e.get("message") or {}).get("content") if isinstance(e, dict) and e.get("type") == "assistant" else None
        said = content if isinstance(content, str) else "\n".join(
            c.get("text", "") for c in content or [] if isinstance(c, dict) and c.get("type") == "text")
        if said.strip():
            return said
    return ""


def keep(event):
    who, agent = str(event.get("agent_type") or ""), str(event.get("agent_id") or "")
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    if who not in KINDS or not SAFE_ID.fullmatch(agent) or not os.path.isfile(os.path.join(root, ".uno", "zones")):
        return
    text = last_words(event)[:MAX]
    first = FIRST.search(text)
    if not first or first.group(1).lower() not in KINDS[who]:
        return
    kind, task = first.group(1).lower(), first.group(2)
    plan = os.path.join(root, ".uno", "plans", f"{task}.md")
    if kind in ("verify", "review") and not os.path.isfile(plan):
        return
    folder = os.path.join(root, ".uno", "evidence", task)
    os.makedirs(folder, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = os.path.join(folder, f"go-{kind}.md")
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(f"<!-- kept by UNO: agent {agent} type {who} {now} -->\n{text[first.start():].rstrip()}\n")
    os.replace(tmp, path)
    if kind in ("verify", "review"):
        commit = COMMIT.findall(text)
        with open(os.path.join(folder, "go-log.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"time": now, "kind": kind, "agent": agent, "commit": commit[-1][:7] if commit else "",
                                 "failed": bool(FAILED.search(text))}) + "\n")


def main():
    event = None
    try:
        event = json.load(sys.stdin)
        keep(event)
    except Exception:
        sys.path.insert(0, HERE)
        import hook_log
        hook_log.crashed("keep_report", event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
