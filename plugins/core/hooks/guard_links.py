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
  - its data folder -> only tasks.md and project-profile.md may be read;
  - a folder read (Grep/Glob path, or their cwd when no path is given; Read of a folder; a Bash
    word that names a folder) that is inside a linked path or holds one is walked (no `.git`, no
    symlinked folders): denied at the first file the rules above deny, or when it has more than
    WALK_LIMIT entries;
  - a linked side whose zones file exists but cannot be read is closed to reads ("zones unreadable").
In Bash, `cd X` / `pushd X` targets are followed: relative words are checked against cwd and
against each target in turn.
Deny = exit 2 with an English then Thai reason, logged to .uno/audit.log with "rule": "linked".
Any other internal error allows the call (exit 0). This is the second layer next to the Claude Code
deny rules that /core:link writes, and the only one covering Bash, reads and zones.

Known limits: paths held in shell variables or built with $(...) or backticks are not seen
(`f=../web-portal/.env; cat $f`); neither are paths a program computes at run time
(`python -c "open('../web-portal/.env')"` with the path split up). Same limits as guard_secrets.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(os.path.dirname(_HERE), "scripts"), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

guard_plan = guard_secrets = guard_zones = None  # imported on first use, so unlinked projects pay nothing

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
READ_TOOLS = ("Read", "Grep", "Glob", "NotebookRead")
TIERS = ("open", "internal", "sensitive")
DATA_READABLE = ("tasks.md", "project-profile.md")
WALK_LIMIT = 20000
CD = re.compile(r"(?:^|[;&|(\n])\s*(?:cd|pushd)\s+([^\s;&|()<>]+)")
HINT_EN = " Narrow the path or Read specific files."
HINT_TH = " ระบุ path ให้แคบลง หรือ Read ทีละไฟล์"


def _deps():
    global guard_plan, guard_secrets, guard_zones
    import guard_plan
    import guard_secrets
    import guard_zones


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


def _contained(path, links):
    """The first link with a root, data folder or worktree inside the folder `path`, or None."""
    for link in links:
        if any(k in link and _under(link[k], path) for k in ("root", "data", "worktree")):
            return link
    return None


def _data_rule(rel):
    return None if rel in DATA_READABLE else "data folder: only tasks.md and project-profile.md"


def _root_rules(root, memo):
    """-> (zones dict, Read deny patterns), or None when the zones file exists but cannot be read."""
    if root not in memo:
        try:
            zones = guard_zones.load_zones(root) or {"forbidden": [], "review": []}
        except (OSError, UnicodeDecodeError, ValueError):
            zones = None
        memo[root] = None if zones is None else (zones, guard_secrets.deny_patterns(root))
    return memo[root]


def _read_rule(path, link, memo):
    """Why reading the file `path` (inside `link`) is denied, or None."""
    if "data" in link and _under(path, link["data"]):
        return _data_rule(os.path.relpath(path, link["data"]).replace(os.sep, "/"))
    base = link["worktree"] if "worktree" in link and _under(path, link["worktree"]) else link["root"]
    rel = os.path.relpath(path, base).replace(os.sep, "/")
    if rel.startswith(".uno/"):
        return _data_rule(rel[len(".uno/"):])
    if rel == ".uno":
        return _data_rule("")
    root = link["root"]
    rules = _root_rules(root, memo)
    if rules is None:
        return "zones unreadable"
    zones, patterns = rules
    for pattern in zones["forbidden"]:
        if guard_zones.matches(rel, pattern):
            return f"forbidden zone {pattern}"
    if link["tier"] == "sensitive":
        for pattern in zones["review"]:
            if guard_zones.matches(rel, pattern):
                return f"review zone {pattern}, sensitive project"
    if not path.endswith(guard_secrets.EXAMPLE_SUFFIXES):
        same = os.path.join(root, rel) if rel != "." else root
        for pattern in patterns:
            if guard_secrets.matches(same, root, pattern):
                return f"Read deny rule {pattern}"
    return None


def _walk_rule(folder, links, limit, memo):
    """-> (link name, rule) for the first file under `folder` that may not be read, or None."""
    seen = 0
    for dirpath, dirnames, filenames in os.walk(folder):  # symlinked folders are not followed
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in filenames:
            full = os.path.realpath(os.path.join(dirpath, name))
            link = _owner(full, links)
            rule = _read_rule(full, link, memo) if link else None
            if rule:
                rel = os.path.relpath(os.path.join(dirpath, name), folder).replace(os.sep, "/")
                return link["name"], f"holds {rel}: {rule}"
        seen += len(dirnames) + len(filenames)
        if seen > limit:
            link = _owner(folder, links) or _contained(folder, links)
            return link["name"], f"too large to check, over {limit} entries"
    return None


def _resolve(cwd, p):
    return os.path.realpath(os.path.join(cwd, os.path.expanduser(p)))


def _bash_targets(cmd, cwd):
    """-> [(shown, resolved, writes?)] for every path-like word, following `cd`/`pushd` targets."""
    bases = [os.path.realpath(cwd)]
    for m in CD.finditer(cmd):
        target = m.group(1)
        if target == "-":
            continue
        full = next((f for _, f in guard_secrets.candidates(target, bases[-1])), None)
        if full:
            bases.append(os.path.realpath(full))
    # a cd target itself is not a read: drop it from the words
    words = CD.sub(lambda m: m.group(0)[:m.start(1) - m.start(0)], cmd)
    writes = guard_plan.writes_files(cmd)
    redirected = {os.path.realpath(full) for base in bases for t in guard_plan.REDIRECT.findall(cmd)
                  for _, full in guard_secrets.candidates(t, base)}
    out, seen = [], set()
    for base in dict.fromkeys(bases):
        for shown, full in guard_secrets.candidates(words, base):
            real = os.path.realpath(full)
            if real not in seen:
                seen.add(real)
                out.append((shown, real, writes or real in redirected))
    return out


def _targets(event, cwd):
    """-> [(shown, resolved, writes?)] for the paths this call touches."""
    tool = event.get("tool_name")
    tin = event.get("tool_input") or {}
    if not isinstance(tin, dict):
        return []
    if tool in EDIT_TOOLS or tool in READ_TOOLS:
        found = [v for k in ("file_path", "path", "notebook_path") if isinstance(v := tin.get(k), str) and v]
        if tool in ("Grep", "Glob") and not found:
            found.append(cwd)
        if tool == "Glob" and isinstance(tin.get("pattern"), str) and tin["pattern"]:
            found.append(os.path.join(tin.get("path") or cwd, tin["pattern"]))
        return [(p, _resolve(cwd, p), tool in EDIT_TOOLS) for p in found]
    if tool == "Bash" and isinstance(tin.get("command"), str):
        return _bash_targets(tin["command"], cwd)
    return []


def _find(event, project_root, cache, limit):
    """-> (shown path, link name, rule, folder?) for the first denied path, or None."""
    links = _valid_links(cache)
    if not links:
        return None
    _deps()
    memo = {}
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) and event.get("cwd") else project_root
    for shown, path, write in _targets(event, cwd):
        link = _owner(path, links)
        is_dir = os.path.isdir(path)
        if write:
            link = link or (_contained(path, links) if is_dir else None)
            if link:
                return shown, link["name"], "writes are not allowed", False
            continue
        if is_dir and (link or _contained(path, links)):
            hit = _walk_rule(path, links, limit, memo)
            if hit:
                return shown, hit[0], hit[1], True
            continue
        rule = _read_rule(path, link, memo) if link else None
        if rule:
            return shown, link["name"], rule, False
    return None


def decide(event, project_root, cache, limit=WALK_LIMIT):
    """-> the deny reason (English line, then Thai line), or None to allow."""
    hit = _find(event, project_root, cache, limit)
    if hit is None:
        return None
    shown, name, rule, folder = hit
    return (f"UNO: '{shown}' belongs to linked project {name} ({rule}). Its own rules apply here; read-only."
            f"{HINT_EN if folder else ''}\n"
            f"UNO: '{shown}' เป็นของโปรเจ็ตที่ลิงก์ {name} ({rule}) ใช้กฎของฝั่งนั้น อ่านได้อย่างเดียว"
            f"{HINT_TH if folder else ''}")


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
