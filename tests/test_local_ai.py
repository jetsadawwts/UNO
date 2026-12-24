#!/usr/bin/env python3
"""Tests for the Local AI launcher (v0.5.55): scripts/local_ai.py.
Run: python3 tests/test_local_ai.py (exit 0 = pass).

Every path is injected: a temp home holds UNO/data, UNO/litellm/master.key and .claude/plugins/installed_plugins.json,
and a temp plugin copy holds the agent files. LiteLLM is a local http.server stub that checks the master-key header.
The real home is never read or written.
"""
import contextlib
import http.server
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(ROOT, "plugins", "core")
SCRIPT = os.path.join(CORE, "scripts", "local_ai.py")
KEY = "sk-uno-test-9f3c1b7e5d"
AGENT_IDS = ("architect", "codebase-explorer", "data-engineer", "developer", "devops-engineer",
             "doc-writer", "incident-scribe", "intake-triager", "release-manager",
             "security-reviewer", "test-writer", "ui-designer")
results = []
ALL_STDERR = []
ERROR_WARNING = "⚠ Local AI ขัดข้อง สมาชิก Local AI ใช้โมเดลเดิมของตัวเอง / Local AI error; Local AI members use their original model"


def check(label, got, want):
    results.append((label, got == want, got, want))


def load_module(name, path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


la = load_module("local_ai", SCRIPT)

MODEL_INFO = {"data": [
    {"model_name": "Elysium", "litellm_params": {"model": "ollama_chat/qwen4:35b-a3b"},
     "model_info": {"supports_function_calling": True}},
    {"model_name": "Genesis", "litellm_params": {"model": "ollama/deepseek-r1:32b"},
     "model_info": {"supports_function_calling": False}},
    {"model_name": "Aether", "litellm_params": {"model": "ollama_chat/llama3.3:70b"}, "model_info": {}},
    {"model_name": "claude-sonnet-5-5", "litellm_params": {"model": "anthropic/claude-sonnet-5-5"},
     "model_info": {"supports_function_calling": True}},
    {"model_name": "CLAUDE-x", "litellm_params": {"model": "anthropic/x"}, "model_info": {}},
    {"model_name": "Sonnet", "litellm_params": {"model": "ollama_chat/qwen4:35b-a3b"},
     "model_info": {"supports_function_calling": True}},
    {"model_name": "haiku", "litellm_params": {"model": "ollama_chat/qwen4:35b-a3b"}, "model_info": {}},
    {"model_name": "Transcendence", "litellm_params": {"model": "gemma4:26b"},
     "model_info": {"supports_function_calling": True}},
]}
WANT_MODELS = [
    {"name": "Aether", "model": "llama3.3:70b", "tools": False},
    {"name": "Elysium", "model": "qwen4:35b-a3b", "tools": True},
    {"name": "Genesis", "model": "deepseek-r1:32b", "tools": False},
    {"name": "Transcendence", "model": "gemma4:26b", "tools": True},
]


class Stub:
    """A LiteLLM stand-in. 401 without the right x-litellm-api-key header."""

    def __init__(self):
        self.health = (200, "application/json", b'"I\'m alive!"')
        self.info = MODEL_INFO
        self.seen = []  # (path, header value)
        stub = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                stub.seen.append((self.path, self.headers.get("x-litellm-api-key")))
                if self.headers.get("x-litellm-api-key") != "Bearer " + KEY:
                    return self._send(401, "application/json", b'{"error":"auth"}')
                if self.path == "/health/liveliness":
                    return self._send(*stub.health)
                if self.path == "/model/info":
                    return self._send(200, "application/json", json.dumps(stub.info).encode())
                if self.path == "/redirected":
                    return self._send(200, "application/json", b"{}")
                self._send(404, "text/plain", b"nope")

            def _send(self, code, ctype, body, extra=None):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

        self.H = H
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def dead_url():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return "http://127.0.0.1:%d" % port


def make_home(tmp, pins=None, fallback=None, context_tokens=None, version="0.5.55", key=KEY):
    home = os.path.join(tmp, "home")
    plugin = os.path.join(tmp, "plugin-cache", "core", version)
    os.makedirs(os.path.join(home, "UNO", "data"))
    os.makedirs(os.path.join(home, "UNO", "litellm"))
    os.makedirs(os.path.join(home, ".claude", "plugins"))
    write_pins(home, pins, fallback, context_tokens)
    if key is not None:
        kp = os.path.join(home, "UNO", "litellm", "master.key")
        with open(kp, "w") as fh:
            fh.write(key + "\n")
        os.chmod(kp, 0o600)
    install_plugin(home, plugin, version)
    return home, plugin


def write_pins(home, pins, fallback=None, context_tokens=None):
    doc = {"version": 2, "members": pins or {}}
    if fallback:
        doc["local_fallback"] = fallback
    if context_tokens:
        doc["context_tokens"] = context_tokens
    with open(os.path.join(home, "UNO", "data", "team-models.json"), "w") as fh:
        json.dump(doc, fh)


def install_plugin(home, plugin, version, overrides=None):
    """Copy the repo's agent files into `plugin` (with per-id text overrides) and point installed_plugins.json at it."""
    os.makedirs(os.path.join(plugin, "agents"), exist_ok=True)
    os.makedirs(os.path.join(plugin, ".claude-plugin"), exist_ok=True)
    with open(os.path.join(plugin, ".claude-plugin", "plugin.json"), "w") as fh:
        json.dump({"name": "core", "version": version}, fh)
    for aid in AGENT_IDS:
        with open(os.path.join(CORE, "agents", aid + ".md"), "rb") as fh:
            data = fh.read()
        if overrides and aid in overrides:
            data = overrides[aid]
        with open(os.path.join(plugin, "agents", aid + ".md"), "wb") as fh:
            fh.write(data)
    with open(os.path.join(home, ".claude", "plugins", "installed_plugins.json"), "w") as fh:
        json.dump({"version": 2, "plugins": {"core@uno": [{"scope": "user", "installPath": plugin,
                                                           "version": version}]}}, fh)


def with_model(aid, value):
    """The repo's agent file with `model: <value>` added after the tools: line (an 'original' model line)."""
    with open(os.path.join(CORE, "agents", aid + ".md"), "rb") as fh:
        data = fh.read()
    return re.sub(rb"(?m)^(tools:.*\n)", lambda m: m.group(1) + b"model: " + value.encode() + b"\n", data, count=1)


def snapshot(plugin):
    out = {}
    for aid in AGENT_IDS:
        with open(os.path.join(plugin, "agents", aid + ".md"), "rb") as fh:
            out[aid] = fh.read()
    return out


def fm_model(plugin, aid):
    """The model: value in the agent's frontmatter, or None."""
    with open(os.path.join(plugin, "agents", aid + ".md"), encoding="utf-8") as fh:
        text = fh.read()
    fm = text.split("---\n")[1]
    vals = [l[len("model:"):].strip() for l in fm.splitlines() if l.startswith("model:")]
    return vals[0] if len(vals) == 1 else (None if not vals else vals)


def without_model(data):
    return re.sub(rb"(?m)^model:.*\n", b"", data, count=1)


def launch(env, home):
    """launch_all without the UNO_TEAM_PINS line: what Local AI itself exports ("" = down or off)."""
    out, err = launch_all(env, home)
    return "\n".join(l for l in out.splitlines() if not l.startswith("export UNO_TEAM_PINS=")), err


def launch_all(env, home):
    """local_ai.launch in-process -> (stdout, stderr text)."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        out = la.launch(env, home)
    ALL_STDERR.append(err.getvalue())
    return out, err.getvalue()


def state(home):
    with open(os.path.join(home, "UNO", "data", "local-ai-state.json"), encoding="utf-8") as fh:
        return json.load(fh)


def state_text(home):
    p = os.path.join(home, "UNO", "data", "local-ai-state.json")
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def exports(url, ctx=65536):
    return ("export ANTHROPIC_BASE_URL=%s\n"
            "export ANTHROPIC_CUSTOM_HEADERS='x-litellm-api-key: Bearer %s'\n"
            "export CLAUDE_CODE_MAX_CONTEXT_TOKENS=%d" % (url, KEY, ctx))


def pins_line(**pins):
    return "export UNO_TEAM_PINS=" + shlex.quote(json.dumps({k.replace("_", "-"): v for k, v in pins.items()}, sort_keys=True))


def test_settings_models_are_applied_at_start(tmp):
    """v0.5.61: the owner sets a model once, in Settings; `uno` writes it into the agent files and says so to the hook."""
    pins = {"codebase-explorer": "opus", "doc-writer": "haiku", "developer": "inherit"}
    home, plugin = make_home(tmp, pins=pins)
    before = snapshot(plugin)
    want = pins_line(codebase_explorer="opus", doc_writer="haiku")
    for env in ({}, {"UNO_LOCAL_AI_URL": "  "}):
        out, err = launch_all(env, home)
        check("settings %r: only the pins are exported" % env, (out, err), (want, ""))
        check("settings %r: files" % env, [fm_model(plugin, a) for a in ("codebase-explorer", "doc-writer", "developer", "architect")], ["opus", "haiku", None, None])
    check("settings: nothing but the model line changes", without_model(snapshot(plugin)["doc-writer"]), before["doc-writer"])
    check("settings: no Local AI state is written", state_text(home), "")
    write_pins(home, {"codebase-explorer": "sonnet"})
    check("settings: a change is applied at the next start", (launch_all({}, home)[0], fm_model(plugin, "codebase-explorer"), fm_model(plugin, "doc-writer")),
          (pins_line(codebase_explorer="sonnet"), "sonnet", None))
    write_pins(home, {})
    check("settings: back to Auto restores the file", (launch_all({}, home)[0], snapshot(plugin) == before), ("", True))
    # Local AI down: the fallback is what the files carry, so it is named too
    write_pins(home, {"developer": "local:Elysium", "architect": "opus"}, fallback="haiku")
    out, err = launch_all({"UNO_LOCAL_AI_URL": dead_url()}, home)
    check("settings, Local AI down", (out, fm_model(plugin, "developer"), fm_model(plugin, "architect")), (pins_line(architect="opus", developer="haiku"), "haiku", "opus"))
    # a member whose file cannot be used is not named as loaded
    write_pins(home, {"architect": "opus", "developer": "opus"})
    os.remove(os.path.join(plugin, "agents", "architect.md"))
    check("settings: a missing file is not claimed", launch_all({}, home)[0], pins_line(developer="opus"))
    os.chmod(os.path.join(plugin, "agents"), 0o500)
    try:
        write_pins(home, {"developer": "sonnet"})
        if os.geteuid() != 0:
            check("settings: files cannot be written -> nothing claimed", launch_all({}, home)[0], "")
    finally:
        os.chmod(os.path.join(plugin, "agents"), 0o700)


def test_up_writes_state_models_and_frontmatter(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium", "architect": "opus"}, context_tokens=32768)
        before = snapshot(plugin)
        out, err = launch_all({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("up: stdout exports url, header, context and the loaded pins", out, exports(stub.url, 32768) + "\n" + pins_line(architect="opus"))
        check("up: no warning", err, "")
        st = state(home)
        check("up: state version/up", (st.get("version"), st.get("up")), (1, True))
        check("up: state models sorted, prefixes stripped, claude dropped", st.get("models"), WANT_MODELS)
        check("up: state context_tokens", st.get("context_tokens"), 32768)
        check("up: checked is UTC ISO seconds", bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", st.get("checked", ""))), True)
        mode = stat.S_IMODE(os.stat(os.path.join(home, "UNO", "data", "local-ai-state.json")).st_mode)
        check("up: state file mode 0600", oct(mode), oct(0o600))
        check("up: state holds no key", KEY in state_text(home), False)
        check("up: developer gets model: Elysium", fm_model(plugin, "developer"), "Elysium")
        check("up: architect gets the model set in Settings (v0.5.61)", fm_model(plugin, "architect"), "opus")
        after = snapshot(plugin)
        check("up: only the pinned members changed", [a for a in AGENT_IDS if before[a] != after[a]], ["architect", "developer"])
        check("up: header sent on both endpoints",
              sorted(set(stub.seen)), [("/health/liveliness", "Bearer " + KEY), ("/model/info", "Bearer " + KEY)])
        # URL with shell-special characters is quoted for eval
        check("exports quote the url", la.export_lines("http://h:1/a b", KEY, 65536).splitlines()[0],
              "export ANTHROPIC_BASE_URL='http://h:1/a b'")
        # probe directly: at most 50, sorted
        stub.info = {"data": [{"model_name": "m%02d" % i, "litellm_params": {"model": "ollama/x%d" % i},
                               "model_info": {"supports_function_calling": True}} for i in range(60, 0, -1)]}
        up, models = la.probe(stub.url, key=KEY)
        check("probe caps at 50 models", (up, len(models)), (True, 50))
        check("probe sorts by name", [m["name"] for m in models][:2], ["m01", "m02"])
        stub.info = {"data": "nope"}
        check("probe: bad model/info shape -> up, no models", la.probe(stub.url, key=KEY), (True, []))
        # injectable opener
        calls = []

        class Resp:
            status = 200

            def __init__(self, body):
                self.body = body

            def read(self, n=-1):
                return self.body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout):
            calls.append((req.full_url, req.get_header("X-litellm-api-key"), timeout))
            return Resp(b'"ok"' if req.full_url.endswith("/liveliness") else json.dumps(MODEL_INFO).encode())

        check("probe with injected opener", la.probe("http://x:4000/", timeout=1.5, key=KEY, opener=opener),
              (True, WANT_MODELS))
        check("probe opener saw header, timeout, trailing / dropped", calls[0],
              ("http://x:4000/health/liveliness", "Bearer " + KEY, 1.5))
    finally:
        stub.close()


def test_down_writes_fallback_and_warns(tmp):
    home, plugin = make_home(tmp, pins={"developer": "local:Elysium", "test-writer": "local:Transcendence"},
                             fallback="opus")
    out, err = launch({"UNO_LOCAL_AI_URL": dead_url()}, home)
    check("down: stdout empty", out, "")
    check("down: warning names the fallback", err.strip(),
          "⚠ Local AI ใช้ไม่ได้ สมาชิก Local AI ใช้ opus / Local AI unavailable; Local AI members use opus")
    st = state(home)
    check("down: state up false, no models", (st.get("up"), st.get("models")), (False, []))
    check("down: developer gets fallback", fm_model(plugin, "developer"), "opus")
    check("down: test-writer gets fallback", fm_model(plugin, "test-writer"), "opus")
    check("down: others untouched", fm_model(plugin, "architect"), None)
    # default fallback is sonnet
    write_pins(home, {"developer": "local:Elysium"})
    out, err = launch({"UNO_LOCAL_AI_URL": dead_url()}, home)
    check("down: default fallback sonnet", (out, fm_model(plugin, "developer"), "use sonnet" in err), ("", "sonnet", True))
    check("down: test-writer (no longer pinned) restored", fm_model(plugin, "test-writer"), None)


def test_non_200_health_is_down(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium"})
        stub.health = (500, "text/html", b"<html><body>Internal Server Error</body></html>")
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("500: down", (out, state(home)["up"], fm_model(plugin, "developer")), ("", False, "sonnet"))
        check("500: warned", "Local AI unavailable" in err, True)
        stub.health = (204, "text/plain", b"")
        check("204: down", launch({"UNO_LOCAL_AI_URL": stub.url}, home)[0], "")
        stub.health = (302, "text/html", b"")
        orig = stub.H._send

        def redirect_send(self, code, ctype, body, extra=None):
            if code == 302:
                return orig(self, 302, ctype, body, {"Location": stub.url + "/redirected"})
            return orig(self, code, ctype, body, extra)

        stub.H._send = redirect_send
        stub.seen.clear()
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("302: down, redirect not followed (key not forwarded)",
              (out, [p for p, _ in stub.seen]), ("", ["/health/liveliness"]))
        stub.H._send = orig
        # a wrong key: LiteLLM answers 401 -> down
        stub.health = (200, "application/json", b'"ok"')
        kp = os.path.join(home, "UNO", "litellm", "master.key")
        with open(kp, "w") as fh:
            fh.write("sk-wrong\n")
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("401 (wrong key): down", (out, fm_model(plugin, "developer")), ("", "sonnet"))
        check("bad url scheme: down", launch({"UNO_LOCAL_AI_URL": "file:///etc/passwd"}, home)[0], "")
    finally:
        stub.close()


def test_key_file_rules(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium"})
        kp = os.path.join(home, "UNO", "litellm", "master.key")
        env = {"UNO_LOCAL_AI_URL": stub.url}
        key_warning = "⚠ Local AI: ~/UNO/litellm/master.key missing or not private (chmod 600) / "
        cases = []
        os.chmod(kp, 0o644)
        cases.append(("group/other readable", launch(env, home)))
        os.chmod(kp, 0o600)
        os.rename(kp, kp + ".real")
        os.symlink(kp + ".real", kp)
        cases.append(("symlink", launch(env, home)))
        os.remove(kp)
        os.rename(kp + ".real", kp)
        with open(kp, "w") as fh:
            fh.write(KEY + "\nsecond line\n")
        cases.append(("two lines", launch(env, home)))
        with open(kp, "w") as fh:
            fh.write("x" * 201)
        cases.append(("over 200 chars", launch(env, home)))
        with open(kp, "w") as fh:
            fh.write(KEY + "\x07\n")
        cases.append(("not printable", launch(env, home)))
        with open(kp, "w") as fh:
            fh.write("")
        cases.append(("empty", launch(env, home)))
        os.remove(kp)
        cases.append(("missing", launch(env, home)))
        os.mkdir(kp)
        cases.append(("a directory", launch(env, home)))
        os.rmdir(kp)
        for label, (out, err) in cases:
            check("key %s: down" % label, (out, fm_model(plugin, "developer")), ("", "sonnet"))
            check("key %s: key warning" % label, key_warning in err, True)
            check("key %s: fallback warning" % label, "Local AI members use sonnet" in err, True)
        check("key rules: no request sent without a valid key", stub.seen, [])
        # a key ending in \r\n is fine
        with open(kp, "w") as fh:
            fh.write(KEY + "\r\n")
        os.chmod(kp, 0o600)
        check("key with CRLF: up", launch(env, home)[0], exports(stub.url))
    finally:
        stub.close()


def test_inherit_fallback_removes_model_line(tmp):
    home, plugin = make_home(tmp, pins={"developer": "local:Elysium", "security-reviewer": "local:Elysium"},
                             fallback="inherit", version="0.5.55",
                             )
    install_plugin(home, plugin, "0.5.55", {"security-reviewer": with_model("security-reviewer", "opus")})
    before = snapshot(plugin)
    out, err = launch({"UNO_LOCAL_AI_URL": dead_url()}, home)
    check("inherit: stdout empty", out, "")
    check("inherit: warning says inherit", "Local AI members use inherit" in err, True)
    check("inherit: developer has no model line (file unchanged)", snapshot(plugin)["developer"], before["developer"])
    check("inherit: security-reviewer's model line removed", fm_model(plugin, "security-reviewer"), None)
    check("inherit: security-reviewer otherwise identical",
          snapshot(plugin)["security-reviewer"], without_model(before["security-reviewer"]))


def test_unpinned_members_get_originals_back(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium", "security-reviewer": "local:Transcendence"})
        install_plugin(home, plugin, "0.5.55", {"security-reviewer": with_model("security-reviewer", "opus")})
        before = snapshot(plugin)
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("pinned: security-reviewer replaced in place", fm_model(plugin, "security-reviewer"), "Transcendence")
        orig = json.load(open(os.path.join(home, "UNO", "data", "local-ai-originals.json")))
        check("originals keyed by version/id", (orig.get("0.5.55/security-reviewer"), orig.get("0.5.55/developer")),
              ("opus", None))
        check("originals cover all 12", len([k for k in orig if k.startswith("0.5.55/")]), 12)
        write_pins(home, {})
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("unpinned: every file byte-identical to the original", snapshot(plugin) == before, True)
        # down with no pins also leaves originals
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        launch({"UNO_LOCAL_AI_URL": dead_url()}, home)
        check("unpinned + down: still originals", snapshot(plugin) == before, True)
    finally:
        stub.close()


def test_only_the_model_line_changes(tmp):
    stub = Stub()
    try:
        pins = {aid: "local:Elysium" for aid in AGENT_IDS}
        home, plugin = make_home(tmp, pins=pins)
        install_plugin(home, plugin, "0.5.55", {"security-reviewer": with_model("security-reviewer", "opus")})
        before = snapshot(plugin)
        modes = {a: stat.S_IMODE(os.stat(os.path.join(plugin, "agents", a + ".md")).st_mode) for a in AGENT_IDS}
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        after = snapshot(plugin)
        for aid in AGENT_IDS:
            check("only model line: %s minus model line identical" % aid,
                  without_model(after[aid]), without_model(before[aid]))
            check("only model line: %s has model: Elysium" % aid, fm_model(plugin, aid), "Elysium")
            lines = after[aid].split(b"\n")
            idx = lines.index(b"model: Elysium")
            if aid != "security-reviewer":
                check("only model line: %s model line right after description" % aid,
                      lines[idx - 1].startswith(b"description:"), True)
            check("only model line: %s mode kept" % aid,
                  stat.S_IMODE(os.stat(os.path.join(plugin, "agents", aid + ".md")).st_mode), modes[aid])
        check("only model line: security-reviewer replaced at its own position",
              after["security-reviewer"], before["security-reviewer"].replace(b"model: opus\n", b"model: Elysium\n"))
        # a file without a frontmatter is left alone
        bare = os.path.join(plugin, "agents", "doc-writer.md")
        with open(bare, "wb") as fh:
            fh.write(b"no frontmatter here\nmodel: x\n")
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("no frontmatter: untouched", open(bare, "rb").read(), b"no frontmatter here\nmodel: x\n")
    finally:
        stub.close()


def test_new_plugin_version_resets_originals(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium"}, version="0.5.55")
        install_plugin(home, plugin, "0.5.55", {"security-reviewer": with_model("security-reviewer", "opus")})
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("v1: developer pinned", fm_model(plugin, "developer"), "Elysium")
        # plugin update: a new install path and version; the new files carry their own model lines
        plugin2 = os.path.join(tmp, "plugin-cache", "core", "0.5.56")
        install_plugin(home, plugin2, "0.5.56", {"security-reviewer": with_model("security-reviewer", "haiku"),
                                                 "developer": with_model("developer", "sonnet")})
        new_before = snapshot(plugin2)
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("v2: pin re-applied", fm_model(plugin2, "developer"), "Elysium")
        check("v2: un-pinned keeps the new version's model", fm_model(plugin2, "security-reviewer"), "haiku")
        orig = json.load(open(os.path.join(home, "UNO", "data", "local-ai-originals.json")))
        check("v2: originals taken from the new files",
              (orig.get("0.5.56/developer"), orig.get("0.5.56/security-reviewer")), ("sonnet", "haiku"))
        check("v2: old version keys dropped", [k for k in orig if k.startswith("0.5.55/")], [])
        write_pins(home, {})
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("v2: unpinned developer back to the new version's own model", snapshot(plugin2) == new_before, True)
        # same version, same folder, files replaced in place (re-install): not re-read as originals
        write_pins(home, {"developer": "local:Elysium"})
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("same version: second run keeps originals", json.load(open(os.path.join(
            home, "UNO", "data", "local-ai-originals.json"))).get("0.5.56/developer"), "sonnet")
    finally:
        stub.close()


def test_unset_url_without_originals_does_nothing(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium"})
        before = snapshot(plugin)
        listing = sorted(os.listdir(os.path.join(home, "UNO", "data")))
        for env in ({}, {"UNO_LOCAL_AI_URL": ""}, {"UNO_LOCAL_AI_URL": "   "}):
            out, err = launch(env, home)
            check("unset %r: no output, no warning" % env, (out, err), ("", ""))
        check("unset: no files written", sorted(os.listdir(os.path.join(home, "UNO", "data"))), listing)
        check("unset: agent files unchanged", snapshot(plugin) == before, True)
        check("unset: no request", stub.seen, [])
    finally:
        stub.close()


def test_unset_url_restores_originals(tmp):
    """Turning Local AI off (UNO_LOCAL_AI_URL removed) puts every agent file back, so the Code tab and plain
    `claude` no longer see a Local AI name in the shared plugin copy."""
    stub = Stub()
    try:
        overrides = {"security-reviewer": with_model("security-reviewer", "haiku")}
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium", "security-reviewer": "local:Transcendence"})
        install_plugin(home, plugin, "0.5.55", overrides)
        pristine = snapshot(plugin)
        out, _ = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("unset after up: the up launch rewrote developer", fm_model(plugin, "developer"), "Elysium")
        seen = len(stub.seen)
        for env in ({}, {"UNO_LOCAL_AI_URL": "  "}):
            out, err = launch(env, home)
            check("unset_url_restores_originals %r: no output, no warning" % env, (out, err), ("", ""))
            check("unset_url_restores_originals %r: every agent file pristine" % env, snapshot(plugin) == pristine, True)
        check("unset_url_restores_originals: no request", len(stub.seen), seen)
        check("unset_url_restores_originals: state file untouched (still the last launch)", state(home)["up"], True)
        # through the CLI as well
        launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        p = run_cli(home, {})
        check("unset_url_restores_originals: cli silent, exit 0", (p.returncode, p.stdout, p.stderr), (0, "", ""))
        check("unset_url_restores_originals: cli restored", snapshot(plugin) == pristine, True)
        # a broken originals file never stops uno
        with open(os.path.join(home, "UNO", "data", "local-ai-originals.json"), "w") as fh:
            fh.write("{broken")
        check("unset with a broken originals file: silent", launch({}, home), ("", ""))
    finally:
        stub.close()


def test_missing_or_toolless_pin_gets_the_fallback(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Gone", "test-writer": "local:Genesis",
                                            "doc-writer": "local:Elysium", "architect": "opus"}, fallback="haiku")
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("missing_or_toolless_pin: still up, exports", out, exports(stub.url))
        check("missing_or_toolless_pin: missing name gets the fallback", fm_model(plugin, "developer"), "haiku")
        check("missing_or_toolless_pin: tools:false gets the fallback", fm_model(plugin, "test-writer"), "haiku")
        check("missing_or_toolless_pin: a good pin keeps its name", fm_model(plugin, "doc-writer"), "Elysium")
        check("missing_or_toolless_pin: an alias pin keeps the Settings model", fm_model(plugin, "architect"), "opus")
        lines = [l for l in err.splitlines() if l.strip()]
        check("missing_or_toolless_pin: one warning line", len(lines), 1)
        line = lines[0] if lines else ""
        check("missing_or_toolless_pin: names member, model and fallback",
              all(t in line for t in ("Mu", "Gone", "Delta", "Genesis", "haiku")), True)
        check("missing_or_toolless_pin: good member not named", "Theta" in line or "Elysium" in line, False)
        check("missing_or_toolless_pin: warning has Thai and English", "ใช้" in line and "uses" in line, True)
        check("missing_or_toolless_pin: no key in warning", KEY in err, False)
        # inherit fallback removes the model line
        write_pins(home, {"developer": "local:Gone"}, fallback="inherit")
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("missing_or_toolless_pin: inherit fallback -> no model line", fm_model(plugin, "developer"), None)
        # /model/info not 200: the names cannot be checked, so every pin gets the fallback
        write_pins(home, {"developer": "local:Elysium"})
        stub.info = "not json"
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("missing_or_toolless_pin: unreadable model list -> fallback", (out, fm_model(plugin, "developer")),
              (exports(stub.url), "sonnet"))
        check("missing_or_toolless_pin: unreadable model list -> warned", "Mu" in err and "Elysium" in err, True)
        stub.info = MODEL_INFO
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("missing_or_toolless_pin: back in the list -> name again, no warning",
              (fm_model(plugin, "developer"), err), ("Elysium", ""))
    finally:
        stub.close()


def run_cli(home, env_extra, patch=""):
    """local_ai.main(["local_ai.py","launch"]) in a subprocess with the home injected."""
    code = ("import sys;sys.path.insert(0,%r);import local_ai as m;m.default_home=lambda:%r;%s"
            "sys.exit(m.main(['local_ai.py','launch']))" % (os.path.dirname(SCRIPT), home, patch))
    env = {k: v for k, v in os.environ.items() if k != "UNO_LOCAL_AI_URL"}
    env.update(env_extra)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=60)
    ALL_STDERR.append(p.stderr)
    return p


def test_exceptions_still_print_a_safe_line_and_exit_0(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium"})
        # data folder is a file: writing the state fails
        data = os.path.join(home, "UNO", "data")
        shutil.rmtree(data)
        with open(data, "w") as fh:
            fh.write("not a folder")
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("exception: stdout empty", out, "")
        check("exception: error warning (original model, not the fallback)", err.strip(), ERROR_WARNING)
        check("exception: no traceback", "Traceback" in err, False)
        os.remove(data)
        os.makedirs(data)
        write_pins(home, {"developer": "local:Elysium"})
        # an exception carrying the key text never reaches stderr; exit 0, empty stdout
        p = run_cli(home, {"UNO_LOCAL_AI_URL": stub.url},
                    "m.apply=lambda *a,**k:(_ for _ in ()).throw(RuntimeError(%r));" % ("boom " + KEY))
        check("cli exception: exit 0", p.returncode, 0)
        check("cli exception: stdout empty", p.stdout, "")
        check("cli exception: error warning", p.stderr.strip(), ERROR_WARNING)
        check("cli exception: key not in stderr", KEY in p.stderr, False)
        p = run_cli(home, {"UNO_LOCAL_AI_URL": stub.url},
                    "m.launch=lambda *a,**k:(_ for _ in ()).throw(RuntimeError(%r));" % ("boom " + KEY))
        check("cli launch crash: exit 0, safe", (p.returncode, p.stdout, KEY in p.stderr,
                                                 p.stderr.strip() == ERROR_WARNING), (0, "", False, True))
        # the normal CLI path prints the exports
        p = run_cli(home, {"UNO_LOCAL_AI_URL": stub.url})
        check("cli up: exit 0 and exports", (p.returncode, p.stdout.strip()), (0, exports(stub.url)))
        p = run_cli(home, {})
        check("cli unset: nothing", (p.returncode, p.stdout, p.stderr), (0, "", ""))
        # broken installed_plugins.json: state is still written, nothing crashes
        with open(os.path.join(home, ".claude", "plugins", "installed_plugins.json"), "w") as fh:
            fh.write("{broken")
        out, err = launch({"UNO_LOCAL_AI_URL": stub.url}, home)
        check("no plugin found: still up, state written", (out, state(home)["up"]), (exports(stub.url), True))
    finally:
        stub.close()


def test_failed_originals_save_never_corrupts_originals(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium"})
        pristine = snapshot(plugin)
        env = {"UNO_LOCAL_AI_URL": stub.url}
        opath = os.path.join(home, "UNO", "data", "local-ai-originals.json")
        # 1. the originals file cannot be written: no agent file may change
        os.mkdir(opath)
        out, err = launch(env, home)
        check("originals unwritable: error path, no exports", (out, err.strip()), ("", ERROR_WARNING))
        check("originals unwritable: agent files untouched", snapshot(plugin) == pristine, True)
        os.rmdir(opath)
        write_pins(home, {})
        launch(env, home)
        check("originals unwritable, then fixed + unpinned: pristine", snapshot(plugin) == pristine, True)
        check("originals unwritable, then fixed: developer original is none",
              json.load(open(opath)).get("0.5.55/developer", "missing"), None)
        # 2. an agent write fails after some files were rewritten: the error path restores the originals
        os.remove(opath)
        write_pins(home, {"developer": "local:Elysium", "test-writer": "local:Elysium"})
        real = la.atomic_write
        state_ = {"n": 0}

        def flaky(path, data, mode):
            if path.endswith(os.path.join("agents", "test-writer.md")) and state_["n"] == 0:
                state_["n"] += 1
                raise OSError("disk full")
            return real(path, data, mode)

        la.atomic_write = flaky
        try:
            out, err = launch(env, home)
        finally:
            la.atomic_write = real
        check("agent write fails: error path", (out, err.strip()), ("", ERROR_WARNING))
        check("agent write fails: files restored to the originals", snapshot(plugin) == pristine, True)
        check("agent write fails: stored originals are the pristine values",
              {k: v for k, v in json.load(open(opath)).items() if v is not None}, {})
        write_pins(home, {})
        launch(env, home)
        check("agent write fails, then unpinned: pristine", snapshot(plugin) == pristine, True)
    finally:
        stub.close()


def test_failed_launch_never_leaves_state_up(tmp):
    stub = Stub()
    try:
        home, plugin = make_home(tmp, pins={"developer": "local:Elysium"})
        env = {"UNO_LOCAL_AI_URL": stub.url}
        launch(env, home)
        check("failed launch: a good launch first says up", state(home)["up"], True)
        good = state(home)
        real = la.apply
        la.apply = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom " + KEY))
        try:
            out, err = launch(env, home)
        finally:
            la.apply = real
        check("failed launch: error path", (out, err.strip()), ("", ERROR_WARNING))
        st = state(home)
        check("failed_launch_never_leaves_state_up: up is false", st["up"], False)
        check("failed launch: state keeps a valid shape",
              (st["version"], st["models"], st["context_tokens"], sorted(st)),
              (1, good["models"], good["context_tokens"], ["checked", "context_tokens", "models", "up", "version"]))
        check("failed launch: checked is UTC ISO seconds",
              bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", st["checked"])), True)
        text = state_text(home)
        check("failed launch: no key and no exception text in the state", (KEY in text, "boom" in text), (False, False))
        check("failed launch: state stays 0600",
              stat.S_IMODE(os.stat(os.path.join(home, "UNO", "data", "local-ai-state.json")).st_mode), 0o600)
        # a failure before the state write (the lock cannot be taken) still turns an old `up` state down
        launch(env, home)
        check("failed launch: up again after a good launch", state(home)["up"], True)
        real_locked = la.locked
        la.locked = lambda path: (_ for _ in ()).throw(OSError("no lock"))
        try:
            out, err = launch(env, home)
        finally:
            la.locked = real_locked
        check("failed launch before the state write: up is false", (out, state(home)["up"]), ("", False))
    finally:
        stub.close()


def test_concurrent_launches_leave_valid_files(tmp):
    stub = Stub()
    try:
        pins = {aid: "local:Elysium" for aid in AGENT_IDS[::2]}
        home, plugin = make_home(tmp, pins=pins)
        code = ("import sys;sys.path.insert(0,%r);import local_ai as m;print(m.launch({'UNO_LOCAL_AI_URL':sys.argv[1]},%r))"
                % (os.path.dirname(SCRIPT), home))
        for rnd in range(4):
            url = stub.url if rnd % 2 == 0 else dead_url()
            procs = [subprocess.Popen([sys.executable, "-c", code, url], stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True) for _ in range(4)]
            for p in procs:
                _, e = p.communicate(timeout=60)
                ALL_STDERR.append(e)
                check("concurrent round %d: exit 0" % rnd, p.returncode, 0)
            for name in ("local-ai-state.json", "local-ai-originals.json"):
                try:
                    json.load(open(os.path.join(home, "UNO", "data", name)))
                    ok = True
                except Exception:
                    ok = False
                check("concurrent round %d: %s parses" % (rnd, name), ok, True)
            for aid, data in snapshot(plugin).items():
                text = data.decode()
                check("concurrent round %d: %s one frontmatter" % (rnd, aid),
                      (text.startswith("---\n"), text.count("\n---\n"), len(re.findall(r"(?m)^model:", text)) <= 1),
                      (True, 1, True))
            want = "Elysium" if rnd % 2 == 0 else "sonnet"
            check("concurrent round %d: pinned files settled" % rnd,
                  {fm_model(plugin, a) for a in AGENT_IDS[::2]}, {want})
        leftovers = [n for n in os.listdir(os.path.join(home, "UNO", "data")) + os.listdir(os.path.join(plugin, "agents"))
                     if n.endswith(".tmp")]
        check("concurrent: no temp files left", leftovers, [])
    finally:
        stub.close()


def test_smoke_test_keeps_the_key_off_curl_argv(tmp):
    """scripts/smoke_test.sh sends the key header to curl on stdin (`-H @-` fed by the shell's printf builtin), never as
    an argument that `ps` would show."""
    with open(os.path.join(ROOT, "scripts", "smoke_test.sh"), encoding="utf-8") as fh:
        text = fh.read()
    curl_lines = [l for l in text.splitlines() if "curl " in l and not l.lstrip().startswith("#")]
    check("smoke_test_keeps_the_key_off_curl_argv: a curl call exists", len(curl_lines) >= 1, True)
    check("smoke_test_keeps_the_key_off_curl_argv: no header variable on a command line",
          [l for l in curl_lines if "ANTHROPIC_CUSTOM_HEADERS" in l and "printf" not in l], [])
    check("smoke_test_keeps_the_key_off_curl_argv: header from stdin",
          any("printf '%s\\n' \"$ANTHROPIC_CUSTOM_HEADERS\" | curl " in l and "-H @-" in l for l in curl_lines), True)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        tmp = tempfile.mkdtemp(prefix="uno-lai-")
        try:
            t(tmp)
        except Exception as e:  # a crash in one test is a failure, not the end of the run
            import traceback
            traceback.print_exc()
            results.append((t.__name__ + " crashed", False, repr(e), "no exception"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    check("key never appears in any stderr", any(KEY in e for e in ALL_STDERR), False)
    bad = [x for x in results if not x[1]]
    for label, ok, got, want in results:
        if not ok:
            print("FAIL", label, "got", got, "want", want)
    print("UNO local_ai tests: %d/%d passed" % (len(results) - len(bad), len(results)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
