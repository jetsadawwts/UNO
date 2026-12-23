#!/usr/bin/env python3
"""Tests for screen_plan.py (scenarios and the step language) and screen_steps.py (running them).

Run: python3 tests/test_screen_steps.py   (cases named browser_* need Playwright and Chromium)
"""
import base64
import contextlib
import functools
import hashlib
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "plugins" / "core" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import screen_plan as sp  # noqa: E402

RUNNER = SCRIPTS / "screen_steps.py"


def raises(fn, line=None, words=""):
    try:
        fn()
    except sp.PlanError as e:
        assert line is None or e.line == line, (e.line, line, str(e))
        assert words in str(e), (words, str(e))
        return
    raise AssertionError(f"no PlanError ({words})")


SCENARIOS = """# Plan T1: x

- Critical: no

## Scenarios
### User side
| # | Who is doing what | What happens | They must see | Source | Tested by |
|---|---|---|---|---|---|
| U1 | staff looks at patient A | opens B at once | only B | assumed | screen |
| U2 | staff opens the chat | server answers empty | list or retry | bug T36 | code |
| U3 | staff talks to the AI | changes the model | same patient | owner | hand — needs the real AI |

### System side
| # | Where | What can go wrong | Must hold | Can cause | Tested by |
|---|---|---|---|---|---|
| S1 | Send.tsx:12 | hn is empty | no patient call | — | code |
| S2 | Send.tsx:40 | old patient in cache | not in the new request | U1 | code + screen |

## Screen steps
### no-carryover (U1, S2)
1. open /chat?hn=TEST001
2. expect text "ok"

## Verification
- On screen: steps
"""


def flow(*lines, head="### f (U1)"):
    return "## Screen steps\n" + head + "\n" + "\n".join(f"{i}. {l}" for i, l in enumerate(lines, 1)) + "\n"


def case_parse_every_verb():
    f, = sp.parse_flows(flow('open /a?hn=T1&u=x', 'click button "Send"', 'fill label "Name" with "x"', 'select testid "m" option "B"',
                             'press "Enter"', 'wait 3s', 'expect text "a"', 'expect no text "b"', 'expect url has "/a"',
                             'expect url without "zz"', 'expect request "GetInfo" 0 times', 'expect request "GetInfo" 1 time',
                             'expect last request "/chat" with "hn"', 'expect last request "/chat" without "patient_info"', 'shot done'))
    assert (f.name, f.scenarios) == ("f", ["U1"])
    assert [(s.verb, s.args) for s in f.steps] == [
        ("open", ("/a?hn=T1&u=x",)), ("click", ("button", "Send")), ("fill", ("label", "Name", "x")), ("select", ("testid", "m", "B")),
        ("press", ("Enter",)), ("wait", (3,)), ("text", ("a",)), ("no-text", ("b",)), ("url-has", ("/a",)), ("url-without", ("zz",)),
        ("requests", ("GetInfo", 0)), ("requests", ("GetInfo", 1)), ("body-with", ("/chat", "hn")), ("body-without", ("/chat", "patient_info")),
        ("shot", ("done",))], f.steps
    assert f.steps[0].line == 3


def case_thai_and_escaped_quotes():
    f, = sp.parse_flows(flow("open /", r'fill label "ชื่อ" with "a \"b\" \\ ค่ะ"', 'expect text "สวัสดี"'))
    assert f.steps[1].args == ("label", "ชื่อ", 'a "b" \\ ค่ะ')


def case_bad_lines_name_the_line():
    for bad, words in [('tap button "x"', "tap"), ('click button "x', ""), ('open http://x.example', "path"), ('open //x.example/a', "path"),
                       ('open /a?hn=<fake>', "placeholder"), ('press "Control+W"', "press"), ("wait 0s", "wait"), ("wait 61s", "wait"),
                       ('click div "x"', ""), ('click button "x" now', ""), ('expect text ""', "empty"), ("shot A_b", "shot")]:
        raises(lambda: sp.parse_flows(flow("open /", bad, 'expect text "a"')), 4, words)
    raises(lambda: sp.parse_flows(flow('click button "x"', 'expect text "a"')), 3, "open")
    raises(lambda: sp.parse_flows(flow("open /", 'click button "x"')), 2, "expect")
    raises(lambda: sp.parse_flows(flow("open /", 'expect text "a"') + '### f (U1)\n1. open /\n2. expect text "a"\n'), 5, "two flows")
    raises(lambda: sp.parse_flows(flow("open /", 'expect text "a"', head="### f")), 2, "scenario")
    raises(lambda: sp.parse_flows("## Screen steps\n1. open /\n"), 2, "###")
    raises(lambda: sp.parse_flows(flow("open /", "shot a", "shot a", 'expect text "a"')), 5, "shot")
    assert sp.parse_flows("# Plan\n") == [] and sp.parse_flows("## Screen steps\nnone\n") == []


def case_screen_level():
    at = lambda v: sp.screen_level(f"## Verification\n- On screen: {v}\n")
    assert [at(v) for v in ("none", "smoke", "steps", "by-hand — iOS app")] == [("none", ""), ("smoke", ""), ("steps", ""), ("by-hand", "iOS app")]
    assert sp.screen_level("## Verification\nrun tests\n") is None
    raises(lambda: at("smoke + steps"), 2, "On screen")
    raises(lambda: at("by-hand"), 2, "reason")
    raises(lambda: at("none | smoke | steps | by-hand — <reason>"), 2, "On screen")


def case_safe_path():
    assert sp.safe_path("/chat?hn=1&usr=x&flag") == "/chat?hn&usr&flag"
    assert sp.safe_path("/a/b") == "/a/b" and sp.safe_path("/a?x=1#frag=9") == "/a?x"


def case_scenarios_parse():
    rows = sp.parse_scenarios(SCENARIOS)
    assert [r.id for r in rows] == ["U1", "U2", "U3", "S1", "S2"]
    u3, s2 = rows[2], rows[4]
    assert (u3.side, u3.source, u3.by, u3.reason) == ("user", "owner", "hand", "needs the real AI")
    assert (s2.side, s2.who_or_where, s2.causes, s2.by) == ("system", "Send.tsx:40", ["U1"], "code + screen")
    assert sp.parse_scenarios("## Scenarios\nnone: docs only\n") is None
    raises(lambda: sp.parse_scenarios("## Scenarios\nnone\n"), 2, "reason")
    raises(lambda: sp.parse_scenarios("# Plan\n"), None, "## Scenarios")
    one = SCENARIOS.split("### System side")[0] + "### System side\nnone: text change only\n"
    assert sp.check_coverage(sp.parse_scenarios(one), sp.parse_flows(SCENARIOS.replace(", S2", ""))) == []


def gaps(text):
    return sp.check_coverage(sp.parse_scenarios(text), sp.parse_flows(text))


def case_coverage_ok():
    assert gaps(SCENARIOS) == []


def case_both_sides_required():
    raises(lambda: sp.parse_scenarios(SCENARIOS.split("### System side")[0]), None, "System side")
    raises(lambda: sp.parse_scenarios("## Scenarios\n### System side\nnone: x\n"), None, "User side")


def case_causes_name_real_rows():
    assert any("U9" in g for g in gaps(SCENARIOS.replace("| U1 | code + screen", "| U9 | code + screen")))


def case_unpaired_user_row_is_a_note():
    notes = sp.unpaired(sp.parse_scenarios(SCENARIOS))
    assert notes == ["U2", "U3"], notes


def case_bad_rows_name_the_line():
    raises(lambda: sp.parse_scenarios(SCENARIOS.replace("opens B at once", " ")), 9, "empty")
    raises(lambda: sp.parse_scenarios(SCENARIOS.replace("assumed", "maybe")), 9, "Source")
    raises(lambda: sp.parse_scenarios(SCENARIOS.replace("| screen |", "| looking |")), 9, "Tested by")
    raises(lambda: sp.parse_scenarios(SCENARIOS.replace("hand — needs the real AI", "hand")), 11, "reason")
    raises(lambda: sp.parse_scenarios(SCENARIOS.replace("| U2 |", "| U1 |")), 10, "twice")
    raises(lambda: sp.parse_scenarios(SCENARIOS.replace("Send.tsx:12", "somewhere")), 16, "file:line")
    raises(lambda: sp.parse_scenarios(SCENARIOS.replace("| U2 |", "| X2 |")), 10, "U")


def case_screen_row_needs_a_flow():
    assert any("U1" in g and "flow" in g for g in gaps(SCENARIOS.replace("(U1, S2)", "(S2)")))


def case_flow_names_unknown_scenario():
    assert any("U7" in g for g in gaps(SCENARIOS.replace("(U1, S2)", "(U1, S2, U7)")))


def case_critical_and_invariants():
    assert sp.critical("# P\n- Critical: no\n") == (False, "")
    assert sp.critical("# P\n- Critical: yes — picks the patient\n") == (True, "picks the patient")
    assert sp.critical("# P\n") is None
    raises(lambda: sp.critical("# P\n- Critical: yes\n"), 2, "reason")
    raises(lambda: sp.critical("# P\n- Critical: maybe\n"), 2, "Critical")
    inv = "## Invariants\n- I1: the HN sent is the HN shown — guard: src/a.ts:12 — test: src/a.test.ts\n"
    assert [i.id for i in sp.parse_invariants(inv)] == ["I1"]
    raises(lambda: sp.parse_invariants("## Invariants\n- I1: the HN sent is the HN shown\n"), 2, "guard")
    assert sp.parse_invariants("# P\n") == []


# --- running the steps ------------------------------------------------------------------

PAGE = """<!DOCTYPE html><html><body><h1>Chat</h1>
<label>Message <input id="m" placeholder="พิมพ์ข้อความ"></label>
<select data-testid="model"><option>A</option><option>B</option></select><p id="picked"></p>
<button id="send">ส่ง</button><button>Copy</button><button>Copy</button><button id="next">Next</button>
<button id="out">Out</button><button id="slow">Slow</button><button id="login">Login</button><button id="boom">Boom</button><button id="sock">Socket</button><div id="out2"></div>
<script>
const $ = i => document.getElementById(i), hn = new URLSearchParams(location.search).get('hn');
if (hn) fetch('/GetInfo?hn=' + hn);
document.querySelector('select').onchange = e => { $('picked').textContent = 'model ' + e.target.value };
$('send').onclick = async () => {
  await fetch('/chat', {method: 'POST', body: JSON.stringify(hn ? {q: $('m').value, patient_info: 'x'} : {q: $('m').value})});
  $('out2').textContent = 'answer to ' + $('m').value };
$('next').onclick = () => { history.pushState({}, '', '/next') };
$('out').onclick = () => { fetch('http://other.example.invalid:9/x').catch(() => {}); try { new WebSocket('ws://other.example.invalid:9/s') } catch (e) {} $('out2').textContent = 'sent out' };
$('slow').onclick = () => setTimeout(() => { $('out2').textContent = 'late' }, 1500);
$('login').onclick = () => { document.body.innerHTML = '<input type=password>' };
$('sock').onclick = () => { const w = new WebSocket('ws://' + location.host + '/ws'); w.onmessage = e => { $('out2').textContent = 'got ' + e.data } };
$('boom').onclick = () => { fetch('/die') };
</script></body></html>"""


class Skip(Exception):
    pass


def browser_ready():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


@contextlib.contextmanager
def app():
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.headers.get("Upgrade", "").lower() == "websocket":
                key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "
                                 + base64.b64encode(hashlib.sha1(key.encode()).digest()) + b"\r\n\r\n" + b"\x81\x02hi")
                self.wfile.flush()
                time.sleep(3)
                self.close_connection = True
                return
            if self.path == "/die":
                threading.Thread(target=self.server.stop, daemon=True).start()
            body = (PAGE if self.path.split("?")[0] in ("/", "/plain") else "{}").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.do_GET()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.stop = lambda: (srv.shutdown(), srv.server_close())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1]
    finally:
        srv.stop()


def approve(plan):
    sys.path.insert(0, str(ROOT / "plugins" / "core" / "hooks"))
    import guard_plan
    text = plan.read_text(encoding="utf-8")
    plan.write_text(text + f"\nApproved-by: tester 2026-01-02 sha256:{guard_plan.plan_hash(text)}\n", encoding="utf-8")


def project(tmp, port, steps, task="T1", interact="allowed", data="fake", ok=True):
    uno = Path(tmp, ".uno")
    (uno / "tasks" / task).mkdir(parents=True, exist_ok=True)
    (uno / "plans").mkdir(exist_ok=True)
    (uno / "project-profile.md").write_text(f"## Preview\n- URL: http://localhost:{port}/\n- Data: {data}\n- Interact: {interact}\n")
    plan = uno / "plans" / f"{task}.md"
    plan.write_text("# Plan\n" + steps, encoding="utf-8")
    if ok:
        approve(plan)
    if not Path(tmp, ".git").exists():
        for c in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", "-C", tmp, *c], check=True, capture_output=True)
    return plan


def run(tmp, *args, env=None):
    r = subprocess.run([sys.executable, str(RUNNER), "--timeout", "3", *(args or ("--task", "T1"))], cwd=tmp, capture_output=True,
                       text=True, timeout=120, env={**os.environ, **(env or {})})
    return r.returncode, r.stdout + r.stderr


def result(tmp, task="T1"):
    return json.loads(Path(tmp, ".uno", "evidence", task, "screen.json").read_text(encoding="utf-8"))["steps"]


def with_app(fn):
    @functools.wraps(fn)
    def wrapper():
        if not BROWSER:
            raise Skip()
        with tempfile.TemporaryDirectory() as tmp, app() as port:
            fn(tmp, port)
    return wrapper


@with_app
def case_browser_flow_passes(tmp, port):
    project(tmp, port, flow('open /?hn=TEST001', 'fill placeholder "พิมพ์ข้อความ" with "สวัสดี"', 'click button "ส่ง"', 'expect text "answer to สวัสดี"',
                            'expect request "/GetInfo" 1 time', 'expect last request "/chat" with "patient_info"', 'shot with-patient',
                            'open /plain', 'fill label "Message" with "x"', 'press "Tab"', 'click button "ส่ง"', 'expect text "answer to x"',
                            'expect request "/GetInfo" 0 times', 'expect last request "/chat" without "patient_info"',
                            'select testid "model" option "B"', 'expect text "model B"', 'click button "Next"', 'expect url has "/next"',
                            'expect url without "hn="', 'expect no text "TEST001"', head="### carry-over (U1, S2)"))
    rc, out = run(tmp)
    assert rc == 0, out
    r = result(tmp)
    assert r["result"] == "pass" and len(r["commit"]) == 40 and r["reason"] is None, r
    assert r["flows"] == [{"name": "carry-over", "scenarios": ["U1", "S2"], "result": "pass", "failed_step": None, "why": None}], r
    ev = Path(tmp, ".uno", "evidence", "T1")
    assert (ev / "raw" / "steps-carry-over-with-patient-1280.png").is_file()
    img, = json.loads((ev / "manifest.json").read_text())["images"]
    assert img["file"] == "raw/steps-carry-over-with-patient-1280.png" and img["path"] == "/?hn", img


@with_app
def case_browser_failed_expect(tmp, port):
    project(tmp, port, flow("open /", 'expect text "never there"', 'expect text "Chat"') + '### g (U2)\n1. open /\n2. expect text "Chat"\n')
    rc, out = run(tmp)
    r = result(tmp)
    assert rc == 1 and r["result"] == "fail", out
    assert [(f["name"], f["result"], f["failed_step"]) for f in r["flows"]] == [("f", "fail", 2), ("g", "pass", None)], r
    assert Path(tmp, ".uno", "evidence", "T1", "raw", "steps-f-failed-1280.png").is_file()


@with_app
def case_browser_wrong_counts_fail(tmp, port):
    for steps, n in [(("open /?hn=T1", 'expect request "/GetInfo" 0 times'), 2), (("open /?hn=T1", 'expect request "/GetInfo" 2 times'), 2),
                     (("open /", 'expect last request "/chat" without "x"'), 2), (("open /", 'expect no text "Chat"'), 2),
                     (("open /missing-text", 'expect url has "zzz"'), 2)]:
        project(tmp, port, flow(*steps))
        rc, out = run(tmp)
        assert rc == 1 and result(tmp)["flows"][0]["failed_step"] == n, (steps, out)


@with_app
def case_browser_waits_for_a_slow_page(tmp, port):
    project(tmp, port, flow("open /", 'click button "Slow"', 'expect text "late"'))
    rc, out = run(tmp)
    assert rc == 0, out


@with_app
def case_browser_ambiguous_target(tmp, port):
    project(tmp, port, flow("open /", 'click button "Copy"', 'expect text "Chat"'))
    rc, out = run(tmp)
    f = result(tmp)["flows"][0]
    assert rc == 1 and (f["failed_step"], f["why"]) == (2, "2 elements match"), f


@with_app
def case_browser_password_field_stops(tmp, port):
    project(tmp, port, flow("open /", 'click button "Login"', 'expect text "x"'))
    rc, out = run(tmp)
    r = result(tmp)
    assert rc == 1 and "REASON: login-needed" in out and (r["result"], r["reason"]) == ("not-done", "login-needed"), (out, r)


@with_app
def case_browser_other_hosts_never_reached(tmp, port):
    project(tmp, port, flow("open /", 'click button "Out"', 'expect text "sent out"', 'expect request "other.example" 0 times'))
    rc, out = run(tmp)
    assert rc == 0 and "blocked" in out, out


@with_app
def case_browser_local_websocket_works(tmp, port):
    project(tmp, port, flow("open /", 'click button "Socket"', 'expect text "got hi"'))
    rc, out = run(tmp)
    assert rc == 0, out


@with_app
def case_browser_no_values_stored(tmp, port):
    project(tmp, port, flow("open /?hn=SECRETHN", 'fill label "Message" with "SECRETTEXT"', 'click button "ส่ง"', 'expect text "SECRETNOPE"', "shot a"))
    rc, out = run(tmp)
    stored = out + "".join(p.read_text(encoding="utf-8") for p in Path(tmp, ".uno", "evidence").rglob("*.json"))
    assert rc == 1 and "SECRET" not in stored and "localhost" not in stored and "patient_info" not in stored, stored


@with_app
def case_browser_app_dies_mid_flow(tmp, port):
    project(tmp, port, flow("open /", 'click button "Boom"', "wait 1s", 'expect text "never"'))
    rc, out = run(tmp)
    r = result(tmp)
    assert rc == 1 and (r["result"], r["reason"]) == ("not-done", "no-preview"), (out, r)


@with_app
def case_browser_one_flow_is_not_a_pass(tmp, port):
    project(tmp, port, flow("open /", 'expect text "Chat"') + '### g (U2)\n1. open /\n2. expect text "Chat"\n')
    rc, out = run(tmp, "--task", "T1", "--flow", "g")
    r = result(tmp)
    assert rc == 0 and r["result"] == "not-done" and [f["result"] for f in r["flows"]] == ["not-run", "pass"], (out, r)


@with_app
def case_browser_two_tasks_do_not_mix(tmp, port):
    project(tmp, port, flow("open /", 'expect text "Chat"'))
    project(tmp, port, flow("open /", 'expect text "nope"'), task="T2")
    assert run(tmp, "--task", "T1")[0] == 0 and run(tmp, "--task", "T2")[0] == 1
    assert (result(tmp)["result"], result(tmp, "T2")["result"]) == ("pass", "fail")


def refused(words, code=1, **kw):
    """A run that must open nothing: the app would record a hit."""
    with tempfile.TemporaryDirectory() as tmp:
        edit = kw.pop("edit", None)
        plan = project(tmp, 9, flow("open /", 'expect text "x"'), **kw)
        if edit:
            plan.write_text(edit(plan.read_text(encoding="utf-8")), encoding="utf-8")
        rc, out = run(tmp)
        assert rc == code and words in out, (rc, out)
        return result(tmp) if Path(tmp, ".uno", "evidence", "T1", "screen.json").exists() else None


def case_not_approved_is_refused():
    assert refused("not approved", ok=False)["result"] == "not-done"


def case_edited_after_approval_is_refused():
    r = refused("changed after approval", edit=lambda t: t.replace("open /", "open /other"))
    assert (r["result"], r["reason"]) == ("not-done", "plan-not-approved"), r


def case_interact_not_allowed():
    assert refused("- Interact: allowed", interact="none")["reason"] == "interact-not-allowed"
    refused("- Data: fake", data="none")


def case_no_steps_in_the_plan():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp, 9, "## Verification\n")
        rc, out = run(tmp)
        assert rc == 3 and "## Screen steps" in out, out


def case_no_playwright_exit_4():
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as fake:
        project(tmp, 9, flow("open /", 'expect text "x"'))
        Path(fake, "playwright.py").write_text("raise ImportError('none here')\n")
        rc, out = run(tmp, env={"PYTHONPATH": fake})
        assert rc == 4 and (result(tmp)["result"], result(tmp)["reason"]) == ("not-done", "no-browser"), out


BROWSER = browser_ready()
CASES = [(n[5:], f) for n, f in sorted(globals().items()) if n.startswith("case_")]


def main():
    failed = skipped = 0
    for name, fn in CASES:
        try:
            fn()
        except Skip:
            skipped += 1
        except Exception as e:
            failed += 1
            print(f"FAIL screens: {name}: {e.__class__.__name__}: {e}")
    note = f", {skipped} skipped (no browser)" if skipped else ""
    print(f"UNO screen tests: {len(CASES) - failed - skipped}/{len(CASES)} passed{note}")
    if skipped and os.environ.get("UNO_REQUIRE_BROWSER") == "1":
        print(f"FAIL screens: {skipped} checks need a browser and none was found: python3 -m pip install playwright, "
              "then python3 -m playwright install chromium")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
