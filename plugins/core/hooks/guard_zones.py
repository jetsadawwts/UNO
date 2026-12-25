#!/usr/bin/env python3
"""PreToolUse hook: block agent edits in forbidden zones and log edits in review zones.

Reads `.uno/zones` in the project root. No zones file → allow everything (project not onboarded).
In an onboarded project the main thread (Uno) may edit only LEAD_FILES; members are told apart by
the `agent_id` Claude Code sends for subagent calls, and each member may write only inside its scope
in member_scopes.json (by `agent_type`; v0.5.31). `.uno/` is UNO's own data and is not scope-checked.
A project may add globs per member in `.uno/member-scopes.json`; UNO_MEMBER_SCOPES=off turns it off.
A file in another git worktree of the same repo is checked against that worktree's root with the
same rules (v0.5.33); other paths outside the project are left to other policies.
Exit 2 blocks the tool call and shows stderr to Claude; exit 0 allows it.
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from fnmatch import fnmatch

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

# Uno (the main thread) plans and delegates: it may edit only UNO's own files. Code, tests, UI,
# infrastructure and docs go to a team member (Mu for code). UNO_LEAD_EDITS=allow turns this off.
LEAD_FILES = (".uno/**", "CLAUDE.md", ".claude/settings.local.json",
              "docs/intent.md", "docs/spec.md", "docs/refactor/**")


def load_zones(root):
    zones = {"forbidden": [], "review": []}
    path = os.path.join(root, ".uno", "zones")
    if not os.path.exists(path):
        return None
    section = None
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1].strip().lower()
                continue
            if section in zones:
                zones[section].append(line)
    return zones


def matches(rel, pattern):
    if fnmatch(rel, pattern):
        return True
    # let "**/x/**" also match "x/..." at the project root
    return pattern.startswith("**/") and fnmatch(rel, pattern[3:])


def audit(root, entry):
    try:
        os.makedirs(os.path.join(root, ".uno"), exist_ok=True)
        with open(os.path.join(root, ".uno", "audit.log"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass  # logging must never break the session


SCOPES_FILE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "member_scopes.json")


def user_docs_folder(root):
    """The profile's `- User docs:` folder under `## Preview`, or None."""
    try:
        text = open(os.path.join(root, ".uno", "project-profile.md"), encoding="utf-8").read()
    except OSError:
        return None
    m = re.search(r"^## Preview\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    found = re.search(r"^- User docs:\s*(\S+)", m.group(1), re.M) if m else None
    folder = found.group(1).strip("`").strip("/") if found else ""
    return folder if folder and not folder.startswith("<") and ".." not in folder.split("/") else None


def scope_problem(root, event, rel):
    """None when the member may write `rel`; else the reason. Unknown agent types are not checked."""
    if not event.get("agent_id") or os.environ.get("UNO_MEMBER_SCOPES", "") == "off":
        return None
    if rel == ".uno" or rel.startswith(".uno/"):
        return None
    kind = str(event.get("agent_type") or "").split(":")[-1]
    try:
        with open(SCOPES_FILE, encoding="utf-8") as fh:
            scope = json.load(fh)["members"].get(kind)
    except (OSError, ValueError, KeyError):
        return None
    if scope is None:
        return None
    allow = [p for p in scope.get("allow", []) if isinstance(p, str)]
    if scope.get("profile_user_docs"):
        folder = user_docs_folder(root)
        if folder:
            allow.append(folder + "/**")
    try:
        with open(os.path.join(root, ".uno", "member-scopes.json"), encoding="utf-8") as fh:
            extra = json.load(fh).get("add", {}).get(kind, [])
        allow += [p for p in extra if isinstance(p, str) and p and not p.startswith("/") and ".." not in p]
    except (OSError, ValueError, AttributeError):
        pass
    for pattern in scope.get("deny", []):
        if matches(rel, pattern):
            return f"denied for {kind} ({pattern})"
    if any(matches(rel, p) for p in allow):
        return None
    return f"outside the {kind} scope"


def worktree_of(root, abs_target):
    """The root of another worktree of this repo that holds abs_target, or None."""
    try:
        out = subprocess.run(["git", "-C", root, "worktree", "list", "--porcelain"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if line.startswith("worktree "):
            wt = os.path.realpath(line[len("worktree "):])
            if abs_target.startswith(wt + os.sep):
                return wt
    return None


def who(event):
    """Who made this call, names only: the subagent type (e.g. core:developer), or "uno" for the main thread."""
    kind = event.get("agent_type")
    if event.get("agent_id") and isinstance(kind, str) and kind:
        return {"name": kind[:64]}
    return {"name": "uno"}


def main():
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    try:
        return guard(event)
    except Exception:  # never block on our own bug
        import hook_log
        hook_log.crashed("guard_zones", event)
        return 0


def guard(event):
    tool = event.get("tool_name", "")
    if tool not in EDIT_TOOLS:
        return 0
    params = event.get("tool_input", {}) or {}
    target = params.get("file_path") or params.get("notebook_path")
    if not target:
        return 0

    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    zones = load_zones(root)
    if zones is None:
        return 0

    abs_target = os.path.realpath(os.path.join(root, target))
    abs_root = os.path.realpath(root)
    if not abs_target.startswith(abs_root + os.sep):
        abs_root = worktree_of(root, abs_target)
        if not abs_root:
            return 0  # outside the project; other policies handle that
    rel = os.path.relpath(abs_target, abs_root).replace(os.sep, "/")

    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "session": event.get("session_id"), **who(event), "tool": tool, "file": rel}
    if event.get("agent_id"):
        entry["agent"] = str(event["agent_id"])[:64]  # v0.6.0: close.py checks that who verified changed nothing

    for pattern in zones["forbidden"]:
        if matches(rel, pattern):
            audit(root, {**entry, "zone": "forbidden", "action": "blocked", "rule": pattern})
            print(f"UNO: '{rel}' is in a forbidden zone ({pattern}). Agents may not edit it. "
                  "Describe the change needed and ask a human to make it.", file=sys.stderr)
            return 2

    lead = not event.get("agent_id") and os.environ.get("UNO_LEAD_EDITS", "") != "allow"
    if lead and not any(fnmatch(rel, p) for p in LEAD_FILES):
        audit(root, {**entry, "zone": "lead", "action": "blocked", "rule": "lead-delegates"})
        print(f"UNO: Uno plans and delegates; it does not edit '{rel}'. Send this step to "
              "Mu (core:developer), or to the member who owns this kind of file: Delta tests, "
              "Gamma UI, Iota infrastructure, Kappa database, Theta docs, Lambda ADRs.", file=sys.stderr)
        return 2

    problem = scope_problem(root, event, rel)
    if problem:
        audit(root, {**entry, "zone": "scope", "action": "blocked", "rule": "member-scope"})
        print(f"UNO: '{rel}' is {problem}. Do not try this file again. Leave it to the member who owns this kind of file and say so "
              "under HANDOFF, or the owner adds a glob for you in .uno/member-scopes.json.", file=sys.stderr)
        return 2

    zone = "normal"
    for pattern in zones["review"]:
        if matches(rel, pattern):
            zone = "review"
            break
    audit(root, {**entry, "zone": zone, "action": "allowed"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
