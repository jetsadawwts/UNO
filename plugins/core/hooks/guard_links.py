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
In Bash, `cd X` / `pushd X` targets are followed (option words like -P / -- skipped): relative words
are checked against cwd and against each target in turn. The folder a segment runs in (cwd or the
last cd target) is walked as a folder read when it is inside a linked path and the segment runs a
recursive tool (rg, find, grep -r, git grep, ...) or names no existing path (`make`, `rg x`).
With a symlink-following flag (-R, -L, --follow, --dereference-recursive, find -follow) folder words
in our own project, and its run folder when the segment names no existing path, are walked with
links followed (loop-guarded), so a symlink into a linked forbidden folder is caught.
A folder that only holds a linked path counts as a write only when a redirect or a writing command
(cp, mv, rm, sed -i, ...) targets it; otherwise it gets the read rules.
Deny = exit 2 with an English then Thai reason, logged to .uno/audit.log with "rule": "linked".
Any other internal error allows the call (exit 0). This is the second layer next to the Claude Code
deny rules that /core:link writes, and the only one covering Bash, reads and zones.

Known limits: a script or program run inside a linked folder with a path word (`sh run.sh`) may read
more than the words show; paths held in shell variables or built with $(...) or backticks are not seen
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
SEGMENT = re.compile(r"&&|\|\||[;|&\n()]")
WRAPPERS = {"sudo", "env", "time", "nice", "command", "exec", "nohup"}
RECURSIVE_HEADS = {"rg", "ag", "ack", "fd", "fdfind", "find", "tree", "du", "rsync", "tar", "zip"}
GIT_RECURSIVE = re.compile(r"\bgit\s+(?:grep|archive|ls-files)\b")
RECURSIVE_FLAG = re.compile(r"-[a-zA-Z]*[rR][a-zA-Z]*|--recursive|--dereference-recursive")
FOLLOW_FLAG = re.compile(r"-[a-zA-Z]*[RL][a-zA-Z]*|--follow|--dereference-recursive|-follow")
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


def _walk_rule(folder, links, limit, memo, follow=False):
    """-> (link name, rule) for the first file under `folder` that may not be read, or None.
    follow=True follows symlinked folders (for -R/-L/--follow commands), with a realpath loop guard."""
    seen, visited = 0, set()
    for dirpath, dirnames, filenames in os.walk(folder, followlinks=follow):
        real_dir = os.path.realpath(dirpath)
        if real_dir in visited:
            dirnames[:] = []
            continue
        visited.add(real_dir)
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
            link = _owner(folder, links) or _contained(folder, links) or links[0]
            return link["name"], f"too large to check, over {limit} entries"
    return None


def _resolve(cwd, p):
    return os.path.realpath(os.path.join(cwd, os.path.expanduser(p)))


def _head(seg):
    """The command word of a shell segment (after VAR=x assignments and sudo/env/time/nice/command)."""
    for word in seg.split():
        if "=" in word and not word.startswith(("-", "/", ".")) or word in WRAPPERS:
            continue
        return os.path.basename(word)
    return ""


def _recursive(seg):
    if _head(seg) in RECURSIVE_HEADS or GIT_RECURSIVE.search(seg):
        return True
    return any(RECURSIVE_FLAG.fullmatch(w) for w in seg.split())


def _bash_targets(cmd, cwd, own_root, links):
    """-> [(shown, resolved, writes?, write target?, follow?)] for every path-like word, following
    `cd`/`pushd` targets. A cd base is added as a folder read for a segment that runs a recursive
    tool or names no existing path (inside a linked path), or, with a follow flag, names no existing
    path (inside our own project)."""
    follow = any(FOLLOW_FLAG.fullmatch(w) for w in cmd.split())
    writes = guard_plan.writes_files(cmd)
    base = os.path.realpath(cwd)
    bases, plain, extra, shown = [base], [], [], "."
    for seg in SEGMENT.split(cmd):
        words = seg.split()
        if words and words[0] in ("cd", "pushd"):
            target = next((w for w in words[1:] if not w.startswith("-")), None)
            full = next((f for _, f in guard_secrets.candidates(target, base)), None) if target else None
            if full:
                base = os.path.realpath(full)
                bases.append(base)
                shown = target
            continue
        if not words:
            continue
        plain.append(seg)
        head = words[0]
        path_words = [f for w, f in guard_secrets.candidates(seg, base)
                      if w != head and os.path.exists(os.path.realpath(f))]
        inside = _owner(base, links) is not None
        if inside and (_recursive(seg) or not path_words):
            extra.append((shown, base, False, False, follow))
        elif follow and not inside and _under(base, own_root) and not path_words:
            extra.append((shown, base, False, False, True))
    # write targets: redirect targets, and every word of a segment that runs a writing command
    redirected = {os.path.realpath(full) for b in bases for t in guard_plan.REDIRECT.findall(cmd)
                  for _, full in guard_secrets.candidates(t, b)}
    destinations = {os.path.realpath(full) for b in bases for seg in plain if guard_plan.WRITE_CMDS.search(seg)
                    for _, full in guard_secrets.candidates(seg, b)}
    out, seen = [], set()
    for b in dict.fromkeys(bases):
        for shown_word, full in guard_secrets.candidates(" ; ".join(plain), b):
            real = os.path.realpath(full)
            if real not in seen:
                seen.add(real)
                target = real in redirected or real in destinations
                out.append((shown_word, real, writes or target, target, follow))
    return out + extra


def _targets(event, cwd, own_root, links):
    """-> [(shown, resolved, writes?, write target?, follow?)] for the paths this call touches."""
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
        edit = tool in EDIT_TOOLS
        return [(p, _resolve(cwd, p), edit, edit, False) for p in found]
    if tool == "Bash" and isinstance(tin.get("command"), str):
        return _bash_targets(tin["command"], cwd, own_root, links)
    return []


def _find(event, project_root, cache, limit):
    """-> (shown path, link name, rule, folder?) for the first denied path, or None."""
    links = _valid_links(cache)
    if not links:
        return None
    _deps()
    memo = {}
    own_root = os.path.realpath(project_root)
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) and event.get("cwd") else project_root
    for shown, path, write, write_target, follow in _targets(event, cwd, own_root, links):
        link = _owner(path, links)
        is_dir = os.path.isdir(path)
        if write and link:
            return shown, link["name"], "writes are not allowed", False
        holder = _contained(path, links) if is_dir and not link else None
        if write_target and holder:
            return shown, holder["name"], "writes are not allowed", False
        if is_dir and (link or holder or (follow and _under(path, own_root))):
            hit = _walk_rule(path, links, limit, memo, follow)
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
