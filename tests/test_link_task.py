#!/usr/bin/env python3
"""Tests for linked projects (v0.5.52): plugins/core/scripts/link_task.py (the hand-off of a proposed task).
Run: python3 tests/test_link_task.py (exit 0 = pass). Everything runs on a temp home; the real ~/UNO is never touched.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "plugins", "core", "scripts", "link_task.py")
QUEUE = os.path.join(ROOT, "plugins", "core", "scripts", "task_queue.py")
results = []

TABLE = """# UNO tasks: web-portal

| ID | Task | Priority | Level | Mode | Zones touched | Acceptance check | depends_on | Status | Branch | PR | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1 | first | P3 | L1 | small | normal | | — | done | | | |
| T2 | second | P2 | L1 | small | normal | | T1 | ready | | | |

## Escalations
"""


def check(label, got, want):
    results.append((label, got == want, got, want))


def queue_module():
    spec = importlib.util.spec_from_file_location("task_queue", QUEUE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def setup(tmp, table=TABLE, linked=True):
    home = os.path.join(tmp, "home")
    data = os.path.join(home, "UNO", "data")
    write(os.path.join(data, "web-portal", "tasks.md"), table)
    write(os.path.join(data, "his-api", "tasks.md"), "| ID | Task | Status |\n|---|---|---|\n| T5 | change | in-review |\n")
    links = [{"name": "web-portal", "root": os.path.join(home, "UNO", "projects", "web-portal"),
              "data": os.path.join(data, "web-portal"), "tier": "internal",
              "worktree": os.path.join(data, "his-api", "linked-worktrees", "web-portal")}] if linked else []
    write(os.path.join(data, "his-api", "links.json"), json.dumps({"version": 1, "links": links}))
    return home, os.path.join(data, "web-portal", "tasks.md")


def run(home, *args):
    r = subprocess.run([sys.executable, SCRIPT, "add", "--home", home, *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def main():
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="link-task-"))
    try:
        tq = queue_module()
        home, tasks = setup(os.path.join(tmp, "a"))
        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T5", "--title", "Update billing client",
                         "--change", "field renamed", "--change", "endpoint removed", "--hit", "src/billing.py:42")
        check("add: prints the new id", (rc, out), (0, "T3"))
        rows = {t["id"]: t for t in tq.parse(read(tasks))}
        t3 = rows.get("T3", {})
        check("add: row is proposed P2 and depends on the other project",
              (t3.get("status"), t3.get("priority"), t3.get("deps"), t3.get("cross")),
              ("proposed", 2, [], [("his-api", "T5")]))
        check("add: existing rows untouched", (rows["T1"]["status"], rows["T2"]["deps"]), ("done", ["T1"]))
        text = read(tasks)
        check("add: row is inside the table, before the next heading", text.index("| T3 |") < text.index("## Escalations"), True)
        row = next(l for l in text.splitlines() if l.startswith("| T3 |"))
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        check("add: cell count matches the header", len(cells), 12)
        check("add: notes name source, changes and hits",
              cells[-1].startswith("from his-api T5") and "field renamed" in cells[-1] and "endpoint removed" in cells[-1]
              and "src/billing.py:42" in cells[-1], True)
        waits = tq.queue(tq.parse(text), lambda p, t: "open")
        check("queue reads it: waiting for the other project", [(i["id"], i["group"], i["waits"]) for i in waits if i["id"] == "T3"],
              [("T3", "waiting", [{"id": "his-api T5", "why": "open"}])])
        done = tq.queue(tq.parse(text), lambda p, t: "done")
        check("queue reads it: proposed once the source is done", [i["group"] for i in done if i["id"] == "T3"], ["proposed"])

        before = read(tasks)
        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T5", "--title", "Other words")
        check("idempotent per source: prints the existing id", (rc, out), (0, "T3"))
        check("idempotent per source: file unchanged", read(tasks), before)
        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T50", "--title", "Other task")
        check("T50 is not T5: new row T4", (rc, out), (0, "T4"))

        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T6", "--title", "Breaking | change\nnext", "--breaking")
        t5 = {t["id"]: t for t in tq.parse(read(tasks))}.get("T5", {})
        check("breaking: P1, pipe and newline cannot break the row", (rc, out, t5.get("priority"), t5.get("title")),
              (0, "T5", 1, "Breaking / change next"))

        home2, tasks2 = setup(os.path.join(tmp, "b"), linked=False)
        before = read(tasks2)
        rc, out, err = run(home2, "--to", "web-portal", "--from", "his-api:T5", "--title", "x")
        check("unlinked: refused, nothing written", (rc, out, "not linked" in err, read(tasks2)), (2, "", True, before))

        home3, tasks3 = setup(os.path.join(tmp, "c"))
        rc, out, err = run(home3, "--to", "ghost", "--from", "his-api:T5", "--title", "x")
        check("project not in the cache: refused", (rc, "not linked" in err), (2, True))
        rc, out, err = run(home3, "--to", "web-portal", "--from", "his-api", "--title", "x")
        check("--from without a task id: refused", (rc, "<project>:T<n>" in err), (2, True))
        rc, out, err = run(home3, "--to", "../web-portal", "--from", "his-api:T5", "--title", "x")
        check("--to with a path: refused", rc, 2)

        home4, tasks4 = setup(os.path.join(tmp, "d"), table="# UNO tasks\n\nno table here\n")
        rc, out, err = run(home4, "--to", "web-portal", "--from", "his-api:T5", "--title", "x")
        check("no task table: refused, file unchanged", (rc, "no task table" in err, read(tasks4)), (2, True, "# UNO tasks\n\nno table here\n"))

        home5, tasks5 = setup(os.path.join(tmp, "e"), table="| ID | Task | Status |\n|---|---|---|\n| T1 | a | ready |\n")
        rc, out, err = run(home5, "--to", "web-portal", "--from", "his-api:T5", "--title", "x")
        check("no depends_on column: refused", (rc, "depends_on" in err), (2, True))

        home6, tasks6 = setup(os.path.join(tmp, "f"), table=TABLE.split("## Escalations")[0].rstrip("\n") + "\n| T9 | late | P2 | L1 | small | normal | | — | proposed | | | |")
        rc, out, _ = run(home6, "--to", "web-portal", "--from", "his-api:T5", "--title", "x")
        check("table at end of file without a newline: next id after the highest", (rc, out), (0, "T10"))
        check("table at end of file without a newline: file ends with a newline", read(tasks6).endswith("|\n"), True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [x for x in results if not x[1]]
    for label, ok, got, want in results:
        if not ok:
            print("FAIL", label, "got", got, "want", want)
    print("UNO link_task tests: %d/%d passed" % (len(results) - len(bad), len(results)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
