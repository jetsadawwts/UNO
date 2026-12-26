#!/usr/bin/env python3
"""UNO routing: which members a task needs, at checkpoints C1–C4.

  route.py c1 --plan .uno/plans/T7.md [--files a b …] [--task T7]   plan written
  route.py c1 --request [--files a b …]                              new request
  route.py c2 --since <sha> --task T7                                after a step
  route.py c3 --handoff <file> --task T7                             member HANDOFF lines
  route.py c4 --base <sha> --task T7                                 before the PR
  common: --repo <project root> (default: current folder)

Prints JSON (sorted, same output for the same input). Reads git, the registry, the plan
and the ledger; writes nothing; no network.
Exit: 0 ok (C4: every required item done) · 2 C4 passes with reasons · 1 C4 blocked ·
3 bad input (one line).
Rules: plugins/core/skills/work/references/routing.md.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

import screen_plan as sp
sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "hooks"))
import guard_zones  # noqa: E402
from uno_routing import BadInput, check_task, load_registry, run, _yaml

ACTIVE = {"open", "in-progress"}
LANG_EXT = {"py", "rs", "go", "ts", "tsx", "js", "jsx", "java", "kt", "cs", "rb", "php", "swift",
            "scala", "ex", "exs", "c", "cc", "cpp", "h", "hpp", "vue", "svelte", "dart", "lua", "sh"}
MANIFESTS = ("package.json", "Cargo.toml", "go.mod", "pyproject.toml", "requirements*.txt", "pom.xml",
             "build.gradle*", "Gemfile", "composer.json", "*.csproj")


# ---------------------------------------------------------------- globs

def _glob_re(pattern):
    """`**` spans folders (including none), `*` and `?` stay inside one folder."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("/**", i) and i + 3 == len(pattern):
            out.append("(?:/.*)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


_CACHE = {}


def matches(pattern, path):
    """No "/" in the pattern: match the file name at any depth. Else: match from the repo root."""
    rx = _CACHE.get(pattern) or _CACHE.setdefault(pattern, _glob_re(pattern))
    target = path if "/" in pattern else PurePosixPath(path).name
    return bool(rx.match(target))


def any_match(patterns, path):
    return any(matches(p, path) for p in patterns)


# ---------------------------------------------------------------- inputs

def git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise BadInput("git not found")
    if r.returncode != 0:
        msg = (r.stderr.strip().splitlines() or ["git failed"])[-1]
        raise BadInput(f"git {args[0]}: {msg}")
    return [l for l in r.stdout.splitlines() if l]


def load_rules(repo):
    """The registry plus the project's add-only globs from .uno/responsibilities.yaml."""
    rules = load_registry()
    p = Path(repo) / ".uno" / "responsibilities.yaml"
    if not p.exists():
        return rules
    yaml = _yaml()
    try:
        extra = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        raise BadInput(".uno/responsibilities.yaml does not parse")
    if not isinstance(extra, dict) or set(extra) - {"version", "add"} or extra.get("version") != 1:
        raise BadInput(".uno/responsibilities.yaml may only hold version: 1 and add (no remove, no new owners)")
    for rid, globs in (extra.get("add") or {}).items():
        if rid not in rules:
            raise BadInput(f".uno/responsibilities.yaml: unknown rule {rid!r}; projects cannot add owners")
        if not isinstance(globs, list) or not all(isinstance(g, str) and g for g in globs):
            raise BadInput(f".uno/responsibilities.yaml: {rid} needs a list of quoted globs")
        when = dict(rules[rid]["when"])
        when["paths"] = list(when.get("paths", [])) + globs
        rules[rid] = {**rules[rid], "when": when}
    return rules


def read_plan(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise BadInput(f"plan not found: {Path(path).name}")
    sections, files, current = {}, [], None
    for line in text.splitlines():
        h = re.match(r"##\s+(.+)", line)
        if h:
            current = h.group(1).strip()
            sections[current] = []
            continue
        if current is not None:
            sections[current].append(line)
            if current.lower().startswith("files to change"):
                cell = re.match(r"\|\s*`([^`]+)`\s*\|", line)
                if cell:
                    files.append(cell.group(1).strip().removeprefix("./"))
    filled = set()
    for name, lines in sections.items():
        body = re.sub(r"<!--.*?-->|<[^>]*>", "", "\n".join(lines), flags=re.S)
        real = [l.strip() for l in body.splitlines()
                if l.strip() and not re.match(r"(?i)before:", l.strip())]  # Gamma's BEFORE line is not design (v0.5.38)
        if real and not all(re.match(r"(?i)none\b", l) for l in real):  # "none", "none (CLI)", "None — …"
            filled.add(name)
    return filled, files


def read_ledger(repo, task):
    if not task:
        return None
    p = Path(repo) / ".uno" / "tasks" / check_task(task) / "ledger.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise BadInput(f"ledger for {task} is not valid JSON")


def new_module(changed, base_files):
    """A new top-level folder, a language the base never had, or a new dependency manifest."""
    tops = {f.split("/", 1)[0] for f in base_files if "/" in f}
    exts = {PurePosixPath(f).suffix[1:] for f in base_files}
    for f in changed:
        if f in base_files:
            continue
        if "/" in f and f.split("/", 1)[0] not in tops:
            return True
        ext = PurePosixPath(f).suffix[1:]
        if ext in LANG_EXT and ext not in exts:
            return True
        if any_match(MANIFESTS, f):
            return True
    return False


# ---------------------------------------------------------------- routing

def fire(rules, files, sections, events):
    """Rule id → sorted list of trigger kinds. No file names: counts only."""
    hits = {}
    for rid, r in rules.items():
        w, why = r["when"], []
        n = sum(1 for f in files
                if any_match(w.get("paths", []), f) and not any_match(w.get("except_paths", []), f))
        if n:
            why.append(f"paths:{n}")
        why += [f"plan:{s}" for s in w.get("plan_sections", [])
                if any(name.lower().startswith(s.lower()) for name in sections)]
        why += [f"event:{e}" for e in w.get("events", []) if e in events]
        if why:
            hits[rid] = sorted(why)
    return hits


def decide(checkpoint, task, rules, hits, ledger):
    items = (ledger or {}).get("items", [])
    out = {"checkpoint": checkpoint, "task": task, "dispatch": [], "skip": [], "plan_change": [], "close": None}
    for rid in sorted(hits):
        mine = [i for i in items if i["rule"] == rid]
        active = [i for i in mine if i["status"] in ACTIVE]
        planned = [i for i in mine if i["status"] != "dropped"]
        base = {"rule": rid, "role": rules[rid]["member"], "why": hits[rid]}
        done = [i for i in planned if i["status"] == "done"]
        if mine and not planned and checkpoint != "c1":
            out["skip"].append({**base, "item": mine[-1]["id"], "reason": "dropped in the approved plan"})
        elif active:
            out["skip"].append({**base, "item": active[0]["id"], "reason": f"already {active[0]['status']}"})
        elif checkpoint == "c4" and planned:
            out["skip"].append({**base, "item": planned[-1]["id"], "reason": "close check only"})
        elif (checkpoint == "c2" and done and len(done) == len(planned)
              and rules[rid].get("repeat") != "per-step"):
            out["skip"].append({**base, "item": done[-1]["id"], "reason": "already done"})
        elif checkpoint == "c1" or planned:
            out["dispatch"].append({**base, "in_plan": True})
        else:
            out["plan_change"].append({**base, "reason": "not in the approved plan"})
    return out


def plan_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


DOC_FILE = re.compile(r"(?:.*/)?[^/]+\.md\Z|docs/.+\.(?:html|png|jpe?g|webp|gif|txt)\Z", re.I)
# Markdown that tells an agent or a pipeline what to do is not documentation.
NOT_DOCS = re.compile(r"(?:.*/)?(?:CLAUDE|AGENTS|GEMINI|SKILL)(?:\.[^/]*)?\.md\Z|(?:.*/)?\.[^/]+/.*", re.I)
DOCS_RULES = ("theta-docs", "epsilon-security")


def docs_mode(text):
    """True when the plan's header says `- Mode: docs` (v0.5.64): documentation only, a shorter way through UNO."""
    header = re.split(r"^##\s", text or "", maxsplit=1, flags=re.M)[0]
    return bool(re.search(r"^-\s*Mode:\s*\**docs\b", header, re.M | re.I))


def not_docs(repo, files):
    """Why these files cannot go the docs way: "" when they can."""
    other = sorted(f for f in files if NOT_DOCS.match(f) or not DOC_FILE.match(f))
    if other:
        return f"mode docs is for documentation only, not {', '.join(other[:3])}"
    zones = guard_zones.load_zones(str(repo)) or {"forbidden": [], "review": []}
    held = sorted(f for f in files if any(guard_zones.matches(f, z) for z in zones["forbidden"] + zones["review"]))
    return f"mode docs cannot touch a review or forbidden zone: {', '.join(held[:3])}" if held else ""


def docs_hits(hits):
    """Theta writes, Epsilon reads for personal data and secrets; nobody else is needed."""
    out = {r: w for r, w in hits.items() if r in DOCS_RULES}
    out.setdefault("theta-docs", ["mode:docs"])
    return out


def check_plan(path):
    """v0.5.59: scenarios, screen steps and invariants must be usable before the owner sees the plan.
    Every problem is reported at once."""
    text, problems, got = plan_text(path) or "", [], {}
    for name, read in (("critical", sp.critical), ("rows", sp.parse_scenarios), ("flows", sp.parse_flows),
                       ("level", sp.screen_level), ("invariants", sp.parse_invariants), ("safe", sp.parse_safe)):
        try:
            got[name] = read(text)
        except sp.PlanError as e:
            problems.append(str(e))
    if "critical" in got and got["critical"] is None:
        problems.append("the plan's header needs `- Critical: yes — <reason>` or `- Critical: no`")
    if got.get("critical") and got["critical"][0] and "invariants" in got and not got["invariants"]:
        problems.append("Critical: yes needs `## Invariants`: what must never break, each with its guard and test")
    if got.get("critical") and got["critical"][0] and "safe" in got and not got["safe"]:
        problems.append("Critical: yes needs `## Safe because`: the one fact the change is safe because of, and how to prove it by running something")
    if "level" in got and got["level"] is None:
        problems.append("`## Verification` needs `- On screen: none — <reason> | smoke | steps | by-hand — <reason>`")
    level = (got.get("level") or ("",))[0]
    if "flows" in got:
        if level == "steps" and not got["flows"]:
            problems.append("On screen: steps needs flows in `## Screen steps`")
        if level and level != "steps" and got["flows"]:
            problems.append("the plan has screen flows, so `- On screen:` must be steps")
        if "rows" in got:
            problems += sp.check_coverage(got["rows"], got["flows"])
    if docs_mode(text):
        if got.get("critical") and got["critical"][0]:
            problems.append("Mode: docs cannot be Critical: yes; use full")
        if level and level != "none":
            problems.append("Mode: docs needs `- On screen: none — docs only`; a document with new screenshots is small or full")
        if got.get("rows"):
            problems.append("Mode: docs has no scenarios (`none: docs only`); a change that needs a test is small or full")
    if problems:
        raise BadInput("plan: " + " · ".join(problems))


def c1(a, rules):
    files = list(a.files or [])
    sections, events = set(), set()
    if a.request:
        events.add("request")
    if a.plan:
        sections, plan_files = read_plan(a.plan)
        check_plan(a.plan)
        files += plan_files
        events |= {"step-done", "branch-ready"}  # every plan has steps and ends in a branch
    base = set(git(a.repo, "ls-files"))
    if new_module(files, base):
        events.add("new-module")
    hits = fire(rules, sorted(set(files)), sections, events)
    if a.plan and docs_mode(plan_text(a.plan)):
        why = not_docs(a.repo, set(files)) if files else "mode docs needs the files in `## Files to change`"
        if why:
            raise BadInput(f"plan: {why}")
        hits = docs_hits(hits)
    return decide("c1", a.task, rules, hits, read_ledger(a.repo, a.task))


def need_ledger(a, cp):
    if not a.task:
        raise BadInput(f"{cp} needs --task")
    ledger = read_ledger(a.repo, a.task)
    if ledger is None:
        raise BadInput(f"no ledger for {a.task}; run ledger.py init first")
    return ledger


def branch_diff(a, sha, events):
    """Changed files since `sha`, and the events they raise."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/~^-]*", sha):
        raise BadInput(f"expected a commit, got {sha!r}")
    git(a.repo, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}")
    files = git(a.repo, "diff", "--name-only", f"{sha}..HEAD")
    if new_module(files, set(git(a.repo, "ls-tree", "-r", "--name-only", sha))):
        events = events | {"new-module"}
    return files, events


def c2(a, rules):
    ledger = need_ledger(a, "c2")
    files, events = branch_diff(a, a.since, {"step-done"})
    hits = fire(rules, files, set(), events)
    if docs_mode(plan_text(Path(a.repo) / ".uno" / "plans" / f"{a.task}.md")) and not not_docs(a.repo, files):
        hits = docs_hits(hits)
    return decide("c2", a.task, rules, hits, ledger)


HANDOFF_LINE = re.compile(r"-\s*(?P<who>[^—]+?)\s*—.*—\s*in-plan:\s*(?P<plan>yes|no)\s*$", re.I)


def handoff_rule(who, rules):
    """A HANDOFF names a member, an agent code or a rule id. Members with several rules need the rule id."""
    who = who.strip()
    if who in rules:
        return who
    found = sorted(rid for rid, r in rules.items() if who.lower() in (r["member"].lower(), r["agent"].lower()))
    if not found:
        raise BadInput(f"HANDOFF to unknown member {who!r}")
    if len(found) > 1:
        raise BadInput(f"HANDOFF to {who} is ambiguous; name the rule: {', '.join(found)}")
    return found[0]


def c3(a, rules):
    """Members' HANDOFF lines → ledger decisions. Only rule ids leave this function: the
    'what' and evidence fields of a line are never printed or stored."""
    ledger = need_ledger(a, "c3")
    try:
        lines = Path(a.handoff).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        raise BadInput(f"handoff file not found: {Path(a.handoff).name}")
    claims, inside = {}, False
    for n, line in enumerate(lines, 1):
        t = line.strip()
        if t.upper() == "HANDOFF":
            inside = True
            continue
        if not inside:
            continue
        if not t.startswith("-"):
            inside = False  # the block ends at the next heading, e.g. DELIVERABLES
            continue
        m = HANDOFF_LINE.match(t)
        if not m:
            raise BadInput(f"HANDOFF line {n} must read: - <member> — <what> — <evidence> — in-plan: yes/no")
        rid = handoff_rule(m.group("who"), rules)
        claims[rid] = claims.get(rid, True) and m.group("plan").lower() == "yes"
    out = decide("c3", a.task, rules, {rid: ["handoff"] for rid in claims}, ledger)
    keep = []
    for d in out["dispatch"]:  # a member saying "not in plan" always goes to the owner
        if claims[d["rule"]]:
            keep.append(d)
        else:
            out["plan_change"].append({k: v for k, v in d.items() if k != "in_plan"}
                                      | {"reason": "member says not in the plan"})
    out["dispatch"] = keep
    out["plan_change"].sort(key=lambda d: d["rule"])
    return out


REPORTED = re.compile(r"^[ \t*`-]*([USI]\d{1,3}|CODE|COMMIT|SAFE|MEASURE)[`*]*:[ \t]*(.*)$", re.M)
WORD = re.compile(r"[`*]*(PASS|FAIL|NOT DONE|CAUGHT|MISSED)[`*]*\s*(?:$|[—–(-])")


def reported(folder, name, head):
    """{id: word} from the `U1: PASS` lines of a member's report; the last line for an id counts.
    A line that is not one plain word is "?", and a report about another commit says nothing."""
    said = dict(REPORTED.findall(plan_text(folder / name) or ""))
    commit = re.match(r"[`*]*([0-9a-f]{7,40})\b", said.pop("COMMIT", ""))
    if not commit or not head.startswith(commit.group(1)):
        return {}
    return {k: m.group(1) if (m := WORD.match(v)) else "?" for k, v in said.items()}


def screen_close(repo, task, text, head):
    """What the plan asked to see on screen, against screen.json, which only the scripts write."""
    try:
        level = sp.screen_level(text) if text else None
        flows = sp.parse_flows(text) if text else []
    except sp.PlanError:
        level, flows = None, []
    if level is None:
        return {"level": None, "result": "undeclared", "why": "the plan does not say what is tested on screen"}
    level, reason = level
    if level in ("none", "by-hand"):
        return {"level": level, "result": "not-needed" if level == "none" else "by-hand", "why": reason}
    try:
        doc = json.loads((repo / ".uno" / "evidence" / task / "screen.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    fails, gaps, flaky = [], [], []
    for part in ("smoke",) if level == "smoke" else ("smoke", "steps"):
        got = doc.get(part) if isinstance(doc, dict) else None
        if not isinstance(got, dict):
            gaps.append(f"{part}: never run")
            continue
        ran = got.get("flows") if isinstance(got.get("flows"), list) else []
        ran = [(f.get("name"), f.get("result")) for f in ran if isinstance(f, dict)]
        if got.get("commit") != head:
            gaps.append(f"{part}: tested on another commit")
        elif part == "steps" and got.get("steps") != sp.steps_hash(flows):
            gaps.append("steps: the plan's steps changed after the test")
        elif got.get("result") == "fail" or part == "steps" and any(r == "fail" for _, r in ran):
            fails.append(f"{part}: failed")
        elif got.get("result") != "pass":
            gaps.append(f"{part}: {got.get('reason') or 'not done'}")
        elif part == "steps" and any((f.name, "pass") not in ran for f in flows):
            gaps.append("steps: not every flow of the plan was run")
        elif got.get("failed_before"):
            flaky.append(f"{part}: failed, then passed with no code change")
    result = "fail" if fails else "not-done" if gaps else "flaky" if flaky else "pass"
    return {"level": level, "result": result, "why": "; ".join(fails or gaps or flaky)}


def plan_close(path, text):
    """C4 reads the plan, so it must be the one the owner approved and one the checks can read."""
    if text is None:
        return []
    problem = sp.approval_problem(str(path))
    if problem:
        return [("plan", "fail", f"the plan is {problem}")]
    if re.search(r"^##\s+Scenarios", text, re.M | re.I):  # a plan from before v0.5.59 has none: `undeclared` says so
        for read in (sp.critical, sp.parse_scenarios, sp.parse_flows, sp.screen_level, sp.parse_invariants, sp.parse_safe):
            try:
                read(text)
            except sp.PlanError as e:
                return [("plan", "fail", f"the plan cannot be read: {e}")]
    return []


def scenario_close(folder, text, screen, head, verify="delta-verify.md", mutation="delta-mutation.md"):
    """[(rule, result, why)] for the code, every scenario, and every invariant of a critical task."""
    try:
        rows, crit, invariants, safe = sp.parse_scenarios(text) or [], sp.critical(text), sp.parse_invariants(text), sp.parse_safe(text)
    except sp.PlanError:
        return []  # plan_close blocks on it
    said, hand = reported(folder, verify, head), reported(folder, "hand-checks.md", head)
    out = []
    if rows and said.get("CODE") != "PASS":
        out.append(("code", "fail", "the code tests failed") if said.get("CODE") == "FAIL" else
                   ("code", "not-done", "no `CODE: PASS` for this commit in delta-verify.md"))
    for r in rows:
        word = (hand if r.by == "hand" else said).get(r.id)
        if word == "FAIL":
            out.append((f"scenario:{r.id}", "fail", "failed"))
        elif word != "PASS":
            out.append((f"scenario:{r.id}", "not-done", "hand check not reported for this commit" if r.by == "hand" else "not reported for this commit"))
        elif "screen" in r.by and screen["result"] not in ("pass", "flaky"):
            out.append((f"scenario:{r.id}", "not-done", "not passed on screen"))
        else:
            out.append((f"scenario:{r.id}", "pass", ""))
    if crit and crit[0] and safe:  # a plan approved before v0.5.65 has no such section and closes as before
        if said.get("SAFE") == "PASS":
            out.append(("safe", "pass", ""))
        elif said.get("SAFE") == "FAIL":
            out.append(("safe", "fail", "the fact the change is safe because of is not true"))
        elif said and hand.get("SAFE") == "PASS":
            out.append(("safe", "not-done", "not proven; the owner accepted that for this commit"))
        else:
            out.append(("safe", "fail", "`Safe because` is not proven for this commit: the member who verifies proves it, or the owner accepts it unproven"))
    if crit and crit[0]:
        proof = reported(folder, mutation, head)
        out += [(f"invariant:{i.id}", "pass" if proof.get(i.id) == "CAUGHT" else "fail",
                 "" if proof.get(i.id) == "CAUGHT" else "no proof for this commit that its test fails without the guard") for i in invariants]
    return out


def c4(a, rules):
    """Close check: every required deliverable done, or each gap has a reason."""
    ledger = need_ledger(a, "c4")
    files, events = branch_diff(a, a.base, {"branch-ready"})
    hits = fire(rules, files, set(), events)
    docs = docs_mode(plan_text(Path(a.repo) / ".uno" / "plans" / f"{a.task}.md"))
    strayed = not_docs(a.repo, files) if docs else ""
    if docs and not strayed:
        hits = docs_hits(hits)
    out = decide("c4", a.task, rules, hits, ledger)
    items = [i for i in ledger["items"] if i["status"] != "dropped"]
    close = {"done": [], "partial": [], "blocked": [], "optional_open": []}
    for i in sorted(items, key=lambda i: int(i["id"][1:])):
        required = rules.get(i["rule"], {}).get("required_at_close", True)
        if i["status"] == "done":
            close["done"].append(i["id"])
        elif not required:
            close["optional_open"].append(i["id"])
        elif i["status"] in ACTIVE:
            close["blocked"].append({"item": i["id"], "rule": i["rule"], "reason": f"still {i['status']}"})
        elif i["reason"]:
            close["partial"].append({"item": i["id"], "rule": i["rule"], "status": i["status"],
                                     "reason": i["reason"]})
        else:
            close["blocked"].append({"item": i["id"], "rule": i["rule"], "reason": f"{i['status']} without a reason"})
    if strayed:
        close["blocked"].append({"item": None, "rule": "plan", "reason": strayed})
    have = {i["rule"] for i in items}
    for rid in sorted(hits):
        if rules[rid]["required_at_close"] and rid not in have:
            close["blocked"].append({"item": None, "rule": rid, "reason": "required but not in the ledger"})
    repo = Path(a.repo)
    plan = repo / ".uno" / "plans" / f"{a.task}.md"
    text, head = plan_text(plan), "".join(git(a.repo, "rev-parse", "HEAD"))
    screen = screen_close(repo, a.task, text, head)
    close["screen"], close["scenarios"] = screen, {}
    checks = [("screen", screen["result"], screen["why"])] + plan_close(plan, text) + \
        scenario_close(repo / ".uno" / "evidence" / a.task, text or "", screen, head)
    for rule, result, why in checks:
        if rule.startswith("scenario:"):
            close["scenarios"][rule[9:]] = result
        if result == "fail":
            close["blocked"].append({"item": None, "rule": rule, "reason": why})
        elif result not in ("pass", "not-needed"):
            close["partial"].append({"item": None, "rule": rule, "status": result, "reason": why})
    close["result"] = "blocked" if close["blocked"] else "pass-with-reasons" if close["partial"] else "pass"
    out["close"] = close
    return out


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BadInput(message)


def main(argv):
    p = Parser(prog="route.py", description="UNO routing checkpoints")
    sub = p.add_subparsers(dest="cp", required=True, parser_class=Parser)
    s1 = sub.add_parser("c1")
    g = s1.add_mutually_exclusive_group(required=True)
    g.add_argument("--plan")
    g.add_argument("--request", action="store_true")
    s1.add_argument("--files", nargs="*")
    s2 = sub.add_parser("c2")
    s2.add_argument("--since", required=True)
    s3 = sub.add_parser("c3")
    s3.add_argument("--handoff", required=True)
    s4 = sub.add_parser("c4")
    s4.add_argument("--base", required=True)
    for s in (s1, s2, s3, s4):
        s.add_argument("--task")
        s.add_argument("--repo", default=".")
    a = p.parse_args(argv)
    if a.task:
        check_task(a.task)
    if not (Path(a.repo) / ".git").exists():
        git(a.repo, "rev-parse", "--git-dir")  # one-line error when not a repo
    rules = load_rules(a.repo)
    out = {"c1": c1, "c2": c2, "c3": c3, "c4": c4}[a.cp](a, rules)
    print(json.dumps(out, indent=2, sort_keys=True))
    if out["close"]:
        return {"pass": 0, "pass-with-reasons": 2, "blocked": 1}[out["close"]["result"]]


if __name__ == "__main__":
    raise SystemExit(run(main))
