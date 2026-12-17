#!/usr/bin/env python3
"""Linked projects (v0.5.54): record a two-way link between two onboarded UNO projects.

  links.py plan   <a> <b> [--remove] [--home DIR] [--registry FILE]   print every change, write nothing
  links.py apply  <a> <b> [--home DIR] [--registry FILE]   write the link (idempotent; repairs a one-sided link)
  links.py remove <a> <b> [--home DIR] [--registry FILE]   remove the link (only what apply added)
  links.py check [--home DIR] [--registry FILE]           list one-sided links and stale caches (exit 1 if any)
  links.py worktree <other> [--data DIR]                  create or update the read-only worktree of a linked
                                                          project (run anywhere inside our own project: the first
                                                          `.uno` upward gives the data folder; prints the pinned sha;
                                                          git runs with the other repo's hooks, fsmonitor and
                                                          filters off)

A link lives in four places, all kept in step by `apply`/`remove`:
  1. the registry: `linked: [x, y]` (flow list, sorted, one line after `onboarding:`) in BOTH entries;
     one-line edit, comments and every other line kept byte for byte (same rule as the Rust editor
     in tools/uno-report/crates/domain/src/settings.rs);
  2. `<root>/.claude/settings.local.json` of both projects: the other root in
     `permissions.additionalDirectories` and one write deny for it (Edit, which covers every editing tool) in `permissions.deny`;
  3. the cache `<data>/links.json` of both projects, the only thing hooks read;
  4. (made later by /core:work) the read-only worktree `<data>/linked-worktrees/<other>`.

Project root = the entry's `path:` when present, else `<home>/UNO/projects/<name>`; data folder =
`<home>/UNO/data/<name>`. The home is found through the passwd entry, never $HOME, and every
function takes explicit paths, so tests never touch the real home. Python 3 stdlib only.
"""
import argparse
import json
import os
import pwd
import re
import subprocess
import sys
import tempfile

# One project-name rule everywhere (case-sensitive: BR-API and br-api are two names; no dots, no slashes)
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
TIERS = ("open", "internal", "sensitive")
# In Claude Code one Edit(path) rule covers every file-editing tool; Write / MultiEdit / NotebookEdit
# rules are dead (Claude Code warns about them). Older versions of this script wrote all four.
LEGACY_TOOLS = ("Write", "MultiEdit", "NotebookEdit")
CACHE_NAME = "links.json"


# ---------- registry (small line parser, no PyYAML) ----------

def _split_lines(text):
    eol = "\r\n" if "\r\n" in text else "\n"
    return text.split(eol), eol


def _indent(line):
    return len(line) - len(line.lstrip(" \t"))


def _split_value(rest):
    """What follows `key:` -> (value, tail) where tail is the whitespace + `# comment` (or "")."""
    t = rest.lstrip()
    if t[:1] in ('"', "'"):
        q = t[0]
        val, i, n = [], 1, len(t)
        while i < n:
            ch = t[i]
            if q == '"' and ch == "\\" and i + 1 < n:
                val.append(t[i + 1])
                i += 2
                continue
            if ch == q:
                if q == "'" and t[i + 1:i + 2] == "'":
                    val.append("'")
                    i += 2
                    continue
                after = t[i + 1:]
                return "".join(val), (after if after.lstrip().startswith("#") else "")
            val.append(ch)
            i += 1
        return t.rstrip(), ""
    pos = 0 if t.startswith("#") else min([p for p in (t.find(" #"), t.find("\t#")) if p >= 0] or [-1])
    if pos < 0 and not t.startswith("#"):
        return t.rstrip(), ""
    value = t[:pos].rstrip()
    start = len(rest) - len(t) + pos
    ws = len(rest[:start]) - len(rest[:start].rstrip())
    return value, rest[start - ws:]


def _name_line(line):
    ind = _indent(line)
    after_dash = line[ind:]
    if not after_dash.startswith("-"):
        return None
    after_dash = after_dash[1:]
    key = after_dash.lstrip()
    if not key.startswith("name:"):
        return None
    gap = len(after_dash) - len(key)
    return ind, ind + 1 + gap, _split_value(key[5:])[0]


def _blocks(lines):
    """-> [(first line, last non-blank line, key column, name)]"""
    out = []
    for i, line in enumerate(lines):
        nl = _name_line(line)
        if nl is None:
            continue
        dash, col, name = nl
        last = i
        for j in range(i + 1, len(lines)):
            m = lines[j]
            if not m.strip():
                continue
            if _indent(m) <= dash or _name_line(m) is not None:
                break
            last = j
        out.append((i, last, col, name))
    return out


def _find_key(lines, block, key):
    start, last, col, _ = block
    prefix = key + ":"
    for i in range(start + 1, last + 1):
        if _indent(lines[i]) == col and lines[i][col:].startswith(prefix):
            return i
    return None


def _get(lines, block, key):
    i = _find_key(lines, block, key)
    if i is None:
        return ""
    col = block[2]
    return _split_value(lines[i][col + len(key) + 1:])[0]


def _parse_flow_list(value):
    v = value.strip()
    if not (v.startswith("[") and v.endswith("]")):
        return []
    names = []
    for part in v[1:-1].split(","):
        p = part.strip().strip("\"'").strip()
        if p and p not in names:
            names.append(p)
    return names


def read_links(registry_text):
    """-> {project: [linked names]} for every project in the registry (sorted lists)."""
    lines, _ = _split_lines(registry_text)
    return {b[3]: _linked_of(lines, b) for b in _blocks(lines) if NAME.match(b[3])}


def _linked_of(lines, block):
    i = _find_key(lines, block, "linked")
    if i is None:
        return []
    value = _get(lines, block, "linked")
    if not value:
        nxt = next((l for l in lines[i + 1:block[1] + 1] if l.strip() and not l.strip().startswith("#")), "")
        if nxt.lstrip().startswith("-") and _indent(nxt) >= block[2]:
            raise ValueError("a block-style `linked:` list is not supported; write it as `linked: [a, b]`")
    return sorted(n for n in _parse_flow_list(value) if NAME.match(n))


def set_linked(registry_text, project, names):
    """Rewrite one `linked:` line of `project`. Empty `names` removes the line. Raises ValueError
    when the project is not in the registry."""
    lines, eol = _split_lines(registry_text)
    block = next((b for b in _blocks(lines) if b[3] == project), None)
    if block is None:
        raise ValueError(f"project '{project}' not found in registry")
    names = sorted(set(names))
    col = block[2]
    i = _find_key(lines, block, "linked")
    if not names:
        if i is not None:
            del lines[i]
        return eol.join(lines)
    head = " " * col + "linked: [" + ", ".join(names) + "]"
    if i is None:
        at = _find_key(lines, block, "onboarding")
        lines.insert((at if at is not None else block[1]) + 1, head)
        return eol.join(lines)
    old = lines[i]
    tail = _split_value(old[col + len("linked:"):])[1]
    if not tail:
        lines[i] = head
    else:
        comment = tail.lstrip()
        orig_col = len(old) - len(comment)
        lines[i] = head + " " * max(orig_col - len(head), 1) + comment
    return eol.join(lines)


def project_paths(registry_text, name, home):
    """-> (root, data, tier). Raises ValueError for an unknown project."""
    lines, _ = _split_lines(registry_text)
    block = next((b for b in _blocks(lines) if b[3] == name), None)
    if block is None:
        raise ValueError(f"project '{name}' not found in registry")
    path = _get(lines, block, "path")
    if path:
        if path.startswith("~"):
            path = os.path.join(home, path[1:].lstrip("/"))
        root = os.path.normpath(path if os.path.isabs(path) else os.path.join(home, path))
    else:
        root = os.path.join(home, "UNO", "projects", name)
    tier = _get(lines, block, "tier")
    return root, os.path.join(home, "UNO", "data", name), (tier if tier in TIERS else "sensitive")


def _onboarding(registry_text, name):
    lines, _ = _split_lines(registry_text)
    block = next(b for b in _blocks(lines) if b[3] == name)
    return _get(lines, block, "onboarding")


# ---------- .claude/settings.local.json ----------

def _denies(other_root):
    # Claude Code's absolute-path form is a double slash; the root already starts with one slash
    return [f"Edit(/{other_root}/**)"]


def _legacy_denies(other_root):
    """The three dead rules older versions wrote for this root."""
    return [f"{tool}(/{other_root}/**)" for tool in LEGACY_TOOLS]


def _load_settings(text):
    if not text.strip():
        return {}
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("settings.local.json is not a JSON object")
    return data


def _dump_settings(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def merge_settings(text_or_empty, other_root):
    """Add the other root to additionalDirectories and the one Edit deny to deny;
    the three legacy deny rules for that root are dropped.
    Existing keys and order are kept; nothing is added twice. Raises ValueError on bad JSON."""
    try:
        data = _load_settings(text_or_empty)
    except json.JSONDecodeError as e:
        raise ValueError(f"settings.local.json is not valid JSON: {e}")
    perms = data.setdefault("permissions", {})
    if not isinstance(perms, dict):
        raise ValueError("settings.local.json: permissions is not an object")
    for key, wanted in (("additionalDirectories", [other_root]), ("deny", _denies(other_root))):
        cur = perms.setdefault(key, [])
        if not isinstance(cur, list):
            raise ValueError(f"settings.local.json: permissions.{key} is not a list")
        if key == "deny":
            legacy = _legacy_denies(other_root)
            cur[:] = [x for x in cur if x not in legacy]
        cur.extend(w for w in wanted if w not in cur)
    return _dump_settings(data)


def strip_settings(text, other_root):
    """Remove exactly the strings merge_settings adds (and the legacy ones it drops), nothing else."""
    try:
        data = _load_settings(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"settings.local.json is not valid JSON: {e}")
    perms = data.get("permissions")
    if isinstance(perms, dict):
        for key, drop in (("additionalDirectories", [other_root]),
                          ("deny", _denies(other_root) + _legacy_denies(other_root))):
            if isinstance(perms.get(key), list):
                perms[key] = [x for x in perms[key] if x not in drop]
    return _dump_settings(data)


# ---------- cache <data>/links.json ----------

def write_cache(data_dir, entries):
    os.makedirs(data_dir, exist_ok=True)
    doc = {"version": 1, "links": sorted(entries, key=lambda e: e["name"])}
    _atomic_write(os.path.join(data_dir, CACHE_NAME), _dump_settings(doc))


def load_cache(data_dir):
    """-> list of link dicts; a missing or unreadable file is no links."""
    try:
        with open(os.path.join(data_dir, CACHE_NAME), encoding="utf-8") as fh:
            doc = json.load(fh)
        links = doc["links"]
        return [e for e in links if isinstance(e, dict)] if isinstance(links, list) else []
    except Exception:
        return []


def _atomic_write(path, text):
    fd, tmp = tempfile.mkstemp(prefix=".links-", suffix=".tmp", dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.chmod(tmp, (os.stat(path).st_mode & 0o7777) if os.path.exists(path) else 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except FileNotFoundError:
        return ""


# ---------- operations ----------

def _cache_entries(registry_text, project, home):
    """The cache `project` should have: only links both sides list."""
    links = read_links(registry_text)
    out = []
    for other in links.get(project, []):
        if project not in links.get(other, []):
            continue
        try:
            root, data, tier = project_paths(registry_text, other, home)
        except ValueError:
            continue
        out.append({"name": other, "root": root, "data": data, "tier": tier,
                    "worktree": os.path.join(data_of(home, project), "linked-worktrees", other)})
    return sorted(out, key=lambda e: e["name"])


def data_of(home, name):
    return os.path.join(home, "UNO", "data", name)


def default_home():
    return os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)


def _validate(registry_text, a, b, home, need_onboarded=True):
    if a == b:
        raise ValueError("a project cannot be linked to itself")
    for n in (a, b):
        if not NAME.match(n):
            raise ValueError(f"'{n}' is not a valid project name")
        project_paths(registry_text, n, home)  # unknown project -> ValueError
        state = _onboarding(registry_text, n)
        if need_onboarded and state != "done":
            raise ValueError(f"project '{n}' is not onboarded (onboarding: {state or 'missing'})")


def _changes(registry_text, a, b, home, add):
    """Compute everything without writing. -> (new registry text, [(path, new text)], [(data dir, entries)], [description lines])"""
    _validate(registry_text, a, b, home, need_onboarded=add)
    links = read_links(registry_text)
    text, notes = registry_text, []
    for me, other in ((a, b), (b, a)):
        cur = links.get(me, [])
        new = sorted(set(cur) | {other}) if add else sorted(set(cur) - {other})
        if new != cur:
            text = set_linked(text, me, new)
            notes.append(f"registry: {me}: linked: [{', '.join(new)}]" if new else f"registry: {me}: remove the linked line")
        else:
            notes.append(f"registry: {me}: no change (already {'linked' if add else 'unlinked'})")
    files, caches = [], []
    for me, other in ((a, b), (b, a)):
        root, data, _ = project_paths(registry_text, me, home)
        other_root = project_paths(registry_text, other, home)[0]
        if not os.path.isdir(root):
            if add:
                raise ValueError(f"project root of '{me}' not found: {root}")
            notes.append(f"settings: {root}: root not found, skipped")
            entries = _cache_entries(text, me, home)
            caches.append((data, entries))
            notes.append(f"cache: {os.path.join(data, CACHE_NAME)}: {', '.join(e['name'] for e in entries) or 'no links'}")
            continue
        path = os.path.join(root, ".claude", "settings.local.json")
        old = _read(path)
        new = merge_settings(old, other_root) if add else (strip_settings(old, other_root) if old.strip() else old)
        if new != old:
            files.append((path, new))
            notes.append(f"settings: {path}: {'add' if add else 'remove'} {other_root} and 1 write deny (Edit, which covers every editing tool)")
        else:
            notes.append(f"settings: {path}: no change")
        entries = _cache_entries(text, me, home)
        caches.append((data, entries))
        notes.append(f"cache: {os.path.join(data, CACHE_NAME)}: {', '.join(e['name'] for e in entries) or 'no links'}")
    return text, files, caches, notes


def plan(registry, a, b, home, add=True):
    return _changes(_read(registry), a, b, home, add)[3]


def apply(registry, a, b, home, add=True):
    reg = _read(registry)
    text, files, caches, notes = _changes(reg, a, b, home, add)
    def write_settings():
        for path, new in files:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _atomic_write(path, new)

    def write_registry():
        if text != reg:
            _atomic_write(registry, text)

    def write_caches():
        for data, entries in caches:
            write_cache(data, entries)

    # Settings are what open the other repo and the hook reads only the caches: on apply the caches
    # land first and the settings last; on remove the settings go first.
    order = (write_caches, write_registry, write_settings) if add else (write_settings, write_registry, write_caches)
    for step in order:
        step()
    return notes


def check(registry, home):
    return check_text(_read(registry), home)


def check_text(text, home):
    """-> list of problem lines (empty = healthy)."""
    links = read_links(text)
    problems = []
    for me in sorted(links):
        for other in links[me]:
            if other not in links:
                problems.append(f"{me} lists unknown project {other}")
            elif me not in links[other]:
                problems.append(f"one-sided link: {me} lists {other} but {other} does not list {me} "
                                f"(repair: /core:link {me} {other})")
    for me in sorted(links):
        if not links[me] and not os.path.exists(os.path.join(data_of(home, me), CACHE_NAME)):
            continue
        if load_cache(data_of(home, me)) != _cache_entries(text, me, home):
            problems.append(f"stale cache: {os.path.join(data_of(home, me), CACHE_NAME)} (repair: /core:link with a partner of {me})")
    return problems


# ---------- worktree of the other side ----------

# Programs the other repo could make git run for us: hooks (post-checkout, reference-transaction, ...),
# the fsmonitor daemon/hook and Git LFS smudging. Every git call here turns them off; for the checkout,
# _filters_off empties every other filter driver defined in any git config (the other repo's, the user's, the
# system's), since a committed .gitattributes may name one (core.attributesFile cannot override that file).
# Git's built-in conversions (eol, ident, working-tree-encoding) still apply; they run no program.
NO_PROGRAMS = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
               "-c", "filter.lfs.smudge=", "-c", "filter.lfs.process=", "-c", "filter.lfs.required=false")


def _git(cwd, *args, timeout=120):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_LFS_SKIP_SMUDGE="1")
    try:
        p = subprocess.run(["git", *NO_PROGRAMS, *args], cwd=cwd, capture_output=True, text=True, env=env,
                           timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, (p.stdout if p.returncode == 0 else p.stderr).strip()


def _filters_off(root):
    """-c pairs that empty every filter driver the other repo's config (or the user's) defines."""
    rc, out = _git(root, "config", "--get-regexp", r"^filter\.")
    names = sorted({line.split(None, 1)[0].rsplit(".", 1)[0] for line in out.splitlines()} if rc == 0 else set())
    off = []
    for name in names:
        off += ["-c", f"{name}.smudge=", "-c", f"{name}.clean=", "-c", f"{name}.process=", "-c", f"{name}.required=false"]
    return off


def _common_dir(path):
    rc, out = _git(path, "rev-parse", "--git-common-dir")
    return os.path.realpath(os.path.join(path, out)) if rc == 0 and out else None


def _same_repo(wt, root):
    """True when `wt` is a worktree of the repo at `root` (same shared .git)."""
    mine = _common_dir(wt)
    return mine is not None and mine == _common_dir(root)


def own_data(cwd):
    """This project's data folder: where the first `.uno` found upward from `cwd` points."""
    cur = os.path.realpath(cwd)
    while True:
        if os.path.lexists(os.path.join(cur, ".uno")):
            return os.path.realpath(os.path.join(cur, ".uno"))
        parent = os.path.dirname(cur)
        if parent == cur:
            raise ValueError("no .uno folder above the working folder: run this from inside an onboarded project")
        cur = parent


def _has_ref(root, ref):
    return _git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}")[0] == 0


def _default_branch(root):
    rc, out = _git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if rc == 0 and out.startswith("refs/remotes/origin/"):
        return out[len("refs/remotes/origin/"):]
    for cand in ("main", "master"):
        if _has_ref(root, "refs/remotes/origin/" + cand) or _has_ref(root, "refs/heads/" + cand):
            return cand
    return "main"


def worktree(data_dir, other):
    """Create or update `<data>/linked-worktrees/<other>`, detached at origin/<default> of the other repo.
    Only `git fetch` (remote refs) and `git worktree add` (a detached checkout in OUR data folder) touch the
    other repo; its checked-out branch, index and working files are never changed. -> the line to print."""
    entry = next((e for e in load_cache(data_dir) if e.get("name") == other), None)
    if not entry or not isinstance(entry.get("root"), str) or not isinstance(entry.get("worktree"), str):
        raise ValueError(f"{other} is not linked to this project (no entry in {os.path.join(data_dir, CACHE_NAME)})")
    root, wt = entry["root"], entry["worktree"]
    if _git(root, "rev-parse", "--git-dir")[0] != 0:
        raise ValueError(f"{root} is not a git repository")
    existing = os.path.exists(os.path.join(wt, ".git"))
    if (existing and not _same_repo(wt, root)) or (not existing and os.path.isdir(wt) and os.listdir(wt)) \
            or (os.path.lexists(wt) and not os.path.isdir(wt)):
        raise ValueError(f"{wt} exists and is not a worktree of {root}; move it away and run again")
    default = _default_branch(root)
    fetched = _git(root, "fetch", "--quiet", "origin", default, timeout=90)[0] == 0
    label, ref, note = "origin/" + default, "refs/remotes/origin/" + default, ""
    if not (fetched and _has_ref(root, ref)):
        note = " (not fetched: offline)"
        if _has_ref(root, "refs/heads/" + default):  # the ref kind is kept: a branch may hold a slash (release/1.0)
            label, ref = default, "refs/heads/" + default
        elif not _has_ref(root, ref):
            raise ValueError(f"cannot find {default} in {root}")
    rc, sha = _git(root, "rev-parse", "--short=7", ref)
    if rc != 0:
        raise ValueError(f"cannot resolve {ref}: {sha}")
    off = _filters_off(root)
    if existing:
        rc, out = _git(wt, *off, "checkout", "--quiet", "--detach", ref)
    else:
        os.makedirs(os.path.dirname(wt), exist_ok=True)
        _git(root, "worktree", "prune")
        rc, out = _git(root, *off, "worktree", "add", "--quiet", "--detach", wt, ref)
    if rc != 0:
        raise ValueError(f"git could not set up {wt}: {out}")
    return f"{other}: {label} @ {sha}{note}"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="links.py", description=__doc__.split("\n")[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="home folder (default: from the passwd entry)")
    common.add_argument("--registry", help="registry file (default: <home>/UNO/uno/registry/projects.yaml)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "apply", "remove"):
        p = sub.add_parser(name, parents=[common])
        p.add_argument("a")
        p.add_argument("b")
        if name == "plan":
            p.add_argument("--remove", action="store_true", help="show the changes of `remove` instead")
    sub.add_parser("check", parents=[common])
    wp = sub.add_parser("worktree")
    wp.add_argument("other")
    wp.add_argument("--data", help="this project's data folder (default: where the first .uno upward points)")
    args = ap.parse_args(argv)
    if args.cmd == "worktree":
        try:
            data = args.data or own_data(os.getcwd())
            print(worktree(data, args.other))
        except (ValueError, OSError) as e:
            print(f"links.py: {e}", file=sys.stderr)
            return 2
        return 0
    home = os.path.realpath(args.home) if args.home else default_home()
    registry = args.registry or os.path.join(home, "UNO", "uno", "registry", "projects.yaml")
    try:
        if not os.path.isfile(registry):
            raise ValueError(f"registry not found: {registry}")
        if args.cmd == "check":
            problems = check(registry, home)
            print("\n".join(problems) if problems else "links: ok")
            return 1 if problems else 0
        if args.cmd == "plan":
            print("\n".join(["plan (nothing written):"] + plan(registry, args.a, args.b, home, add=not args.remove)))
        else:
            notes = apply(registry, args.a, args.b, home, add=args.cmd == "apply")
            print("\n".join(notes + ["Open new sessions in both projects: settings are read at session start."]))
    except (ValueError, OSError) as e:
        print(f"links.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
