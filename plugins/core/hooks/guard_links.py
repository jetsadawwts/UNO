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
In Bash, each segment (split on && || ; | & newlines, parentheses) has a run folder: the last
`cd X` / `pushd X` target (option words like -P / -- skipped; `popd` pops), else a `-C X` / `-CX` /
`--chdir` / `--directory` / `--git-dir` / `--work-tree` folder or a leading `GIT_DIR=` /
`GIT_WORK_TREE=` assignment, else cwd. Relative words are checked against cwd, every cd target so
far and the run folder. A run folder inside a linked path is ALWAYS walked as a folder read; when
any word of the segment is git (`git`, backslash-git, `/usr/bin/git`, behind timeout/nice/sudo/env) or it
sets GIT_DIR/GIT_WORK_TREE, the whole linked repo or worktree is walked, since git reads history.
Following symlinks is decided per segment and tool: grep -R/--dereference-recursive, rg -L/--follow,
find -L/-follow, ag/ack --follow, cp -L, tar -h. Then folder words in our own project, and the run
folder when the segment names no existing path, are walked with links followed (loop-guarded), so a
symlink into a linked forbidden folder is caught.
A folder that only holds a linked path counts as a write only when a redirect or a writing command
(cp, mv, rm, sed -i, ...) targets it; otherwise it gets the read rules.
Deny = exit 2 with an English then Thai reason, logged to .uno/audit.log with "rule": "linked".
Any other internal error allows the call (exit 0). This is the second layer next to the Claude Code
deny rules that /core:link writes, and the only one covering Bash, reads and zones.

Known limits: `bash -c` / `sh -c` strings are not parsed as commands (only their path-like words are
checked); scripts and programs can read beyond the words they are given; paths held in shell variables or built with $(...) or backticks are not seen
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
ANY_REDIRECT = re.compile(r"[0-9]*>{1,2}\s*([^\s;&|<>]+)")  # also 2>/dev/null, which guard_plan.REDIRECT skips
GIT_ENV = {"GIT_DIR", "GIT_WORK_TREE"}
CHDIR_OPTS = {"-C", "--chdir", "--directory", "--git-dir", "--work-tree"}
HINT_EN = " Narrow the path, or read single files with the Read tool."
HINT_TH = " ระบุ path ให้แคบลง หรืออ่านทีละไฟล์ด้วย Read tool"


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


def _command(words):
    """The command word of a segment's words, after VAR=x, wrappers (sudo, env, ...) and their options."""
    skip = False
    for w in words:
        if skip:
            skip = False
        elif w in WRAPPERS or ("=" in w and not w.startswith(("-", "/", "."))):
            continue
        elif w.startswith("-"):
            skip = w in CHDIR_OPTS
        else:
            return os.path.basename(w.lstrip("\\"))
    return ""


def _runs_git(words):
    """True when any word is the git program (`git`, `\\git`, `/usr/bin/git`, behind timeout/nice/sudo/env)
    or the segment starts with a GIT_DIR= / GIT_WORK_TREE= assignment."""
    if any(os.path.basename(w.lstrip("\\")) == "git" for w in words):
        return True
    for w in words:
        if not ("=" in w and not w.startswith(("-", "/", "."))):
            return False
        if w.split("=", 1)[0] in GIT_ENV:
            return True
    return False


def _run_folder(words, base):
    """-> (shown, resolved) of a `-C X` / `-CX` / `--chdir X` / `--directory=X` / `--git-dir X` /
    `--work-tree X` argument, or a leading `GIT_DIR=X` / `GIT_WORK_TREE=X` assignment, that names an
    existing folder; or None (then the segment runs in `base`)."""
    leading = True
    for i, w in enumerate(words):
        arg = None
        assignment = "=" in w and not w.startswith(("-", "/", "."))
        leading = leading and assignment
        if leading and w.split("=", 1)[0] in GIT_ENV:
            arg = w.split("=", 1)[1]
        elif w in CHDIR_OPTS and i + 1 < len(words):
            arg = words[i + 1]
        elif "=" in w and w.split("=", 1)[0] in CHDIR_OPTS:
            arg = w.split("=", 1)[1]
        elif w.startswith("-C") and len(w) > 2:
            arg = w[2:]
        if arg:
            full = next((f for _, f in guard_secrets.candidates(arg, base)), None)
            if full and os.path.isdir(os.path.realpath(full)):
                return arg, os.path.realpath(full)
    return None


def _follows(words):
    """True when this segment's tool reads file contents through symlinked folders."""
    tool = _command(words)
    flags = [w for w in words if w.startswith("-")]
    short = [w for w in flags if not w.startswith("--")]
    if tool == "grep":
        return any("R" in w for w in short) or "--dereference-recursive" in flags
    if tool == "rg":
        return any("L" in w for w in short) or "--follow" in flags
    if tool == "find":
        return "-L" in flags or "-follow" in flags
    if tool in ("ag", "ack"):
        return "--follow" in flags
    if tool == "cp":
        return any("L" in w for w in short) or "--dereference" in flags
    if tool == "tar":
        return any("h" in w for w in short) or "--dereference" in flags
    return False


def _git_scope(path, link):
    """The whole linked repo (root or worktree) that holds `path`; git reads history across it."""
    for key in ("worktree", "root", "data"):
        if key in link and _under(path, link[key]):
            return link[key]
    return path


def _bash_targets(cmd, cwd, own_root, links):
    """-> [(shown, resolved, writes?, write target?, follow?)] for a Bash command.

    Segments (split on && || ; | & newlines and parentheses) are read in order. `cd`/`pushd` move the
    base; a segment's run folder is its `-C`/`--chdir`/`--directory`/`--git-dir`/`--work-tree` folder,
    else the base. Words are resolved against cwd, every base so far and the run folder. A run folder
    inside a linked path is always walked (git: the whole linked repo). With a content-reading
    follow flag (_follows) folder words are walked with links followed, and so is the run folder in
    our own project when the segment names no existing path."""
    writes = guard_plan.writes_files(cmd)
    base = os.path.realpath(cwd)
    base_shown, bases, out, seen, stack = ".", [base], [], set(), []
    for seg in SEGMENT.split(cmd):
        words = seg.split()
        if not words:
            continue
        if words[0] == "popd":
            if stack:
                base, base_shown = stack.pop()
            continue
        if words[0] in ("cd", "pushd"):
            target = next((w for w in words[1:] if not w.startswith("-")), None)
            full = next((f for _, f in guard_secrets.candidates(target, base)), None) if target else None
            if full:
                if words[0] == "pushd":
                    stack.append((base, base_shown))
                base, base_shown = os.path.realpath(full), target
                bases.append(base)
            continue
        run_shown, run = _run_folder(words, base) or (base_shown, base)
        follow = _follows(words)
        seg_bases = list(dict.fromkeys(bases + [run]))
        redirect_words = guard_plan.REDIRECT.findall(seg)
        redirected = {os.path.realpath(f) for b in seg_bases for t in redirect_words
                      for _, f in guard_secrets.candidates(t, b)}
        write_seg = bool(guard_plan.WRITE_CMDS.search(seg))
        head, path_words, not_paths = words[0], False, set(redirect_words) | set(ANY_REDIRECT.findall(seg))
        for b in seg_bases:
            for shown, full in guard_secrets.candidates(seg, b):
                real = os.path.realpath(full)
                if shown != head and shown not in not_paths and os.path.exists(real):
                    path_words = True
                if (real, follow) in seen:
                    continue
                seen.add((real, follow))
                target = real in redirected or write_seg
                out.append((shown, real, writes or target, target, follow))
        link = _owner(run, links)
        if link:
            folder = _git_scope(run, link) if _runs_git(words) else run
            out.append((run_shown, folder, False, False, follow))
        elif follow and _under(run, own_root) and not path_words:
            out.append((run_shown, run, False, False, True))
    return out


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
