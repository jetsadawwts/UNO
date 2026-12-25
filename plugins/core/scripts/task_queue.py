#!/usr/bin/env python3
"""UNO task queue: which task to do first, from `.uno/tasks.md` (v0.5.48). Read-only.

Usage: task_queue.py [--tasks PATH] [--data-root DIR] [--json]

Rules (the Rust dashboard follows the same ones; both pass tests/fixtures/task_queue_cases.json):
- Only `ready` and `proposed` tasks are in the queue. `done`/`merged` count as finished.
- Priority P1 (first) · P2 · P3. Empty or unknown counts as 2 for ordering and shows as "—".
- Effective priority: the best of the task's own and that of every open task waiting on it,
  directly or through others. `raised_by` names the waiting task that raised it.
- Groups, in order: ready (ready, nothing to wait for) · proposed (needs the owner) ·
  waiting (a dependency is open, dropped, missing, or leads back to the task: cycle).
- Cross-project dependency (v0.5.54): `<project>:T<n>` in depends_on waits on that task in
  `<data-root>/<project>/tasks.md` (default `~/UNO/data`). done/merged = finished; any other status = open;
  unknown project or task, or an unreadable file = missing. It shows as `waits for <project> T<n>`.
- Closed tasks may be in `tasks-archive.md` next to `tasks.md` (v0.5.64, archive_tasks.py); a row in `tasks.md` wins.
- Within a group: effective priority, own priority, task number.
"""
import argparse
import json
import os
import re
import sys

DONE = {"done", "merged"}
DROPPED = {"dropped", "won't", "wont"}
TASK_ID = re.compile(r"T[0-9]+")
# Same as the dashboard: an id ends at any character that is not an ASCII letter or digit (Thai text, `_`, `(`).
DEP_ID = re.compile(r"(?<![A-Za-z0-9])[Tt][0-9]+(?![A-Za-z0-9])")
# `<project>:T<n>`: the name is the whole run of [A-Za-z0-9_.-] before the colon; it must match the project-name rule
# (case-sensitive, 1-64 chars, starts with a letter or digit, no dot, so `a.b:T1` is not cross)
# (the dashboard scans the same way). It is cut out of the cell before DEP_ID, so `his-api:T5` is never a local T5.
CROSS_ID = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_-]{0,63}):([Tt][0-9]+)(?![A-Za-z0-9])")
GROUPS = ("ready", "proposed", "waiting")


def cells(line):
    parts = line.strip().strip("|").split("|")
    return [p.strip() for p in parts]


def word(cell):
    """First word of a cell, lower-case, without `*` or backticks anywhere (`**P2** (asked)` -> `p2`)."""
    parts = cell.replace("*", "").replace("`", "").lower().split()
    return parts[0] if parts else ""


def parse(text):
    """Rows of the task tables, first row per id, as dicts: id, title, status, priority, deps (local ids),
    cross ([(project, "T<n>")] from `<project>:T<n>` tokens)."""
    tasks, seen, cols = [], set(), None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        c = cells(line)
        if c and c[0] == "ID":
            cols = {}
            for i, name in enumerate(c):
                cols.setdefault(name, i)  # a repeated header name: the first column wins
            continue
        if not cols or "Status" not in cols:
            continue
        tid = c[0] if c else ""
        if not TASK_ID.fullmatch(tid) or tid in seen:
            continue
        seen.add(tid)
        get = lambda name: c[cols[name]] if name in cols and cols[name] < len(c) else ""
        status = word(get("Status"))
        prio = word(get("Priority")).upper()
        cell, cross = get("depends_on"), []
        for proj, d in CROSS_ID.findall(cell):
            if (proj, d.upper()) not in cross:
                cross.append((proj, d.upper()))
        deps = []
        for d in (x.upper() for x in DEP_ID.findall(CROSS_ID.sub(" ", cell))):
            if d not in deps:
                deps.append(d)
        tasks.append({"id": tid, "title": get("Task"), "status": status,
                      "priority": int(prio[1]) if prio in ("P1", "P2", "P3") else None, "deps": deps, "cross": cross})
    return tasks


def num(tid):
    return int(tid[1:])


def rank(t):
    return t["priority"] if t["priority"] is not None else 2


def queue(tasks, cross_status=None):
    """cross_status(project, task_id) -> "done" | "open" | "missing"; None = every cross dependency is missing."""
    cross_status = cross_status or (lambda project, tid: "missing")
    by_id = {t["id"]: t for t in tasks}
    open_ids = {t["id"] for t in tasks if t["status"] not in DONE and t["status"] not in DROPPED}
    waiters = {}
    for t in tasks:
        if t["id"] in open_ids:
            for d in t["deps"]:
                waiters.setdefault(d, []).append(t["id"])

    def reaches(start, target):
        stack, seen = [start], set()
        while stack:
            cur = stack.pop()
            if cur == target:
                return True
            # a closed task no longer waits on anything: its old depends_on cannot close a cycle
            if cur in seen or cur not in open_ids:
                continue
            seen.add(cur)
            stack.extend(by_id[cur]["deps"])
        return False

    def all_waiters(tid):
        out, stack = set(), list(waiters.get(tid, []))
        while stack:
            w = stack.pop()
            if w in out or w == tid:
                continue
            out.add(w)
            stack.extend(waiters.get(w, []))
        return out

    items = []
    for t in tasks:
        if t["status"] not in ("ready", "proposed"):
            continue
        own = rank(t)
        best = None
        for w in all_waiters(t["id"]):
            r = rank(by_id[w])
            if r < own and (best is None or (r, num(w), w) < (rank(by_id[best]), num(best), best)):
                best = w
        waits = []
        for d in t["deps"]:
            if d == t["id"] or reaches(d, t["id"]):
                waits.append({"id": d, "why": "cycle"})
            elif d not in by_id:
                waits.append({"id": d, "why": "missing"})
            elif by_id[d]["status"] in DROPPED:
                waits.append({"id": d, "why": "dropped"})
            elif by_id[d]["status"] not in DONE:
                waits.append({"id": d, "why": "open"})
        for proj, d in t.get("cross", []):
            state = cross_status(proj, d)
            if state != "done":
                waits.append({"id": f"{proj} {d}", "why": "open" if state == "open" else "missing"})
        items.append({"id": t["id"], "title": t["title"],
                      "group": "waiting" if waits else t["status"],
                      "own": t["priority"], "effective": rank(by_id[best]) if best else own,
                      "raised_by": best, "waits": waits})
    items.sort(key=lambda i: (GROUPS.index(i["group"]), i["effective"],
                              i["own"] if i["own"] is not None else 2, num(i["id"]), i["id"]))
    return items


def text_view(items):
    names = {"ready": "Ready to start", "proposed": "Waiting for owner approval", "waiting": "Blocked"}
    lines, n = [], 0
    for g in GROUPS:
        group = [i for i in items if i["group"] == g]
        if not group:
            continue
        lines.append(f"{names[g]}:")
        for i in group:
            n += 1
            own = f"P{i['own']}" if i["own"] else "—"
            extra = []
            if i["raised_by"]:
                extra.append(f"raised to P{i['effective']} because {i['raised_by']} waits on it")
            if i["waits"]:
                extra.append("waits for " + ", ".join(f"{w['id']} ({w['why']})" for w in i["waits"]))
            lines.append(f"  {n}. {i['id']} [{own}] {i['title']}" + (f" — {'; '.join(extra)}" if extra else ""))
    return "\n".join(lines) if lines else "Queue is empty: no ready or proposed tasks."


def archive_of(path):
    return os.path.join(os.path.dirname(path), "tasks-archive.md")


def read_tasks(path):
    """The text of a `tasks.md`, then of its archive (an unreadable archive counts as none)."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    try:
        with open(archive_of(path), encoding="utf-8") as f:
            return text + "\n" + f.read()
    except (OSError, UnicodeDecodeError):
        return text


def data_root_status(root):
    """cross_status reading `<root>/<project>/tasks.md`; each file is read once."""
    cache = {}

    def status(project, tid):
        if project not in cache:
            try:
                cache[project] = {t["id"]: t["status"] for t in reversed(parse(read_tasks(os.path.join(root, project, "tasks.md"))))}
            except (OSError, UnicodeDecodeError):
                cache[project] = None
        found = cache[project]
        if found is None or tid not in found:
            return "missing"
        return "done" if found[tid] in DONE else "open"
    return status


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tasks", default=os.path.join(".uno", "tasks.md"))
    ap.add_argument("--data-root", help="folder holding every project's data folder (default: ~/UNO/data)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        text = read_tasks(a.tasks)
    except OSError:
        print(f"no {a.tasks}")
        return 0
    except UnicodeDecodeError:
        print(f"cannot read {a.tasks}: not UTF-8 (save it as UTF-8)")
        return 0
    root = a.data_root
    if root is None:
        try:
            import links  # same folder as this script; the passwd home, never $HOME
            root = os.path.join(links.default_home(), "UNO", "data")
        except Exception:
            root = os.path.join(os.path.expanduser("~"), "UNO", "data")
    items = queue(parse(text), data_root_status(root))
    if a.json:
        print(json.dumps([{k: i[k] for k in ("id", "group", "own", "effective", "raised_by", "waits")} for i in items],
                         ensure_ascii=False))
    else:
        print(text_view(items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
