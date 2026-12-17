#!/usr/bin/env python3
"""Hand a follow-up task to a linked project (v0.5.52).

  link_task.py add --to <project> --from <project>:T<n> --title "..." [--breaking]
                   [--change "..."]... [--hit file:line]... [--home DIR]

Adds one row to the `--to` project's `<data>/tasks.md`: status `proposed` (the owner approves it there), priority
P2 (P1 with --breaking), `depends_on` = `<from-project>:T<n>`, Notes starting `from <from-project> T<n>` followed by the
changes and `file:line` hits. Prints the new task id. The row is written through the table only, with the next free T<n>.

Refuses (exit 2, nothing written) when the two projects are not linked (the cache `<data of --from>/links.json`, written
by links.py, is the only source), when `tasks.md` has no task table (or no depends_on column), or on bad arguments.
When a row `from <from-project> T<n>` already exists, prints its id and exits 0 (running twice adds one task).
`--home` is for tests (default: the passwd home, never $HOME). Python 3 stdlib only.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import links  # noqa: E402  (same folder)

NAME = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
SOURCE = re.compile(r"([a-z0-9][a-z0-9-]*):(T[0-9]+)\Z")
TASK_ID = re.compile(r"T[0-9]+\Z")


def cells(line):
    return [p.strip() for p in line.strip().strip("|").split("|")]


def flat(text):
    """One line, no table separator: what a cell may hold."""
    return " ".join(text.replace("|", "/").split())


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


def add(home, to, source, title, breaking=False, changes=(), hits=()):
    """-> task id. Raises ValueError on a refusal."""
    proj, src_id = source
    data = linked_data(home, proj, to)
    path = os.path.join(data, "tasks.md")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"cannot read {path}: {e}")
    lines = text.split("\n")
    table = find_table(lines)
    if table is None:
        raise ValueError(f"{path} has no task table (| ID | ... | Status |)")
    head, last, cols = table
    if "depends_on" not in cols or "Task" not in cols:
        raise ValueError(f"{path}: the task table needs Task and depends_on columns")
    origin = f"from {proj} {src_id}"
    seen = re.compile(re.escape(origin) + r"(?![A-Za-z0-9])")
    top = 0
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if c and TASK_ID.match(c[0]):
            top = max(top, int(c[0][1:]))
            if seen.search(line):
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
    if "Notes" not in cols:
        row["Task"] += f" ({origin})"
    new = "| " + " | ".join(row.get(name, "") for name in cols) + " |"
    lines.insert(last + 1, new)
    out = "\n".join(lines)
    if not out.endswith("\n"):
        out += "\n"
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(out)
    os.replace(tmp, path)
    return tid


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
