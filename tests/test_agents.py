#!/usr/bin/env python3
"""Instruction tests for UNO's agents (flow redesign, phase 2).

Every agent has the same Responsibility headings, a Hand-offs and deliverables section, and
HANDOFF + DELIVERABLES in every return block; its examples parse with route.py and ledger.py;
and no agent gained a tool. Run: python3 tests/test_agents.py   (needs PyYAML, like test_route.py)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "plugins" / "core" / "agents"
TEMPLATE = ROOT / "plugins" / "core" / "skills" / "onboard" / "templates" / "project-profile.md"
ONBOARD = ROOT / "plugins" / "core" / "skills" / "onboard" / "SKILL.md"
sys.path.insert(0, str(ROOT / "scripts"))

try:
    import route
    import ledger
except ImportError as e:  # PyYAML missing (route/ledger import it lazily, so this is rare)
    print(f"cannot import route/ledger: {e}")
    sys.exit(3)

HEADINGS = ["Owns", "Notices when called", "Does without asking", "Must deliver", "Evidence kept",
            "Reports to Uno", "Stops and asks"]
# v0.5.26 values: phase 2 must not grant any tool (entitlements change only in phase 4)
TOOLS = {
    "architect": "Read, Grep, Glob, Write, Edit",
    "codebase-explorer": "Read, Grep, Glob",
    "data-engineer": "Read, Grep, Glob, Edit, Write, Bash",
    "developer": "Read, Grep, Glob, Edit, Write, Bash",
    "devops-engineer": "Read, Grep, Glob, Edit, Write, Bash",
    "doc-writer": "Read, Grep, Glob, Edit, Write, Bash",
    "incident-scribe": "Read, Grep, Glob, Bash, Write, Edit",
    "intake-triager": "Read, Grep, Glob, Write, Edit",
    "release-manager": "Read, Grep, Glob, Bash, Write",
    "security-reviewer": "Read, Grep, Glob, Bash",
    "test-writer": "Read, Grep, Glob, Edit, Write, Bash",
    "ui-designer": "Read, Grep, Glob, Edit, Write, Bash",
}
DELIV_LINE = re.compile(r"-\s*(L[0-9]+|-)\s*—\s*(?P<status>[a-z-]+)\s*—\s*[^—]+?(\s*—\s*(?P<reason>[a-z-]+))?\s*$")


def text(name):
    return (AGENTS / f"{name}.md").read_text(encoding="utf-8")


def section(t, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", t, flags=re.M | re.S)
    return m.group(1) if m else None


def return_blocks(t):
    """Fenced blocks introduced by a line that mentions 'return' (within the 2 lines above)."""
    lines, out = t.splitlines(), []
    i = 0
    while i < len(lines):
        if lines[i].startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            before = [l for l in lines[max(0, i - 3):i] if l.strip()][-2:]
            if any("return" in l.lower() for l in before):
                out.append("\n".join(lines[i + 1:j]))
            i = j + 1
        else:
            i += 1
    return out


def examples(t):
    """Inline `- …` examples in the Hand-offs and deliverables section."""
    sec = section(t, "Hand-offs and deliverables") or ""
    return re.findall(r"`(- [^`]+)`", sec)


# ---------------------------------------------------------------- cases

def case_tools_frozen():
    found = {p.stem for p in AGENTS.glob("*.md")}
    assert found == set(TOOLS), f"agent set changed: {sorted(found ^ set(TOOLS))}"
    for name, want in TOOLS.items():
        m = re.search(r"^tools:\s*(.+)$", text(name), flags=re.M)
        assert m and m.group(1).strip() == want, f"{name}: tools changed to {m.group(1) if m else None!r}"


def case_responsibility_sections():
    for name in TOOLS:
        sec = section(text(name), "Responsibility")
        assert sec is not None, f"{name}: no ## Responsibility"
        got = re.findall(r"^- ([A-Z][A-Za-z ]+?):\s*(\S.*)$", sec, flags=re.M)
        assert [h for h, _ in got] == HEADINGS, f"{name}: headings {[h for h, _ in got]}"


def case_handoff_section_rules():
    for name in TOOLS:
        sec = section(text(name), "Hand-offs and deliverables")
        assert sec is not None, f"{name}: no ## Hand-offs and deliverables"
        codes = re.findall(r"`([a-z-]+)`", sec.split("reason code", 1)[-1])
        assert set(ledger.REASONS) <= set(codes), f"{name}: reason codes missing {set(ledger.REASONS) - set(codes)}"
        for must in ("never hand off to Uno", "Never put prompts, real data, secrets or command output"):
            assert must in sec, f"{name}: missing rule {must!r}"


def case_every_return_block_has_both():
    for name in TOOLS:
        blocks = return_blocks(text(name))
        assert blocks, f"{name}: no return block found"
        for b in blocks:
            assert re.search(r"^HANDOFF$", b, flags=re.M) and re.search(r"^DELIVERABLES$", b, flags=re.M), \
                f"{name}: a return block lacks HANDOFF/DELIVERABLES:\n{b[:120]}"
            h = b.split("HANDOFF", 1)[1].split("DELIVERABLES", 1)[0]
            assert "— in-plan:" in h, f"{name}: HANDOFF template lacks '— in-plan:'"
            d = b.split("DELIVERABLES", 1)[1]
            assert all(s in d for s in ("done", "conditionally-complete", "incomplete")), f"{name}: statuses"


def case_examples_parse():
    rules = route.load_rules(ROOT)  # the repo has no .uno/, so registry only
    for name in TOOLS:
        ex = examples(text(name))
        hand = [e for e in ex if "in-plan:" in e]
        deliv = [e for e in ex if "in-plan:" not in e]
        assert hand and deliv, f"{name}: needs one HANDOFF and one DELIVERABLES example"
        for e in hand:
            m = route.HANDOFF_LINE.match(e)
            assert m, f"{name}: HANDOFF example does not parse: {e}"
            rid = route.handoff_rule(m.group("who"), rules)  # raises on unknown or ambiguous
            assert rules[rid]["agent"] != name, f"{name}: hands off to itself"
        for e in deliv:
            m = DELIV_LINE.match(e)
            assert m, f"{name}: DELIVERABLES example does not parse: {e}"
            assert m.group("status") in ledger.STATUSES, f"{name}: status {m.group('status')}"
            if m.group("status") != "done":
                assert m.group("reason") in ledger.REASONS, f"{name}: reason {m.group('reason')}"


def case_theta_lifecycle():
    t = text("doc-writer")
    for must in ("User docs", "docs/user-guide/", ".uno/evidence/", "conditionally-complete", "no-browser",
                 "no-preview", "HTML", "alt"):
        assert must in t, f"doc-writer: missing {must!r}"
    assert not re.search(r"\b(pip|npm|brew|apt)\s+install\b", t), "doc-writer must not install anything"


def case_gamma_screenshots():
    t = text("ui-designer")
    for must in ("Data: fake", "login-needed", ".uno/evidence/", "HANDOFF Theta"):
        assert must in t, f"ui-designer: missing {must!r}"


def case_no_ownership_moves_yet():
    """D1: commits, pushes and PRs stay with Uno until phase 3."""
    t = section(text("developer"), "Responsibility") or ""
    assert re.search(r"no commit", t, flags=re.I), "developer: Responsibility must say Mu does not commit yet"


def case_profile_template_user_docs():
    t = TEMPLATE.read_text(encoding="utf-8")
    prev = t.split("## Preview", 1)[1].split("\n## ", 1)[0]
    assert re.search(r"^- User docs:", prev, flags=re.M), "template: no '- User docs:' under ## Preview"
    assert "User docs" in ONBOARD.read_text(encoding="utf-8"), "onboard SKILL.md does not fill User docs"


CASES = [(n[5:], f) for n, f in sorted(globals().items()) if n.startswith("case_")]


def main():
    failed = 0
    for name, fn in CASES:
        try:
            fn()
        except (AssertionError, route.BadInput) as e:
            failed += 1
            print(f"FAIL agents: {name}: {e}")
    print(f"UNO agent tests: {len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
