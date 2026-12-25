#!/usr/bin/env python3
"""Tests for plugins/core/hooks/trace_tokens.py. Run: python3 tests/test_trace_tokens.py (exit 0 = pass).

Uses a throwaway project folder and made-up transcripts; nothing outside the temp folder is touched.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "plugins", "core", "hooks", "trace_tokens.py")
results = []


def check(label, got, want):
    results.append((label, got == want, got, want))


def run(proj, event, raw=None, hook=HOOK, env_extra=None):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SUBAGENT_MODEL" and not k.startswith("ANTHROPIC_DEFAULT_")}
    env.update(CLAUDE_PROJECT_DIR=proj, **(env_extra or {}))
    r = subprocess.run([sys.executable, hook], input=raw if raw is not None else json.dumps(event),
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def msg(mid, i, o, cr, cw, model="claude-x", text="SECRET PROMPT"):
    return json.dumps({"type": "assistant", "message": {"id": mid, "model": model, "content": [{"type": "text", "text": text}],
                       "usage": {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": cr,
                                 "cache_creation_input_tokens": cw}}}) + "\n"


def plugin_copy(tmp, agents):
    """A throwaway plugin: the hook in hooks/ and the given agents/<name>.md files. Returns the hook path."""
    hooks, ag = os.path.join(tmp, "plug", "hooks"), os.path.join(tmp, "plug", "agents")
    os.makedirs(hooks)
    os.makedirs(ag)
    shutil.copy(HOOK, hooks)
    for name, text in agents.items():
        open(os.path.join(ag, name + ".md"), "w").write(text)
    return os.path.join(hooks, "trace_tokens.py")


def log_rows(proj):
    p = os.path.join(proj, ".uno", "tokens.log")
    return [json.loads(x) for x in open(p).read().splitlines()] if os.path.exists(p) else []


def main():
    with tempfile.TemporaryDirectory() as tmp:
        proj = os.path.join(tmp, "p")
        os.makedirs(os.path.join(proj, ".uno"))
        tr = os.path.join(tmp, "t.jsonl")
        ev = {"session_id": "s1", "hook_event_name": "Stop", "transcript_path": tr, "cwd": proj}
        with open(tr, "w") as f:
            f.write(msg("m1", 10, 5, 100, 20) + msg("m1", 10, 9, 100, 20) + msg("m2", 1, 2, 3, 4) + "not json\n")
        check("exit 0, silent", run(proj, ev), (0, ""))
        rows = log_rows(proj)
        check("one line", len(rows), 1)
        r = rows[0]
        check("a repeated message counts once (largest value)", (r["input"], r["output"], r["cache_read"], r["cache_write"]), (11, 11, 103, 24))
        check("member and model", (r["name"], r["model"], r["action"], r["session"]), ("uno", "claude-x", "tokens", "s1"))
        check("no content in the log", "SECRET" in open(os.path.join(proj, ".uno", "tokens.log")).read(), False)
        check("no path in the position file", tmp in open(os.path.join(proj, ".uno", "tokens_pos.json")).read(), False)

        run(proj, ev)
        check("a second run with nothing new adds nothing", len(log_rows(proj)), 1)

        with open(tr, "a") as f:
            f.write(msg("m2", 1, 2, 3, 4) + msg("m3", 7, 0, 0, 0))
        run(proj, ev)
        rows = log_rows(proj)
        check("only the new message is added; an id from the last window is not counted again", [(x["input"], x["output"]) for x in rows[1:]], [(7, 0)])

        with open(tr, "a") as f:
            f.write(msg("m4", 1, 1, 1, 1)[:40])
        run(proj, ev)
        check("a half-written last line waits", len(log_rows(proj)), 2)

        with open(tr, "w") as f:
            f.write(msg("n1", 2, 2, 2, 2))
        run(proj, ev)
        check("a shorter file is read from the start", len(log_rows(proj)), 3)

        sub = os.path.join(tmp, "a.jsonl")
        open(sub, "w").write(msg("a1", 3, 4, 5, 6, model="claude-y"))
        sev = {"session_id": "s1", "hook_event_name": "SubagentStop", "agent_id": "ag1", "agent_type": "core:doc-writer",
               "agent_transcript_path": sub, "cwd": proj}
        run(proj, sev)
        last = log_rows(proj)[-1]
        check("subagent line names the agent type", (last["name"], last["model"], last["input"]), ("core:doc-writer", "claude-y", 3))
        check("subagent without a transcript path records nothing", (run(proj, dict(sev, agent_transcript_path=None)), len(log_rows(proj))), ((0, ""), 4))

        check("no usage numbers: nothing recorded", (open(sub, "w").write(json.dumps({"type": "assistant", "message": {"id": "z"}}) + "\n"), run(proj, dict(sev, agent_id="ag2")), len(log_rows(proj)))[1:], ((0, ""), 4))
        check("bad session id", (run(proj, dict(ev, session_id="../x")), len(log_rows(proj))), ((0, ""), 4))
        check("garbage input still exits 0", run(proj, None, raw="{{{"), (0, ""))
        plain = os.path.join(tmp, "plain")
        os.makedirs(plain)
        check("not onboarded: nothing written", (run(plain, dict(ev, cwd=plain)), os.listdir(plain)), ((0, ""), []))

        # v0.5.47: each line also records the model the member should use ("expected")
        hook = plugin_copy(tmp, {"developer": "---\nname: developer\nmodel: qwen3-coder:30b\n---\nbody\n",
                                 "doc-writer": "---\nname: doc-writer\n---\nmodel: opus in body only\n",
                                 "test-writer": "---\nname: test-writer\nmodel: \"inherit\"\n---\n",
                                 "architect": "---\nname: architect\nmodel: 'opus'\n---\n"})
        p2 = os.path.join(tmp, "p2")
        os.makedirs(os.path.join(p2, ".uno"))

        def exp(agent_type, n=[0], env_extra=None):
            n[0] += 1
            f = os.path.join(tmp, "e%d.jsonl" % n[0])
            open(f, "w").write(msg("e%d" % n[0], 1, 1, 1, 1))
            run(p2, {"session_id": "s9", "hook_event_name": "SubagentStop", "agent_id": "x%d" % n[0], "agent_type": agent_type,
                     "agent_transcript_path": f, "cwd": p2}, hook=hook, env_extra=env_extra)
            row = log_rows(p2)[-1]
            return row.get("expected", "<missing>") if row["name"] == agent_type else "<no line>"

        check("expected from frontmatter", exp("core:developer"), "qwen3-coder:30b")
        check("model: outside frontmatter is ignored", exp("core:doc-writer"), "")
        check("inherit counts as none", exp("core:test-writer"), "")
        check("quotes are stripped", exp("core:architect"), "opus")
        check("agent from another plugin", exp("superpowers:code-reviewer"), "")
        check("no agent file", exp("core:missing"), "")
        check("path traversal is refused", exp("core:..x"), "")
        check("CLAUDE_CODE_SUBAGENT_MODEL is the expectation of an unpinned member",
              exp("core:doc-writer", env_extra={"CLAUDE_CODE_SUBAGENT_MODEL": "claude-haiku-5-5"}), "claude-haiku-5-5")
        check("an agent file pin wins over CLAUDE_CODE_SUBAGENT_MODEL (frontmatter beats the env)",
              exp("core:developer", env_extra={"CLAUDE_CODE_SUBAGENT_MODEL": "claude-haiku-5-5"}), "qwen3-coder:30b")
        check("an alias pin resolves through ANTHROPIC_DEFAULT_<ALIAS>_MODEL",
              exp("core:architect", env_extra={"ANTHROPIC_DEFAULT_OPUS_MODEL": "qwen3-coder:30b"}), "qwen3-coder:30b")
        check("other plugins stay empty even with CLAUDE_CODE_SUBAGENT_MODEL",
              exp("superpowers:x", env_extra={"CLAUDE_CODE_SUBAGENT_MODEL": "claude-haiku-5-5"}), "")
        ut = os.path.join(tmp, "u9.jsonl")
        open(ut, "w").write(msg("u9", 1, 1, 1, 1))
        run(p2, {"session_id": "s9", "hook_event_name": "Stop", "transcript_path": ut, "cwd": p2}, hook=hook)
        # v0.5.65: the task of the branch and the plugin version, to compare tokens per task and per release
        import subprocess as sp
        for c in (["init", "-q", "-b", "fix/T12-chat"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x"]):
            sp.run(["git", "-C", p2, *c], check=True)
        exp("core:developer")
        got = log_rows(p2)[-1]
        released = json.load(open(os.path.join(ROOT, "plugins", "core", ".claude-plugin", "plugin.json")))["version"]
        ut2 = os.path.join(tmp, "u10.jsonl")
        open(ut2, "w").write(msg("u10", 1, 1, 1, 1))
        run(p2, {"session_id": "s10", "hook_event_name": "Stop", "transcript_path": ut2, "cwd": p2})
        check("task and version are recorded", (log_rows(p2)[-1]["task"], log_rows(p2)[-1]["version"]), ("T12", released))
        check("a plugin copy without the helper still records", got["name"], "core:developer")
        check("uno line has expected empty", log_rows(p2)[-1].get("expected", "<missing>"), "")

    bad = [x for x in results if not x[1]]
    for label, ok, got, want in results:
        if not ok:
            print("FAIL", label, "got", got, "want", want)
    print("UNO trace_tokens tests: %d/%d passed" % (len(results) - len(bad), len(results)))
    sys.exit(1 if bad else 0)


main()
