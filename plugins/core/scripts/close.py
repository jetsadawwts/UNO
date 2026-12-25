#!/usr/bin/env python3
"""The gate of `/core:go` (v0.6.0): is this task really finished?

  close.py plan  --task T7    before the owner sees the plan: what is missing in it
  close.py pack  --task T7    write the whole branch as one patch for the Advisor (.uno/tasks/T7/review.patch)
  close.py close --task T7    before the PR: every check below, as JSON, saved as go-close.json

`close` looks at facts a script can see: the approved plan, git, the log of who edited what, screen.json, and the two
reports that keep_report.py saved from the Worker who verified and the Advisor who reviewed, both for the last commit.
Uno can push only when go-close.json says so for that commit (guard_lead_bash). No network.
Exit: 0 pass · 2 pass with reasons · 1 blocked · 3 bad input.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import go_plan  # noqa: E402
import route  # noqa: E402  (the screen and scenario checks; they move here when route.py goes, v0.7.0)
import screen_plan as sp  # noqa: E402
import guard_git  # noqa: E402  (route put hooks/ on the path)

BY = re.compile(r"<!-- kept by UNO: agent (\S+) type (\S+) ")
REVIEWED = re.compile(r"^[ *`-]*REVIEWED[`*]*:\s*[`*]*([0-9a-f]{7,40})\b", re.M)
VERDICT = re.compile(r"^[ *`-]*VERDICT[`*]*:\s*[`*]*(PASS WITH NOTES|PASS|BLOCK)[`*]*\s*(?:$|[—–(-])", re.M)
WEIGHT = {"input": 1, "output": 5, "cache_read": 0.1, "cache_write": 1.25}


class Bad(Exception):
    pass


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise Bad(f"git {args[0]}: {r.stderr.strip()[:200]}")
    return r.stdout


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def base_of(root):
    """Where the branch left the default branch."""
    name = guard_git.default_branch(str(root))
    for ref in (f"origin/{name}", name):
        r = subprocess.run(["git", "-C", str(root), "merge-base", "HEAD", ref], capture_output=True, text=True, timeout=20)
        if r.returncode == 0:
            return r.stdout.strip()
    raise Bad(f"no common commit with {name}")


def log_lines(path):
    out = []
    for line in (read(path) or "").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def changed_by(root, agent):
    """The first project file this helper edited, or "a commit", or ""."""
    for e in log_lines(root / ".uno" / "audit.log"):
        if e.get("agent") != agent:
            continue
        if e.get("action") == "commit":
            return "a commit"
        if e.get("action") == "allowed" and e.get("file") and not str(e["file"]).startswith(".uno/"):
            return str(e["file"])
    return ""


def cost(root, task):
    """(helper calls, million weighted tokens) of this task so far, from tokens.log. Uno's running turn is not in it yet."""
    calls, total = 0, 0.0
    for e in log_lines(root / ".uno" / "tokens.log"):
        if e.get("task") != task:
            continue
        calls += str(e.get("name", "")).startswith("core:")
        total += sum(w * e[k] for k, w in WEIGHT.items() if isinstance(e.get(k), (int, float)))
    return calls, round(total / 1e6, 2)


def check(root, task):
    """-> [(rule, "pass" | "fail" | "not-done" | …, why)] and the head commit."""
    head = git(root, "rev-parse", "HEAD").strip()
    plan = root / ".uno" / "plans" / f"{task}.md"
    folder = root / ".uno" / "evidence" / task
    text = read(plan)
    if text is None or not go_plan.is_go(text):
        raise Bad(f"{task} has no /core:go plan")
    problem = sp.approval_problem(str(plan))
    out = [("plan", "fail" if problem else "pass", f"the plan is {problem}" if problem else "")]
    wrong = go_plan.project_problems(str(root), text)
    if wrong:
        return out + [("plan", "fail", " · ".join(wrong))], head
    if git(root, "status", "--porcelain", "--untracked-files=no").strip():
        out.append(("commit", "fail", "there are changes that are not committed"))
    patterns = go_plan.files(text)
    changed = [f for f in git(root, "diff", "--name-only", "--no-renames", "-z", f"{base_of(root)}..HEAD").split("\0") if f and not f.startswith(".uno/")]
    extra = [f for f in changed if not go_plan.covers(patterns, f)]
    out.append(("files", "fail", "not in the plan: " + ", ".join(extra[:5])) if extra else
               ("files", "pass", "") if changed else ("files", "fail", "the branch changes nothing"))

    kept = read(folder / "go-verify.md") or ""
    said, by = route.reported(folder, "go-verify.md", head), BY.match(kept)
    if not said:
        out.append(("verify", "fail", "no verify report for the last commit"))
    else:
        for name in ("CODE", "MEASURE"):
            word = said.get(name)
            out.append((name.lower(), "pass" if word == "PASS" else "fail", "" if word == "PASS" else f"verify says {word or 'nothing'}"))
        wrote = changed_by(root, by.group(1)) if by else "unknown"
        if wrote:
            out.append(("two-people", "fail", f"the Worker who verified also changed {wrote}" if by else "the report does not say who verified"))
    crit = sp.critical(text)
    screen = route.screen_close(root, task, text, head)
    out.append(("screen", screen["result"], screen["why"]))
    if sp.section(text, "Scenarios"):
        out += [c for c in route.scenario_close(folder, text, screen, head, "go-verify.md", "go-verify.md") if c[0] != "code"]
    if crit and crit[0] and not read(folder / "go-plan.md"):
        out.append(("advisor-plan", "fail", "critical: the Advisor has not read the plan"))

    review = read(folder / "go-review.md") or ""
    seen, verdict = REVIEWED.findall(review), VERDICT.findall(review)
    if not seen or not head.startswith(seen[-1]):
        out.append(("review", "fail", "no review of the last commit"))
    elif not verdict:
        out.append(("review", "fail", "the review has no VERDICT"))
    else:
        out.append(("review", {"PASS": "pass", "BLOCK": "fail"}.get(verdict[-1], "notes"),
                    {"BLOCK": "the Advisor blocks it", "PASS": ""}.get(verdict[-1], "the Advisor passed it with notes")))
    return out, head


def close(root, task):
    checks, head = check(root, task)
    ok = ("pass", "not-needed")
    doc = {"task": task, "commit": head, "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "blocked": [f"{r}: {w}" for r, s, w in checks if s == "fail"],
           "reasons": [f"{r}: {s} — {w}" for r, s, w in checks if s not in ok + ("fail",)],
           "passed": [r for r, s, _ in checks if s in ok]}
    doc["result"] = "blocked" if doc["blocked"] else "pass-with-reasons" if doc["reasons"] else "pass"
    folder = root / ".uno" / "evidence" / task
    failed = {e.get("commit") for e in log_lines(folder / "go-log.jsonl") if e.get("failed")}
    rounds, tokens = go_plan.limits(read(root / ".uno" / "plans" / f"{task}.md"))
    doc["calls"], doc["tokens_m"] = cost(root, task)
    doc["failed_rounds"] = len(failed)
    if doc["blocked"] and rounds is not None and len(failed) > rounds:
        doc["stop"] = f"{len(failed)} commits failed and the plan allows {rounds} fix rounds: stop and ask the owner"
    elif doc["blocked"] and tokens and doc["tokens_m"] > tokens:
        doc["stop"] = f"{doc['tokens_m']}M tokens used and the plan allows {tokens}M: stop and ask the owner"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f".go-close-{os.getpid()}.tmp"
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, folder / "go-close.json")
    return doc


def pack(root, task):
    if git(root, "status", "--porcelain", "--untracked-files=no").strip():
        raise Bad("there are changes that are not committed; a review reads commits")
    base, head = base_of(root), git(root, "rev-parse", "HEAD").strip()
    diff = git(root, "diff", "--no-ext-diff", "--no-textconv", f"{base}..{head}")
    if not diff.strip():
        raise Bad("the branch changes nothing")
    folder = root / ".uno" / "tasks" / task
    folder.mkdir(parents=True, exist_ok=True)
    stat = git(root, "diff", "--no-ext-diff", "--stat", f"{base}..{head}")
    (folder / "review.patch").write_text(f"# {task} REVIEWED: {head[:12]} (base {base[:12]})\n{stat}\n{diff}", encoding="utf-8")
    return f"COMMIT: {head[:12]}\nPATCH: .uno/tasks/{task}/review.patch ({len(diff.splitlines())} lines)"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("plan", "pack", "close"))
    ap.add_argument("--task", required=True)
    a = ap.parse_args(argv)
    try:
        if not re.fullmatch(r"T\d+", a.task):
            raise Bad("--task is like T7")
        root = Path(git(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd(), "rev-parse", "--show-toplevel").strip())
        if a.what == "pack":
            print(pack(root, a.task))
            return 0
        if a.what == "plan":
            text = read(root / ".uno" / "plans" / f"{a.task}.md")
            if text is None or not go_plan.is_go(text):
                raise Bad(f".uno/plans/{a.task}.md is missing or has no `- Flow: go`")
            wrong = go_plan.project_problems(str(root), text)
            print("\n".join(f"- {w}" for w in wrong) if wrong else "plan ok: show it to the owner")
            return 1 if wrong else 0
        doc = close(root, a.task)
        print(json.dumps(doc, indent=2, ensure_ascii=False))
        return {"pass": 0, "pass-with-reasons": 2, "blocked": 1}[doc["result"]]
    except (Bad, OSError, subprocess.SubprocessError, sp.PlanError, UnicodeDecodeError) as e:
        print(f"close: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
