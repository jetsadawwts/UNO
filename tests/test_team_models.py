#!/usr/bin/env python3
"""Tests for team-models pins (v0.5.51): scripts/team_models.py, hooks/guard_model.py and
trace_tokens.expected_model. Run: python3 tests/test_team_models.py (exit 0 = pass).
Everything runs on a temp folder; the real ~/UNO is never read (UNO_TEAM_MODELS_FILE).
"""
import importlib.util
import io
import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(ROOT, "plugins", "core")
SCRIPT = os.path.join(CORE, "scripts", "team_models.py")
HOOK = os.path.join(CORE, "hooks", "guard_model.py")
FIXTURE = os.path.join(ROOT, "tools", "uno-report", "tests", "fixtures", "team-models.json")
results = []


def check(label, got, want):
    results.append((label, got == want, got, want))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tm = load_module("team_models", SCRIPT)
gm = load_module("guard_model", HOOK)
tt = load_module("trace_tokens", os.path.join(CORE, "hooks", "trace_tokens.py"))


def call(sub, model=None, tool="Agent"):
    ti = {"subagent_type": sub, "description": "x", "prompt": "y"}
    if model is not None:
        ti["model"] = model
    return {"tool_name": tool, "tool_input": ti}


def run_hook(pins_file, event, raw=None, proj=None):
    """guard_model.main(path) in-process with a faked stdin; -> (exit code, stderr text)."""
    old = (sys.stdin, sys.stderr, os.environ.get("CLAUDE_PROJECT_DIR"))
    sys.stdin = io.StringIO(raw if raw is not None else json.dumps(event))
    sys.stderr = io.StringIO()
    if proj:
        os.environ["CLAUDE_PROJECT_DIR"] = proj
    try:
        code = gm.main(pins_file)
        return code, sys.stderr.getvalue()
    finally:
        sys.stdin, sys.stderr = old[0], old[1]
        if old[2] is None:
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
        else:
            os.environ["CLAUDE_PROJECT_DIR"] = old[2]


def main():
    tmp = tempfile.mkdtemp()
    try:
        pf = os.path.join(tmp, "team-models.json")

        def write(text):
            with open(pf, "w", encoding="utf-8") as fh:
                fh.write(text)

        pins = {"developer": "inherit", "security-reviewer": "inherit", "architect": "opus", "test-writer": "sonnet", "doc-writer": "haiku"}
        write(json.dumps({"version": 1, "members": pins}))

        # hook rule, every row, through the real process
        rows = [
            ("sonnet pin allows model sonnet", call("core:test-writer", "sonnet"), 0),
            ("sonnet pin denies model haiku", call("core:test-writer", "haiku"), 2),
            ("sonnet pin denies no model", call("core:test-writer"), 2),
            ("opus pin allows opus", call("core:architect", "opus"), 0),
            ("haiku pin denies opus", call("core:doc-writer", "opus"), 2),
            ("inherit_pin_on_member_with_frontmatter_model_requires_explicit_inherit: absent denied", call("core:developer"), 2),
            ("inherit_pin_on_member_with_frontmatter_model_requires_explicit_inherit: inherit allowed", call("core:developer", "inherit"), 0),
            ("inherit_pin_without_frontmatter_allows_absent_model", call("core:security-reviewer"), 0),
            ("inherit_pin_without_frontmatter_allows_model_inherit", call("core:security-reviewer", "inherit"), 0),
            ("inherit_pin_refuses_an_explicit_other_model", call("core:developer", "haiku"), 2),
            ("Task tool is covered too", call("core:architect", "haiku", tool="Task"), 2),
            ("non-core agent passes", call("superpowers:code-reviewer", "haiku"), 0),
            ("general-purpose passes", call("general-purpose", "haiku"), 0),
            ("unpinned member passes", call("core:intake-triager", "haiku"), 0),
            ("other tools pass", {"tool_name": "Bash", "tool_input": {"command": "ls"}}, 0),
        ]
        for label, ev, want in rows:
            check(label, run_hook(pf, ev)[0], want)
        check("non_core_and_unpinned_pass (decide)",
              (gm.decide(call("core:unknown-x", "haiku"), pins), gm.decide(call("core:intake-triager"), pins)),
              ((True, ""), (True, "")))

        # deny message
        code, out = run_hook(pf, call("core:developer", "haiku"))
        check("deny_reason inherit: Greek name", "Mu" in out and "developer" in out, True)
        check("deny_reason inherit: pinned value", "inherit" in out, True)
        check("deny_reason inherit: fix English", "call again with model: inherit" in out, True)
        check("deny_reason inherit: Thai", "วิธีแก้" in out and "เรียกอีกครั้งโดยใส่ model: inherit" in out, True)
        code, out = run_hook(pf, call("core:architect", "haiku"))
        check("deny_reason_names_member_value_and_fix_in_both_languages: English",
              "Lambda" in out and "'opus'" in out and "call again with model: opus" in out, True)
        check("deny_reason_names_member_value_and_fix_in_both_languages: Thai",
              "เรียกอีกครั้งโดยใส่ model: opus" in out and "Lambda" in out.split("\n")[1], True)

        # denial is audited when the project has .uno
        proj = os.path.join(tmp, "proj")
        os.makedirs(os.path.join(proj, ".uno"))
        run_hook(pf, call("core:architect", "haiku"), proj=proj)
        log = open(os.path.join(proj, ".uno", "audit.log"), encoding="utf-8").read()
        check("denial written to audit.log", '"action": "denied"' in log and "core:architect" in log, True)

        # bad files mean auto
        bad = {
            "not json": "{nope",
            "array": "[]",
            "members is a list": '{"version":1,"members":[]}',
            "members missing": '{"version":1}',
            "string": '"hi"',
        }
        for label, text in bad.items():
            write(text)
            got = tm.load(pf)
            check("bad_files_mean_auto: %s" % label, got, ({}, True))
            check("bad_files_mean_auto: %s allows the call" % label, run_hook(pf, call("core:architect", "haiku"))[0], 0)
        write('{"version":1,"members":{"architect":"opus","nobody":"opus","developer":"gpt","doc-writer":3,"test-writer":null}}')
        check("bad entries are dropped one by one, no error", tm.load(pf), ({"architect": "opus"}, False))
        write("")
        check("empty file = no pins, no error", tm.load(pf), ({}, False))
        write("  \n")
        check("blank file = no pins, no error", tm.load(pf), ({}, False))
        check("missing file = no pins, no error", tm.load(os.path.join(tmp, "absent.json")), ({}, False))
        check("directory instead of file = error flag", tm.load(tmp), ({}, True))
        write('{"version":1,"members":{}}')
        check("empty members map", tm.load(pf), ({}, False))

        # hook errors allow
        write(json.dumps({"version": 1, "members": pins}))
        check("hook_errors_allow: garbage stdin", run_hook(pf, None, raw="not json")[0], 0)
        check("hook_errors_allow: tool_input is a string", run_hook(pf, {"tool_name": "Agent", "tool_input": "x"})[0], 0)
        check("model is a number is denied", run_hook(pf, call("core:architect", 5))[0], 2)
        check("hook_errors_allow: subagent_type is a number",
              run_hook(pf, {"tool_name": "Agent", "tool_input": {"subagent_type": 7}})[0], 0)

        # expected_model precedence
        env_keys = [k for k in os.environ if k.startswith("ANTHROPIC_DEFAULT_") or k == "CLAUDE_CODE_SUBAGENT_MODEL"]
        saved = {k: os.environ.pop(k) for k in env_keys}
        try:
            check("expected_model_prefers_the_pin: alias", tt.expected_model("core:architect", {"architect": "haiku"}), "haiku")
            check("expected_model: inherit means Uno's model", tt.expected_model("core:architect", {"architect": "inherit"}), "")
            os.environ["ANTHROPIC_DEFAULT_SONNET_MODEL"] = "qwen3-coder:30b"
            check("expected_model: alias goes through env", tt.expected_model("core:developer", {"developer": "sonnet"}), "qwen3-coder:30b")
            os.environ["CLAUDE_CODE_SUBAGENT_MODEL"] = "claude-haiku-5-5"
            check("subagent_model_env_wins_over_pins: inherit", tt.expected_model("core:developer", {"developer": "inherit"}), "claude-haiku-5-5")
            check("subagent_model_env_wins_over_pins: alias", tt.expected_model("core:architect", {"architect": "opus"}), "claude-haiku-5-5")
            check("subagent_model_env_wins_over_pins: agent file pin", tt.expected_model("core:developer", {}), "claude-haiku-5-5")
            check("expected_model: auto falls back to today's rule", tt.expected_model("core:architect", {}), "claude-haiku-5-5")
            os.environ.pop("CLAUDE_CODE_SUBAGENT_MODEL")
            check("expected_model: owner pin beats the agent file's pin", tt.expected_model("core:developer", {"developer": "opus"}), "opus")
            check("expected_model: no owner pin keeps the agent file's pin", tt.expected_model("core:developer", {}), "qwen3.8:27b")
            check("expected_model: inherit pin on a member with a frontmatter model is Uno's model", tt.expected_model("core:developer", {"developer": "inherit"}), "")
            check("expected_model: non-core stays empty", tt.expected_model("superpowers:x", {"x": "opus"}), "")
        finally:
            for k in ("ANTHROPIC_DEFAULT_SONNET_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL"):
                os.environ.pop(k, None)
            os.environ.update(saved)

        # the file Rust wrote
        check("rust_written_file_reads_the_same", tm.load(FIXTURE),
              ({"security-reviewer": "opus", "test-writer": "sonnet"}, False))

        # CLI
        write(json.dumps({"version": 1, "members": {"architect": "opus"}}))
        # CLI reads the passwd home; fake it with a wrapper that patches default_path
        wrap = ("import sys,runpy,importlib.util as u;sys.argv=['t']+sys.argv[1:];"
                "s=u.spec_from_file_location('team_models',%r);m=u.module_from_spec(s);s.loader.exec_module(m);"
                "m.default_path=lambda:%r;sys.modules['team_models']=m;sys.exit(m.main(sys.argv))" % (SCRIPT, pf))
        cli = lambda a: subprocess.run([sys.executable, "-c", wrap] + a, capture_output=True, text=True).stdout.strip()
        check("cli prints the pin", cli(["architect"]), "opus")
        check("cli_prints_auto_for_unpinned", cli(["developer"]), "auto")
        check("cli prints auto with no argument", cli([]), "auto")
        saved_env = {k: os.environ.get(k) for k in ("HOME", "UNO_TEAM_MODELS_FILE")}
        try:
            os.environ["HOME"] = tmp
            os.environ["UNO_TEAM_MODELS_FILE"] = os.path.join(tmp, "evil.json")
            dp = tm.default_path()
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        check("default_path ignores $HOME and env overrides", dp, pwd.getpwuid(os.getuid()).pw_dir + "/UNO/data/team-models.json")
        check("default_path is not under fake $HOME", dp.startswith(tmp), False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    bad = [x for x in results if not x[1]]
    for label, ok, got, want in results:
        if not ok:
            print("FAIL", label, "got", got, "want", want)
    print("UNO team_models tests: %d/%d passed" % (len(results) - len(bad), len(results)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
