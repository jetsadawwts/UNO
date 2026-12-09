#!/usr/bin/env python3
"""Tests for plugins/core/scripts/task_queue.py against the cases shared with the Rust dashboard."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "plugins", "core", "scripts", "task_queue.py")
CASES = os.path.join(ROOT, "tests", "fixtures", "task_queue_cases.json")
results = []


def check(name, got, want):
    results.append((name, got == want))
    if got != want:
        print(f"FAIL {name}\n  got  {got}\n  want {want}")


def run(args, cwd):
    return subprocess.run([sys.executable, SCRIPT] + args, cwd=cwd, capture_output=True, text=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for case in json.load(open(CASES, encoding="utf-8")):
            path = os.path.join(tmp, "tasks.md")
            open(path, "w", encoding="utf-8").write(case["tasks_md"])
            r = run(["--tasks", path, "--json"], tmp)
            try:
                got = json.loads(r.stdout)
            except ValueError:
                got = {"rc": r.returncode, "stderr": r.stderr[-300:]}
            check(case["name"], got, case["queue"])
        r = run(["--tasks", os.path.join(tmp, "elsewhere.md")], tmp)
        check("missing --tasks file is named", "elsewhere.md" in r.stdout and r.returncode == 0, True)
        r = run([], tmp)
        check("no file: exit 0", r.returncode, 0)
        check("no file: says so", "no .uno/tasks.md" in r.stdout, True)
        bad = os.path.join(tmp, "cp874.md")
        open(bad, "wb").write("| ID | Task | Status |\n| T1 | งาน | ready |\n".encode("cp874"))
        r = run(["--tasks", bad], tmp)
        check("not UTF-8: exit 0, one message", (r.returncode, "not UTF-8" in r.stdout, r.stderr), (0, True, ""))
        path = os.path.join(tmp, "tasks.md")
        open(path, "w", encoding="utf-8").write(json.load(open(CASES, encoding="utf-8"))[1]["tasks_md"])
        r = run(["--tasks", path], tmp)
        check("text view names the raise", "T9" in r.stdout and "T4" in r.stdout and r.returncode == 0, True)
    bad = [x for x in results if not x[1]]
    print(f"UNO task_queue tests: {len(results) - len(bad)}/{len(results)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
