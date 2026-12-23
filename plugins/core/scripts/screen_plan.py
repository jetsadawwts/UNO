#!/usr/bin/env python3
"""What a plan says about scenarios and screen tests (v0.5.59). Reads text only; runs nothing.

Used by screen_steps.py (runs the steps), route.py (C1 checks the plan, C4 the results) and
doc_capture.py (result file). The format is in skills/work/templates/plan.md. Standard library only.
"""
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
SLUG = r"[a-z0-9][a-z0-9-]{0,39}"
IDS = r"[US]\d{1,3}"
SOURCE = re.compile(r"(bug T\d+|owner|guide|assumed)\Z")
FILE_LINE = re.compile(r"`?[^\s:`]+:\d+")
STEPS = [(verb, re.compile(rx + r"\Z")) for verb, rx in (
    ("click", r"click " + TARGET),
    ("fill", r"fill " + TARGET + r" with " + Q),
    ("select", r"select " + TARGET + r" option " + Q),
    ("press", r"press " + Q),
    ("wait", r"wait (\d{1,3})s"),
    ("text", r"expect text " + Q),
    ("no-text", r"expect no text " + Q),
    ("url-has", r"expect url has " + Q),
    ("url-without", r"expect url without " + Q),
    ("requests", r"expect request " + Q + r" (\d{1,3}) times?"),
    ("body-with", r"expect last request " + Q + r" with " + Q),
    ("body-without", r"expect last request " + Q + r" without " + Q),
    ("shot", r"shot (" + SLUG + r")"),
)]
EXPECTS = {"text", "no-text", "url-has", "url-without", "requests", "body-with", "body-without"}


class PlanError(Exception):
    """A plan line that cannot be used; `line` is its number in the plan (None: the whole plan)."""

    def __init__(self, line, why):
        super().__init__(f"line {line}: {why}" if line else why)
        self.line = line


def section(text, title):
    """[(line number, line)] of `## <title>`, or None when the plan has no such section. Text inside
    HTML comments is blanked, so a template's hints are never read as content."""
    text = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[^\n]", "", m.group(0)), text, flags=re.S)
    out = None
    for n, line in enumerate(text.splitlines(), 1):
        head = re.match(r"##\s+(.+?)\s*$", line)
        if head:
            if out is not None:
                return out
            if head.group(1).lower().startswith(title.lower()):
                out = []
        elif out is not None and not line.startswith("Approved-by:"):  # the owner's approval ends the plan
            out.append((n, line))
    return out


def unquote(s):
    return re.sub(r'\\(["\\])', r"\1", s)


def safe_path(path):
    """A path that can be stored: query names stay, their values and any #fragment do not."""
    base, _, query = path.split("#", 1)[0].partition("?")
    names = [p.split("=", 1)[0] for p in query.split("&") if p]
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
        args = tuple(unquote(a) for a in m.groups())
        if verb in ("wait", "requests"):
            args = args[:-1] + (int(args[-1]),)
        if verb == "wait" and not 1 <= args[0] <= 60:
            raise PlanError(n, "wait takes 1s to 60s")
        if verb == "press" and args[0] not in KEYS:
            raise PlanError(n, f"press takes only {', '.join(KEYS)}")
        if verb != "fill" and "" in args or verb == "fill" and not args[1]:
            raise PlanError(n, "empty text in quotes")
        return Step(n, verb, args)
    raise PlanError(n, f"not a screen step: {text[:60]}")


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
        seen = set()
        for s in steps:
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
            raise PlanError(n, f"not a numbered step: {line[:60]}")
    close()
    return flows


def screen_level(text):
    """(level, reason) from `- On screen:` in `## Verification`; None when the plan has no such line."""
    for n, line in section(text, "Verification") or []:
        m = re.match(r"\s*-\s*On screen:\s*(.*?)\s*$", line, re.I)
        if m:
            level, _, reason = (p.strip() for p in m.group(1).partition("—"))
            if level not in LEVELS:
                raise PlanError(n, "`- On screen:` is one of none, smoke, steps, by-hand — <reason>")
            if level == "by-hand" and (not reason or reason.startswith("<")):
                raise PlanError(n, "by-hand needs a reason: `- On screen: by-hand — <reason>`")
            return level, reason
    return None


def critical(text):
    """(yes?, reason) from the plan's `- Critical:` line; None when there is none."""
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r"-\s*Critical:\s*(.*?)\s*$", re.sub(r"<!--.*?(-->|$)", "", line), re.I)
        if m:
            value, _, reason = (p.strip() for p in m.group(1).partition("—"))
            if value.lower() not in ("yes", "no"):
                raise PlanError(n, "`- Critical:` is `yes — <reason>` or `no`")
            if value.lower() == "yes" and (not reason or reason.startswith("<")):
                raise PlanError(n, "Critical: yes needs a reason")
            return value.lower() == "yes", reason
    return None


def parse_invariants(text):
    out = []
    for n, line in section(text, "Invariants") or []:
        m = re.match(r"\s*-\s*(I\d{1,2}):\s*(.+)$", line)
        if not m:
            continue
        g = re.search(r"—\s*guard:\s*(\S+?:\d+|\S+)\s*—\s*test:\s*(\S.*?)\s*$", m.group(2))
        if not g:
            raise PlanError(n, f"{m.group(1)} needs `— guard: <file:line> — test: <test file or name>`")
        if any(i.id == m.group(1) for i in out):
            raise PlanError(n, f"{m.group(1)} is used twice")
        out.append(Invariant(m.group(1), m.group(2)[:g.start()].strip(), g.group(1), g.group(2), n))
    return out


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
        if not line.startswith("|") or re.match(r"\|\s*(#|:?-+:?)\s*\|", line):
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        if side is None or len(cells) != 6:
            raise PlanError(n, "a scenario row has 6 cells, under `### User side` or `### System side`")
        rid, who, event, expected, fifth, by = cells
        if not re.match(("U" if side == "user" else "S") + r"\d{1,3}\Z", rid):
            raise PlanError(n, f"ids are U1, U2 … on the user side and S1, S2 … on the system side, not {rid[:20]!r}")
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
    """Merge one part (`smoke` or `steps`) into .uno/evidence/<task>/screen.json."""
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
    doc[part] = {"commit": commit, "uncommitted_changes": changes, "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **data}
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".screen-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
