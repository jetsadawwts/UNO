#!/usr/bin/env python3
"""UNO task ledger: one record per deliverable, in .uno/tasks/<T#>/ledger.json.

  ledger.py init --task T7 --from-route c1.json      items from route.py's dispatch list
  ledger.py add  --task T7 --rule iota-infra --source c2 (--in-plan | --plan-change-approved)
  ledger.py set  --task T7 --item L3 --status done --evidence after-1.png
  ledger.py set  --task T7 --item L4 --status conditionally-complete --reason no-preview
  ledger.py show --task T7 [--json]
  common: --repo <project root> (default: current folder)

Exit: 0 ok · 1 refused by a ledger rule · 3 bad input. One line on stderr, never a traceback.
Evidence must exist: a file in .uno/evidence/<T#>/, a file in the repo, or `reply`.
Stores rule ids, statuses, reason codes and evidence names only: never prompts, answers,
commands, file contents or changed-file lists. Rules: plugins/core/skills/work/references/routing.md.
"""
import argparse
import json
import re
from pathlib import Path

from uno_routing import BadInput, Refused, check_task, load_registry, now_utc, run, write_json_atomic

STATUSES = ("open", "in-progress", "done", "conditionally-complete", "incomplete", "dropped")
MOVES = {
    "open": {"in-progress", "dropped"},
    "in-progress": {"done", "conditionally-complete", "incomplete"},
    "conditionally-complete": {"in-progress"},
    "incomplete": {"in-progress"},
    "done": set(),
    "dropped": set(),
}
ACTIVE = {"open", "in-progress"}
NEEDS_REASON = {"conditionally-complete", "incomplete", "dropped"}
REASONS = ("no-preview", "no-browser", "login-needed", "needs-hand-check", "owner-skipped", "blocked-by-zone", "out-of-scope", "other")
SOURCES = ("c1", "c2", "c3", "c4")
EVIDENCE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*")


def ledger_path(repo, task):
    return Path(repo) / ".uno" / "tasks" / check_task(task) / "ledger.json"


def read(repo, task):
    p = ledger_path(repo, task)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BadInput(f"no ledger for {task}; run: ledger.py init --task {task} --from-route <c1.json>")
    except json.JSONDecodeError as e:
        raise BadInput(f"ledger for {task} is not valid JSON (line {e.lineno})")
    if data.get("version") != 1 or data.get("task") != task or not isinstance(data.get("items"), list):
        raise BadInput(f"ledger for {task} has an unexpected shape")
    return data


def check_evidence(name):
    """Evidence is a name inside the task's evidence folder, nothing else."""
    if len(name) > 160 or not EVIDENCE_RE.fullmatch(name) or ".." in name.split("/"):
        raise Refused(f"evidence must be a plain name inside the task's evidence folder, got {name!r}")
    return name


def evidence_exists(repo, task, name):
    """`reply`: the member's reply is the deliverable (read-only members). Else a file in the
    task's evidence folder, or a file in the repo (e.g. the source file Mu changed)."""
    if name == "reply":
        return True
    root = Path(repo)
    return (root / ".uno" / "evidence" / task / name).is_file() or (root / name).is_file()


def next_id(items):
    n = max((int(i["id"][1:]) for i in items), default=0)
    return f"L{n + 1}"


def new_item(items, rule, registry, source, in_plan):
    if rule not in registry:
        raise BadInput(f"unknown rule {rule!r}")
    active = [i for i in items if i["rule"] == rule and i["status"] in ACTIVE]
    if active:
        raise Refused(f"{rule} already has {active[0]['id']} ({active[0]['status']}); no duplicate")
    t = now_utc()
    item = {"id": next_id(items), "rule": rule, "role": registry[rule]["member"], "status": "open",
            "source": source, "in_plan": in_plan, "evidence": [], "reason": None, "created": t, "updated": t}
    items.append(item)
    return item


def cmd_init(a):
    p = ledger_path(a.repo, a.task)
    if p.exists():
        raise Refused(f"ledger for {a.task} already exists; use add")
    try:
        route = json.loads(Path(a.from_route).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BadInput(f"route output not found: {Path(a.from_route).name}")
    except json.JSONDecodeError:
        raise BadInput("route output is not valid JSON")
    if route.get("checkpoint") != "c1" or not isinstance(route.get("dispatch"), list):
        raise BadInput("init needs route.py c1 output (checkpoint c1 with a dispatch list)")
    registry = load_registry()
    items = []
    for d in sorted(route["dispatch"], key=lambda d: d.get("rule", "")):
        new_item(items, d.get("rule"), registry, "c1", True)
    write_json_atomic(p, {"version": 1, "task": a.task, "items": items})
    print(f"{a.task}: {len(items)} items")


def cmd_add(a):
    if a.in_plan == a.plan_change_approved:
        raise BadInput("say where the item comes from: --in-plan or --plan-change-approved")
    data = read(a.repo, a.task)
    item = new_item(data["items"], a.rule, load_registry(), a.source, a.in_plan)
    write_json_atomic(ledger_path(a.repo, a.task), data)
    print(f"{a.task}: added {item['id']} {item['rule']}")


def cmd_set(a):
    data = read(a.repo, a.task)
    item = next((i for i in data["items"] if i["id"] == a.item), None)
    if item is None:
        raise BadInput(f"{a.task} has no item {a.item}")
    old, new = item["status"], a.status
    if new not in MOVES[old]:
        allowed = ", ".join(sorted(MOVES[old])) or "nothing (final)"
        raise Refused(f"{a.item}: {old} → {new} not allowed; from {old}: {allowed}")
    if new == "dropped" and not a.plan_change_approved:
        raise Refused(f"{a.item}: dropping needs an approved plan change (--plan-change-approved)")
    added = [check_evidence(e) for e in a.evidence if e not in item["evidence"]]
    for e in added:
        if not evidence_exists(a.repo, a.task, e):
            raise Refused(f"{a.item}: evidence {e!r} not found in .uno/evidence/{a.task}/ or in the repo")
    evidence = item["evidence"] + added
    if new == "done" and not evidence:
        raise Refused(f"{a.item}: done needs at least one --evidence")
    if load_registry().get(item["rule"], {}).get("done_when") == "verify":
        verified = any("verify" in e for e in evidence)
        if new == "done" and not verified:
            raise Refused(f"{a.item}: {item['rule']} is done only with the verify report (an evidence name containing 'verify')")
        if new in ("conditionally-complete", "incomplete") and not verified and a.reason != "owner-skipped":
            raise Refused(f"{a.item}: {item['rule']} stays in-progress until verify (or reason owner-skipped)")
    if new in NEEDS_REASON and not a.reason:
        raise Refused(f"{a.item}: {new} needs --reason ({', '.join(REASONS)})")
    if new not in NEEDS_REASON and a.reason:
        raise Refused(f"{a.item}: --reason is only for {', '.join(sorted(NEEDS_REASON))}")
    item.update(status=new, evidence=evidence, reason=a.reason if new in NEEDS_REASON else None,
                updated=now_utc())
    write_json_atomic(ledger_path(a.repo, a.task), data)
    print(f"{a.task}: {a.item} {old} → {new}")


def cmd_show(a):
    data = read(a.repo, a.task)
    items = sorted(data["items"], key=lambda i: int(i["id"][1:]))
    if a.json:
        print(json.dumps({"task": a.task, "items": items}, indent=2, sort_keys=True))
        return
    for i in items:
        extra = f" — {i['reason']}" if i["reason"] else ""
        ev = f" — {len(i['evidence'])} evidence" if i["evidence"] else ""
        plan = "" if i["in_plan"] else " — plan change"
        print(f"{i['id']} {i['role']} {i['rule']}: {i['status']}{extra}{ev}{plan}")


class Parser(argparse.ArgumentParser):
    def error(self, message):  # usage errors are bad input (exit 3), not argparse's exit 2
        raise BadInput(message)


def main(argv):
    p = Parser(prog="ledger.py", description="UNO task ledger")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    for name in ("init", "add", "set", "show"):
        s = sub.add_parser(name)
        s.add_argument("--task", required=True)
        s.add_argument("--repo", default=".")
    sub.choices["init"].add_argument("--from-route", required=True)
    sub.choices["add"].add_argument("--rule", required=True)
    sub.choices["add"].add_argument("--source", required=True, choices=SOURCES)
    sub.choices["add"].add_argument("--in-plan", action="store_true")
    sub.choices["add"].add_argument("--plan-change-approved", action="store_true")
    s = sub.choices["set"]
    s.add_argument("--item", required=True)
    s.add_argument("--status", required=True, choices=STATUSES)
    s.add_argument("--evidence", action="append", default=[])
    s.add_argument("--reason", choices=REASONS)
    s.add_argument("--plan-change-approved", action="store_true")
    sub.choices["show"].add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    check_task(a.task)
    {"init": cmd_init, "add": cmd_add, "set": cmd_set, "show": cmd_show}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(run(main))
