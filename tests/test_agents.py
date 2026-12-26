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
sys.path.insert(0, str(ROOT / "plugins" / "core" / "scripts"))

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


GO = {"advisor", "worker"}  # the two roles of /core:go have their own form; tests/test_go.py checks them (v0.6.0)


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
    found = {p.stem for p in AGENTS.glob("*.md")} - GO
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


def case_capture_members_use_the_scripts():
    """Phase 4 (v0.5.32): Delta, Gamma and Theta capture with doc_capture.py; Theta checks with doc_check.py."""
    for name in ("test-writer", "ui-designer", "doc-writer"):
        t = text(name)
        assert "doc_capture.py" in t or "capture command" in t, f"{name}: no capture instructions"
        assert "capture command from" in t, f"{name}: must use the command from the brief"
        for code in ("no-preview", "no-browser", "login-needed"):
            assert code in t, f"{name}: missing reason {code}"
        assert "phase 4" not in t and "cannot capture" not in t, f"{name}: old 'not yet' wording left"
        assert "with Read" in t, f"{name}: must look at the images"
    assert "--assets <doc>" in text("doc-writer") and "doc_check.py" in text("doc-writer")
    assert "never clicks" in text("test-writer") and "screen_steps.py" in text("test-writer")
    for name in ("developer", "security-reviewer", "release-manager", "intake-triager", "codebase-explorer"):
        assert "doc_capture" not in text(name), f"{name} must not capture"


def flat(name):
    return re.sub(r"\s+", " ", text(name))


def case_verify_says_code_and_screen_apart():
    t = text("test-writer")
    block = t.split("## Verify mode", 1)[1].split("```", 2)[1]
    lines = block.strip().splitlines()
    assert lines.pop(0).startswith("COMMIT: "), "C4 counts a report only for the last commit"
    assert lines[0].startswith("CODE: PASS | FAIL"), lines[0]
    assert lines[1].startswith("SCREEN: PASS | FAIL | NOT DONE — <reason> | NOT NEEDED"), lines[1]
    assert lines[2].startswith("VERIFY: PASS | FAIL | CODE ONLY"), lines[2]
    assert "U1: PASS | FAIL | NOT DONE — <reason>" in block
    assert "`VERIFY: PASS` only when CODE is PASS and SCREEN is PASS or NOT NEEDED" in flat("test-writer")
    assert "screen_steps.py" in t and "needs clicks" not in t


def case_scenarios_from_both_sides():
    t = flat("test-writer")
    assert "## Scenarios mode" in text("test-writer") and "`mode: scenarios`" in t
    for must in ("User side", "System side", "`file:line`", "`assumed`", "who would meet it", "past bugs", "no partner"):
        assert must in t, must
    e = flat("security-reviewer")
    assert "`mode: scenarios`" in e and "wrong person" in e and "without seeing Delta's" in e


def case_mutation_mode_proves_the_tests():
    t = flat("test-writer")
    for must in ("`mode: mutation`", "outside the repo", "1,000", "CAUGHT", "MISSED", "delta-mutation.md"):
        assert must in t, must


def case_incident_names_the_missed_scenario():
    assert "MISSED SCENARIO" in text("incident-scribe")
    tpl = (ROOT / "plugins/core/skills/incident/templates/incident.md").read_text(encoding="utf-8")
    assert "## Missed scenario" in tpl


def case_pr_says_what_was_tested_first():
    t = flat("release-manager")
    assert "## Tested" in t and "`close.screen`" in t and "`close.scenarios`" in t


def case_ownership_moved():
    """Phase 3: Mu owns branch, commits, push and draft PR; Delta verifies; Zeta writes the PR; Alpha the backlog."""
    mu = section(text("developer"), "Responsibility") or ""
    assert re.search(r"commit it", mu) and "draft PR" in mu and "no commit" not in mu, "developer: ownership"
    for name, mode in (("developer", "Setup mode"), ("developer", "Handover mode"), ("test-writer", "Verify mode"),
                       ("release-manager", "PR mode"), ("intake-triager", "Backlog mode")):
        assert section(text(name), mode) is not None, f"{name}: no ## {mode}"
    zeta = text("release-manager")
    for must in ("review: careful", "`Approved-by:` line shows a `backend:`", "pass-with-reasons", "never opens the PR"):
        assert must in zeta, f"release-manager: missing {must!r}"
    for must in ("gh pr ready", "--draft", "--force"):
        assert must in text("developer"), f"developer: missing {must!r}"


def case_profile_template_user_docs():
    t = TEMPLATE.read_text(encoding="utf-8")
    prev = t.split("## Preview", 1)[1].split("\n## ", 1)[0]
    assert re.search(r"^- User docs:", prev, flags=re.M), "template: no '- User docs:' under ## Preview"
    assert "User docs" in ONBOARD.read_text(encoding="utf-8"), "onboard SKILL.md does not fill User docs"



def case_writers_save_their_own_report():
    for name, m in (("developer", "mu"), ("test-writer", "delta"), ("ui-designer", "gamma"),
                    ("devops-engineer", "iota"), ("data-engineer", "kappa"), ("doc-writer", "theta")):
        t = text(name)
        assert f"`.uno/evidence/<task-id>/{m}-<mode>.md`" in t, f"{name}: no own-report rule"
        assert "the only place in `.uno/` you may write" in t, name
    for ro in ("security-reviewer", "codebase-explorer"):
        assert "<mode>.md`" not in text(ro), f"{ro} is read-only; Uno saves its report"



def case_paths_relative_and_mu_git_safety():
    for name in TOOLS:
        assert "never full local paths" in text(name), f"{name}: no repo-relative path rule"
    mu = text("developer")
    for must in ("--no-track origin/<default>", "never a bare `git push`", "origin is not a GitHub host"):
        assert must in mu, f"developer: missing {must!r}"
    assert "`URL: none` (the app has no screens)" in text("release-manager")



def case_before_in_design_and_shot_names():
    """v0.5.34: Gamma captures BEFORE in design and lists it; AFTER in build; Delta names verify shots."""
    g = text("ui-designer")
    assert "In `design` mode, capture **before** evidence" in g and "--shot <screen>-before=<path>" in g
    assert "- BEFORE: <screenshot names" in g and "--shot <screen>-after=<path>" in g
    assert "except the BEFORE screenshots" in g
    assert "--shot <screen>-verify=<path>" in text("test-writer")


def case_theta_regenerates_html():
    assert "regenerate the HTML whenever the Markdown changes" in text("doc-writer")


def case_refusal_is_final_and_bash_rules():
    """v0.5.37: every agent keeps a refusal; members with Bash run UNO scripts alone and start no server."""
    for name in sorted(TOOLS):
        t = text(name)
        assert "**A refusal is final.**" in t and "REFUSED: <what was refused> — by <owner | hook>" in t, name
        assert "owner-skipped" in t and "blocked-by-zone" in t, name
        has_bash = "Bash" in re.search(r"^tools:\s*(.+)$", t, re.M).group(1)
        assert ("**Bash:** run UNO's plugin scripts" in t) == has_bash, name
        if has_bash:
            assert "never check a page with `curl`" in t and "Never start a server from the shell" in t, name
    for name in ("test-writer", "ui-designer", "doc-writer"):
        assert "--start" in text(name), f"{name}: no --start"
    assert "in the background" not in text("test-writer"), "Delta must not start the app itself"


def case_epsilon_verdict_is_defined():
    t = text("security-reviewer")
    assert "**`PASS`** only when the table is empty" in t and "**`PASS WITH NOTES`** when it has any finding" in t
    assert "never by judgement" in t


def case_done_log_format_and_theta_dates():
    """v0.5.38: Alpha's Done log format is stated; Theta dates documents and types no version."""
    assert "**newest entry first**" in text("intake-triager") and "7 characters" in text("intake-triager")
    t = text("doc-writer")
    assert "As of v1.3.0" not in t and "Never type the app's version number" in t and "As of 2026-11-30" in t


def case_mu_setup_no_worktree():
    """v0.5.33: Mu branches in the project folder, checks it is clean, never stashes."""
    setup = section(text("developer"), "Setup mode") or ""
    assert "git worktree add --" not in setup and "using-git-worktrees" not in setup, "setup still makes a worktree"
    assert "Never `git worktree add`" in setup and "git status --porcelain" in setup, "no clean check"
    assert "Never stash" in setup and "WORKTREE: none" in setup


def case_every_agent_names_its_scope():
    import json as _j
    scopes = _j.loads((ROOT / "plugins/core/hooks/member_scopes.json").read_text(encoding="utf-8"))["members"]
    assert set(scopes) == set(TOOLS) | GO, f"member_scopes.json members differ: {set(scopes) ^ set(TOOLS)}"
    for name in TOOLS:
        assert "Your write scope, enforced by `guard_zones`" in text(name), name


def case_intake_triager_sets_priority():
    t = text("intake-triager")
    for must in ("Priority", "P1", "P3"):
        assert must in t, f"intake-triager: missing {must!r}"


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
