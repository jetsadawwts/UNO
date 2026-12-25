#!/usr/bin/env python3
"""PreToolUse hook: a linked project's repo is read-only here and keeps its own rules (v0.5.54).

Reads only this project's cache `.uno/links.json` (written by /core:link through scripts/links.py). No
links.json = no checks: main() stats that one file before importing anything. A links.json with no links
only protects the link record (below). For a path (resolved with os.path.realpath, so symlinks count;
compared casefolded on macOS, CASE_FOLD) under a linked project's root, data folder or read-only worktree:
  - write -> deny always: Edit/Write/MultiEdit/NotebookEdit; in Bash see the default-deny rules below;
  - read (Read/Grep/Glob/NotebookRead; every path-like word of a Bash command) -> deny when it
    matches that project's `.uno/zones` [forbidden] ([review] files are readable at every tier), or
    its `Read(...)` deny rules (same list guard_secrets uses for its own project), or lies inside its
    `.git` (git metadata; config may hold tokens; not the one-line `.git` pointer file of our worktree);
  - its data folder -> only tasks.md, tasks-archive.md and project-profile.md may be read;
  - a folder read (Grep/Glob path, or their cwd when no path is given; Read of a folder; a Bash
    word that names a folder) that is inside a linked path or holds one is walked (no symlinked
    folders; a linked `.git` is denied, our own `.git` skipped): denied at the first file the rules
    above deny, or when it has more than WALK_LIMIT entries. A one-level listing (`ls` without -R, the Glob
    tool with a pattern that has no `/` or `**`) of a folder under a linked root is not walked: it shows only
    the names of that folder's direct children and is denied when the folder itself is protected (`.git`, a
    forbidden folder). Anything that goes down the tree (ls -R, find, deeper Glob patterns) is walked. Our own data folder (`.uno`) is not a
    holder except its linked-worktrees/: `ls .uno` passes, a recursive read of it walks linked-worktrees/;
  - a linked side whose zones file exists but cannot be read is closed to reads ("zones unreadable").
The link record is protected: Edit-family tools, redirects and any Bash command that is not read-only
are denied on `.uno/links.json`, `.uno/linked-worktrees/`, the data folder (or a folder above it) and
the `.uno` link itself (rm/ln/mv .uno). Only links.py, run as a script, writes them.

Bash (_bash_find) is default-deny around linked paths. The command is tokenised with shlex (quotes and
backslashes removed, `#` not a comment), braces expanded ({a,b}, nested, {x..y}); an unreadable command
(unbalanced quotes, too many brace words) that names a linked folder is denied. Segments split on
&& || ; | & newlines and parentheses; redirect targets ([n]> >> >| &> &>> >& <>) are writes. Then:
  - a word naming `.../<linked folder name>/...` that cannot be resolved into a linked path, our own
    project or the temp folder ($VAR, $(...), backticks, another folder) -> deny;
  - a redirect into a linked path (or a folder holding one, or the link record) -> deny;
  - a segment whose run folder is inside a linked path -> deny, except a pure cd/pushd/popd. The run
    folder is the last `cd X` / `pushd X` (`popd` pops), for a command that is not read-only also a
    `-C X` / `--chdir` / `--directory` / `--git-dir` / `--work-tree` folder or a leading `GIT_DIR=` /
    `GIT_WORK_TREE=`, else cwd; relative words are resolved against cwd, every cd target and the run folder;
  - when any word of the command is inside a linked path, EVERY segment must be read-only: one of
    cat head tail less more grep egrep fgrep rg ls wc file stat diff cmp find, or a pure consumer
    (head tail wc sort uniq cut tr less more), without a flag that writes or runs a program
    (rg --pre/--pre-glob/--hostname-bin; find -exec -execdir -ok -okdir -delete -fls -fprint
    -fprint0 -fprintf; file -C/--compile; sort -o/--output/--compress-program; a second uniq file;
    less/more -o/-O/--log-file/+cmd), else deny (`find ../x | xargs rm`, `cat ../x/a.sh | sh`);
  - a folder holding a linked path, or the link record, named by a segment that is not read-only -> deny;
  - then the read rules above for every word. Following symlinks is decided per segment and tool:
    grep -R/--dereference-recursive, rg -L/--follow, find -L/-follow, ag/ack --follow, cp -L, tar -h;
    folder words in our own project, and the run folder when the segment names no existing path, are
    then walked with links followed (loop-guarded), so a symlink into a linked forbidden folder is caught.
Deny = exit 2 with an English then Thai reason, logged to .uno/audit.log with "rule": "linked".
Text is not a path (v0.5.62): a lone `/` in a sed/awk/grep/git pattern, in code or in a heredoc body that no shell runs, and
`.uno` in a plain `git status|diff|log|...`; see _no_path, _plain_heredocs and _git_view.
Any other internal error allows the call (exit 0). This is the second layer next to the Claude Code
deny rules that /core:link writes, and the only one covering Bash, reads and zones.

Known limits: a one-level listing can show the names of forbidden files in the folder (not their contents), and
those names can be fed to a later command that names no linked path (`xargs cat < list`), which is seen only
where a path is spelled out, like the other run-time paths below; `bash -c` / `sh -c` / eval strings are not parsed as commands (their words are checked as
words, so a linked path in them still triggers the read-only rule); scripts and programs read beyond the
words they are given; a path held in a shell variable or built with $(...) or backticks is seen only where
it is spelled out (`f=../web-portal/.env; cat $f` is denied, since the assignment names the linked path and is
not read-only); a path a program computes at run time is not seen (`python -c "open('../web-' + 'portal/.env')"`). Wrappers (timeout, nice, env, sudo, command, nohup,
stdbuf, ionice) are not unwrapped: `timeout 5 cat ../linked/x` is denied (over-denial; use the Read
tool). Same for `cp ../linked/README ./x` and `git diff --no-index ../linked/...`. The Grep and Glob tools
are assumed not to follow symlinked folders during their own walk.
"""
import json
import os
import re
import shlex
import sys
import tempfile
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(os.path.dirname(_HERE), "scripts"), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

guard_secrets = guard_zones = None  # imported on first use, so unlinked projects pay nothing

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
READ_TOOLS = ("Read", "Grep", "Glob", "NotebookRead")
TIERS = ("open", "internal", "sensitive")
DATA_READABLE = ("tasks.md", "tasks-archive.md", "project-profile.md")
WALK_LIMIT = 20000
WRAPPERS = {"sudo", "env", "time", "nice", "command", "exec", "nohup"}
# Bash: only these commands may name a linked path (and only without the flags _read_only refuses)
READ_ONLY = frozenset(("cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "ls", "wc", "file",
                       "stat", "diff", "cmp", "find"))
CONSUMERS = frozenset(("head", "tail", "wc", "sort", "uniq", "cut", "tr", "less", "more"))
NOT_RECURSIVE = frozenset(("cat", "head", "tail", "less", "more", "wc", "file", "stat", "cmp", "cut", "tr", "sort", "uniq"))
MOVES = frozenset(("cd", "pushd", "popd"))
FIND_WRITES = frozenset(("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fls", "-fprint", "-fprint0", "-fprintf"))
OUT_OPS = frozenset((">", ">>", ">|", "&>", "&>>", ">&", "<>"))
IN_OPS = frozenset(("<", "<<", "<<<", "<&"))
PUNCT = "();<>|&\n"
LOOSE = re.compile(r"[();<>|&\n]+|[^\s();<>|&]+")  # tokens when shlex cannot read the command
SEQUENCE = re.compile(r"(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?\Z|([A-Za-z])\.\.([A-Za-z])(?:\.\.(-?\d+))?\Z")
BRACE_LIMIT = 256
EXPANSION = re.compile(r"\$(?!HOME(?![A-Za-z0-9_])|\{HOME\})|`")
CASE_FOLD = sys.platform == "darwin"  # macOS file systems ignore case
GIT_ENV = {"GIT_DIR", "GIT_WORK_TREE"}
CACHE_NAME = "links.json"
CHDIR_OPTS = {"-C", "--chdir", "--directory", "--git-dir", "--work-tree"}
HINT_EN = " Narrow the path, or read single files with the Read tool."
HINT_TH = " ระบุ path ให้แคบลง หรืออ่านทีละไฟล์ด้วย Read tool"


def _deps():
    global guard_secrets, guard_zones
    import guard_secrets
    import guard_zones


def _fold(text):
    """Text as the file system compares it: casefolded on macOS (CASE_FOLD), else unchanged."""
    return text.casefold() if CASE_FOLD else text


def _parts(path):
    return [p for p in path.split(os.sep) if p]


def _under(path, base):
    if not CASE_FOLD:
        return path == base or path.startswith(base + os.sep)
    pp, bp = _parts(path), _parts(base)
    return len(pp) >= len(bp) and all(a.casefold() == b.casefold() for a, b in zip(pp, bp))


def _same(a, b):
    return _fold(a) == _fold(b)


def _rel(path, base):
    """`path` relative to `base` (path is under base), with `/`; case kept as written in `path`."""
    return "/".join(_parts(path)[len(_parts(base)):]) or "."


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


def _own_record(project_root):
    """This project's link record: the `.uno` link, its data folder, links.json and linked-worktrees/, or None
    when there is no `.uno`."""
    uno = os.path.normpath(os.path.join(os.path.realpath(project_root), ".uno"))
    if not os.path.lexists(uno):
        return None
    data = os.path.realpath(uno)
    return {"uno": uno, "data": data, "cache": os.path.join(data, CACHE_NAME),
            "worktrees": os.path.join(data, "linked-worktrees"), "root": os.path.realpath(project_root)}


def _protected(real, lexical, own):
    """True when a write to this path would change the link record: links.json, linked-worktrees/, the
    data folder or a folder above it (not our own root or above), or the `.uno` link itself."""
    if not own:
        return False
    if _under(real, own["cache"]) or _under(real, own["worktrees"]) or _same(lexical, own["uno"]):
        return True
    if any(_under(lexical, os.path.join(own["uno"], n)) for n in (CACHE_NAME, "linked-worktrees")):
        return True  # through the .uno link, also when it cannot be resolved (macOS case variant)
    return _under(own["data"], real) and not _under(own["root"], real)


def _data_rule(rel):
    return None if _fold(rel) in DATA_READABLE else "data folder: only tasks.md, tasks-archive.md and project-profile.md"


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
        return _data_rule(_rel(path, link["data"]))
    base = link["worktree"] if "worktree" in link and _under(path, link["worktree"]) else link["root"]
    rel = _rel(path, base)
    if _fold(rel) == ".git" and base == link.get("worktree") and os.path.isfile(path):
        return None  # v0.5.62: git's one-line pointer file of our read-only worktree; it holds no config and no token
    if ".git" in _fold(rel).split("/"):
        return "git metadata (.git), may hold tokens"
    if _fold(rel).startswith(".uno/"):
        return _data_rule(rel[len(".uno/"):])
    if _fold(rel) == ".uno":
        return _data_rule("")
    root = link["root"]
    rules = _root_rules(root, memo)
    if rules is None:
        return "zones unreadable"
    zones, patterns = rules
    for pattern in zones["forbidden"]:
        if guard_zones.matches(_fold(rel), _fold(pattern)):
            return f"forbidden zone {pattern}"
    if not _fold(path).endswith(guard_secrets.EXAMPLE_SUFFIXES):
        same = os.path.join(root, rel) if rel != "." else root
        for pattern in patterns:
            if guard_secrets.matches(_fold(same), _fold(root), _fold(pattern)):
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
        for d in dirnames:
            if _fold(d) == ".git":
                full = os.path.realpath(os.path.join(dirpath, d))
                link = _owner(full, links)
                if link:  # a linked repo's .git is never read
                    rel = os.path.relpath(os.path.join(dirpath, d), folder).replace(os.sep, "/")
                    return link["name"], f"holds {rel}: git metadata (.git), may hold tokens"
        dirnames[:] = [d for d in dirnames if _fold(d) != ".git"]  # our own .git: not ours to check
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


# ---------- Bash: tokens, segments, read-only commands ----------

def _sequence(body):
    """Bash `{a..c}` / `{1..9..2}` -> its words, or None when `body` is not a sequence."""
    m = SEQUENCE.match(body)
    if not m:
        return None
    if m.group(1) is not None:
        a, b, step = int(m.group(1)), int(m.group(2)), abs(int(m.group(3) or 1)) or 1
        to = str
    else:
        a, b, step = ord(m.group(4)), ord(m.group(5)), abs(int(m.group(6) or 1)) or 1
        to = chr
    if abs(b - a) // step > BRACE_LIMIT:
        raise ValueError("brace sequence too long")
    return [to(i) for i in (range(a, b + 1, step) if a <= b else range(a, b - 1, -step))]


def _braces(word):
    """Bash brace expansion of one word (`{a,b}`, nested, `{x..y}`); `${...}` is left alone.
    Raises ValueError past BRACE_LIMIT words."""
    i = 0
    while i < len(word):
        if word[i] != "{" or (i and word[i - 1] == "$"):
            i += 1
            continue
        depth, commas, end = 0, [], None
        for j in range(i, len(word)):
            if word[j] == "{":
                depth += 1
            elif word[j] == "}":
                depth -= 1
                if depth == 0:
                    end = j
                    break
            elif word[j] == "," and depth == 1:
                commas.append(j)
        if end is None:
            return [word]
        if commas:
            cuts = [i] + commas + [end]
            parts = [word[cuts[k] + 1:cuts[k + 1]] for k in range(len(cuts) - 1)]
        else:
            parts = _sequence(word[i + 1:end])
            if parts is None:
                i += 1
                continue
        out = []
        for part in parts:
            out.extend(_braces(word[:i] + part + word[end + 1:]))
            if len(out) > BRACE_LIMIT:
                raise ValueError("brace expansion too long")
        return out
    return [word]


def _segments(tokens, braces=True):
    """Tokens -> [{"words", "outs", "ins"}]: one entry per simple command (split on && || ; | & newlines and
    parentheses). `outs` are the targets of > >> >| &> &>> >& <>, `ins` of < << <<< <&; an fd number
    before a redirect is dropped."""
    segs, cur, pending = [], {"words": [], "outs": [], "ins": []}, None
    for t in tokens:
        if t and all(c in PUNCT for c in t):
            if t in OUT_OPS or t in IN_OPS:
                if cur["words"] and cur["words"][-1].isdigit():
                    cur["words"].pop()
                pending = "outs" if t in OUT_OPS else "ins"
                continue
            if any(cur.values()):
                segs.append(cur)
            cur, pending = {"words": [], "outs": [], "ins": []}, None
            continue
        words = _braces(t) if braces else [t]
        cur[pending or "words"].extend(words)
        pending = None
    if any(cur.values()):
        segs.append(cur)
    return segs


def _split(cmd):
    """A Bash command -> segments, after quote and backslash removal (shlex, POSIX) and brace expansion.
    Raises ValueError when it cannot be read (unbalanced quotes, too many brace words)."""
    lex = shlex.shlex(cmd, posix=True, punctuation_chars=PUNCT)
    lex.whitespace_split = True
    lex.whitespace = " \t\r"
    lex.commenters = ""
    return _segments(list(lex))


def _unquote(cmd):
    return cmd.replace('"', "").replace("'", "").replace("\\", "")


def _mentions(text, links):
    """The first link whose root/data/worktree folder name appears in `text` as a path part next to a `/`."""
    flags = re.IGNORECASE if CASE_FOLD else 0
    for link in links:
        for key in ("root", "data", "worktree"):
            if key in link:
                b = re.escape(os.path.basename(link[key]))
                if re.search(r"(?<![^\s/=:])%s(?=/)|(?<=/)%s(?![^\s/])" % (b, b), text, flags):
                    return link
    return None


def _short_flags(args):
    return "".join(a[1:] for a in args if a.startswith("-") and not a.startswith("--"))


def _read_only(words):
    """True when the segment is one of the read-only commands (READ_ONLY, or a pure consumer in CONSUMERS)
    without a flag that writes or runs a program."""
    if not words:
        return True  # only redirects: their targets are checked as writes
    tool, args = words[0], words[1:]
    if tool not in READ_ONLY and tool not in CONSUMERS:
        return False
    if tool == "rg":
        return not any(a.startswith(("--pre", "--hostname-bin")) for a in args)
    if tool == "find":
        return not any(a in FIND_WRITES for a in args)
    if tool == "file":
        return not any(a == "--compile" for a in args) and "C" not in _short_flags(args)
    if tool == "sort":
        return not any(a.startswith(("--output", "--compress-program")) for a in args) and "o" not in _short_flags(args)
    if tool == "uniq":
        rest, skip = [], False
        for a in args:
            if skip:
                skip = False
            elif a in ("-f", "-s", "-w"):
                skip = True
            elif a == "-" or not a.startswith("-"):
                rest.append(a)
        return len(rest) <= 1  # a second file name is uniq's output
    if tool in ("less", "more"):
        return not any(a.startswith(("--log-file", "--LOG-FILE", "+")) for a in args) and \
            not set("oO") & set(_short_flags(args))
    return True


PRINTS = frozenset(("echo", "printf", "tr"))
CODE = {"python": "-c", "python3": "-c", "node": "-e"}
RUNS = re.compile(r"system|subprocess|exec|spawn|rmtree|popen", re.I)
SCRIPTED = frozenset(("sed", "awk", "gawk", "grep", "egrep", "fgrep", "rg", "git"))  # take a script or pattern as one word
DELIMITED = {"cut": "-d", "awk": "-F", "gawk": "-F", "sort": "-t", "paste": "-d"}
SHELLS = re.compile(r"\b(?:ba|z|da|k)?sh\b|\b(?:eval|source|xargs|sudo|parallel)\b")
FILE_COMMAND = re.compile(r"\s*(?:\$\s+)?(?:rm|rmdir|mv|cp|ln|chmod|chown|find|ls|cd|cat|tar|rsync|git|dd|touch|mkdir|grep|rg)\b")
HEREDOC = re.compile(r"(<<-?[ \t]*(['\"]?)([A-Za-z_]\w*)\2[^\n]*\n)(.*?)(?=^[ \t]*\3[ \t]*$)", re.S | re.M)
# a slash that is not a path, in code or prose: only the slash itself is taken out, so every other word is still checked
SLASHES = (
    (re.compile(r"([\w)\]`])\s+//?(?=\s+[\w(\[`])"), r"\1 "),                                       # a / b, a // b
    (re.compile(r"((?:^|[\s;{},'\"]))//+(?=[ \t]+\S)", re.M), r"\1"),                               # // a comment
    (re.compile(r"/\*+(?=\s)|(?<=\s)\*+/"), " "),                                                  # /* a comment */
    (re.compile(r"(<[A-Za-z][^<>\n]*)/(?=>)|^([ \t]*)/(?=>)", re.M), lambda m: (m.group(1) or m.group(2) or "") + " "),  # <br />
    (re.compile(r"(\.r?(?:split|strip|partition|replace|replaceAll|startswith|endswith|startsWith|endsWith|includes|count|index|find|indexOf|lastIndexOf)"
                r"\(\s*)(['\"])/+\2"), r"\1"),                                                    # x.split('/')
    (re.compile(r"(\]\.join\(\s*)(['\"])/+\2"), r"\1"),                                          # ['x'].join('/')
    (re.compile(r"(['\"])/+\1(?=\s*\.join\(|\s+(?:not\s+)?in\s)"), " "),                        # '/'.join(x), '/' in x
    (re.compile(r"([!=]=\s*)(['\"])/+\2"), r"\1"),                                                # x == '/'
)


def _only_shows(cmd, infos):
    """True when every part of the command only prints, reads or changes folder, and nothing is substituted."""
    return not any(x in cmd for x in ("$(", "`", "<(", ">(")) and \
        all(kind != "other" or _command(seg["words"]) in PRINTS for seg, kind, *_ in infos)


def _lone(text):
    """True for a word that is only slashes: on macOS the folder that holds every link."""
    return bool(text) and not text.strip("/")


def _without_slashes(text):
    """`text` (code or prose) without the slashes SLASHES knows are not a path. Text that starts a program is left as it is."""
    if RUNS.search(text):
        return text
    for pattern, new in SLASHES:
        text = pattern.sub(new, text)
    return text


def _plain_heredocs(cmd):
    """v0.5.62: the command with those slashes taken out of its heredoc bodies. Not when the command names a shell (the body may
    then be run), and not on a body line that starts like a file command (`rm -rf x / y`)."""
    if "<<" not in cmd or SHELLS.search(cmd):
        return cmd

    def body(m):
        if RUNS.search(m.group(4)):
            return m.group(0)
        return m.group(1) + "".join(line if FILE_COMMAND.match(line) else _without_slashes(line)
                                    for line in m.group(4).splitlines(keepends=True))
    return HEREDOC.sub(body, cmd)


def _no_path(words, token, shown, shows, shell):
    """True when `shown` is only text (v0.5.60, wider in v0.5.62): an argument of echo / printf / tr in a command that only shows
    things; or a lone slash, when no shell is named in the command, inside a sed / awk / grep / git pattern, as the delimiter of cut / awk / sort, or in
    `python3 -c` / `node -e` code where SLASHES explains every one. On macOS a lone `/` is the folder that holds every link,
    so `4 / 2` was refused as a write to it. Used only for folders that hold a link, never for a path in one."""
    tool = _command(words)
    if tool in PRINTS:
        return token not in words[:1] and shows
    if not _lone(shown) or token not in words or shell or RUNS.search(token):
        return False
    before = words[words.index(token) - 1] if words.index(token) else ""
    if _lone(token):
        return DELIMITED.get(tool) == before
    if tool in SCRIPTED:
        return not token.startswith("-")
    return CODE.get(tool) == before and not any(_lone(w) for w in guard_secrets.WORD.findall(_without_slashes(token)))


GIT_VIEWS = frozenset(("status", "diff", "log", "show", "ls-files", "grep", "blame", "shortlog"))
GIT_ACTS = ("--no-index", "--output", "--ext-diff", "--textconv", "-O", "--open-files-in-pager")


def _git_view(words):
    """v0.5.62: True for a plain `git status|diff|log|...` of this repo. Git does not follow the `.uno` link, so naming it reads
    nothing below it. Options before the subcommand (-C, -c, --git-dir) are not plain."""
    rest = [w for w in words[1:] if w not in ("--no-pager", "-P")] if words[:1] == ["git"] else []
    return bool(rest) and rest[0] in GIT_VIEWS and not any(a.startswith(GIT_ACTS) for a in rest[1:])


def _recursive(words):
    """True when the segment's tool may read below a folder it is given."""
    tool, args = (words[0], words[1:]) if words else ("", [])
    if tool in NOT_RECURSIVE or tool in MOVES:
        return False
    short = _short_flags(args)
    if tool == "ls":
        return "R" in short or "--recursive" in args
    if tool == "diff":
        return "r" in short or "--recursive" in args
    return True


def _bash_find(cmd, cwd, ctx):
    """-> (shown, link name, rule, folder?) for the first denied part of a Bash command, or None.

    The command is split into segments with quotes, backslashes and braces removed (unreadable + names a
    linked folder -> deny). Each segment has a run folder: the last `cd X` / `pushd X` (`popd` pops), for a
    command that is not read-only also its `-C X` / `--chdir` / `--directory` / `--git-dir` / `--work-tree`
    folder or a leading `GIT_DIR=` / `GIT_WORK_TREE=`, else cwd. Relative words are resolved against cwd,
    every cd target so far and the run folder. Denied, in this order:
      - a word that names a linked folder (`.../<linked name>/...`) but cannot be resolved there or to our
        own project or the temp folder (shell variables, $(...), an unknown folder);
      - a redirect target inside a linked path, or a folder holding one;
      - a segment (other than a pure cd/pushd/popd) whose run folder is inside a linked path;
      - when any word is inside a linked path: any segment that is not a read-only command (READ_ONLY or a
        pure consumer, without the flags _read_only refuses);
      - a folder holding a linked path named by a segment that is not read-only;
      - then the read rules for every word (files: zones / deny rules / data folder; folders: walked)."""
    links, links_hit = ctx["links"], None
    cmd = _plain_heredocs(cmd)
    try:
        segs = _split(cmd)
    except ValueError:
        links_hit = _mentions(_unquote(cmd), links)
        if links_hit:
            return cmd[:80], links_hit["name"], "the command cannot be read safely (quotes or braces)", False
        segs = _segments(LOOSE.findall(_unquote(cmd)), braces=False)
    base = os.path.realpath(cwd)
    base_shown, bases, stack, infos = ".", [base], [], []
    for seg in segs:
        words = seg["words"]
        head = words[0] if words else ""
        if head == "popd":
            if stack:
                base, base_shown = stack.pop()
            infos.append((seg, "move", base_shown, base, list(bases)))
            continue
        if head in ("cd", "pushd"):
            target = next((w for w in words[1:] if not w.startswith("-")), None)
            full = next((f for _, f in guard_secrets.candidates(target, base)), None) if target else None
            if full:
                if head == "pushd":
                    stack.append((base, base_shown))
                base, base_shown = os.path.realpath(full), target
                bases.append(base)
            infos.append((seg, "move", base_shown, base, list(bases)))
            continue
        kind = "read" if _read_only(words) else "other"
        run_shown, run = (_run_folder(words, base) if kind == "other" else None) or (base_shown, base)
        infos.append((seg, kind, run_shown, run, list(dict.fromkeys(bases + [run]))))

    tmp = [os.path.realpath(tempfile.gettempdir()), os.path.realpath("/tmp")]
    resolved, seen, shows, shell = [], set(), _only_shows(cmd, infos), bool(SHELLS.search(cmd))
    for i, (seg, kind, run_shown, run, seg_bases) in enumerate(infos):
        for token in seg["words"] + seg["outs"] + seg["ins"]:
            link = _unresolved(token, seg_bases, links, ctx["root"], tmp)
            if link:
                return token, link["name"], "a path to it that cannot be resolved (shell variable, $(...), unknown folder)", False
        for token in seg["outs"]:
            for b in seg_bases:
                for shown, full in guard_secrets.candidates(token, b):
                    real = os.path.realpath(full)
                    link = _owner(real, links) or (_contained(real, links) if os.path.isdir(real) else None)
                    if link:
                        return shown, link["name"], "writes are not allowed", False
                    if _protected(real, full, ctx["own"]):
                        return shown, None, "link record", False
        if kind != "move":
            link = _owner(run, links)
            if link:
                return run_shown, link["name"], "no command may run inside it, only cd out of it", True
        for token in seg["words"] + seg["ins"]:
            for b in seg_bases:
                for shown, full in guard_secrets.candidates(token, b):
                    real = os.path.realpath(full)
                    if ctx["own"] and _same(full, ctx["own"]["uno"]) and _git_view(seg["words"]):
                        continue
                    if (i, real) not in seen and not (_no_path(seg["words"], token, shown, shows, shell) and not _owner(real, links)):
                        seen.add((i, real))
                        resolved.append((i, shown, real, full))

    touched = next(((shown, link) for _, shown, real, _ in resolved if (link := _owner(real, links))), None)
    if touched and any(kind == "other" for _, kind, _, _, _ in infos):
        return touched[0], touched[1]["name"], "writes are not allowed (only read-only commands may name it)", False
    for i, shown, real, lexical in resolved:
        if infos[i][1] != "other":
            continue
        holder = _contained(real, links) if os.path.isdir(real) else None
        if holder:
            return shown, holder["name"], "writes are not allowed", False
        if _protected(real, lexical, ctx["own"]):
            return shown, None, "link record", False

    walked = set()
    for i, shown, real, _ in resolved:
        if infos[i][1] == "move":
            continue  # cd / pushd only move; what runs there is checked by its run folder
        words = infos[i][0]["words"]
        follow = _follows(words)
        names = _names_only(words)
        if (real, follow, names) in walked:  # `names` is part of the key: a names-only check must not hide a later content read
            continue
        walked.add((real, follow, names))
        hit = _read_hit(shown, real, follow, _recursive(words), ctx, names_only=names)
        if hit:
            return hit
    for i, (seg, kind, run_shown, run, _) in enumerate(infos):
        if kind == "move" or not _follows(seg["words"]) or not _under(run, ctx["root"]):
            continue
        head = seg["words"][0] if seg["words"] else ""
        if any(shown != head and os.path.exists(real) for j, shown, real, _ in resolved if j == i):
            continue  # the segment names its own paths; they were walked above
        hit = _read_hit(run_shown, run, True, True, ctx)
        if hit:
            return hit
    return None


def _unresolved(token, bases, links, own_root, tmp):
    """The link a word names as `.../<linked name>/...` when that word cannot be resolved inside a linked
    path, our own project or the temp folder (it holds $VAR / $(...) / backticks, or points elsewhere)."""
    link = _mentions(token, links)
    if not link:
        return None
    if EXPANSION.search(token):
        return link
    for piece in guard_secrets.WORD.findall(token):
        if not _mentions(piece, links):
            continue
        ok = False
        for b in bases:
            for _, full in guard_secrets.candidates(piece, b):
                real = os.path.realpath(full)
                if _owner(real, links) or _contained(real, links) or any(_under(real, t) for t in [own_root] + tmp):
                    ok = True
        if not ok:
            return link
    return None


# ---------- one check for every tool ----------

def _names_only(words):
    """True when the segment lists one level of names and nothing more: `ls` without -R / --recursive. Nothing
    that goes down the tree (ls -R, find) qualifies: it would show names inside forbidden folders."""
    if _command(words) != "ls":
        return False
    args = [w for w in words if w.startswith("-")]
    return "R" not in _short_flags(args) and "--recursive" not in args


def _one_level(pattern):
    """True for a Glob pattern that stays in the folder it is given (no `/`, no `**`)."""
    return isinstance(pattern, str) and bool(pattern) and "/" not in pattern and "**" not in pattern


def _read_hit(shown, path, follow, recursive, ctx, names_only=False):
    """-> (shown, link name, rule, folder?) when reading `path` is denied, or None. A folder inside a
    linked path, or holding one, is walked; so is a folder in our own project when `follow` is set.
    names_only (ls, find, the Glob tool) on a folder under a link's root skips the walk: it is denied only
    when a file directly inside that folder would be (the folder is `.git`, `secrets/`, a forbidden folder)."""
    links = ctx["links"]
    link = _owner(path, links)
    is_dir = os.path.isdir(path)
    holder = _contained(path, links) if is_dir and not link else None
    own = ctx.get("own")
    if holder and own and _under(path, own["data"]) and not _under(path, own["worktrees"]):
        # our own data folder: only its linked-worktrees/ holds linked files, and only a recursive read gets there
        if not recursive or not os.path.isdir(own["worktrees"]):
            return None
        hit = _walk_rule(own["worktrees"], links, ctx["limit"], ctx["memo"], follow)
        return (shown, hit[0], hit[1].replace("holds ", "holds linked-worktrees/", 1), True) if hit else None
    if names_only and is_dir and link and _under(path, link["root"]) \
            and not any(k in link and _under(path, link[k]) for k in ("data", "worktree")):
        rule = _read_rule(os.path.join(path, "_probe"), link, ctx["memo"])
        return (shown, link["name"], rule, True) if rule else None
    if is_dir and (link or holder or (follow and _under(path, ctx["root"]))):
        hit = _walk_rule(path, links, ctx["limit"], ctx["memo"], follow)
        return (shown, hit[0], hit[1], True) if hit else None
    rule = _read_rule(path, link, ctx["memo"]) if link else None
    return (shown, link["name"], rule, False) if rule else None


def _tool_targets(event, cwd):
    """-> [(shown, resolved, lexical, writes?)] for the paths an Edit/Read-family tool call names."""
    tool = event.get("tool_name")
    tin = event.get("tool_input") or {}
    if not isinstance(tin, dict):
        return []
    found = [v for k in ("file_path", "path", "notebook_path") if isinstance(v := tin.get(k), str) and v]
    if tool in ("Grep", "Glob") and not found:
        found.append(cwd)
    if tool == "Glob" and isinstance(tin.get("pattern"), str) and tin["pattern"]:
        found.append(os.path.join(tin.get("path") or cwd, tin["pattern"]))
    edit = tool in EDIT_TOOLS
    return [(p, _resolve(cwd, p), os.path.normpath(os.path.join(cwd, os.path.expanduser(p))), edit) for p in found]


def _find(event, project_root, cache, limit):
    """-> (shown path, link name, rule, folder?) for the first denied path, or None."""
    links = _valid_links(cache)
    tool = event.get("tool_name")
    if tool not in EDIT_TOOLS and tool not in READ_TOOLS and tool != "Bash":
        return None
    own = _own_record(project_root)
    if not links and not (own and os.path.exists(own["cache"])):
        return None  # no links and no links.json: nothing to guard
    _deps()
    own_root = os.path.realpath(project_root)
    ctx = {"links": links, "root": own_root, "memo": {}, "limit": limit, "own": own}
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) and event.get("cwd") else project_root
    if tool == "Bash":
        tin = event.get("tool_input")
        cmd = tin.get("command") if isinstance(tin, dict) else None
        return _bash_find(cmd, cwd, ctx) if isinstance(cmd, str) else None
    glob_level = tool == "Glob" and _one_level((event.get("tool_input") or {}).get("pattern"))
    for shown, path, lexical, write in _tool_targets(event, cwd):
        link = _owner(path, links)
        if write and link:
            return shown, link["name"], "writes are not allowed", False
        if write and _protected(path, lexical, own):
            return shown, None, "link record", False
        if write:
            continue
        hit = _read_hit(shown, path, False, tool == "Grep", ctx, names_only=glob_level)
        if hit:
            return hit
    return None


def decide(event, project_root, cache, limit=WALK_LIMIT):
    """-> the deny reason (English line, then Thai line), or None to allow."""
    hit = _find(event, project_root, cache, limit)
    if hit is None:
        return None
    shown, name, rule, folder = hit
    if name is None:
        return (f"UNO: '{shown}' is this project's link record (.uno/links.json, .uno/linked-worktrees/, the .uno link); "
                f"only links.py changes it. Use /core:link to change links.\n"
                f"UNO: '{shown}' เป็นข้อมูลลิงก์ของโปรเจ็ตนี้ (.uno/links.json, .uno/linked-worktrees/, ลิงก์ .uno) "
                f"แก้ได้ผ่าน links.py เท่านั้น ใช้ /core:link เพื่อเปลี่ยนลิงก์")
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
    event = None
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            return 0
        tool = event.get("tool_name")
        if tool not in EDIT_TOOLS and tool not in READ_TOOLS and tool != "Bash":
            return 0
        root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
        if not os.path.exists(os.path.join(root, ".uno", CACHE_NAME)):
            return 0  # unlinked: one stat, no imports
        import links
        cache = links.load_cache(os.path.join(root, ".uno"))
        reason = decide(event, root, cache)
        if not reason:
            return 0
        audit(root, event, reason)
        print(reason, file=sys.stderr)
        return 2
    except Exception:
        import hook_log
        hook_log.crashed("guard_links", event)
        return 0


if __name__ == "__main__":
    sys.exit(main())
