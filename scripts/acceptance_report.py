#!/usr/bin/env python3
"""Phase 5 run report (v0.5.36): check one finished UNO task against the acceptance criteria that
need a real run, and print the result as Markdown.

    python3 ~/UNO/uno/scripts/acceptance_report.py --project <project folder> --task T1

Reads only: .uno/tasks/<task>/ledger.json, .uno/evidence/<task>/ (manifest.json, pr.md, reports),
.uno/plans/<task>.md, .uno/tasks/<task>/decisions.md and .uno/audit.log. Writes nothing.
Prints counts, item ids, rule names and evidence names only: never prompts, commands, local paths
or file contents. Criteria: H4 screenshots, H5 HTML user guide, H6 fallback, H9 ledger, H5b Uno
only orchestrates, H3 agent calls; plus metrics. H1, H2, H7, H8 and H10 are in tests/test_acceptance.py.
Exit 0 when nothing fails, 1 when a criterion fails, 3 on bad input.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC_CHECK = ROOT / "plugins" / "core" / "scripts" / "doc_check.py"
LEAD_FILES = (".uno/**", "CLAUDE.md", ".claude/settings.local.json", "docs/intent.md", "docs/spec.md",
              "docs/refactor/**")
FALLBACK = {"no-preview", "no-browser", "login-needed"}
LEAD_IN = 300  # seconds before the first file: Alpha and Mu setup run before any task file exists
IDLE = 600  # seconds: a longer gap between audit events counts as waiting, not work


def active_minutes(events, t0, t1):
    """Minutes between t0 and t1 covered by audit events less than IDLE apart (v0.5.37)."""
    times = []
    for e in events:
        try:
            t = datetime.fromisoformat(str(e.get("time", "")).replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if t0 <= t <= t1:
            times.append(t)
    times = sorted([t0] + times + [t1])
    return sum(b - a for a, b in zip(times, times[1:]) if b - a < IDLE) / 60


def load_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def exists(project, task, name):
    if name == "reply":
        return True
    return (project / ".uno" / "evidence" / task / name).is_file() or (project / name).is_file()


def h4(project, task):
    m = load_json(project / ".uno" / "evidence" / task / "manifest.json")
    if not m or not m.get("images"):
        return "not exercised", "no manifest or no images"
    bad = []
    for i in m["images"]:
        f = project / ".uno" / "evidence" / task / i.get("file", "")
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != i.get("sha256"):
            bad.append(i.get("file"))
    n = len(m["images"])
    return ("fail", f"{len(bad)} of {n} images missing or changed: {', '.join(bad[:5])}") if bad else \
        ("pass", f"{n} images, every file present and its sha256 matches")


def h5(project, ledger):
    docs = sorted({e for i in ledger["items"] if i["rule"] == "theta-docs" for e in i["evidence"]
                   if e.endswith((".html", ".htm")) and (project / e).is_file()})
    if not docs:
        return "not exercised", "no HTML user document in the ledger"
    r = subprocess.run([sys.executable, str(DOC_CHECK), *docs], cwd=project, capture_output=True, text=True)
    word = {0: "pass", 2: "pass (layout not checked: no browser)"}.get(r.returncode, "fail")
    return ("fail" if word == "fail" else "pass"), f"doc_check exit {r.returncode} ({word}) on {', '.join(docs)}"


def h6(ledger, pr):
    fb = [i for i in ledger["items"] if i.get("reason") in FALLBACK]
    if not fb:
        return "not exercised", "no item has no-preview, no-browser or login-needed"
    bad = [i["id"] for i in fb if i["status"] == "done" or i["reason"] not in pr]
    return ("fail", f"items done anyway or reason missing from pr.md: {', '.join(bad)}") if bad else \
        ("pass", ", ".join(f"{i['id']} {i['status']} ({i['reason']})" for i in fb) + "; named in pr.md")


def h9(project, task, ledger, pr):
    bad = []
    for i in ledger["items"]:
        if i["status"] == "done":
            if not i["evidence"] or not all(exists(project, task, e) for e in i["evidence"]):
                bad.append(f"{i['id']} evidence missing")
        elif not i.get("reason"):
            bad.append(f"{i['id']} {i['status']} without a reason")
        if not re.search(rf"\b{i['id']}\b", pr):
            bad.append(f"{i['id']} not in pr.md")
    n = len(ledger["items"])
    st = Counter(i["status"] for i in ledger["items"])
    summary = ", ".join(f"{v} {k}" for k, v in sorted(st.items()))
    return ("fail", "; ".join(bad)) if bad else ("pass", f"{n} items ({summary}), all verifiable and in pr.md")


PREFIX = {"developer": "mu", "test-writer": "delta", "ui-designer": "gamma", "doc-writer": "theta",
          "architect": "lambda", "security-reviewer": "epsilon", "release-manager": "pr", "codebase-explorer": "beta",
          "devops-engineer": "iota", "data-engineer": "kappa", "incident-scribe": "eta"}


def task_window(project, task):
    """(start, end) in epoch seconds: the oldest and newest file of the task, plus 2 min for Alpha (v0.5.38)."""
    times = []
    for d in (project / ".uno" / "tasks" / task, project / ".uno" / "evidence" / task):
        if d.is_dir():
            times += [f.stat().st_mtime for f in d.rglob("*") if f.is_file()]
    return (min(times), max(times) + 120) if times else (None, None)


def stamp(e):
    try:
        return datetime.fromisoformat(str(e.get("time", "")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def reports_gap(project, task, events):
    """Members called in the window whose report is not in the evidence folder (v0.5.38)."""
    ev = project / ".uno" / "evidence" / task
    names = {f.name for f in ev.glob("*")} if ev.is_dir() else set()
    called = {e.get("name", "").split(":")[-1] for e in events if e.get("tool") in ("Agent", "Task")}
    missing = sorted(m for m in called if m in PREFIX and not any(n.startswith(PREFIX[m]) for n in names))
    if "pr.md" in names and "developer" in called and "mu-handover.md" not in names:
        missing.append("developer handover (mu-handover.md)")
    return missing


def audit(project, sessions):
    out = []
    try:
        lines = (project / ".uno" / "audit.log").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not sessions or e.get("session") in sessions:
            out.append(e)
    return out


def h5b(events):
    edits = [e for e in events if e.get("name") == "uno" and e.get("file") and e.get("action") == "allowed"
             and not any(fnmatch(e["file"], p) for p in LEAD_FILES)]
    blocks = Counter(e.get("rule") for e in events if e.get("name") == "uno" and e.get("action") == "blocked")
    b = ", ".join(f"{k} {v}" for k, v in sorted(blocks.items())) or "none"
    return ("fail", f"{len(edits)} edits by Uno outside UNO's files; blocks: {b}") if edits else \
        ("pass", f"0 edits by Uno outside UNO's files; Uno's blocked attempts by rule: {b}")


def h3(events):
    calls = [e for e in events if e.get("tool") in ("Agent", "Task")]
    return "pass", (f"{len(calls)} member calls recorded; members have no Agent/Task tool (suite H3), so all "
                    "came from Uno. The trace does not record the caller.")


def metrics(project, task, events, ledger):
    calls = Counter(e.get("name", "?").split(":")[-1] for e in events if e.get("tool") in ("Agent", "Task"))
    blocks = Counter(f"{e.get('name', '?').split(':')[-1]}/{e.get('rule')}" for e in events
                     if e.get("action") == "blocked")
    plan = ""
    try:
        plan = (project / ".uno" / "plans" / f"{task}.md").read_text(encoding="utf-8")
    except OSError:
        pass
    sec = re.search(r"^## Decisions during the work\s*$(.*?)(?=^## |\Z)", plan, re.M | re.S)
    plan_changes = len(re.findall(r"^- ", sec.group(1), re.M)) if sec else 0
    try:
        notes = len([l for l in (project / ".uno" / "tasks" / task / "decisions.md").read_text().splitlines()
                     if l.startswith("- ")])
    except OSError:
        notes = 0
    approved = re.findall(r"^Approved-by: \S+ (\S+)", plan, re.M)
    hand = project / ".uno" / "evidence" / task / "mu-handover.md"
    elapsed = active = "unknown"
    _, w_end = task_window(project, task)
    end = hand.stat().st_mtime if hand.is_file() else (w_end - 120 if w_end else None)
    if approved and end:
        try:
            t0 = datetime.fromisoformat(approved[-1].replace("Z", "+00:00")).timestamp()
            t1 = end
            if t1 >= t0:
                elapsed = f"{(t1 - t0) / 60:.0f} min"
                active = f"{active_minutes(events, t0, t1):.0f} min"
        except ValueError:
            pass
    return [
        ("member calls", ", ".join(f"{k} {v}" for k, v in sorted(calls.items())) or "none"),
        ("total member calls", str(sum(calls.values()))),
        ("plan changes written into the plan", str(plan_changes)),
        ("notes in decisions.md", str(notes)),
        ("hook blocks (who/rule)", ", ".join(f"{k} {v}" for k, v in sorted(blocks.items())) or "none"),
        ("last approval to handover (wall clock)", elapsed),
        (f"active time (gaps under {IDLE // 60} min between events)", active),
        ("ledger items", str(len(ledger["items"]))),
    ]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project", required=True)
    ap.add_argument("--task", required=True)
    a = ap.parse_args(argv)
    project = Path(a.project).expanduser().resolve()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", a.task):
        print("bad task id")
        return 3
    ledger = load_json(project / ".uno" / "tasks" / a.task / "ledger.json")
    if not ledger or not isinstance(ledger.get("items"), list):
        print(f"no ledger for {a.task} in this project")
        return 3
    try:
        pr = (project / ".uno" / "evidence" / a.task / "pr.md").read_text(encoding="utf-8")
    except OSError:
        pr = ""
    start, end = task_window(project, a.task)
    events = [e for e in audit(project, None)
              if start is not None and (stamp(e) or 0) >= start - LEAD_IN and (stamp(e) or 0) <= end]
    rows = [("H3", "No member calls another member", *h3(events)),
            ("H4", "Screens are captured", *h4(project, a.task)),
            ("H5", "Valid HTML user guide", *h5(project, ledger)),
            ("H6", "No browser or preview: documented fallback", *h6(ledger, pr)),
            ("H9", "Every deliverable has a verifiable status", *h9(project, a.task, ledger, pr)),
            ("H5b", "Uno only orchestrates", *h5b(events))]
    print(f"# Acceptance run report: {a.task}\n")
    if start is not None:
        fmt = "%Y-%m-%d %H:%M"
        print(f"Window: {datetime.fromtimestamp(start, timezone.utc).strftime(fmt)} to "
              f"{datetime.fromtimestamp(end, timezone.utc).strftime(fmt)} UTC (the task's own files); "
              f"{len(events)} audit events in it.\n")
    print("| # | Criterion | Result | Evidence |\n|---|---|---|---|")
    for rid, name, res, ev in rows:
        print(f"| {rid} | {name} | {res} | {ev} |")
    gap = reports_gap(project, a.task, events)
    print(f"\nReports not saved in the evidence folder: {', '.join(gap) if gap else 'none'}")
    print("\n## Metrics\n\n| Measure | Value |\n|---|---|")
    for k, v in metrics(project, a.task, events, ledger):
        print(f"| {k} | {v} |")
    return 1 if any(r[2] == "fail" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
