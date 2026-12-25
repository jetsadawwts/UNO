#!/usr/bin/env python3
"""What a plan says about scenarios and screen tests (v0.5.59). Reads text only; runs nothing.

Used by screen_steps.py (runs the steps), route.py (C1 checks the plan, C4 the results) and
doc_capture.py (result file). The format is in skills/work/templates/plan.md. Standard library only.
"""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import tempfile
from collections import namedtuple
from datetime import datetime, timezone

Step = namedtuple("Step", "line verb args")
Flow = namedtuple("Flow", "name scenarios steps line")
Scenario = namedtuple("Scenario", "id side who_or_where event expected source causes by reason line")
Invariant = namedtuple("Invariant", "id text guard test line")

LEVELS = ("none", "smoke", "steps", "by-hand")
TESTED_BY = ("code", "screen", "code + screen", "hand")
KEYS = ("Enter", "Escape", "Tab", "ArrowUp", "ArrowDown")
Q = r'"((?:[^"\\]|\\["\\])*)"'
TARGET = r"(button|link|label|placeholder|text|testid) " + Q
NTH = r"(?: (\d{1,2}) of (\d{1,2}))?"  # which of several with the same name, and how many there must be
FIELD = Q + r" field " + Q
NOTED = r"([a-z][a-z0-9-]{0,19})"
SLUG = r"[a-z0-9][a-z0-9-]{0,39}"
IDS = r"[US]\d{1,3}"
SOURCE = re.compile(r"(bug T\d+|owner|guide|assumed)\Z")
FILE_LINE = re.compile(r"`?[^\s:`]+:\d+")
STEPS = [(verb, re.compile(rx + r"\Z")) for verb, rx in (
    ("click", r"click " + TARGET + NTH),
    ("fill", r"fill " + TARGET + NTH + r" with " + Q),
    ("select", r"select " + TARGET + NTH + r" option " + Q),
    ("press", r"press " + Q),
    ("wait", r"wait (\d{1,3})s"),
    ("text", r"expect text " + Q),
    ("no-text", r"expect no text " + Q),
    ("url-has", r"expect url has " + Q),
    ("url-without", r"expect url without " + Q),
    ("requests", r"expect request " + Q + r" (\d{1,3}) times?"),
    ("body-with", r"expect last request " + Q + r" with " + Q),
    ("body-without", r"expect last request " + Q + r" without " + Q),
    ("note", r"note last request " + FIELD + r" as " + NOTED),
    ("field-same", r"expect last request " + FIELD + r" same as " + NOTED),
    ("field-other", r"expect last request " + FIELD + r" not same as " + NOTED),
    ("shot", r"shot (" + SLUG + r")"),
)]
EXPECTS = {"text", "no-text", "url-has", "url-without", "requests", "body-with", "body-without", "field-same", "field-other"}


class PlanError(Exception):
    """A plan line that cannot be used; `line` is its number in the plan (None: the whole plan)."""

    def __init__(self, line, why):
        super().__init__(f"line {line}: {why}" if line else why)
        self.line = line


def visible_lines(text):
    """[(line number, line)] as the owner reads them: comments and code fences are blanked, and so are
    approval lines, before anything else, because the plan's hash does not cover them."""
    out, fence, comment = [], "", 0
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("Approved-by:"):
            line = ""
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if not comment and mark and (not fence or mark.group(1).startswith(fence)):
            fence = "" if fence else mark.group(1)
            line = ""
        elif fence:
            line = ""
        else:
            kept, rest = "", line
            while rest:
                cut = rest.find("-->" if comment else "<!--")
                if cut < 0:
                    kept += "" if comment else rest
                    break
                kept += "" if comment else rest[:cut]
                rest = rest[cut + (3 if comment else 4):]
                comment = 0 if comment else n
            line = kept
        out.append((n, line))
    if comment:
        raise PlanError(comment, "a comment `<!--` is never closed")
    return out


def section(text, title):
    """[(line number, line)] of `## <title>`, or None when the plan has no such section."""
    out, inside = None, False
    for n, line in visible_lines(text):
        head = re.match(r"##\s+(.+?)\s*$", line)
        if head:
            inside = head.group(1).lower().startswith(title.lower())
            if inside and out is not None:
                raise PlanError(n, f"`## {title}` is in the plan twice")
            if inside:
                out = []
        elif inside:
            out.append((n, line))
    return out


def one_line(lines, name):
    """(line number, value) of the only `- <name>: …` line, or None."""
    found = [(n, m.group(1)) for n, line in lines for m in (re.match(rf"\s*-\s*{name}:\s*(.*?)\s*$", line, re.I),) if m]
    if len(found) > 1:
        raise PlanError(found[1][0], f"`- {name}:` is in the plan twice")
    return found[0] if found else None


def unquote(s):
    return re.sub(r'\\(["\\])', r"\1", s)


def safe_path(path):
    """A path that can be stored: query names stay; their values, any #fragment, and parts of the path
    that look like an id (four digits or more) do not."""
    base, _, query = path.split("#", 1)[0].partition("?")
    base = "/".join("<value>" if re.search(r"\d{4}", p) else p for p in base.split("/"))
    names = [p.split("=", 1)[0] for p in query.split("&") if p]
    names = [n if re.fullmatch(r"[A-Za-z_.-]{1,40}\d{0,2}", n) else "<value>" for n in names]
    return base + ("?" + "&".join(names) if names else "")


def check_path(path):
    """None when a page path may be opened, else why not."""
    if re.search(r"[<>]|%3[ce]", path, re.I):
        return "still a placeholder: replace <…> with a fake test value"
    if not re.match(r"/(?!/)[A-Za-z0-9._~/%-]*(\?[A-Za-z0-9._~%&=+,:@/-]*)?\Z", path) or ".." in path.split("?")[0].split("/"):
        return "a path starts with one / and has no host, spaces or #"
    return None


def parse_step(n, text):
    if text.startswith("open "):
        path = text[5:].strip()
        why = check_path(path)
        if why:
            raise PlanError(n, f"open: {why}")
        return Step(n, "open", (path,))
    for verb, rx in STEPS:
        m = rx.match(text)
        if not m:
            continue
        groups, nth = list(m.groups()), None
        if verb in ("click", "fill", "select"):
            i, of = groups[2:4]
            del groups[2:4]
            if i:
                nth = (int(i), int(of))
                if not 1 <= nth[0] <= nth[1] <= 9:
                    raise PlanError(n, "`<i> of <n>`: i from 1 to n, n at most 9")
        args = tuple(unquote(a) for a in groups)
        if verb in ("wait", "requests"):
            args = args[:-1] + (int(args[-1]),)
        if verb == "wait" and not 1 <= args[0] <= 60:
            raise PlanError(n, "wait takes 1s to 60s")
        if verb == "press" and args[0] not in KEYS:
            raise PlanError(n, f"press takes only {', '.join(KEYS)}")
        if verb != "fill" and "" in args or verb == "fill" and not args[1]:
            raise PlanError(n, "empty text in quotes")
        return Step(n, verb, args + (nth,) if nth else args)
    word = text.split(" ", 1)[0]
    known = word in {"open", "expect"} | {v for v, _ in STEPS}
    raise PlanError(n, f"this `{word}` step is not written as in the template" if known else "unknown step")


def parse_flows(text):
    flows, name, ids, start, steps = [], None, [], 0, []

    def close():
        if name is None:
            return
        if not steps:
            raise PlanError(start, f"flow {name} has no steps")
        if steps[0].verb != "open":
            raise PlanError(steps[0].line, "a flow starts with `open <path>`")
        if not any(s.verb in EXPECTS for s in steps):
            raise PlanError(start, f"flow {name} checks nothing: add an `expect` step")
        seen, noted = set(), set()
        for s in steps:
            if s.verb == "note":
                noted.add(s.args[2])
            elif s.verb.startswith("field-") and s.args[2] not in noted:
                raise PlanError(s.line, f"`{s.args[2]}` was never noted in this flow: add `note last request … as {s.args[2]}` before it")
            if s.verb == "shot" and (s.args[0] in seen or s.args[0] == "failed"):
                raise PlanError(s.line, f"shot name used twice or reserved: {s.args[0]}")
            if s.verb == "shot":
                seen.add(s.args[0])
        flows.append(Flow(name, ids, steps, start))

    for n, line in section(text, "Screen steps") or []:
        line = line.strip()
        head = re.match(r"###\s+(.*)", line)
        if head:
            close()
            m = re.match(rf"({SLUG})\s*(?:\(\s*({IDS}(?:\s*,\s*{IDS})*)\s*\))?\s*\Z", head.group(1))
            if not m:
                raise PlanError(n, "a flow heading is `### <name> (U1, S2)`, name in a-z 0-9 -")
            if not m.group(2):
                raise PlanError(n, "name the scenario ids this flow tests: `### <name> (U1, S2)`")
            if any(f.name == m.group(1) for f in flows):
                raise PlanError(n, f"two flows are named {m.group(1)}")
            name, ids, start, steps = m.group(1), re.findall(IDS, m.group(2)), n, []
            continue
        step = re.match(r"\d+\.\s+(.*)", line)
        if step and name is None:
            raise PlanError(n, "steps need a flow heading first: `### <name> (U1)`")
        if step:
            steps.append(parse_step(n, step.group(1)))
        elif line and not re.match(r"(?i)none\b", line):
            raise PlanError(n, "not a numbered step")
    close()
    return flows


def screen_level(text):
    """(level, reason) from `- On screen:` in `## Verification`; None when the plan has no such line."""
    found = one_line(section(text, "Verification") or [], "On screen")
    if not found:
        return None
    level, _, reason = (p.strip() for p in found[1].partition("—"))
    if level not in LEVELS:
        raise PlanError(found[0], "`- On screen:` is one of none — <reason>, smoke, steps, by-hand — <reason>")
    if level in ("none", "by-hand") and (not reason or reason.startswith("<")):
        raise PlanError(found[0], f"{level} needs a reason: `- On screen: {level} — <reason>`")
    return level, reason


def critical(text):
    """(yes?, reason) from the plan's `- Critical:` line; None when there is none."""
    found = one_line(visible_lines(text), "Critical")
    if not found:
        return None
    value, _, reason = (p.strip() for p in found[1].partition("—"))
    if value.lower() not in ("yes", "no"):
        raise PlanError(found[0], "`- Critical:` is `yes — <reason>` or `no`")
    if value.lower() == "yes" and (not reason or reason.startswith("<")):
        raise PlanError(found[0], "Critical: yes needs a reason")
    return value.lower() == "yes", reason


def steps_hash(flows):
    """Names one exact set of steps, so a result cannot count for other steps."""
    plain = [[f.name, f.scenarios, [[s.verb, *s.args] for s in f.steps]] for f in flows]
    return hashlib.sha256(json.dumps(plain, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def approval_problem(plan):
    """None when the owner approved this exact plan (the guard_plan hook's own rule)."""
    path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "hooks", "guard_plan.py")
    spec = importlib.util.spec_from_file_location("guard_plan", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.approval_status(plan)


def parse_invariants(text):
    out = []
    for n, line in section(text, "Invariants") or []:
        if not line.strip() or re.match(r"(?i)\s*none\b", line):
            continue
        m = re.match(r"\s*-\s*(I\d{1,2}):\s*(.+)$", line)
        if not m or re.search(r"<(rule|file:line|test)", line):
            raise PlanError(n, "an invariant is `- I1: <rule> — guard: <file:line> — test: <test file or name>`, filled in")
        g = re.search(r"—\s*guard:\s*(\S+?:\d+|\S+)\s*—\s*test:\s*(\S.*?)\s*$", m.group(2))
        if not g:
            raise PlanError(n, f"{m.group(1)} needs `— guard: <file:line> — test: <test file or name>`")
        if any(i.id == m.group(1) for i in out):
            raise PlanError(n, f"{m.group(1)} is used twice")
        out.append(Invariant(m.group(1), m.group(2)[:g.start()].strip(), g.group(1), g.group(2), n))
    return out


def parse_safe(text):
    """(fact, proof) from `## Safe because` (v0.5.65), or None when the plan has no such section or says none."""
    lines = section(text, "Safe because")
    body = [(n, l) for n, l in lines or [] if l.strip()]
    if not body or re.match(r"(?i)\s*none\b", body[0][1]):
        return None
    got = {}
    for name in ("Fact", "Proof"):
        found = one_line(body, name)
        if not found or not found[1] or re.search(r"<[^>]*>", found[1]):
            raise PlanError(found[0] if found else body[0][0], f"Safe because needs `- {name}: …`, filled in")
        got[name] = found[1]
    return got["Fact"], got["Proof"]


def parse_scenarios(text):
    """The rows of both sides; None when the whole section says `none: <reason>`."""
    body = section(text, "Scenarios")
    if body is None:
        raise PlanError(None, "the plan has no `## Scenarios` section (or `none: <reason>` in it)")
    rows, side, said = [], None, {}
    for n, line in body:
        line = line.strip()
        head = re.match(r"###\s+(User|System) side", line, re.I)
        if head:
            side = head.group(1).lower()
            continue
        none = re.match(r"(?i)none\b[:\s—-]*(.*)", line)
        if none:
            if not none.group(1) or none.group(1).startswith("<"):
                raise PlanError(n, "`none` needs a reason: `none: <reason>`")
            if side is None:
                return None
            said[side] = True
            continue
        if not line or re.match(r"\|\s*(#|:?-+:?)\s*\|", line):
            continue
        if not line.startswith("|"):
            raise PlanError(n, "only `### User side`, `### System side`, table rows and `none: <reason>` belong in ## Scenarios")
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        if side is None or len(cells) != 6:
            raise PlanError(n, "a scenario row has 6 cells, under `### User side` or `### System side`")
        rid, who, event, expected, fifth, by = cells
        if not re.match(("U" if side == "user" else "S") + r"\d{1,3}\Z", rid):
            raise PlanError(n, f"ids are U1, U2 … on the user side and S1, S2 … on the system side")
        if any(r.id == rid for r in rows):
            raise PlanError(n, f"{rid} is used twice")
        if any(not c or c.startswith("<") for c in (who, event, expected, fifth, by)):
            raise PlanError(n, f"{rid} has an empty cell")
        by, _, reason = (p.strip() for p in by.partition("—"))
        if by not in TESTED_BY:
            raise PlanError(n, f"Tested by is one of {', '.join(TESTED_BY)}")
        if by == "hand" and not reason:
            raise PlanError(n, f"{rid} by hand needs a reason: `hand — <reason>`")
        if side == "user" and not SOURCE.match(fifth):
            raise PlanError(n, "Source is `bug T<n>`, `owner`, `guide` or `assumed`")
        if side == "system" and not FILE_LINE.match(who):
            raise PlanError(n, f"{rid}: Where must be a `file:line`")
        rows.append(Scenario(rid, side, who.strip("`"), event, expected, fifth if side == "user" else "",
                             re.findall(r"U\d+", fifth) if side == "system" else [], by, reason, n))
        said[side] = True
    for s in ("user", "system"):
        if s not in said:
            raise PlanError(None, f"## Scenarios has no rows under `### {s.capitalize()} side` (or `none: <reason>`)")
    return rows


def check_coverage(rows, flows):
    """One message per gap between the scenarios and the screen flows."""
    ids = {r.id for r in rows or []}
    in_flows = {i for f in flows for i in f.scenarios}
    out = [f"line {r.line}: {r.id} names {c}, which is not a scenario" for r in rows or [] for c in r.causes if c not in ids]
    out += [f"line {r.line}: {r.id} is tested on screen but no flow in ## Screen steps names it"
            for r in rows or [] if "screen" in r.by and r.id not in in_flows]
    out += [f"line {f.line}: flow {f.name} names {i}, which is not a scenario" for f in flows for i in f.scenarios if i not in ids]
    return out


def unpaired(rows):
    """User rows that no system row can cause: worth a second look, not an error."""
    caused = {c for r in rows or [] for c in r.causes}
    return [r.id for r in rows or [] if r.side == "user" and r.id not in caused]


def head_commit(root):
    """(HEAD's sha, True when tracked files differ from it); ("", False) outside git."""
    def git(*a):
        r = subprocess.run(["git", "-C", root, *a], capture_output=True, text=True, timeout=20)
        return r.stdout.strip() if r.returncode == 0 else ""
    try:
        sha = git("rev-parse", "HEAD")
        return sha, bool(sha and git("status", "--porcelain", "--untracked-files=no"))
    except (OSError, subprocess.SubprocessError):
        return "", False


def write_result(root, task, part, data):
    """Merge one part (`smoke` or `steps`) into .uno/evidence/<task>/screen.json; returns what was written.

    On the same commit and the same steps, what is known stays known: a flow that was not run keeps its
    result, a failure is not replaced by "not done", and a pass after a failure says `failed_before`."""
    folder = os.path.join(root, ".uno", "evidence", task)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "screen.json")
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        if not isinstance(doc, dict):
            doc = {}
    except (OSError, ValueError):
        doc = {}
    doc["version"] = 1
    commit, changes = head_commit(root)
    old, new = doc.get(part), dict(data)
    same = isinstance(old, dict) and commit and old.get("commit") == commit and old.get("steps") == new.get("steps")
    old = old if same else {}
    if part == "steps":
        was = {f["name"]: f for f in old.get("flows") or [] if isinstance(f, dict) and isinstance(f.get("name"), str)}
        new["flows"] = [was.get(f["name"], f) if f["result"] == "not-run" else f for f in new["flows"]]
        results = [f["result"] for f in new["flows"]]
        if "fail" in results:
            new.update(result="fail", reason=None)
        elif results and set(results) == {"pass"} and new["reason"] in (None, "other"):
            new.update(result="pass", reason=None)
    if old.get("result") == "fail" and new["result"] == "not-done":
        new = {k: v for k, v in old.items() if k not in ("commit", "uncommitted_changes", "time")}
    new["failed_before"] = bool(old.get("failed_before") or old.get("result") == "fail")
    doc[part] = {"commit": commit, "uncommitted_changes": changes, "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **new}
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".screen-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
    return doc[part]
