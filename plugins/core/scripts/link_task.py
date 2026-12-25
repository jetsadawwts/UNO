#!/usr/bin/env python3
"""Hand a follow-up task to a linked project (v0.5.54).

  link_task.py add --to <project> --from <project>:T<n> --title "..." [--breaking]
                   [--change "..."]... [--hit file:line]... [--home DIR]

Adds one row to the `--to` project's `<data>/tasks.md`: status `proposed` (the owner approves it there), priority
P2 (P1 with --breaking), `depends_on` = `<from-project>:T<n>`, Notes starting `from <from-project> T<n>` followed by the
changes and `file:line` hits. Prints the new task id. The row is written through the table only, with the next free T<n>.

`--from` must be the session's own project: walk up from the working folder to the first folder holding `.uno`, and
take the name of the data folder it points to. A different name, or no `.uno`, is refused (so a session in A cannot
write on behalf of B). Refuses (exit 2, nothing written) when the two projects are not linked (the cache `<data of --from>/links.json`, written
by links.py, is the only source), when `tasks.md` has no task table (`| ID | ... | Status |`), when that table lacks a
Task, depends_on or Notes column, or on bad arguments.
When a row whose Notes start `from <from-project> T<n>` already exists, the new --change/--hit texts it does not list
yet are added to that row's Notes (each once), nothing else changes, and its id is printed (exit 0): one source task
gives one row. A row that is already in `tasks-archive.md` (v0.5.64) is closed: its id is printed and nothing is added;
the next free id counts both files. The read-modify-write holds an fcntl lock on `<data>/tasks.md.lock`, so parallel hand-offs never lose a
row. `--home` is for tests (default: the passwd home, never $HOME). Python 3 stdlib only.
"""
import argparse
import contextlib
import os
import re
import sys
import tempfile

try:
    import fcntl
except ImportError:  # not on POSIX: no lock (UNO runs on macOS and Linux)
    fcntl = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import links  # noqa: E402  (same folder)

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
SOURCE = re.compile(r"([A-Za-z0-9][A-Za-z0-9_-]{0,63}):(T[0-9]+)\Z")
TASK_ID = re.compile(r"T[0-9]+\Z")


def cells(line):
    return [p.strip() for p in line.strip().strip("|").split("|")]


def flat(text):
    """One line, no table separator: what a cell may hold."""
    return " ".join(text.replace("|", "/").split())


def own_project(cwd):
    """Name of the project the session works in: the data folder `.uno` points to, found upward from `cwd`."""
    cur = os.path.realpath(cwd)
    while True:
        if os.path.lexists(os.path.join(cur, ".uno")):
            return os.path.basename(os.path.realpath(os.path.join(cur, ".uno")))
        parent = os.path.dirname(cur)
        if parent == cur:
            raise ValueError("no .uno folder above the working folder: run this from inside an onboarded project")
        cur = parent


def linked_data(home, source, target):
    """`<data>` of `target` when `source`'s cache lists it, else raise ValueError."""
    for entry in links.load_cache(links.data_of(home, source)):
        if entry.get("name") == target and isinstance(entry.get("data"), str) and entry["data"]:
            return entry["data"]
    raise ValueError(f"{source} and {target} are not linked (run /core:link first)")


def find_table(lines):
    """-> (header index, last row index, column names) of the first table with ID and Status columns, or None."""
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if c and c[0] == "ID" and "Status" in c:
            last = i
            while last + 1 < len(lines) and lines[last + 1].strip().startswith("|"):
                last += 1
            return i, last, c
    return None


@contextlib.contextmanager
def locked(path):
    """Hold an exclusive fcntl lock on `<path>.lock` (e.g. tasks.md.lock) for a read-modify-write of `path`."""
    if fcntl is None:
        yield
        return
    fd = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)  # closing releases the lock


def merge_notes(note, changes, hits):
    """`note` (a Notes cell written by add) with the changes and hits it does not list yet, each once."""
    m = re.match(r"(.*?)(?:\. changes: (.*?))?(?:\. hits: (.*))?\Z", note)
    head, old_c, old_h = m.group(1), m.group(2), m.group(3)
    cs = old_c.split("; ") if old_c else []
    hs = old_h.split(", ") if old_h else []
    cs += [x for x in dict.fromkeys(flat(c) for c in changes) if x and x not in cs]
    hs += [x for x in dict.fromkeys(flat(h) for h in hits) if x and x not in hs]
    parts = [head] + (["changes: " + "; ".join(cs)] if cs else []) + (["hits: " + ", ".join(hs)] if hs else [])
    return ". ".join(parts)


def add(home, to, source, title, breaking=False, changes=(), hits=(), cwd=None):
    """-> task id. Raises ValueError on a refusal."""
    proj, src_id = source
    mine = own_project(cwd or os.getcwd())
    if mine != proj:
        raise ValueError(f"--from names {proj}, but this session works in {mine}: a task can only be sent on behalf of your own project")
    data = linked_data(home, proj, to)
    path = os.path.join(data, "tasks.md")
    with locked(path):
        return _add_locked(path, proj, src_id, title, breaking, changes, hits)


def _add_locked(path, proj, src_id, title, breaking, changes, hits):
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"cannot read {path}: {e}")
    lines = text.split("\n")
    table = find_table(lines)
    if table is None:
        raise ValueError(f"{path} has no task table (| ID | ... | Status |)")
    head, last, cols = table
    if not {"Task", "depends_on", "Notes"} <= set(cols):
        raise ValueError(f"{path}: the task table needs Task, depends_on and Notes columns")
    origin = f"from {proj} {src_id}"
    seen = re.compile(re.escape(origin) + r"(?![A-Za-z0-9])")
    top, at = 0, cols.index("Notes")
    for tid, notes in _archived(os.path.join(os.path.dirname(path), "tasks-archive.md")):
        top = max(top, int(tid[1:]))
        if seen.match(notes):
            return tid
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if c and TASK_ID.match(c[0]):
            top = max(top, int(c[0][1:]))
            notes = c[at] if len(c) > at else ""
            if seen.match(notes):  # only at the start of the Notes cell
                merged = merge_notes(notes, changes, hits)
                if merged != notes:
                    c += [""] * (len(cols) - len(c))
                    c[at] = merged
                    lines[i] = "| " + " | ".join(c) + " |" + ("\r" if line.endswith("\r") else "")
                    _write(path, lines)
                return c[0]
    tid = f"T{top + 1}"
    notes = [origin + (" (breaking)" if breaking else "")]
    if changes:
        notes.append("changes: " + "; ".join(flat(x) for x in changes))
    if hits:
        notes.append("hits: " + ", ".join(flat(x) for x in hits))
    note = ". ".join(notes)
    row = {"ID": tid, "Task": flat(title), "Priority": "P1" if breaking else "P2",
           "depends_on": f"{proj}:{src_id}", "Status": "proposed", "Notes": note}
    crlf = lines[head].endswith("\r")  # keep the file's line endings
    new = "| " + " | ".join(row.get(name, "") for name in cols) + " |" + ("\r" if crlf else "")
    lines.insert(last + 1, new)
    _write(path, lines)
    return tid


def _archived(path):
    """[(task id, Notes cell)] of the closed tasks; none when there is no archive."""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"cannot read {path}: {e}")  # guessing the next id could use one twice
    out, at = [], None
    for line in lines:
        if line.strip().startswith("|"):
            c = cells(line)
            if c[0] == "ID":
                at = c.index("Notes") if "Notes" in c else None
            elif TASK_ID.match(c[0]):
                out.append((c[0], c[at] if at is not None and at < len(c) else ""))
    return out


def _write(path, lines):
    crlf = any(l.endswith("\r") for l in lines)
    out = "\n".join(lines)
    if not out.endswith("\n"):
        out += "\r\n" if crlf else "\n"
    fd, tmp = tempfile.mkstemp(prefix=".tasks-", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(out)
        os.chmod(tmp, os.stat(path).st_mode & 0o7777)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(prog="link_task.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("--to", required=True, help="project that gets the proposed task")
    p.add_argument("--from", dest="source", required=True, help="<this project>:T<n> that causes it")
    p.add_argument("--title", required=True)
    p.add_argument("--breaking", action="store_true", help="P1: the change breaks what the other project relies on")
    p.add_argument("--change", action="append", default=[], help="one change, repeatable")
    p.add_argument("--hit", action="append", default=[], help="file:line in the other project, repeatable")
    p.add_argument("--home", help="home folder (default: from the passwd entry)")
    a = ap.parse_args(argv)
    home = os.path.realpath(a.home) if a.home else links.default_home()
    try:
        m = SOURCE.match(a.source)
        if not m:
            raise ValueError(f"--from must look like <project>:T<n>, got '{a.source}'")
        if not NAME.match(a.to):
            raise ValueError(f"--to must be a project name, got '{a.to}'")
        if not flat(a.title):
            raise ValueError("--title is empty")
        print(add(home, a.to, (m.group(1), m.group(2)), a.title, a.breaking, a.change, a.hit))
    except ValueError as e:
        print(f"link_task.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
