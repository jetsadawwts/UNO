#!/usr/bin/env python3
"""Tests for team-models pins (v0.5.53): scripts/team_models.py, hooks/guard_model.py and
trace_tokens.expected_model. Run: python3 tests/test_team_models.py (exit 0 = pass).
Everything runs on a temp folder or a faked default_path; the real ~/UNO is never read (the real home
is found through the passwd entry, and the CLI test replaces default_path).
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


def ld(path):
    """The v1-shaped view of load(): (members, error)."""
    r = tm.load(path)
    return r.members, r.error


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


LOCAL_SESSION = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:4000", "UNO_LOCAL_AI_URL": "http://127.0.0.1:4000"}
SESSION_KEYS = ("ANTHROPIC_BASE_URL", "UNO_LOCAL_AI_URL", "UNO_TEAM_PINS")


def session_env(env):
    """Set exactly these session variables (the others of SESSION_KEYS are removed) in this process."""
    for k in SESSION_KEYS:
        os.environ.pop(k, None)
    os.environ.update(env)


def main():
    session_env({})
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
            ("inherit_pin_allows_absent_model", call("core:developer"), 0),
            ("inherit_pin_allows_absent_model: another member", call("core:security-reviewer"), 0),
            ("inherit_pin_allows_literal_inherit", call("core:developer", "inherit"), 0),
            ("inherit_pin_refuses_an_alias_with_fix_without_model", call("core:developer", "haiku"), 2),
            ("inherit_pin_refuses_an_alias: sonnet", call("core:security-reviewer", "sonnet"), 2),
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
        check("deny_reason inherit: fix English", "call again without model" in out and "model: inherit" not in out, True)
        check("deny_reason inherit: Thai", "วิธีแก้" in out and "เรียกอีกครั้งโดยไม่ใส่ model" in out, True)
        code, out = run_hook(pf, call("core:architect", "haiku"))
        check("deny_reason_names_member_value_and_fix_in_both_languages: English",
              "Lambda" in out and "'opus'" in out and "call again with model: opus" in out, True)
        check("deny_reason_names_member_value_and_fix_in_both_languages: Thai",
              "เรียกอีกครั้งโดยใส่ model: opus" in out and "Lambda" in out.split("\n")[1], True)

        # v0.5.61: a call without `model` is right when `uno` loaded the setting into this session's agent files
        agents = os.path.join(tmp, "agents-v61")
        os.makedirs(agents)

        def agent_file(ident, model):
            with open(os.path.join(agents, ident + ".md"), "w", encoding="utf-8") as fh:
                fh.write("---\nname: %s\n%s---\nmodel: opus is only text here\n" % (ident, "model: %s\n" % model if model else ""))

        def loaded(env, ident="test-writer", model=None):
            old, gm.AGENTS_DIR = gm.AGENTS_DIR, agents
            session_env({} if env is None else {"UNO_TEAM_PINS": env})
            try:
                return run_hook(pf, call("core:" + ident, model))[0]
            finally:
                gm.AGENTS_DIR = old
                session_env({})

        agent_file("test-writer", "sonnet")
        agent_file("architect", None)
        good = json.dumps({"test-writer": "sonnet", "architect": "opus"})
        for label, args, want in (("loaded setting: no model is allowed", (good,), 0), ("loaded setting: the same model is allowed", (good, "test-writer", "sonnet"), 0),
                                  ("loaded setting: another model is still denied", (good, "test-writer", "opus"), 2), ("empty model is not `no model`", (good, "test-writer", ""), 2),
                                  ("plain session (no UNO_TEAM_PINS): denied as before", (None,), 2), ("setting changed since the start: denied", (json.dumps({"test-writer": "opus"}),), 2),
                                  ("the file does not carry it: denied", (good, "architect"), 2), ("bad value 1", ("not json",), 2), ("bad value 2", ("[1]",), 2), ("bad value 3", ('{"test-writer": 5}',), 2)):
            check("v61 " + label, loaded(*args), want)
        agent_file("test-writer", "opus")
        check("v61 the file was changed by a later start: denied", loaded(good), 2)

        # Local AI pin in a Local AI session (ANTHROPIC_BASE_URL = UNO_LOCAL_AI_URL): the agent file carries the model,
        # so any `model` parameter is refused
        lpins = {"developer": "local:Elysium"}
        write(json.dumps({"version": 2, "members": lpins}))
        session_env(LOCAL_SESSION)
        for m in ("sonnet", "opus", "haiku", "inherit", "Elysium", "local:Elysium", ""):
            check("local_ai_pin_refuses_any_model_param: %r" % m, run_hook(pf, call("core:developer", m))[0], 2)
        check("local_ai_pin_allows_no_model", run_hook(pf, call("core:developer"))[0], 0)
        check("local_ai_pin_allows_no_model: Task tool", run_hook(pf, call("core:developer", tool="Task"))[0], 0)
        code, out = run_hook(pf, call("core:developer", "Elysium"))
        check("local_ai_pin deny reason: English", "Mu" in out and "local:Elysium" in out and "call again without model" in out, True)
        check("local_ai_pin deny reason: Thai", "เรียกอีกครั้งโดยไม่ใส่ model" in out, True)
        check("local_ai_pin: other members unchanged", run_hook(pf, call("core:architect", "haiku"))[0], 0)
        session_env({"ANTHROPIC_BASE_URL": "http://127.0.0.1:4000/", "UNO_LOCAL_AI_URL": "http://127.0.0.1:4000"})
        check("local_session_ignores_trailing_slash", run_hook(pf, call("core:developer", "sonnet"))[0], 2)

        # Local AI pin in a session that is not through Local AI (Code tab, plain claude, uno with Local AI off):
        # the call must carry the fallback alias (the agent file may still name a Local AI model)
        for label, env in (("no env", {}), ("UNO_LOCAL_AI_URL only", {"UNO_LOCAL_AI_URL": "http://127.0.0.1:4000"}),
                           ("base url only", {"ANTHROPIC_BASE_URL": "http://127.0.0.1:4000"}),
                           ("other base url", {"ANTHROPIC_BASE_URL": "https://proxy.example.org",
                                               "UNO_LOCAL_AI_URL": "http://127.0.0.1:4000"})):
            session_env(env)
            check("non_local_session_requires_fallback_alias: %s, sonnet allowed" % label,
                  run_hook(pf, call("core:developer", "sonnet"))[0], 0)
            for m in (None, "", "haiku", "opus", "inherit", "Elysium", "local:Elysium"):
                check("non_local_session_requires_fallback_alias: %s, %r denied" % (label, m),
                      run_hook(pf, call("core:developer", m))[0], 2)
        session_env({})
        code, out = run_hook(pf, call("core:developer"))
        check("non_local_session deny reason: English", "Mu" in out and "local:Elysium" in out
              and "not through Local AI" in out and "call again with model: sonnet" in out, True)
        check("non_local_session deny reason: Thai", "เรียกอีกครั้งโดยใส่ model: sonnet" in out
              and "ไม่ได้ผ่าน Local AI" in out, True)
        write(json.dumps({"version": 2, "members": lpins, "local_fallback": "haiku"}))
        check("non_local_session_requires_fallback_alias: haiku fallback allows haiku", run_hook(pf, call("core:developer", "haiku"))[0], 0)
        check("non_local_session_requires_fallback_alias: haiku fallback denies sonnet", run_hook(pf, call("core:developer", "sonnet"))[0], 2)
        write(json.dumps({"version": 2, "members": lpins, "local_fallback": "inherit"}))
        for m in ("sonnet", "opus", "haiku"):
            check("non_local_session_inherit_fallback_allows_any_alias: %s" % m, run_hook(pf, call("core:developer", m))[0], 0)
        for m in (None, "", "inherit", "Elysium", "Sonnet"):
            check("non_local_session_inherit_fallback_denies: %r" % (m,), run_hook(pf, call("core:developer", m))[0], 2)
        code, out = run_hook(pf, call("core:developer"))
        check("non_local_session inherit deny reason names the three aliases",
              "sonnet, opus or haiku" in out, True)
        session_env(LOCAL_SESSION)
        check("local session with inherit fallback still refuses any model", run_hook(pf, call("core:developer", "sonnet"))[0], 2)
        check("local session with inherit fallback allows no model", run_hook(pf, call("core:developer"))[0], 0)
        check("decide keeps its two-argument form for alias pins", gm.decide(call("core:architect", "opus"), {"architect": "opus"}), (True, ""))
        session_env({})
        write(json.dumps({"version": 1, "members": pins}))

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
            got = ld(pf)
            check("bad_files_mean_auto: %s" % label, got, ({}, True))
            check("bad_files_mean_auto: %s allows the call" % label, run_hook(pf, call("core:architect", "haiku"))[0], 0)
        write('{"version":1,"members":{"architect":"opus","nobody":"opus","developer":"gpt","doc-writer":3,"test-writer":null}}')
        check("bad entries are dropped one by one, no error", ld(pf), ({"architect": "opus"}, False))
        write("")
        check("empty file = no pins, no error", ld(pf), ({}, False))
        write("  \n")
        check("blank file = no pins, no error", ld(pf), ({}, False))
        check("missing file = no pins, no error", ld(os.path.join(tmp, "absent.json")), ({}, False))
        check("directory instead of file = error flag", ld(tmp), ({}, True))
        write('{"version":1,"members":{}}')
        check("empty members map", ld(pf), ({}, False))

        # hook errors allow
        write(json.dumps({"version": 1, "members": pins}))
        check("hook_errors_allow: garbage stdin", run_hook(pf, None, raw="not json")[0], 0)
        check("hook_errors_allow: tool_input is a string", run_hook(pf, {"tool_name": "Agent", "tool_input": "x"})[0], 0)
        check("model is a number is denied", run_hook(pf, call("core:architect", 5))[0], 2)
        check("hook_errors_allow: subagent_type is a number",
              run_hook(pf, {"tool_name": "Agent", "tool_input": {"subagent_type": 7}})[0], 0)

        # expected_model order: owner alias pin > agent file model > CLAUDE_CODE_SUBAGENT_MODEL > "" (Uno's model)
        env_keys = [k for k in os.environ if k.startswith("ANTHROPIC_DEFAULT_") or k == "CLAUDE_CODE_SUBAGENT_MODEL"]
        saved = {k: os.environ.pop(k) for k in env_keys}
        saved_dir = tt.AGENTS_DIR
        agents = os.path.join(tmp, "agents")
        os.makedirs(agents)
        with open(os.path.join(agents, "developer.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nname: developer\nmodel: qwen3-coder:30b\n---\nbody\n")
        try:
            check("shipped_developer_has_no_file_model", tt.pinned_model("developer"), "")
            check("expected_model_prefers_the_pin: alias", tt.expected_model("core:architect", {"architect": "haiku"}), "haiku")
            check("expected_model: inherit means Uno's model", tt.expected_model("core:architect", {"architect": "inherit"}), "")
            os.environ["ANTHROPIC_DEFAULT_SONNET_MODEL"] = "qwen3-coder:30b"
            check("expected_model: alias goes through env", tt.expected_model("core:developer", {"developer": "sonnet"}), "qwen3-coder:30b")
            os.environ["CLAUDE_CODE_SUBAGENT_MODEL"] = "claude-haiku-5-5"
            check("pins_beat_the_env: alias", tt.expected_model("core:architect", {"architect": "opus"}), "opus")
            check("pins_beat_the_env: alias through ANTHROPIC_DEFAULT", tt.expected_model("core:developer", {"developer": "sonnet"}), "qwen3-coder:30b")
            check("env_applies_when_no_pin_and_no_file_model", tt.expected_model("core:architect", {}), "claude-haiku-5-5")
            check("env_applies_to_an_inherit_pin_without_a_file_model", tt.expected_model("core:architect", {"architect": "inherit"}), "claude-haiku-5-5")
            tt.AGENTS_DIR = agents
            check("file_model_beats_the_env", tt.expected_model("core:developer", {}), "qwen3-coder:30b")
            check("inherit_pin_skips_the_owner_step_and_falls_to_file_model", tt.expected_model("core:developer", {"developer": "inherit"}), "qwen3-coder:30b")
            check("alias_pin_beats_file_model_and_env", tt.expected_model("core:developer", {"developer": "opus"}), "opus")
            os.environ.pop("CLAUDE_CODE_SUBAGENT_MODEL")
            check("expected_model: no pin keeps the file model", tt.expected_model("core:developer", {}), "qwen3-coder:30b")
            tt.AGENTS_DIR = saved_dir
            check("expected_model: no pin, no file model, no env is Uno's model", tt.expected_model("core:developer", {}), "")
            check("expected_model: non-core stays empty", tt.expected_model("superpowers:x", {"x": "opus"}), "")

            # Local AI pin: up -> the Local AI name, down -> the fallback (alias through env), no/bad state -> ""
            os.environ.pop("ANTHROPIC_DEFAULT_SONNET_MODEL", None)
            st = os.path.join(tmp, "local-ai-state.json")

            def state(doc):
                with open(st, "w", encoding="utf-8") as fh:
                    fh.write(doc if isinstance(doc, str) else json.dumps(doc))

            lp = {"developer": "local:Elysium"}
            em = lambda fb="sonnet": tt.expected_model("core:developer", lp, fb, st)
            models = [{"name": "Elysium", "model": "qwen4:35b-a3b", "tools": True}]
            state({"version": 1, "up": True, "models": models, "context_tokens": 65536, "checked": "2026-12-17T00:00:00Z"})
            check("expected_model_follows_state_up_and_down: up", em(), "Elysium")
            check("expected_model_follows_state_up_and_down: up ignores fallback", em("haiku"), "Elysium")
            state({"version": 1, "up": False, "models": [], "context_tokens": 65536, "checked": "2026-12-17T00:00:00Z"})
            check("expected_model_follows_state_up_and_down: down -> fallback", em(), "sonnet")
            check("expected_model_follows_state_up_and_down: down -> haiku", em("haiku"), "haiku")
            os.environ["ANTHROPIC_DEFAULT_SONNET_MODEL"] = "claude-sonnet-5-5"
            check("expected_model_follows_state_up_and_down: down alias through env", em(), "claude-sonnet-5-5")
            os.environ.pop("ANTHROPIC_DEFAULT_SONNET_MODEL")
            check("expected_model_follows_state_up_and_down: down, inherit fallback is Uno's model", em("inherit"), "")
            os.environ["CLAUDE_CODE_SUBAGENT_MODEL"] = "claude-haiku-5-5"
            check("expected_model: down, inherit fallback follows CLAUDE_CODE_SUBAGENT_MODEL", em("inherit"), "claude-haiku-5-5")
            os.environ.pop("CLAUDE_CODE_SUBAGENT_MODEL")
            os.remove(st)
            check("expected_model_without_state_is_empty: missing", em(), "")
            for label, doc in (("garbage", "{nope"), ("array", "[]"), ("up not bool", {"version": 1, "up": "yes"}),
                               ("no up", {"version": 1})):
                state(doc)
                check("expected_model_without_state_is_empty: %s" % label, em(), "")
            state({"version": 1, "up": True, "models": []})
            check("expected_model: state is not read for an alias pin",
                  tt.expected_model("core:architect", {"architect": "haiku"}, "sonnet", st), "haiku")
            check("expected_model: default state path is under the passwd home",
                  tt.local_ai_state_path(), pwd.getpwuid(os.getuid()).pw_dir + "/UNO/data/local-ai-state.json")
        finally:
            tt.AGENTS_DIR = saved_dir
            for k in ("ANTHROPIC_DEFAULT_SONNET_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL"):
                os.environ.pop(k, None)
            os.environ.update(saved)

        # a newer-version file (> 2) is read-only for this reader: no pins, error flag
        write('{"version":3,"members":{"architect":"opus"}}')
        check("newer_version_file_reads_as_no_pins_with_flag", ld(pf), ({}, True))
        check("newer_version_file_allows_the_call", run_hook(pf, call("core:architect", "haiku"))[0], 0)
        write('{"version":"1","members":{"architect":"opus"}}')
        check("non_numeric_version_is_not_1", ld(pf), ({}, True))
        write('{"version":true,"members":{"architect":"opus"}}')
        check("bool_version_is_refused", ld(pf), ({}, True))
        write('{"version":1,"members":{"architect":"opus"}}')
        check("version 1 reads normally", ld(pf), ({"architect": "opus"}, False))
        write('{"version":2,"members":{"architect":"opus"}}')
        check("version 2 reads normally", ld(pf), ({"architect": "opus"}, False))

        # v2: reads, v1 files read as before, Local AI pins, fallback, context_tokens
        write('{"version":1,"members":{"architect":"opus","developer":"inherit"}}')
        check("v1_file_reads_and_writes_back_as_v2: v1 reads", tm.load(pf),
              tm.TeamModels({"architect": "opus", "developer": "inherit"}, "sonnet", 65536, False))
        check("v1 file: fallback defaults to sonnet", tm.load(pf).fallback, "sonnet")
        write(json.dumps({"version": 2, "members": {"developer": "local:Elysium", "architect": "local:Genesis"}}))
        check("local_ai_value_is_accepted_and_canonical", tm.load(pf).members,
              {"developer": "local:Elysium", "architect": "local:Genesis"})
        for name in ("Transcendence", "Aether", "qwen3.5:35b-a3b", "a/b_c-d.e:f", "notclaude", "a" * 100,
                     "opus2", "sonnet-local", "haiku.x", "my-opus"):
            write(json.dumps({"version": 2, "members": {"developer": "local:" + name}}))
            check("local name accepted: %s" % name[:20], tm.load(pf).members, {"developer": "local:" + name})
        bad_locals = ["local:opus", "local:Sonnet", "local:HAIKU", "local:sonnet", "local:", "local:claude", "local:Claude-opus", "local:CLAUDE", "local:a b", 'local:a"b',
                      "local:\u00e9", "local:a;b", "Local:Genesis", "local:" + "a" * 101, "local:a\n"]
        for v in bad_locals:
            write(json.dumps({"version": 2, "members": {"developer": v, "architect": "local:Aether"}}))
            check("local_ai_claude_prefix_and_bad_chars_refused: %r" % v[:20], ld(pf), ({"architect": "local:Aether"}, False))
        write(json.dumps({"version": 2, "members": {}}))
        check("fallback_defaults_to_sonnet_and_edits: default", tm.load(pf).fallback, "sonnet")
        for v in ("sonnet", "opus", "haiku", "inherit"):
            write(json.dumps({"version": 2, "local_fallback": v, "members": {}}))
            check("fallback_defaults_to_sonnet_and_edits: %s" % v, tm.load(pf).fallback, v)
        for v in ("gpt", "auto", 7, None, "local:Genesis", "Sonnet"):
            write(json.dumps({"version": 2, "local_fallback": v, "members": {"architect": "opus"}}))
            r = tm.load(pf)
            check("bad fallback %r ignored, rest kept" % (v,), (r.fallback, r.members, r.error), ("sonnet", {"architect": "opus"}, False))
        check("context_tokens default", tm.load(pf).context_tokens, 65536)
        for v, want in ((32768, 32768), (16384, 16384), (262144, 262144), (16383, 65536), (262145, 65536),
                        ("32768", 65536), (1.5, 65536), (True, 65536), (None, 65536), (-5, 65536)):
            write(json.dumps({"version": 2, "context_tokens": v, "members": {"architect": "opus"}}))
            r = tm.load(pf)
            check("context_tokens %r -> %r, rest kept" % (v, want), (r.context_tokens, r.members, r.error), (want, {"architect": "opus"}, False))
        write('{"version":2,"context_tokens":1e5,"members":{}}')
        check("context_tokens float-form is ignored", tm.load(pf).context_tokens, 65536)
        for label, text in (("absent", None), ("blank", ""), ("wrong shape", "[]"), ("newer", '{"version":3,"members":{}}')):
            path = os.path.join(tmp, "absent.json") if text is None else pf
            if text is not None:
                write(text)
            r = tm.load(path)
            check("defaults on %s file" % label, (r.fallback, r.context_tokens), ("sonnet", 65536))
        check("load returns a record with the four fields", tm.TeamModels._fields, ("members", "fallback", "context_tokens", "error"))

        # load never raises, even on a pathological file
        write("[" * 200000 + "]" * 200000)
        check("load_survives_deeply_nested_json", ld(pf), ({}, True))
        write('{"members":' + "[" * 100000)
        check("load_survives_deeply_nested_garbage", ld(pf), ({}, True))

        # the file Rust wrote
        check("rust_written_file_reads_the_same", ld(FIXTURE),
              ({"security-reviewer": "opus", "test-writer": "sonnet"}, False))
        check("rust_written_v2_reads_the_same: fallback and tokens", (tm.load(FIXTURE).fallback, tm.load(FIXTURE).context_tokens), ("sonnet", 65536))

        # CLI
        write(json.dumps({"version": 1, "members": {"architect": "opus"}}))
        # CLI reads the passwd home; fake it with a wrapper that patches default_path
        wrap = ("import sys,runpy,importlib.util as u;sys.argv=['t']+sys.argv[1:];"
                "s=u.spec_from_file_location('team_models',%r);m=u.module_from_spec(s);s.loader.exec_module(m);"
                "m.default_path=lambda:%r;sys.modules['team_models']=m;sys.exit(m.main(sys.argv))" % (SCRIPT, pf))
        cli = lambda a: subprocess.run([sys.executable, "-c", wrap] + a, capture_output=True, text=True).stdout.strip()
        check("cli prints the pin", cli(["architect"]), "opus")
        check("cli_prints_auto_for_unpinned", cli(["developer"]), "auto")
        write(json.dumps({"version": 2, "local_fallback": "haiku", "context_tokens": 32768,
                          "members": {"architect": "opus", "developer": "local:Elysium"}}))
        check("cli_prints_local_ai_and_fallback: local", cli(["developer"]), "local")
        check("cli_prints_local_ai_and_fallback: alias still printed", cli(["architect"]), "opus")
        check("cli_prints_local_ai_and_fallback: --fallback", cli(["--fallback"]), "haiku")
        check("cli --context-tokens", cli(["--context-tokens"]), "32768")
        session_env(LOCAL_SESSION)
        check("cli_session_says_local_ai_or_claude: local-ai", cli(["--session"]), "local-ai")
        session_env({"ANTHROPIC_BASE_URL": "https://proxy.example.org", "UNO_LOCAL_AI_URL": "http://127.0.0.1:4000"})
        check("cli_session_says_local_ai_or_claude: other base url", cli(["--session"]), "claude")
        session_env({})
        check("cli_session_says_local_ai_or_claude: no env", cli(["--session"]), "claude")
        write("[]")
        check("cli: wrong shape, id is auto", cli(["architect"]), "auto")
        check("cli: wrong shape, fallback sonnet", cli(["--fallback"]), "sonnet")
        check("cli: wrong shape, tokens 65536", cli(["--context-tokens"]), "65536")
        write(json.dumps({"version": 1, "members": {"architect": "opus"}}))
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
