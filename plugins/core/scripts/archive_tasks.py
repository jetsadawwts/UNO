#!/usr/bin/env python3
"""Move closed work out of `.uno/tasks.md` into `.uno/tasks-archive.md` next to it (v0.5.64).

  archive_tasks.py [--tasks PATH] [--dry-run]

Every member that reads `tasks.md` pays for all of it. On a project with 85 tasks, 79% of the file was closed work.
Moved: rows whose Status is done, merged, dropped or won't, and Done log entries (`### T<n> …`) after the newest KEEP.
Kept: open rows, the rows of the newest KEEP entries, and every other line as it is (other sections, comments, lists).
Rows go under a table with the same header, so columns that changed over time stay right. A task closed again after it
was reopened replaces its old row. `task_queue.py`, `link_task.py` and the dashboard read both files.

Under the title of `tasks.md` one line says where closed tasks are and which id was used last, so no id is used twice.
Safe: the lock of link_task.py, the archive is written first, both writes are atomic, and nothing is written unless
every task is still there with its status. Prints one line. Exit 0 also when there is nothing to move; 2 on a refusal.
"""
import argparse
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from link_task import locked  # noqa: E402  (same folder)
from task_queue import DONE, DROPPED, TASK_ID, archive_of, cells, parse, word  # noqa: E402

KEEP = 5
ENTRY = re.compile(r"###\s+(T[0-9]+)\b")
POINTER = re.compile(r"> Closed tasks: .*last id used: T[0-9]+\.\s*\Z")
CLOSED = DONE | DROPPED


def split_entries(lines):
    """-> (index of the first entry, [(task id, lines)], index after the last) of `## Done log`; comments are not entries."""
    try:
        at = next(i for i, l in enumerate(lines) if re.match(r"##\s+Done log\b", l, re.I))
    except StopIteration:
        return None
    end = next((i for i in range(at + 1, len(lines)) if re.match(r"##\s", lines[i])), len(lines))
    entries, first, comment, i = [], None, False, at + 1
    while i < end:
        line = lines[i]
        if comment or "<!--" in line:
            comment = "-->" not in line[line.rfind("<!--") + 4 if "<!--" in line else 0:]
            if entries:
                entries[-1][1].append(line)
        elif line.startswith("### "):
            m = ENTRY.match(line)
            first = i if first is None else first
            entries.append((m.group(1) if m else None, [line]))
        elif entries:
            entries[-1][1].append(line)
        i += 1
    return (end if first is None else first), entries, end


def move(text, keep=KEEP):
    """-> (new text, [(header line, separator line, row line)], [entry text]) with what leaves `tasks.md`."""
    lines = text.split("\n")
    log, moved_entries, recent = split_entries(lines), [], set()
    if log:
        first, entries, end = log
        stay = entries[:keep]
        # An entry without a task id is somebody's own note: it stays.
        stay += [e for e in entries[keep:] if e[0] is None]
        moved_entries = ["\n".join(e[1]).strip("\n") for e in entries[keep:] if e[0] is not None]
        recent = {e[0] for e in entries[:keep]}
        if moved_entries:
            lines[first:end] = [l for e in stay for l in e[1]]
    out, rows, seen, head, sep, cols = [], [], set(), "", "", None
    for i, line in enumerate(lines):
        if line.strip().startswith("|"):
            c = cells(line)
            if c and c[0] == "ID":
                cols, head = c, line
                sep = lines[i + 1] if i + 1 < len(lines) and set(lines[i + 1].strip()) <= set("|-: ") else "|" + "---|" * len(c)
            elif cols and "Status" in cols and c and TASK_ID.fullmatch(c[0]) and c[0] not in seen:
                seen.add(c[0])
                at = cols.index("Status")
                if at < len(c) and word(c[at]) in CLOSED and c[0] not in recent:
                    rows.append((head, sep, line))
                    continue
        out.append(line)
    return "\n".join(out), rows, moved_entries


def merge(archive, name, rows, entries):
    """The archive's text with the moved rows and entries added; new entries come first."""
    if not archive:
        archive = (f"# UNO closed tasks: {name}\n\n> Moved here by `archive_tasks.py`. Open tasks are in `tasks.md`. "
                   "Search this file by id or word; do not read all of it.\n\n## Tasks\n\n## Done log\n")
    again = {cells(r[2])[0] for r in rows}
    lines = [l for l in archive.split("\n") if not (l.strip().startswith("|") and cells(l)[:1] and cells(l)[0] in again)]
    for head, sep, row in rows:
        heads = [i for i, l in enumerate(lines) if l.strip().startswith("|") and cells(l) == cells(head)]
        if heads:
            at = heads[-1]
            while at + 1 < len(lines) and lines[at + 1].strip().startswith("|"):
                at += 1
            lines.insert(at + 1, row)
        else:
            at = next(i for i, l in enumerate(lines) if re.match(r"##\s+Done log\b", l))
            lines[at:at] = [head, sep, row, ""]
    if entries:
        at = next(i for i, l in enumerate(lines) if re.match(r"##\s+Done log\b", l))
        lines[at + 1:at + 1] = [l for e in entries for l in e.split("\n") + [""]]
    return "\n".join(lines).rstrip("\n") + "\n"


def point(text, archive):
    """`text` with the one line under the title that names the archive and the last id used."""
    both = parse(text) + parse(archive)
    last = max((int(t["id"][1:]) for t in both), default=0)
    line = f"> Closed tasks: `tasks-archive.md` (search it by id or word) · last id used: T{last}."
    lines = [l for l in text.split("\n") if not POINTER.match(l)]
    at = next((i for i, l in enumerate(lines) if l.startswith("# ")), -1)
    lines.insert(at + 1, line)
    return "\n".join(lines)


def write(path, text, like):
    fd, tmp = tempfile.mkstemp(prefix=".tasks-", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.chmod(tmp, os.stat(like).st_mode & 0o7777)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def archive(path, dry=False):
    """-> the line to print. Raises ValueError on a refusal (nothing written)."""
    path = os.path.realpath(path)
    target = archive_of(path)
    if os.path.islink(target):
        raise ValueError("tasks-archive.md is a link; move it away and run again")
    try:
        text = read(path)
        old = read(target) if os.path.exists(target) else ""
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"cannot read the task files: {e}")
    if "\r" in text or "\r" in old:
        raise ValueError("the task files have Windows line endings; save them with LF first")
    if old and not re.search(r"^##\s+Done log\b", old, re.M):
        raise ValueError("tasks-archive.md has no `## Done log` section")
    kept, rows, entries = move(text)
    if not rows and not entries:
        return "nothing to move"
    new = merge(old, os.path.basename(os.path.dirname(path)), rows, entries)
    kept = point(kept, new)
    status = lambda t: {x["id"]: x["status"] for x in reversed(parse(t))}
    logged = lambda t: {l.strip() for l in t.split("\n") if ENTRY.match(l)}
    if {**status(new), **status(kept)} != {**status(old), **status(text)} or \
            logged(text) | logged(old) != logged(kept) | logged(new):
        raise ValueError("the result would lose or change a task; nothing was written")
    size = lambda t: round(len(t.encode()) / 1024)
    said = f"{len(rows)} closed task(s) and {len(entries)} log entr{'y' if len(entries) == 1 else 'ies'} to tasks-archive.md · tasks.md {size(text)} KB -> {size(kept)} KB"
    if dry:
        return "would move " + said
    write(target, new, path)
    write(path, kept, path)
    return "moved " + said


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tasks", default=os.path.join(".uno", "tasks.md"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.tasks):
        print(f"no {a.tasks}")
        return 0
    try:
        with locked(os.path.realpath(a.tasks)):
            print(archive(a.tasks, a.dry_run))
    except (ValueError, OSError) as e:
        print(f"archive_tasks: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
