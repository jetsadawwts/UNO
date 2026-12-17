#!/usr/bin/env python3
"""Tests for linked projects (v0.5.54): plugins/core/scripts/link_task.py (the hand-off of a proposed task).
Run: python3 tests/test_link_task.py (exit 0 = pass). Everything runs on a temp home; the real ~/UNO is never touched.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import fcntl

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
    for name in ("his-api", "web-portal", "other"):  # project roots whose `.uno` points at the data folder
        root = os.path.join(home, "UNO", "projects", name)
        os.makedirs(os.path.join(root, "src"), exist_ok=True)
        os.makedirs(os.path.join(data, name), exist_ok=True)
        os.symlink(os.path.join(data, name), os.path.join(root, ".uno"))
    return home, os.path.join(data, "web-portal", "tasks.md")


def run(home, *args, cwd="his-api/src"):
    """cwd is a folder under <home>/UNO/projects (a session works from inside its project), or an absolute path."""
    where = cwd if os.path.isabs(cwd) else os.path.join(home, "UNO", "projects", cwd)
    r = subprocess.run([sys.executable, SCRIPT, "add", "--home", home, *args], capture_output=True, text=True, cwd=where)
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
        # final fix E: a second hand-off from the same source adds its new changes/hits to that row's Notes
        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T5", "--title", "Other words",
                         "--change", "field renamed", "--change", "new header", "--hit", "src/billing.py:42",
                         "--hit", "src/api.py:7")
        notes = next(l for l in read(tasks).splitlines() if l.startswith("| T3 |")).strip().strip("|").split("|")[-1].strip()
        check("dedupe: prints the existing id", (rc, out), (0, "T3"))
        check("dedupe: new change and hit added once, old ones not repeated",
              notes, "from his-api T5. changes: field renamed; endpoint removed; new header. hits: src/billing.py:42, src/api.py:7")
        check("dedupe: still one row from his-api T5", sum(1 for l in read(tasks).splitlines() if "from his-api T5" in l), 1)
        check("dedupe: other rows and the title untouched", [t["title"] for t in tq.parse(read(tasks))], ["first", "second", "Update billing client"])
        before = read(tasks)
        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T5", "--title", "x", "--change", "new header",
                         "--hit", "src/api.py:7")
        check("dedupe: the same text again changes nothing", (rc, out, read(tasks)), (0, "T3", before))
        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T50", "--title", "Other task")
        check("T50 is not T5: new row T4", (rc, out), (0, "T4"))

        rc, out, _ = run(home, "--to", "web-portal", "--from", "his-api:T6", "--title", "Breaking | change\nnext", "--breaking")
        t5 = {t["id"]: t for t in tq.parse(read(tasks))}.get("T5", {})
        check("breaking: P1, pipe and newline cannot break the row", (rc, out, t5.get("priority"), t5.get("title")),
              (0, "T5", 1, "Breaking / change next"))

        # upper-case project names: --to BR-API, --from uno-sandbox:T3
        home9, tasks9 = setup(os.path.join(tmp, "u"))
        ud = os.path.join(home9, "UNO", "data")
        os.makedirs(os.path.join(ud, "BR-API"), exist_ok=True)
        os.makedirs(os.path.join(ud, "uno-sandbox"), exist_ok=True)
        write(os.path.join(ud, "BR-API", "tasks.md"), TABLE)
        write(os.path.join(ud, "uno-sandbox", "links.json"), json.dumps({"version": 1, "links": [{
            "name": "BR-API", "root": os.path.join(home9, "UNO", "projects", "BR-API"), "data": os.path.join(ud, "BR-API"),
            "tier": "internal", "worktree": os.path.join(ud, "uno-sandbox", "linked-worktrees", "BR-API")}]}))
        sroot = os.path.join(home9, "UNO", "projects", "uno-sandbox")
        os.makedirs(sroot, exist_ok=True)
        os.symlink(os.path.join(ud, "uno-sandbox"), os.path.join(sroot, ".uno"))
        rc, out, err = run(home9, "--to", "BR-API", "--from", "uno-sandbox:T3", "--title", "Upper", cwd="uno-sandbox")
        check("upper-case names: row added", (rc, out, err), (0, "T3", ""))
        row9 = next((l for l in read(os.path.join(ud, "BR-API", "tasks.md")).splitlines() if l.startswith("| T3 |")), "")
        check("upper-case names: depends_on and Notes", ("uno-sandbox:T3" in row9, "from uno-sandbox T3" in row9), (True, True))
        rc, out, err = run(home9, "--to", "BR-API", "--from", "uno-sandbox:T3", "--title", "Again", cwd="uno-sandbox")
        check("upper-case names: idempotent", (rc, out), (0, "T3"))
        rc, out, err = run(home9, "--to", "br-api", "--from", "uno-sandbox:T3", "--title", "x", cwd="uno-sandbox")
        check("br-api is another name than BR-API: not linked", (rc, "not linked" in err), (2, True))
        rc, out, err = run(home9, "--to", "a.b", "--from", "uno-sandbox:T3", "--title", "x", cwd="uno-sandbox")
        check("dot in a name refused", rc, 2)

        home2, tasks2 = setup(os.path.join(tmp, "b"), linked=False)
        before = read(tasks2)
        rc, out, err = run(home2, "--to", "web-portal", "--from", "his-api:T5", "--title", "x")
        check("unlinked: refused, nothing written", (rc, out, "not linked" in err, read(tasks2)), (2, "", True, before))

        # the --from project must be the session's own project (found from the cwd's .uno)
        home7, tasks7 = setup(os.path.join(tmp, "g"))
        before = read(tasks7)
        rc, out, err = run(home7, "--to", "web-portal", "--from", "his-api:T5", "--title", "x", cwd="other")
        check("--from is not the session's project: refused, nothing written", (rc, out, "his-api" in err and "other" in err, read(tasks7)), (2, "", True, before))
        rc, out, err = run(home7, "--to", "web-portal", "--from", "his-api:T5", "--title", "x", cwd=tmp)
        check("no .uno above the cwd: refused, nothing written", (rc, out, ".uno" in err, read(tasks7)), (2, "", True, before))
        rc, out, _ = run(home7, "--to", "web-portal", "--from", "his-api:T5", "--title", "x", cwd="his-api")
        check("cwd at the project root works", (rc, out), (0, "T3"))

        home3, tasks3 = setup(os.path.join(tmp, "c"))
        rc, out, err = run(home3, "--to", "ghost", "--from", "his-api:T5", "--title", "x")
        check("project not in the cache: refused", (rc, "not linked" in err), (2, True))
        rc, out, err = run(home3, "--to", "web-portal", "--from", "his-api", "--title", "x")
        check("--from without a task id: refused", (rc, "<project>:T<n>" in err), (2, True))
        rc, out, err = run(home3, "--to", "../web-portal", "--from", "his-api:T5", "--title", "x")
        check("--to with a path: refused", rc, 2)

        # idempotence looks only at the start of the Notes cell
        t8 = TABLE.rstrip("\n").replace("## Escalations", "") + "\n| T3 | fix from his-api T5 notes | P2 | L1 | small | normal | | — | ready | | | see from his-api T5 |\n"
        home8, tasks8 = setup(os.path.join(tmp, "h"), table=t8)
        rc, out, _ = run(home8, "--to", "web-portal", "--from", "his-api:T5", "--title", "real")
        check("'from his-api T5' in a title or inside notes does not count", (rc, out), (0, "T4"))

        # CRLF files stay CRLF
        crlf = TABLE.replace("\n", "\r\n")
        home9, tasks9 = setup(os.path.join(tmp, "i"), table=crlf)
        rc, out, _ = run(home9, "--to", "web-portal", "--from", "his-api:T5", "--title", "x")
        raw = open(tasks9, "rb").read().decode("utf-8")
        check("CRLF: new row ends with CRLF, no bare LF anywhere", (rc, out, "\n" in raw, raw.replace("\r\n", "").count("\n"), "| T3 |" in raw and "|\r\n" in raw.split("| T3 |")[1]),
              (0, "T3", True, 0, True))
        rc, out, _ = run(home9, "--to", "web-portal", "--from", "his-api:T5", "--title", "again")
        check("CRLF: still idempotent", (rc, out), (0, "T3"))

        # --change / --hit values with | and newlines are flattened
        home10, tasks10 = setup(os.path.join(tmp, "j"))
        rc, out, _ = run(home10, "--to", "web-portal", "--from", "his-api:T5", "--title", "t",
                         "--change", "a | b\nc", "--hit", "x.py:1 | y\nz")
        row = next(l for l in read(tasks10).splitlines() if l.startswith("| T3 |"))
        check("--change/--hit with | and newlines: one row, 12 cells", (rc, len([c for c in row.strip().strip("|").split("|")])), (0, 12))
        check("--change/--hit flattened", ("a / b c" in row, "x.py:1 / y z" in row), (True, True))

        # the temp file is not a fixed name and is gone afterwards (tasks.md.lock is the lock file, kept)
        check("no leftover temp files", sorted(os.listdir(os.path.dirname(tasks10))), ["tasks.md", "tasks.md.lock"])

        # final fix E: read-modify-write holds an fcntl lock on <data>/tasks.md.lock
        home11, tasks11 = setup(os.path.join(tmp, "k"))
        lock = open(os.path.join(os.path.dirname(tasks11), "tasks.md.lock"), "a")
        fcntl.flock(lock, fcntl.LOCK_EX)
        proc = subprocess.Popen([sys.executable, SCRIPT, "add", "--home", home11, "--to", "web-portal", "--from", "his-api:T5",
                                 "--title", "x"], cwd=os.path.join(home11, "UNO", "projects", "his-api"),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(1.0)
        waiting = proc.poll() is None
        unchanged = "| T3 |" not in read(tasks11)
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
        out, err = proc.communicate(timeout=30)
        check("lock: waits while another writer holds tasks.md.lock", (waiting, unchanged), (True, True))
        check("lock: then writes", (proc.returncode, out.strip()), (0, "T3"))
        procs = [subprocess.Popen([sys.executable, SCRIPT, "add", "--home", home11, "--to", "web-portal", "--from",
                                   "his-api:T%d" % (20 + i), "--title", "p%d" % i],
                                  cwd=os.path.join(home11, "UNO", "projects", "his-api"),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i in range(8)]
        outs = sorted(p.communicate(timeout=60)[0].strip() for p in procs)
        rows = [t["id"] for t in tq.parse(read(tasks11))]
        check("lock: 8 parallel hand-offs give 8 distinct rows", (len(set(outs)), len(rows), len(set(rows))), (8, 11, 11))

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
