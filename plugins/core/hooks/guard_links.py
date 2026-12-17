#!/usr/bin/env python3
"""PreToolUse hook: a linked project's repo is read-only here and keeps its own rules (v0.5.52).

Reads only this project's cache `.uno/links.json` (written by /core:link through scripts/links.py);
no cache or no links = no checks. For a path (resolved with os.path.realpath, so symlinks count)
under a linked project's root, data folder or read-only worktree:
  - write (Edit/Write/MultiEdit/NotebookEdit; a Bash command that writes files, or redirects into
    the linked path) -> deny always;
  - read (Read/Grep/Glob/NotebookRead; every path-like word of a Bash command) -> deny when it
    matches that project's `.uno/zones` [forbidden], or [review] when its tier is sensitive, or
    its `Read(...)` deny rules (same list guard_secrets uses for its own project);
  - its data folder -> only tasks.md and project-profile.md may be read.
Deny = exit 2 with an English then Thai reason, logged to .uno/audit.log with "rule": "linked".
Any internal error allows the call (exit 0). This is the second layer next to the Claude Code
deny rules that /core:link writes, and the only one covering Bash, reads and zones.
"""
import json
import os
import sys
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(os.path.dirname(_HERE), "scripts"), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import guard_plan  # noqa: E402
import guard_secrets  # noqa: E402
import guard_zones  # noqa: E402

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
READ_TOOLS = ("Read", "Grep", "Glob", "NotebookRead")
TIERS = ("open", "internal", "sensitive")
DATA_READABLE = ("tasks.md", "project-profile.md")


def _under(path, base):
    return path == base or path.startswith(base + os.sep)


def _valid_links(cache):
    out = []
    for e in cache or []:
        if not isinstance(e, dict) or not isinstance(e.get("name"), str):
            continue
        paths = {k: os.path.realpath(e[k]) for k in ("root", "data", "worktree")
                 if isinstance(e.get(k), str) and os.path.isabs(e[k])}
        if "root" not in paths:
            continue
        tier = e.get("tier") if e.get("tier") in TIERS else "sensitive"
        out.append({"name": e["name"], "tier": tier, **paths})
    return out


def _owner(path, links):
    for link in links:
        if any(k in link and _under(path, link[k]) for k in ("root", "data", "worktree")):
            return link
    return None


def _data_rule(rel):
    return None if rel in DATA_READABLE else "data folder: only tasks.md and project-profile.md"


def _read_rule(path, link):
    """Why reading `path` (inside `link`) is denied, or None."""
    if "data" in link and _under(path, link["data"]):
        return _data_rule(os.path.relpath(path, link["data"]).replace(os.sep, "/"))
    base = link["worktree"] if "worktree" in link and _under(path, link["worktree"]) else link["root"]
    rel = os.path.relpath(path, base).replace(os.sep, "/")
    if rel.startswith(".uno/"):
        return _data_rule(rel[len(".uno/"):])
    if rel == ".uno":
        return _data_rule("")
    root = link["root"]
    # a folder is checked as if one of its files were named, so `rg x secrets` meets `secrets/**`
    rels = [rel] + ([("" if rel == "." else rel + "/") + "_"] if os.path.isdir(path) else [])
    zones = guard_zones.load_zones(root) or {"forbidden": [], "review": []}
    for pattern in zones["forbidden"]:
        if any(guard_zones.matches(r, pattern) for r in rels):
            return f"forbidden zone {pattern}"
    if link["tier"] == "sensitive":
        for pattern in zones["review"]:
            if any(guard_zones.matches(r, pattern) for r in rels):
                return f"review zone {pattern}, sensitive project"
    if not path.endswith(guard_secrets.EXAMPLE_SUFFIXES):
        same = [os.path.normpath(os.path.join(root, r)) for r in rels]
        for pattern in guard_secrets.deny_patterns(root):
            if any(guard_secrets.matches(p, root, pattern) for p in same):
                return f"Read deny rule {pattern}"
    return None


def _resolve(cwd, p):
    return os.path.realpath(os.path.join(cwd, os.path.expanduser(p)))


def _targets(event, cwd):
    """-> (write?, [(shown, resolved)]) for the paths this call touches, or (None, [])."""
    tool = event.get("tool_name")
    tin = event.get("tool_input") or {}
    if not isinstance(tin, dict):
        return None, []
    if tool in EDIT_TOOLS or tool in READ_TOOLS:
        found = [v for k in ("file_path", "path", "notebook_path") if isinstance(v := tin.get(k), str) and v]
        if tool == "Glob" and isinstance(tin.get("pattern"), str) and tin["pattern"]:
            found.append(os.path.join(tin.get("path") or cwd, tin["pattern"]))
        return tool in EDIT_TOOLS, [(p, _resolve(cwd, p)) for p in found]
    if tool == "Bash":
        cmd = tin.get("command")
        if not isinstance(cmd, str):
            return None, []
        writes = guard_plan.writes_files(cmd)
        redirected = {os.path.realpath(full) for t in guard_plan.REDIRECT.findall(cmd)
                      for _, full in guard_secrets.candidates(t, cwd)}
        out = []
        for shown, full in guard_secrets.candidates(cmd, cwd):
            real = os.path.realpath(full)
            out.append((shown, real, writes or real in redirected))
        return "bash", out
    return None, []


def _find(event, project_root, cache):
    """-> (shown path, link name, rule) for the first denied path, or None."""
    links = _valid_links(cache)
    if not links:
        return None
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) and event.get("cwd") else project_root
    kind, items = _targets(event, cwd)
    for item in items:
        shown, path = item[0], item[1]
        write = item[2] if kind == "bash" else kind
        link = _owner(path, links)
        if link is None:
            continue
        rule = "writes are not allowed" if write else _read_rule(path, link)
        if rule:
            return shown, link["name"], rule
    return None


def decide(event, project_root, cache):
    """-> the deny reason (English line, then Thai line), or None to allow."""
    hit = _find(event, project_root, cache)
    if hit is None:
        return None
    shown, name, rule = hit
    return (f"UNO: '{shown}' belongs to linked project {name} ({rule}). Its own rules apply here; read-only.\n"
            f"UNO: '{shown}' เป็นของโปรเจ็ตที่ลิงก์ {name} ({rule}) ใช้กฎของฝั่งนั้น อ่านได้อย่างเดียว")


def audit(root, event, reason):
    uno = os.path.join(root, ".uno")
    if not os.path.isdir(uno):
        return
    tin = event.get("tool_input") or {}
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "session": event.get("session_id"), **guard_zones.who(event), "tool": event.get("tool_name"),
             "action": "blocked", "rule": "linked", "reason": reason.split("\n")[0][:300]}
    if event.get("tool_name") == "Bash":
        entry["command"] = str(tin.get("command", ""))[:200]
    try:
        with open(os.path.join(uno, "audit.log"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass  # logging must never break the session


def main():
    try:
        import links
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            return 0
        tool = event.get("tool_name")
        if tool not in EDIT_TOOLS and tool not in READ_TOOLS and tool != "Bash":
            return 0
        root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
        cache = links.load_cache(os.path.join(root, ".uno"))
        if not cache:
            return 0
        reason = decide(event, root, cache)
        if not reason:
            return 0
        audit(root, event, reason)
        print(reason, file=sys.stderr)
        return 2
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main())
