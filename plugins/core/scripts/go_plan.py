#!/usr/bin/env python3
"""The one-page plan of `/core:go` (v0.6.0). Reads text only; used by the hooks and by close.py.

A plan with `- Flow: go` in it starts with what the owner decides: `- Goal:`, `- Measure:`, `- Stop:`, `- Critical:`.
`## Files` is a promise: guard_plan refuses an edit to any other file. Scenarios, invariants, `Safe because` and screen
steps have the format of screen_plan.py and are required only for a critical task (screen steps: when the plan says so).
Template: skills/go/templates/plan.md. Standard library only.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import screen_plan as sp  # noqa: E402

FLOW = re.compile(r"^\s*-\s*Flow:\s*go\s*$", re.M | re.I)
ROUNDS = re.compile(r"(\d{1,2})\s*(?:rounds?\b|รอบ)", re.I)
TOKENS = re.compile(r"(\d+(?:\.\d+)?)\s*(?:M\b|ล้าน)")
ENTRY = re.compile(r"-\s+`?([^\s`]+)`?(?:\s+—\s*(.*))?$")
REPORTS = ("go-facts.md", "go-plan.md", "go-verify.md", "go-review.md", "go-log.jsonl", "go-close.json")  # scripts write these


def visible(text):
    return "\n".join(line for _, line in sp.visible_lines(text))


def is_go(text):
    """True for a plan of `/core:go`. A plan that cannot be read is not one, unless its raw text says so."""
    try:
        return bool(FLOW.search(visible(text)))
    except sp.PlanError:
        return bool(FLOW.search(text))


def header(text, name):
    found = sp.one_line(sp.visible_lines(text), name)
    return found[1] if found and found[1] and not re.search(r"<[^>]*>", found[1]) else ""


def files(text):
    """The globs of `## Files`: `- path — what changes`. `*` stays inside one folder, `**` crosses folders."""
    out = []
    for n, line in sp.section(text, "Files") or []:
        if not line.strip():
            continue
        m = ENTRY.match(line.strip())
        path = m.group(1) if m else ""
        if not path or path.startswith(("/", "~", "*", "<", "-")) or ".." in path.split("/"):
            raise sp.PlanError(n, "a file is `- path/from/the/repo — what changes`; a path does not start with `*` or `/`")
        out.append(path)
    return out


def covers(patterns, rel):
    """True when one of the plan's paths names `rel`."""
    for p in patterns:
        rx = "".join(".*" if part == "**" else "[^/]*" if part == "*" else re.escape(part) for part in re.split(r"(\*\*|\*)", p))
        if re.fullmatch(rx + (".*" if p.endswith("/") else ""), rel):
            return True
    return False


def limits(text):
    """(rounds, million weighted tokens or None) from `- Stop:`."""
    stop = header(text, "Stop")
    r, t = ROUNDS.search(stop), TOKENS.search(stop)
    return int(r.group(1)) if r else None, float(t.group(1)) if t else None


def problems(text, review=lambda path: False):
    """Everything that keeps this plan from being approved, in one list. `review(path)`: in a review zone?"""
    out, got = [], {}

    def read(name, fn):
        try:
            got[name] = fn(text)
        except sp.PlanError as e:
            out.append(str(e))
    try:
        for name in ("Goal", "Measure", "Stop"):
            if not header(text, name):
                out.append(f"`- {name}:` is missing or not filled in")
        if header(text, "Stop") and not limits(text)[0]:
            out.append("`- Stop:` needs a number of fix rounds, e.g. `2 rounds`")
        for title in ("Steps", "Verification", "Rollback"):
            if not any(l.strip() for _, l in sp.section(text, title) or []):
                out.append(f"`## {title}` is missing or empty")
        has = {t: any(l.strip() for _, l in sp.section(text, t) or []) for t in ("Scenarios",)}
    except sp.PlanError as e:
        return [str(e)]
    read("files", files)
    if "files" in got and not got["files"]:
        out.append("`## Files` lists no file")
    read("critical", sp.critical)
    crit = got.get("critical")
    if "critical" in got and crit is None:
        out.append("`- Critical: yes — <reason>` or `- Critical: no` is missing")
    if crit and not crit[0] and not crit[1]:
        near = [p for p in got.get("files") or [] if review(p)]
        if near:
            out.append(f"{near[0]} is in a review zone: `- Critical: no — <reason>` must say why this is not critical")
    read("level", sp.screen_level)
    if "level" in got and got["level"] is None:
        out.append("`## Verification` needs `- On screen: none — <reason> | smoke | steps | by-hand — <reason>`")
    read("flows", sp.parse_flows)
    read("invariants", sp.parse_invariants)
    read("safe", sp.parse_safe)
    if has["Scenarios"] or crit and crit[0]:
        read("rows", sp.parse_scenarios)
    if crit and crit[0]:
        if "invariants" in got and not got["invariants"]:
            out.append("Critical: yes needs `## Invariants`")
        if "safe" in got and not got["safe"]:
            out.append("Critical: yes needs `## Safe because`")
        if "rows" in got and not got["rows"]:
            out.append("Critical: yes needs rows in `## Scenarios`")
    level = (got.get("level") or ("",))[0]
    if "flows" in got:
        if level == "steps" and not got["flows"]:
            out.append("On screen: steps needs flows in `## Screen steps`")
        if level and level != "steps" and got["flows"]:
            out.append("the plan has screen flows, so `- On screen:` must be steps")
        if "rows" in got:
            out += sp.check_coverage(got["rows"], got["flows"])
    return out


def project_problems(root, text):
    """problems() with this project's review zones."""
    sys.path.insert(1, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "hooks"))
    import guard_zones
    zones = guard_zones.load_zones(root) or {"review": []}
    return problems(text, lambda p: any(guard_zones.matches(p, z) for z in zones["review"]))
