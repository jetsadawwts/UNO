#!/usr/bin/env python3
"""Phase 5 acceptance suite (v0.5.36): the H criteria of the flow redesign that code can check alone.

H1 routing by file kind (12 fixtures), H2 a mixed task, H3 no member can call another member,
H7 members have no browser and capture never acts, H8 no duplicate dispatch, H10 no new authority.
H4-H6, H9 and H5b need a finished run: scripts/acceptance_report.py checks those.
Run: python3 tests/test_acceptance.py   (needs PyYAML, like test_route.py)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "plugins" / "core"
ROUTE = CORE / "scripts" / "route.py"
sys.path.insert(0, str(CORE / "scripts"))

# Files that exist at the base, so a change to them is not a "new module".
BASE = ["src/app.py", "src/pages/Home.tsx", "src/auth/session.py", "src/cli/args.rs", "migrations/001_init.sql",
        "db/schema.prisma", "docs/index.md", "tests/test_app.py", "README.md", "Dockerfile",
        "infra/main.tf", ".github/workflows/ci.yml", "requirements.txt"]
EVERY_PLAN = {"delta-tests", "epsilon-security", "lambda-review"}  # step-done / branch-ready events
H1 = [  # (label, changed file, roles beyond EVERY_PLAN)
    ("UI component", "src/pages/Home.tsx", {"gamma-ui", "theta-docs"}),
    ("migration", "migrations/002_add_room.sql", {"kappa-migration"}),
    ("Dockerfile", "Dockerfile", {"iota-infra"}),
    ("CI workflow", ".github/workflows/ci.yml", {"iota-infra"}),
    ("user docs", "docs/index.md", {"theta-docs"}),
    ("auth code", "src/auth/session.py", {"mu-code"}),
    ("user-visible CLI flag", "src/cli/args.rs", {"mu-code", "theta-docs"}),
    ("new module", "services/billing/main.py", {"mu-code", "lambda-adr"}),
    ("schema", "db/schema.prisma", {"kappa-migration"}),
    ("tests only", "tests/test_app.py", set()),
    ("terraform", "infra/main.tf", {"iota-infra"}),
    ("README", "README.md", {"theta-docs"}),
]
PLAN_NO_UI = "# Plan T1: x\n\n- Critical: no\n\n## Scenarios\nnone: fixture\n\n## Verification\n- On screen: none — fixture\n\n## UI design\nnone\n\n## Steps\n1. change\n"
PLAN_UI = "# Plan T1: x\n\n- Critical: no\n\n## Scenarios\nnone: fixture\n\n## Verification\n- On screen: none — fixture\n\n## UI design\n- Intent: match; a board screen\n\n## Steps\n1. change\n"


def repo_with_base(tmp):
    subprocess.run(["git", "init", "-q", "-b", "main", tmp], check=True)
    for f in BASE:
        p = Path(tmp, f)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n")
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    subprocess.run(["git", "-C", tmp, "add", "-A"], check=True)
    subprocess.run(["git", "-C", tmp, "commit", "-qm", "base"], check=True, env=env)


def c1(tmp, plan_text, files):
    plan = Path(tmp, "plan.md")
    plan.write_text(plan_text)
    r = subprocess.run([sys.executable, str(ROUTE), "c1", "--plan", str(plan), "--files", *files,
                        "--repo", tmp], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return {d["rule"] for d in json.loads(r.stdout)["dispatch"]}


def case_h1_routing_by_file_kind():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        repo_with_base(tmp)
        for label, f, extra in H1:
            got = c1(tmp, PLAN_NO_UI, [f])
            if got != EVERY_PLAN | extra:
                bad.append(f"{label}: want {sorted(EVERY_PLAN | extra)}, got {sorted(got)}")
    assert not bad, "; ".join(bad)
    assert len(H1) == 12


def case_h2_mixed_ui_migration_docs_task():
    with tempfile.TemporaryDirectory() as tmp:
        repo_with_base(tmp)
        got = c1(tmp, PLAN_UI, ["src/pages/Board.tsx", "migrations/003_board.sql", "docs/board.md"])
    want = {"gamma-ui", "kappa-migration", "delta-tests", "epsilon-security", "lambda-review", "theta-docs"}
    assert got == want, sorted(got)


def tools(name):
    m = re.search(r"^tools:\s*(.+)$", (CORE / "agents" / f"{name}.md").read_text(), re.M)
    return {t.strip() for t in m.group(1).split(",")} if m else set()


AGENTS = sorted(p.stem for p in (CORE / "agents").glob("*.md"))


def case_h3_no_member_can_call_a_member():
    assert len(AGENTS) == 14, AGENTS  # 12 members, and worker and advisor of /core:go (v0.6.0)
    for name in AGENTS:
        assert not tools(name) & {"Agent", "Task"}, f"{name} can call subagents"


def case_h7_members_have_no_browser_and_capture_never_acts():
    allowed = {"Read", "Grep", "Glob", "Edit", "Write", "Bash"}
    for name in AGENTS:
        extra = tools(name) - allowed
        assert not extra, f"{name} has {sorted(extra)}"
    src = (CORE / "scripts" / "doc_capture.py").read_text()
    for verb in (".click(", ".fill(", ".type(", ".press(", ".check(", ".select_option(", ".set_input_files("):
        assert verb not in src, verb


def case_h8_no_duplicate_dispatch():
    import route
    rules = {"theta-docs": {"member": "Theta", "required_at_close": True},
             "delta-tests": {"member": "Delta", "required_at_close": True, "repeat": "per-step"}}
    hits = {"theta-docs": ["docs/**"], "delta-tests": ["step-done"]}
    busy = {"items": [{"id": "L1", "rule": "theta-docs", "status": "in-progress", "reason": None},
                      {"id": "L2", "rule": "delta-tests", "status": "in-progress", "reason": None}]}
    for cp in ("c2", "c3"):
        for _ in range(2):  # the same diff twice
            out = route.decide(cp, "T1", rules, hits, busy)
            assert out["dispatch"] == [] and not out["plan_change"], (cp, out)
    done = {"items": [{"id": "L1", "rule": "theta-docs", "status": "done", "reason": None}]}
    out = route.decide("c2", "T1", {"theta-docs": rules["theta-docs"]}, {"theta-docs": ["docs/**"]}, done)
    assert out["dispatch"] == [], out


def case_h10_no_new_authority():
    writers = set()
    for p in list((CORE / "hooks").glob("*.py")) + list((CORE / "scripts").glob("*.py")) + \
            list((ROOT / "scripts").glob("*.py")):
        text = p.read_text(encoding="utf-8")
        if "Approved-by" in text:
            writers.add(p.name)
        for pat in (r'"gh",\s*"pr",\s*"(merge|ready)"', r'"git",\s*"(tag|merge)"', r'"gh",\s*"release"',
                    r'"(docker|kubectl|helm|terraform)",\s*"(push|apply|deploy|install|upgrade)"'):
            assert not re.search(pat, text), f"{p.name} runs {pat}"
    # approve_on_prompt and approve_plan write it; guard_plan and acceptance_report only read it
    readers = {"guard_plan.py": CORE / "hooks" / "guard_plan.py",
               "acceptance_report.py": ROOT / "scripts" / "acceptance_report.py"}
    # screen_plan (v0.5.59) skips the line when it reads a plan's last section, and never touches a plan file
    assert writers == {"approve_on_prompt.py", "approve_plan.py", "screen_plan.py"} | set(readers), writers
    assert not re.search(r"plans|\.md\b.*\"w\"", (CORE / "scripts" / "screen_plan.py").read_text(encoding="utf-8").split('"""', 2)[2])
    for name, path in readers.items():
        src = path.read_text()
        assert not re.search(r'open\([^\n]*,\s*"w"', src) and "write_text" not in src, f"{name} must not write files"
    for f in ("settings.internal.json", "settings.sensitive.json"):
        deny = json.loads((CORE / "skills" / "new-project" / "templates" / f).read_text())["permissions"]["deny"]
        for must in ("Bash(gh pr merge:*)", "Bash(gh pr ready:*)", "Bash(gh release:*)", "Bash(docker push:*)"):
            assert must in deny, (f, must)


def case_d1_read_only_members_checked_by_git_status():
    t = (CORE / "skills" / "work" / "SKILL.md").read_text()
    assert "git status --porcelain" in t and "a read-only member wrote to the repo" in t


def case_run_report_on_a_synthetic_task():
    """scripts/acceptance_report.py: passes a clean run; fails a done item without evidence, a fallback item
    marked done, and an edit by Uno outside UNO's files; prints no prompt, command or path."""
    import hashlib
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        ev, tasks = t / ".uno" / "evidence" / "T1", t / ".uno" / "tasks" / "T1"
        (ev / "raw").mkdir(parents=True)
        tasks.mkdir(parents=True)
        (ev / "raw" / "home-after-1280.png").write_bytes(b"png")
        (ev / "manifest.json").write_text(json.dumps({"version": 1, "images": [
            {"file": "raw/home-after-1280.png", "sha256": hashlib.sha256(b"png").hexdigest()}]}))
        (ev / "gamma-build.md").write_text("report")
        items = [{"id": "L1", "rule": "gamma-ui", "status": "done", "reason": None, "evidence": ["gamma-build.md"]},
                 {"id": "L2", "rule": "delta-tests", "status": "conditionally-complete", "reason": "no-preview",
                  "evidence": []}]
        (tasks / "ledger.json").write_text(json.dumps({"version": 1, "task": "T1", "items": items}))
        (ev / "pr.md").write_text("| L1 | done |\n| L2 | conditionally-complete — no-preview |\n")
        from datetime import datetime as _dt, timezone as _tz
        now = _dt.now(_tz.utc).isoformat()
        old = "2020-01-01T00:00:00+00:00"   # another task, long before this one: outside the window
        (t / ".uno" / "audit.log").write_text(
            json.dumps({"time": now, "session": "s", "tool": "Agent", "name": "core:ui-designer",
                        "description": "SECRET-PROMPT", "action": "called"}) + "\n" +
            json.dumps({"time": old, "name": "uno", "action": "blocked", "rule": "secrets"}) + "\n" +
            json.dumps({"time": old, "tool": "Agent", "name": "core:developer", "action": "called"}) + "\n")

        def report():
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "acceptance_report.py"), "--project", tmp,
                                "--task", "T1"], capture_output=True, text=True)
            return r.returncode, r.stdout

        rc, out = report()
        assert rc == 0, out
        assert "| H4 | Screens are captured | pass |" in out and "| H6 |" in out and "L2 conditionally-complete" in out
        assert "SECRET-PROMPT" not in out and tmp not in out, "report leaks text or paths"
        assert "| total member calls | 1 |" in out and "secrets" not in out, "events outside the task window counted"
        (t / ".uno" / "plans").mkdir(exist_ok=True)
        (t / ".uno" / "plans" / "T1.md").write_text("# Plan\nApproved-by: owner %s via prompt sha256:x\n"
                                                    % _dt.fromtimestamp(_dt.now(_tz.utc).timestamp() - 120, _tz.utc).strftime("%Y-%m-%dT%H:%M+00:00"))
        rc, out = report()
        assert "| last approval to handover (wall clock) | unknown |" not in out, "no end time without mu-handover.md"
        assert "Window:" in out and "Reports not saved in the evidence folder: none" in out, out
        (ev / "pr.md").write_text("| L1 | done |\n| L2 | conditionally-complete |\n")   # reason not in the PR
        rc, out = report()
        assert rc == 1 and "| H6 | No browser or preview: documented fallback | fail |" in out, out
        (ev / "pr.md").write_text("| L1 | done |\n| L2 | conditionally-complete — no-preview |\n")
        items[1]["status"], items[1]["reason"] = "done", "no-preview"
        items[0]["evidence"] = ["missing.md"]
        (tasks / "ledger.json").write_text(json.dumps({"version": 1, "task": "T1", "items": items}))
        with open(t / ".uno" / "audit.log", "a") as fh:
            fh.write(json.dumps({"time": now, "name": "uno", "file": "src/app.py", "action": "allowed"}) + "\n")
            fh.write(json.dumps({"time": now, "tool": "Agent", "name": "core:security-reviewer", "action": "called"}) + "\n")
        rc, out = report()
        assert rc == 1 and "| H6 | No browser or preview: documented fallback | fail |" in out, out
        (ev / "raw" / "home-after-1280.png").write_bytes(b"edited")
        rc, out = report()
        assert "| H4 | Screens are captured | fail |" in out, out
        assert "Reports not saved in the evidence folder: security-reviewer" in out, out
        assert "| H9 | Every deliverable has a verifiable status | fail |" in out and "| H5b | Uno only orchestrates | fail |" in out, out


def case_report_active_time_skips_idle_gaps():
    sys.path.insert(0, str(ROOT / "scripts"))
    import acceptance_report as ar
    t0 = 1_000_000.0
    ev = [{"time": __import__("datetime").datetime.fromtimestamp(t0 + x, __import__("datetime").timezone.utc).isoformat()}
          for x in (60, 120, 120 + 3 * 3600, 120 + 3 * 3600 + 300)]
    # 0→60→120 (2 min) + idle 3 h (not counted) + 300 s + 60 s to t1 = 8 min
    assert round(ar.active_minutes(ev, t0, t0 + 120 + 3 * 3600 + 360)) == 8


CASES = [(n[5:], f) for n, f in sorted(globals().items()) if n.startswith("case_")]


def main():
    failed = 0
    for name, fn in CASES:
        try:
            fn()
        except Exception as e:
            failed += 1
            print(f"FAIL acceptance: {name}: {e.__class__.__name__}: {e}")
    print(f"UNO acceptance tests: {len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
