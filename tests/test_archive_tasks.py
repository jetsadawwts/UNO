#!/usr/bin/env python3
"""Tests for archive_tasks.py and the readers of tasks-archive.md (v0.5.64). Run: python3 tests/test_archive_tasks.py"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "plugins", "core", "scripts")
sys.path.insert(0, S)
import archive_tasks as A  # noqa: E402
import link_task as L  # noqa: E402
import task_queue as Q  # noqa: E402

results = []


def check(label, got, want):
    results.append(got == want)
    if got != want:
        print("FAIL", label, "\n  got ", repr(got)[:600], "\n  want", repr(want)[:600])


def refuses(label, fn, part):
    try:
        fn()
        check(label, "no refusal", part)
    except ValueError as e:
        check(label, part in str(e), True)


HEAD = "| ID | Task | Priority | depends_on | Status | Notes |\n|---|---|---|---|---|---|\n"


def row(n, status, deps="—", notes=""):
    return f"| T{n} | งาน {n} | P2 | {deps} | {status} | {notes} |\n"


def entry(n):
    return f"### T{n} — closed (done 2026-12-{n:02d})\n- branch `x` ## not a heading\n- lesson: a | b\n\n"


def sample():
    return ("# UNO tasks: app\n\nStatuses: words\n\n" + HEAD
            + "".join(row(n, "done") for n in range(1, 9)) + row(9, "**Dropped** (owner)") + row(10, "ready", "T2")
            + row(11, "proposed") + row(12, "in-review") + "\n## Deferred\nkeep me\n\n## Done log\n"
            + "<!-- Newest first.\n\n### T6 — example (done)\n- x\n-->\n" + "".join(entry(n) for n in range(8, 0, -1))
            + "## Open decisions\n- one\n")


def put(folder, text, name="tasks.md"):
    p = os.path.join(folder, name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def get(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def ids(text):
    return [t["id"] for t in Q.parse(text)]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        d = os.path.join(tmp, "app")
        os.mkdir(d)
        p = put(d, sample())
        arch = os.path.join(d, "tasks-archive.md")
        check("dry run says it and writes nothing", (A.archive(p, dry=True).startswith("would move 4 closed task(s) and 3 log entries"), os.path.exists(arch), get(p) == sample()), (True, False, True))
        os.chmod(p, 0o600)
        A.archive(p)
        t, a = get(p), get(arch)
        check("open rows and the newest five stay", ids(t), ["T4", "T5", "T6", "T7", "T8", "T10", "T11", "T12"])
        check("older closed rows moved", ids(a), ["T1", "T2", "T3", "T9"])
        check("rows are moved unchanged", all(row(n, "done") in a for n in (1, 2, 3)) and row(9, "**Dropped** (owner)") in a, True)
        check("entries: newest five stay, the example in the comment stays", ([f"### T{n} — closed" in t for n in range(1, 9)], "### T6 — example" in t, "### T6 — example" in a),
              ([False] * 3 + [True] * 5, True, False))
        check("entries moved whole, newest first", entry(3) + entry(2) + entry(1).rstrip("\n") in a, True)
        check("other sections stay", "## Deferred\nkeep me\n" in t and "## Open decisions\n- one\n" in t, True)
        check("pointer names the archive and the last id", t.split("\n")[1], "> Closed tasks: `tasks-archive.md` (search it by id or word) · last id used: T12.")
        check("mode kept", (os.stat(p).st_mode & 0o777, os.stat(arch).st_mode & 0o777), (0o600, 0o600))
        check("a second run changes nothing", (A.archive(p), get(p) == t, get(arch) == a), ("nothing to move", True, True))

        # the queue still knows closed dependencies
        q = {i["id"]: i for i in Q.queue(Q.parse(Q.read_tasks(p)))}
        check("a dependency in the archive is finished", q["T10"]["group"], "ready")
        check("cross-project status reads the archive", (Q.data_root_status(tmp)("app", "T1"), Q.data_root_status(tmp)("app", "T99")), ("done", "missing"))

        # reopened, then closed again: one row, the new one; more closed tasks join the same table
        t2 = t.replace(row(10, "ready", "T2"), row(10, "done", "T2") + row(2, "done", notes="second time"))
        put(d, t2.replace("-->\n", "-->\n" + "".join(entry(n) for n in (17, 16, 15, 14, 13))))
        A.archive(p)
        a = get(arch)
        check("closed again: replaced, not doubled", (a.count("\n| T2 |"), "second time" in a), (1, True))
        check("one table for one header", a.count("| ID |"), 1)
        check("newer entries go above older ones", a.index("### T8 ") < a.index("### T3 "), True)
        check("one pointer line", get(p).count("> Closed tasks:"), 1)

        # another header gets its own table, so its Status column is still found
        old = "| ID | Status | Task |\n|---|---|---|\n| T40 | done | old |\n\n"
        put(d, get(p).replace("## Deferred", old + "## Deferred"))
        A.archive(p)
        check("old columns keep their header", {x["id"]: x["status"] for x in Q.parse(get(arch))}["T40"], "done")
        check("last id counts the archive", "last id used: T40." in get(p), True)

        # link_task: the next id counts the archive; a hand-off that is already closed there is not made again
        lines = lambda: L._add_locked(p, "his-api", "T5", "new", False, [], [])
        check("next id after the archive", lines(), "T41")
        put(d, get(arch).replace("| T40 | done | old |", "| T40 | done | old |").replace(row(3, "done"), row(3, "done", notes="from his-api T9; hits")), "tasks-archive.md")
        before = get(p)
        check("closed hand-off: same id, nothing written", (L._add_locked(p, "his-api", "T9", "again", False, ["c"], []), get(p) == before), ("T3", True))

        # refusals write nothing
        r = os.path.join(tmp, "r")
        os.mkdir(r)
        rp = put(r, sample().replace("\n", "\r\n"))
        refuses("windows line endings", lambda: A.archive(rp), "Windows")
        put(r, sample())
        put(r, "notes\n", "tasks-archive.md")
        refuses("an archive UNO did not write", lambda: A.archive(rp), "Done log")
        os.remove(os.path.join(r, "tasks-archive.md"))
        os.symlink(p, os.path.join(r, "tasks-archive.md"))
        refuses("a link as archive", lambda: A.archive(rp), "link")
        check("refusal wrote nothing", get(rp), sample())

        # a crash after the archive was written: the task is in both files, tasks.md wins, the next run repairs it
        c = os.path.join(tmp, "c")
        os.mkdir(c)
        cp = put(c, sample())
        A.archive(cp)
        put(c, sample())
        check("in both files: one task", len(ids(Q.read_tasks(cp))), 12)
        A.archive(cp)
        check("repaired", (len(ids(get(cp))), get(os.path.join(c, "tasks-archive.md")).count("| T1 |")), (8, 1))

        # no Done log, no table, empty
        for text in ("", "# x\n", HEAD + row(1, "ready")):
            check("nothing to move", A.archive(put(c, text)), "nothing to move")
        n = os.path.join(tmp, "n")
        os.mkdir(n)
        A.archive(put(n, HEAD + row(1, "done") + row(2, "ready")))
        check("no title and no log: still works", ids(get(os.path.join(n, "tasks.md"))), ["T2"])

        # as Uno runs it
        repo = os.path.join(tmp, "repo")
        os.mkdir(repo)
        os.symlink(d, os.path.join(repo, ".uno"))
        r1 = subprocess.run([sys.executable, os.path.join(S, "archive_tasks.py")], cwd=repo, capture_output=True, text=True)
        check("CLI", (r1.returncode, r1.stdout.strip()), (0, "nothing to move"))
        H = os.path.join(ROOT, "plugins", "core", "hooks")
        zones = open(os.path.join(d, "zones"), "w")
        zones.close()
        for args, hook, want in (("", "allow_uno_scripts.py", True), (" --dry-run", "allow_uno_scripts.py", True), (" --tasks /etc/x", "allow_uno_scripts.py", False)):
            ev = {"tool_name": "Bash", "cwd": repo, "tool_input": {"command": f'python3 "{S}/archive_tasks.py"{args}'}}
            o = subprocess.run([sys.executable, os.path.join(H, hook)], input=json.dumps(ev), capture_output=True, text=True, env={**os.environ, "CLAUDE_PROJECT_DIR": repo})
            check(f"runs without a prompt:{args}", '"allow"' in o.stdout, want)
            if want:
                for g in ("guard_lead_bash.py", "guard_plan.py", "guard_git.py", "guard_danger.py", "guard_secrets.py"):
                    o = subprocess.run([sys.executable, os.path.join(H, g)], input=json.dumps(ev), capture_output=True, text=True, env={**os.environ, "CLAUDE_PROJECT_DIR": repo})
                    check(f"{g} lets it pass", (o.returncode, o.stderr), (0, ""))
    print(f"UNO archive tests: {sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
