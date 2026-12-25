#!/usr/bin/env python3
"""Instruction tests for UNO's skills (flow redesign, phase 3): Uno only orchestrates.

/core:work runs route.py C1–C4 and the ledger at the right points, hands every hands-on job to a
member; since v0.5.32 (phase 4) members capture screens too, so Uno has no exception left. refactor and
new-project give commits and PRs to Mu. Run: python3 tests/test_skills.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "plugins" / "core" / "skills"
WORK = SKILLS / "work" / "SKILL.md"

# Things only members do now. None may appear in /core:work as something Uno runs or does.
UNO_MUST_NOT = [
    r"\bgit (commit|push|switch|checkout|fetch|cherry-pick|worktree)\b",
    r"\bgh pr (create|edit)\b",
    r"commit (its|the|each) step yourself",
    r"\byou commit\b",
    r"\bPush the branch\b",
    r"open the PR yourself",
    r"Update the task row",
    r"Run the task's acceptance check",
]


CORE = Path(__file__).resolve().parent.parent / "plugins" / "core"


def text(p):
    return Path(p).read_text(encoding="utf-8")


def section(t, title):
    m = re.search(rf"^## {re.escape(title)}.*?$(.*?)(?=^## |\Z)", t, flags=re.M | re.S)
    return m.group(1) if m else ""


def case_work_runs_every_checkpoint():
    t = text(WORK)
    for must in ("route.py c1", "route.py c2", "route.py c3", "route.py c4", "ledger.py init", "ledger.py set",
                 "ledger.py add --plan-change-approved", "references/routing.md"):
        assert must in t, f"work: missing {must!r}"


def case_work_close_before_handover():
    t = text(WORK)
    c4, pr, handover = t.index("## 7. Close — C4"), t.index("Zeta (`mode: pr`)"), t.index("Mu (`mode: handover`)")
    approve, init = t.index("Show the plan in chat and **stop**"), t.index("After approval: `ledger.py init`")
    assert approve < init, "ledger init must come after plan approval"
    assert c4 < pr < handover, "C4 must run before Zeta writes the PR and Mu opens it"


def case_work_hands_on_jobs_belong_to_members():
    t = text(WORK)
    for pat in UNO_MUST_NOT:
        m = re.search(pat, t)
        assert not m, f"work: Uno still told to {m.group(0)!r}"
    for must in ("Mu (`developer`): `setup`, step, `handover`", "Delta (`test-writer`): default, `review`, `verify`",
                 "Zeta (`release-manager`): `pr`", "Alpha (`intake-triager`): `backlog`"):
        assert must in t, f"work: job table lacks {must!r}"


def case_work_label_rules_live_with_zeta():
    t = text(WORK)
    assert "### Review label" not in t, "the 10 label conditions moved to Zeta"
    assert "`backend:` other than `anthropic`" in text(ROOT / "plugins/core/agents/release-manager.md")


def case_work_members_capture_screens():
    """Phase 4 (v0.5.32): the temporary screenshot exception is gone; members capture, Uno routes."""
    t = text(WORK)
    assert "temporary exception" not in t.lower() and "until phase 4" not in t, "exception must be removed"
    assert "Members capture; you only route" in t and "they judge; you do not." in t
    assert '"<plugin>/scripts/doc_capture.py"' in t and '"<plugin>/scripts/doc_check.py"' in t
    for code in ("no-preview", "no-browser", "login-needed"):
        assert code in t, code
    assert not re.search(r"(?i)you (open|take|capture)[^.]*(browser|screenshot|preview)", t), "Uno must not capture"
    assert not re.search(r"\b(built-in browser|Claude in Chrome)\b", t), "Uno must not be told to use a browser"


def case_work_scenarios_before_tests():
    t = (CORE / "skills" / "work" / "SKILL.md").read_text(encoding="utf-8")
    for must in ("`mode: scenarios`", "`assumed`", "which ones really happen", "only the owner removes", "hand-checks.md"):
        assert must in t, must


def case_work_checks_the_machine_first():
    t = (CORE / "skills" / "work" / "SKILL.md").read_text(encoding="utf-8")
    pre = t.split("## 0. Preconditions", 1)[1].split("## 1.", 1)[0]
    assert "doc_capture.py\" --check" in pre and "READY: no" in pre and "by-hand" in pre


def case_work_critical_tasks():
    t = (CORE / "skills" / "work" / "SKILL.md").read_text(encoding="utf-8")
    for must in ("Critical", "Invariants", "without seeing", "`mode: mutation`", "delta-mutation.md", "Only the owner may"):
        assert must in t, must


def case_plan_template_is_read_by_the_parser():
    sys.path.insert(0, str(CORE / "scripts"))
    import screen_plan as sp
    t = (CORE / "skills" / "work" / "templates" / "plan.md").read_text(encoding="utf-8")
    order = [t.index(h) for h in ("- Critical:", "## Scenarios", "### User side", "### System side", "## Invariants", "## Screen steps", "## Verification")]
    assert order == sorted(order), order
    for fn in (sp.critical, sp.parse_scenarios, sp.screen_level):
        try:
            fn(t)
        except sp.PlanError:
            continue
        raise AssertionError(f"{fn.__name__} accepts the empty template: C1 would let it through")


def case_profile_template_clicking_is_off():
    t = (CORE / "skills" / "onboard" / "templates" / "project-profile.md").read_text(encoding="utf-8")
    line, = [l for l in t.splitlines() if l.startswith("- Interact:")]
    assert line.startswith("- Interact: none") and "only the owner" in line and "backend" in line


def case_work_plan_change_from_routing():
    t = text(WORK)
    assert "every `plan_change` that `route.py` reports" in t
    assert "`plan_change` → stop (point 2)" in t


def case_plan_template_has_deliverables():
    t = text(SKILLS / "work" / "templates" / "plan.md")
    assert "## Deliverables" in t and "route.py c1" in t, "plan template: no Deliverables section from C1"


def case_team_and_brief():
    team = text(SKILLS / "work" / "references" / "team.md")
    row = next(l for l in team.splitlines() if l.startswith("| Uno |"))
    assert "orchestrat" in row and "commits each step" not in row and "never writes code, commits, pushes or opens PRs" in row, row
    assert "Ledger item" in text(SKILLS / "work" / "references" / "subagent-brief.md")


def case_refactor_and_new_project_use_mu():
    for name in ("refactor", "new-project"):
        t = text(SKILLS / name / "SKILL.md")
        assert not re.search(r"Uno (commits|opens the PR|writes items)", t), f"{name}: Uno still commits or opens PRs"
        assert "handover" in t and "Zeta (`release-manager`, `mode: pr`)" in t, f"{name}: PRs not via Zeta and Mu"



def case_work_decisions_do_not_void_approval():
    t = text(WORK)
    assert "`.uno/tasks/<task-id>/decisions.md`, **never in the plan**" in t
    assert "A choice that leaves the plan as it is" in t and "no new approval" in t
    assert "decisions.md, never here" in text(SKILLS / "work" / "templates" / "plan.md")


def case_work_evidence_record_keeping_named():
    t = text(WORK)
    assert "**Evidence and record keeping.**" in t and "not hands-on work" in t
    assert "you never change what they wrote" in t
    assert "keep it `in-progress` until Delta's `verify` report" in t



def case_commit_message_format_is_one():
    assert "`<type>(<task-id>): <step>`" in text(WORK)
    assert "`<type>(<task-id>): <step>`" in text(SKILLS / "work" / "templates" / "plan.md")
    assert "even if the plan or brief spells it differently" in text(ROOT / "plugins/core/agents/developer.md")



def case_branch_diff_for_reviewers_and_label_exception():
    t = text(WORK)
    assert "git diff --output=.uno/tasks/<task-id>/branch.diff <base sha>..HEAD" in t
    assert "`URL: none` (no screens)" in t



def case_work_no_worktree_and_release_line():
    """v0.5.33: full mode branches in the project folder; the plan names the installed UNO release."""
    t = text(WORK)
    assert "Mu setup (branch)" in t and "Mu setup (worktree)" not in t
    assert "using-git-worktrees" not in t and "**No worktrees:**" in t
    assert "never from another folder" in t and "`UNO release:`" in t
    assert "- UNO release:" in text(SKILLS / "work" / "templates" / "plan.md")


def case_capture_dry_run_fixes():
    """v0.5.34: not-needed items dropped after approval, shot names, BEFORE in design, evidence check."""
    t = text(WORK)
    assert "--status dropped --reason out-of-scope --plan-change-approved" in t, "drop not-needed items"
    assert "open (optional)" in t
    for flag in ("--shot <screen>-before=<path>", "--shot <screen>-after=<path>", "--shot <screen>-verify=<path>",
                 "--shot <doc>-<step>=<path> --assets <doc>"):
        assert flag in t, flag
    assert "Gamma captures BEFORE now" in t and "copy the BEFORE names" in t
    assert "**Check after every return.**" in t and "saved by Uno: <file>" in t
    assert "BEFORE:" in text(SKILLS / "work" / "templates" / "plan.md")
    assert "right after approval when the approved plan marks it not needed" in text(SKILLS / "work" / "references" / "routing.md")


def case_user_doc_is_three_files_in_the_plan():
    """v0.5.35: Theta's user document is .md, .html and assets in "Files to change"."""
    assert "A user document Theta writes is three rows" in text(WORK)
    assert "<doc>.md (source), <doc>.html, <User docs>/assets/<doc>/*.png" in text(SKILLS / "work" / "templates" / "plan.md")


def case_read_only_members_checked_by_git_status():
    """Phase 5 D1 (A): after a read-only member returns, Uno checks git status and stops on any change."""
    t = text(WORK)
    assert "git status --porcelain" in t and "Stop with a PLAN CHANGE that names the member" in t


def case_refusal_is_final_and_preview_by_start():
    """v0.5.37: Uno never re-briefs a refused action; the preview starts only with doc_capture --start."""
    t = text(WORK)
    assert "**A refusal is final.**" in t and "never re-brief anyone to retry it" in t
    assert "the member adds `--start`" in t and "Nobody starts a server from the shell" in t
    assert "Delta starts it with the profile's `Run` command" not in t


def case_handover_report_checked():
    """v0.5.38: the handover step names mu-handover.md; Alpha's Done log format is not restated in the brief."""
    t = text(WORK)
    assert "`.uno/evidence/<task-id>/mu-handover.md` must exist" in t
    assert "do not restate the format in the brief" in t


def case_uno_bash_read_only_named():
    t = text(WORK)
    assert "**Your Bash is read-only**" in t and "never `git -C`" in t and ".uno/member-scopes.json" in t
    for t2 in ("internal", "sensitive"):
        s = text(SKILLS / "new-project" / "templates" / f"settings.{t2}.json")
        assert '"Bash(git ls-files:*)"' in s and '"Bash(git symbolic-ref:*)"' in s, t2


def case_onboard_checks_ignore_by_stack():
    t = text(SKILLS / "onboard" / "SKILL.md")
    p1 = section(t, "Phase 1 — Discovery (read-only)")
    for must in ("git ls-files -ci --exclude-per-directory=.gitignore", "Phase 2's top 5 risks", "every row of `## Stack`", "every `.gitignore`",
                 "repository's own `.gitignore` files", "never open", "rotate",
                 "`.claude/settings.local.json`", "lock files", "[inferred]"):
        assert must in p1, f"onboard phase 1: missing {must!r}"
    p5 = section(t, "Phase 5 — First tasks at L1")
    assert "## Ignore check" in p5 and "next pull" in p5, "phase 5: ignore tasks or teammate warning missing"
    assert "-ci --exclude-standard" not in t, "personal excludes must not decide the check"
    prof = text(SKILLS / "onboard" / "templates" / "project-profile.md")
    for must in ("## Ignore check", "Tracked but ignored:", "Tracked, should be ignored:", "Missing patterns:"):
        assert must in prof, f"profile: missing {must!r}"


def case_new_project_writes_gitignore_first():
    s4 = section(text(SKILLS / "new-project" / "SKILL.md"), "Step 4 — Scaffold")
    for must in ("`.gitignore` for the chosen stack", "before the first commit", "lock file"):
        assert must in s4, f"new-project step 4: missing {must!r}"


def case_work_without_task_id_suggests_from_queue():
    t = text(SKILLS / "work" / "SKILL.md")
    for must in ("task_queue.py", "without a task id", "owner confirms"):
        assert must in t, f"work: missing {must!r}"


def case_tasks_template_has_priority():
    t = text(SKILLS / "work" / "templates" / "tasks.md")
    assert "| ID | Task | Priority |" in t, "template: Priority must follow Task"
    for must in ("P1", "P2", "P3", "Empty counts as P2"):
        assert must in t, f"template: missing {must!r}"


def case_onboard_starters_are_p3():
    assert "P3" in section(text(SKILLS / "onboard" / "SKILL.md"), "Phase 5 — First tasks at L1")


def case_poteto_rules():
    """v0.5.65: five ways of working taken from pstack, each with the member that carries it."""
    agent = lambda n: text(ROOT / "plugins/core/agents" / f"{n}.md")
    work = text(WORK)
    for where, must in ((agent("codebase-explorer"), ("## Impact mode", "SAFE BECAUSE:", "PROVE BY:")),
                        (agent("test-writer"), ("## Prove mode", "SAFE: PASS | FAIL | NOT DONE", "Test what a user of the code can see")),
                        (agent("architect"), ("prove:", "must — unproven")),
                        (agent("developer"), ("TAKEN FOR GRANTED", "Two failed tries")),
                        (work, ("`mode: impact`", "`mode: prove`", "TAKEN FOR GRANTED", "is never dropped", "owner accepts it unproven"))):
        for m in must:
            assert m in where, m


CASES = [(n[5:], f) for n, f in sorted(globals().items()) if n.startswith("case_")]


def main():
    failed = 0
    for name, fn in CASES:
        try:
            fn()
        except (AssertionError, ValueError, StopIteration) as e:
            failed += 1
            print(f"FAIL skills: {name}: {e}")
    print(f"UNO skill tests: {len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
