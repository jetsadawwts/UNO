#!/usr/bin/env python3
"""/core:go (v0.6.0), end to end with the real hooks and scripts on a throwaway project.

Covers: the short plan and its approval, `## Files` as a promise, who may write reports, the Worker/Advisor reports a hook
keeps, close.py's gate (each way it must block), Uno's own branch/push/PR, and NOTES.md.
Run: python3 tests/test_go.py   (exit 0 = all pass)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "plugins" / "core"
HOOKS, SCRIPTS = CORE / "hooks", CORE / "scripts"
sys.path[:0] = [str(SCRIPTS), str(HOOKS)]
import go_plan  # noqa: E402
import notes  # noqa: E402

ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "ANTHROPIC_", "UNO_", "CLAUDE_"))}
results = []

PLAN = """# T7 — drop late answers

- Flow: go
- Goal: an old answer never shows in the new chat
- Measure: python3 tests/test_a.py prints ok
- Stop: 1 rounds · 4M tokens
- Critical: no

## Files
- src/a.py — drop it
- tests/** — tests

## Steps
1. code — drop it

## Verification
- On screen: none — no screens

## Rollback
- revert the PR
"""
CRITICAL = PLAN.replace("- Critical: no", "- Critical: yes — which patient is shown") + """
## Scenarios
### User side
| # | Who is doing what | What happens | They must see | Source | Tested by |
|---|---|---|---|---|---|
| U1 | nurse switches patient | late answer | only the new chat | owner | code |
### System side
| # | Where | What can go wrong | Must hold | Can cause | Tested by |
|---|---|---|---|---|---|
| S1 | `src/a.py:1` | two at once | right chat | U1 | code |

## Invariants
- I1: right chat only — guard: src/a.py:1 — test: tests/test_a.py

## Safe because
- Fact: the id is fixed — seen: src/a.py:1
- Proof: hold the answer and switch
"""


def check(label, got, want=True):
    results.append((label, got == want, got, want))


class Project:
    def __init__(self, tmp):
        self.root = Path(tmp) / "p"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "Owner")
        (self.root / "src").mkdir()
        (self.root / "src/a.py").write_text("x = 1\n")
        (self.root / ".gitignore").write_text(".uno/\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("clone", "-q", "--bare", ".", str(Path(tmp) / "o.git"))
        self.git("remote", "add", "origin", str(Path(tmp) / "o.git"))
        self.git("fetch", "-q", "origin")
        self.uno = self.root / ".uno"
        (self.uno / "plans").mkdir(parents=True)
        (self.uno / "zones").write_text("[forbidden]\nsecret/**\n[review]\nsrc/auth/**\n")

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.root, check=True, capture_output=True, text=True, env=ENV).stdout.strip()

    def hook(self, name, event):
        event = {"cwd": str(self.root), "session_id": "s1", **event}
        r = subprocess.run([sys.executable, str(HOOKS / f"{name}.py")], input=json.dumps(event), capture_output=True, text=True,
                           env={**ENV, "CLAUDE_PROJECT_DIR": str(self.root)})
        return r.returncode, r.stdout + r.stderr

    def edit(self, path, by=None, hook="guard_plan", **params):
        e = {"tool_name": "Write", "tool_input": {"file_path": str(self.root / path), "content": "x", **params}}
        return self.hook(hook, {**e, **(helper(by) if by else {})})

    def bash(self, cmd, by=None, hook="guard_lead_bash"):
        return self.hook(hook, {"tool_name": "Bash", "tool_input": {"command": cmd}, **(helper(by) if by else {})})

    def plan(self, text, approve=True):
        (self.uno / "plans/T7.md").write_text(text, encoding="utf-8")
        return self.hook("approve_on_prompt", {"prompt": "approve T7"})[1] if approve else ""

    def report(self, by, text, **extra):
        return self.hook("keep_report", {"hook_event_name": "SubagentStop", **helper(by), "last_assistant_message": text, **extra})

    def close(self, what="close"):
        r = subprocess.run([sys.executable, str(SCRIPTS / "close.py"), what, "--task", "T7"], cwd=self.root, capture_output=True,
                           text=True, env={**ENV, "CLAUDE_PROJECT_DIR": str(self.root)})
        return r.returncode, r.stdout + r.stderr

    def head(self):
        return self.git("rev-parse", "--short=12", "HEAD")


def helper(name):
    kind, _, n = name.partition("-")
    return {"agent_id": name, "agent_type": f"core:{kind}"}


def verify(sha, extra="", code="PASS"):
    return f"Here it is.\n\nREPORT: verify T7\nCOMMIT: {sha}\nMEASURE: PASS — ok\nCODE: {code} — 3 passed\nSCREEN: NOT NEEDED\n{extra}"


def review(sha, verdict="PASS"):
    return f"REPORT: review T7\nREVIEWED: {sha}\nVERDICT: {verdict}\nFINDINGS: none"


def case_plan():
    check("a good plan has no problem", go_plan.problems(PLAN), [])
    check("a good critical plan has no problem", go_plan.problems(CRITICAL), [])
    template = (CORE / "skills/go/templates/plan.md").read_text(encoding="utf-8")
    check("the empty template cannot be approved", len(go_plan.problems(template)) > 3)
    extra = template[template.index("## Scenarios"):template.index("Source: bug T<n>")]
    shown = PLAN.replace("- Critical: no", "- Critical: yes — a patient is shown").replace("none — no screens", "steps") + extra
    check("the template's own examples are valid", go_plan.problems(shown), [])
    for label, a, b, want in (
        ("no goal", "- Goal: an old answer never shows in the new chat\n", "", "Goal"),
        ("measure not filled in", "python3 tests/test_a.py prints ok", "<command>", "Measure"),
        ("no rounds", "1 rounds · ", "", "rounds"),
        ("no critical line", "- Critical: no\n", "", "Critical"),
        ("critical without its sections", "- Critical: no", "- Critical: yes — patient", "Invariants"),
        ("every file", "- src/a.py — drop it", "- ** — all", "a file is"),
        ("outside the repo", "- src/a.py — drop it", "- src/../../x — all", "a file is"),
        ("no rollback", "- revert the PR\n", "", "Rollback"),
        ("no screen level", "- On screen: none — no screens\n", "tests\n", "On screen"),
    ):
        check(f"plan: {label}", want in " ".join(go_plan.problems(PLAN.replace(a, b))))
    near = lambda p: p.startswith("src/")
    check("plan: a review zone needs a reason for not critical", "review zone" in " ".join(go_plan.problems(PLAN, near)))
    check("plan: with the reason it is fine", go_plan.problems(PLAN.replace("Critical: no", "Critical: no — text only"), near), [])
    check("Thai limits", go_plan.limits(PLAN.replace("1 rounds · 4M tokens", "แก้ได้ 2 รอบ · 3.5 ล้าน")), (2, 3.5))
    for pattern, path, want in (("src/*.py", "src/a.py", True), ("src/*.py", "src/x/a.py", False), ("src/**", "src/x/a.py", True),
                                ("src/", "src/x.py", True), ("app/[id]/page.tsx", "app/[id]/page.tsx", True), ("src/a.py", "src/a.pyc", False)):
        check(f"covers {pattern} {path}", go_plan.covers([pattern], path), want)
    check("an old plan is not a go plan", go_plan.is_go("# Plan T1\n## Goal\nx\n"), False)
    check("a commented flow line is not a go plan", go_plan.is_go("# T\n<!-- \n- Flow: go\n-->\n"), False)


def case_flow(p):
    check("approval is refused with the reasons", "NOT approved" in (said := p.plan(PLAN.replace("## Rollback", "## Back"))) and "Rollback" in said)
    check("close.py plan says the same", p.close("plan")[0], 1)
    p.plan(PLAN, approve=False)
    new = "git switch -c fix/T7-late --no-track origin/main"
    check("no branch before the approval", p.bash(new)[0], 2)
    check("approved", "approved plan T7" in p.plan(PLAN))
    check("close.py plan ok", p.close("plan")[0], 0)
    check("fetch", p.bash("git fetch origin")[0], 0)
    check("branch from something else", p.bash("git switch -c fix/T7-late")[0], 2)
    check("a branch for a task without a go plan", p.bash("git switch -c fix/T8-x --no-track origin/main")[0], 2)
    check("a branch without a task", p.bash("git switch -c x --no-track origin/main")[0], 2)
    check("the branch", p.bash(new)[0], 0)
    p.git(*new.split()[1:])

    check("Worker edits a planned file", p.edit("src/a.py", "worker-1")[0], 0)
    check("Worker edits another file", p.edit("src/b.py", "worker-1")[0], 2)
    check("Worker's scope: not CLAUDE.md", p.edit("CLAUDE.md", "worker-1", "guard_zones")[0], 2)
    check("Uno does not edit code", p.edit("src/a.py", None, "guard_zones")[0], 2)
    check("Worker edits, logged with its id", p.edit("src/a.py", "worker-1", "guard_zones")[0], 0)
    (p.root / "src/a.py").write_text("x = 2\n")
    check("pack refuses open changes", p.close("pack")[0], 3)
    check("Worker commits", p.bash("git commit -am x", "worker-1", "guard_git")[0], 0)
    p.git("commit", "-qam", "fix(T7): x")
    check("Worker does not push", p.bash("git push -u origin fix/T7-late", "worker-1", "guard_git")[0], 2)

    rc, out = p.close()
    check("nothing verified: blocked", (rc, "no verify report" in out, "no review" in out), (1, True, True))
    push, pr = "git push -u origin fix/T7-late", 'gh pr create --draft --base main --title "fix(T7): x; y" --body-file .uno/evidence/T7/pr.md'
    check("no push while blocked", p.bash(push)[0], 2)
    check("no PR while blocked", p.bash(pr)[0], 2)

    ev = p.uno / "evidence/T7"
    for name in ("go-verify.md", "go-review.md", "go-close.json", "go-log.jsonl"):
        check(f"Uno cannot write {name}", p.edit(f".uno/evidence/T7/{name}")[0], 2)
        check(f"nor from the shell: {name}", p.bash(f"cp x .uno/evidence/T7/{name}", "worker-1", "guard_plan")[0], 2)
    check("reading one is fine", p.bash("cat .uno/evidence/T7/go-verify.md", "worker-1", "guard_plan")[0], 0)
    p.report("advisor-1", verify(p.head()))
    check("the Advisor cannot report a verify", (ev / "go-verify.md").exists(), False)
    p.report("worker-2", review(p.head()))
    check("a Worker cannot report a review", (ev / "go-review.md").exists(), False)

    p.report("worker-1", verify(p.head()))
    p.report("advisor-1", review(p.head()))
    rc, out = p.close()
    check("who wrote cannot verify", (rc, "also changed src/a.py" in out), (1, True))
    p.report("worker-2", verify(p.head()))
    rc, out = p.close()
    check("a second Worker verified: pass", (rc, json.loads(out)["result"]), (0, "pass"))
    check("push", p.bash(push)[0], 0)
    for bad in ("git push", "git push -u origin main", "git push -f -u origin fix/T7-late", "git push -u origin fix/T7-late:main"):
        check(f"not: {bad}", p.bash(bad)[0], 2)
    check("draft PR", p.bash(pr)[0], 0)
    check("a PR that is not a draft", p.bash(pr.replace("--draft ", ""))[0], 2)
    check("a PR body from elsewhere", p.bash(pr.replace(".uno/evidence/T7/pr.md", ".env"))[0], 2)
    check("a merge", p.bash("gh pr merge 1")[0], 2)

    rc, out = p.close("pack")
    patch = (p.uno / "tasks/T7/review.patch").read_text()
    check("pack: the commit and the diff", (rc, p.head() in patch.splitlines()[0], "+x = 2" in patch), (0, True, True))

    p.report("advisor-2", review(p.head(), "PASS WITH NOTES"))
    check("notes: pass with reasons, and push", (p.close()[0], p.bash(push)[0]), (2, 0))
    old = p.head()
    p.git("commit", "-q", "--allow-empty", "-m", "later")
    check("a commit after close.py passed: no push, no PR", (p.bash(push)[0], p.bash(pr)[0]), (2, 2))
    p.report("worker-2", verify(p.head()))
    check("a review of the commit before does not count", json.loads(p.close()[1])["blocked"], ["review: no review of the last commit"])
    p.report("advisor-2", review(p.head()))
    p.report("worker-2", verify(old))
    check("a verify of the commit before does not count", json.loads(p.close()[1])["blocked"], ["verify: no verify report for the last commit"])
    p.report("worker-2", verify(p.head()))
    p.report("advisor-2", review(p.head(), "PASS | PASS WITH NOTES | BLOCK"))
    check("a copied verdict line does not count", p.close()[0], 1)
    p.report("advisor-2", review(p.head(), "BLOCK"))
    rc, out = p.close()
    check("BLOCK blocks, first failed round", (rc, json.loads(out)["failed_rounds"], "stop" in json.loads(out)), (1, 1, False))

    (p.root / "src/b.py").write_text("y = 1\n")
    p.git("add", "-A")
    p.git("commit", "-qm", "more")
    check("a new commit: no push", p.bash(push)[0], 2)
    p.report("worker-3", verify(p.head(), code="FAIL"))
    p.report("advisor-3", review(p.head()))
    doc = json.loads(p.close()[1])
    check("a file outside the plan", "files: not in the plan: src/b.py" in doc["blocked"])
    check("more failed rounds than the plan allows: stop", "ask the owner" in doc.get("stop", ""))
    check("the verifier's commit counts too", (p.bash("git -c a=b commit -m x", "worker-9", "guard_git")[0],
                                              '"agent": "worker-9", "action": "commit"' in (p.uno / "audit.log").read_text()), (0, True))
    p.git("reset", "-q", "--hard", "HEAD~1")

    with open(p.uno / "plans/T7.md", "a", encoding="utf-8") as fh:
        fh.write("\n- one more thing\n")
    p.report("worker-2", verify(p.head()))
    p.report("advisor-1", review(p.head()))
    check("the plan changed after the approval", "changed after approval" in p.close()[1])
    check("then no push either", p.bash(push)[0], 2)


def case_critical(p):
    p.git("switch", "-q", "main")
    p.plan(CRITICAL)
    p.git("switch", "-qc", "fix/T7-b", "--no-track", "origin/main")
    (p.root / "src/a.py").write_text("x = 3\n")
    p.git("commit", "-qam", "fix(T7): y")
    full = "SAFE: PASS — ran it\nU1: PASS — test\nS1: PASS — test\nI1: CAUGHT — test\n"
    p.report("advisor-1", review(p.head()))
    for label, lines, want in (("no proof", full.replace("SAFE: PASS", "SAFE: NOT DONE"), "safe"), ("test missed it", full.replace("CAUGHT", "MISSED"), "invariant:I1"),
                               ("scenario failed", full.replace("U1: PASS", "U1: FAIL"), "scenario:U1")):
        p.report("worker-7", verify(p.head(), lines))
        check(f"critical: {label}", any(b.startswith(want) for b in json.loads(p.close()[1])["blocked"]))
    p.report("worker-7", verify(p.head(), full))
    check("critical: the Advisor must have read the plan", json.loads(p.close()[1])["blocked"], ["advisor-plan: critical: the Advisor has not read the plan"])
    p.report("advisor-5", "REPORT: plan T7\nMISSING: none")
    check("critical: pass", p.close()[0], 0)
    p.report("worker-7", verify(p.head(), full.replace("S1: PASS", "S1: NOT DONE")))
    check("critical: a row not done is a reason", p.close()[0], 2)


def case_report_from_transcript(p):
    path = p.root.parent / "t.jsonl"
    path.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "REPORT: facts T7\nANSWER: here"}]}}) + "\n"
                    + json.dumps({"type": "user", "message": {"content": "x"}}) + "\n")
    p.report("advisor-6", "", agent_transcript_path=str(path))
    kept = (p.uno / "evidence/T7/go-facts.md").read_text()
    check("a report from the transcript", ("agent advisor-6" in kept, "ANSWER: here" in kept), (True, True))
    check("an odd event never blocks", p.hook("keep_report", {"agent_type": 5, "agent_id": ["x"]})[0], 0)


def case_notes(p):
    load = lambda source="compact": p.hook("load_notes", {"hook_event_name": "SessionStart", "source": source})[1]
    check("no notes: silent", load(), "")
    run = lambda what: subprocess.run([sys.executable, str(SCRIPTS / "notes.py"), what], cwd=p.root, capture_output=True, text=True, env=ENV)
    check("notes start", (run("start").returncode, (p.uno / "NOTES.md").exists()), (0, True))
    (p.uno / "NOTES.md").write_text(notes.TEMPLATE.replace("## Now", "## Now\n- T7 step 2", 1), encoding="utf-8")
    doc = json.loads(load())["hookSpecificOutput"]
    check("loaded with the branch and the plan", ("T7 step 2" in doc["additionalContext"], "fix/T7-b" in doc["additionalContext"],
                                                  "Plan T7: approved" in doc["additionalContext"]), (True, True, True))
    write = lambda text, by=None: p.edit(".uno/NOTES.md", by, "guard_notes", content=text)[0]
    check("Uno writes notes", write("- T7: HN0000000 is the fake one, see src/a.py:12, lint 48 of 2026-12-26"), 0)
    check("a Worker does not", write("x", "worker-1"), 2)
    for label, text in (("national ID", "-".join(("1", "2345", "67890", "12", "3"))), ("ID without dashes", "1234567" + "890123"), ("HN", "HN 4512345"), ("phone", "081-234-5678"),
                        ("token", "ghp_abcdefghij12345"), ("password", "password: hunter22")):
        check(f"notes refuse a {label}", write(f"- T7: {text}"), 2)
    check("notes refuse too much", write("- x\n" * 3000), 2)
    p.edit(".uno/NOTES.md", None, "guard_notes", content=None, old_string="step 2", new_string="HN 4512345")
    check("an edit is read as a whole", p.edit(".uno/NOTES.md", None, "guard_notes", content=None, old_string="step 2", new_string="HN 4512345")[0], 2)
    entries = "".join(f"- 2026-12-{i:02d} T{i}: {'w' * 300}\n  more {i}\n" for i in range(28, 0, -1))
    (p.uno / "NOTES.md").write_text(notes.TEMPLATE.replace("## Learned", "## Learned\n" + entries, 1), encoding="utf-8")
    run("archive")
    text, old = (p.uno / "NOTES.md").read_text(), (p.uno / "notes-archive.md").read_text()
    check("archive: small, newest stay, nothing lost", (len(text.encode()) <= notes.SMALL, "T28:" in text, "T1:" in old,
                                                       all(f" T{i}:" in text + old and f"more {i}\n" in text + old for i in range(1, 29))), (True,) * 4)


def case_instructions():
    skill = (CORE / "skills/go/SKILL.md").read_text(encoding="utf-8")
    check("the skill stays short", len(skill.split()) <= 1500)
    tools = lambda n: re.search(r"^tools: (.+)$", (CORE / f"agents/{n}.md").read_text(encoding="utf-8"), re.M).group(1)
    check("the Advisor can only read", tools("advisor"), "Read, Grep, Glob")
    check("the Worker cannot start helpers", tools("worker"), "Read, Grep, Glob, Edit, Write, Bash")
    kinds = {f.stem for f in (CORE / "skills/go/kinds").glob("*.md")}
    named = set(re.findall(r"kind ([a-z, ]+) or db", (CORE / "agents/worker.md").read_text())[0].replace(" ", "").split(",")) | {"db"}
    check("every kind has a guide", kinds, named)
    for f in [CORE / "skills/go/SKILL.md", *(CORE / "skills/go/kinds").glob("*.md")]:
        for script in re.findall(r"(\w+\.py)", f.read_text(encoding="utf-8")):
            check(f"{f.name}: {script} is there", (SCRIPTS / script).exists() or (HOOKS / script).exists())
    import allow_uno_scripts as a
    ok = lambda cmd, m=None: a.allowed(cmd, str(CORE), m)
    check("close.py runs without a question", ok(f'python3 "{SCRIPTS}/close.py" close --task T7'))
    check("a Worker may click through the steps", ok(f'python3 "{SCRIPTS}/screen_steps.py" --task T7', "worker"))


def main():
    base = os.path.realpath(tempfile.gettempdir())
    tmp = tempfile.mkdtemp(prefix=".uno-test-", dir=os.path.expanduser("~") if base in ("/tmp", "/private/tmp") else None)
    try:
        case_plan()
        p = Project(tmp)
        case_flow(p)
        case_critical(p)
        case_report_from_transcript(p)
        case_notes(p)
        case_instructions()
        log = p.uno / "audit.log"
        check("no hook crashed", [l for l in log.read_text().splitlines() if "hook-error" in l and "keep_report" not in l], [])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [r for r in results if not r[1]]
    for label, _, got, want in bad:
        print(f"FAIL {label}: got {got!r}, want {want!r}")
    print(f"UNO /core:go tests: {len(results) - len(bad)}/{len(results)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
