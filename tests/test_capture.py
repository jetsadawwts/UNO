#!/usr/bin/env python3
"""Tests for plugins/core/scripts/doc_capture.py (v0.5.32, phase 4 D1/D2).

Without a browser: profile and host checks, argument checks, exit codes. With Playwright and Chromium
installed: a real capture of a local page, the password-field stop, console errors, requests to other
hosts aborted, the manifest and the --assets copy. Browser cases are skipped (and say so) otherwise.
Run: python3 tests/test_capture.py
"""
import contextlib
import functools
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins" / "core" / "scripts" / "doc_capture.py"
sys.path.insert(0, str(SCRIPT.parent))
import doc_capture as dc  # noqa: E402

PROFILE = """# Project profile: t

## Stack
- URL: http://prod.example.invalid/  (not the preview section)

## Preview
<!-- comment -->
- Run: python3 -m http.server {port} --directory site
- URL: http://localhost:{port}/
- Main pages: /, /about.html
- Allowed hosts: {hosts}
- User docs: docs/user-guide/
- Data: {data}   <!-- none | fake -->
- Confirmed by: owner, test

## Next
- Data: fake
"""


def project(tmp, data="fake", hosts="<UAT host(s)>", port=8000, task="T1"):
    os.makedirs(os.path.join(tmp, ".uno", "tasks", task), exist_ok=True)
    os.makedirs(os.path.join(tmp, "site"), exist_ok=True)
    Path(tmp, ".uno", "project-profile.md").write_text(PROFILE.format(port=port, hosts=hosts, data=data))
    return tmp


def run(tmp, *args):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=tmp, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


def browser_ready():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


@contextlib.contextmanager
def serve(folder):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    handler = functools.partial(Quiet, directory=folder)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


# --- no browser needed ------------------------------------------------------------------

def case_preview_reads_only_its_section():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp, data="none")
        pv = dc.preview(tmp)
        assert pv["data"] == "none" and pv["url"] == "http://localhost:8000/", pv
        assert "allowed hosts" not in pv, "placeholder <…> must be dropped"


def case_data_not_fake_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp, data="none")
        rc, out = run(tmp, "--task", "T1", "--smoke")
        assert rc == 1 and "REASON: no-preview" in out and "Data: fake" in out, (rc, out)


def case_no_preview_section_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp)
        Path(tmp, ".uno", "project-profile.md").write_text("# p\n\n## Stack\n- Data: fake\n")
        rc, out = run(tmp, "--task", "T1", "--shot", "a=/")
        assert rc == 1 and "no-preview" in out and "Data: fake" in out, (rc, out)


def case_url_must_be_local_or_allowed():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp)
        prof = Path(tmp, ".uno", "project-profile.md")
        prof.write_text(prof.read_text().replace("http://localhost:8000/", "https://app.realcorp.example.invalid/"))
        rc, out = run(tmp, "--task", "T1", "--shot", "a=/")
        assert rc == 1 and "not localhost or an Allowed host" in out, (rc, out)
        prof.write_text(prof.read_text().replace("<UAT host(s)>", "app.realcorp.example.invalid"))
        base, allowed, _, _ = dc.settings(tmp)
        assert base.startswith("https://app.realcorp") and "app.realcorp.example.invalid" in allowed


def case_host_ok():
    assert dc.host_ok("http://localhost:3000/x", set())
    assert dc.host_ok("http://127.0.0.1/x", set())
    assert not dc.host_ok("https://prod.example.invalid/", set())
    assert dc.host_ok("https://uat.example.invalid/", {"uat.example.invalid"})
    assert dc.host_ok("http://uat.example.invalid:8080/", {"uat.example.invalid:8080"})
    assert not dc.host_ok("http://uat.example.invalid.evil.test/", {"uat.example.invalid"})


def case_bad_input_exit_3():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp)
        for args in (["--task", "T9", "--smoke"],                 # no such task folder
                     ["--task", "../x", "--smoke"],               # not a task id
                     ["--task", "T1"],                            # nothing to capture
                     ["--task", "T1", "--shot", "a"],             # no path
                     ["--task", "T1", "--shot", "a=/../../etc"],  # escapes
                     ["--task", "T1", "--shot", "A=/"],           # name case
                     ["--task", "T1", "--shot", "a=/", "--shot", "a=/x"],  # duplicate name
                     ["--task", "T1", "--shot", "a=/", "--viewport", "99"],
                     ["--task", "T1", "--shot", "a=/", "--viewport", "wide"],
                     ["--task", "T1", "--shot", "a=/", "--assets", "../x"],
                     ["--nope"]):
            rc, out = run(tmp, *args)
            assert rc == 3, (args, rc, out)


def case_task_from_tasks_md_row():
    """v0.5.35: Gamma's design mode runs before .uno/tasks/<task>/ exists; a tasks.md row is enough."""
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp, data="none", task="T1")
        os.rmdir(os.path.join(tmp, ".uno", "tasks", "T1"))
        Path(tmp, ".uno", "tasks.md").write_text("| ID | Task |\n|---|---|\n| T3 | footer |\n")
        assert dc.known_task(tmp, "T3") and not dc.known_task(tmp, "T1") and not dc.known_task(tmp, "T")
        rc, out = run(tmp, "--task", "T3", "--smoke")
        assert rc == 1 and "Data: fake" in out, (rc, out)       # got past the task check
        rc, out = run(tmp, "--task", "T4", "--smoke")
        assert rc == 3 and "not in .uno/tasks.md" in out, (rc, out)


def case_not_repo_root():
    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run(tmp, "--task", "T1", "--smoke")
        assert rc == 3, (rc, out)


def case_smoke_names():
    shots = dc.parse_shots(type("A", (), {"shot": None, "smoke": True})(), ["/", "/log/opd"])
    assert shots == [("smoke-home", "/"), ("smoke-log-opd", "/log/opd")], shots


def case_smoke_names_with_a_query():
    shots = dc.parse_shots(type("A", (), {"shot": None, "smoke": True})(), ["/chat?hn=TEST1&usr=x", "/chat?hn=TEST2&usr=x"])
    assert shots == [("smoke-chat-hn-usr", "/chat?hn=TEST1&usr=x"), ("smoke-chat-hn-usr-2", "/chat?hn=TEST2&usr=x")], shots


def pages(tmp, value, extra=""):
    p = Path(tmp, ".uno", "project-profile.md")
    p.write_text(p.read_text().replace("- Main pages: /, /about.html", f"- Main pages: {value}{extra}"))


def smoke_result(tmp):
    return json.loads(Path(tmp, ".uno", "evidence", "T1", "screen.json").read_text())["smoke"]


def case_placeholder_page_says_so():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp)
        pages(tmp, "/chatbot?hn=<fake>&usr=<test>")
        rc, out = run(tmp, "--task", "T1", "--smoke")
        assert rc == 3 and "still a placeholder" in out and "Main pages" in out, out
        assert (smoke_result(tmp)["result"], smoke_result(tmp)["reason"]) == ("not-done", "bad-profile")


def case_check_reports_each_problem():
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as fake:
        project(tmp)
        pages(tmp, "/a?hn=<fake>")
        Path(fake, "playwright.py").write_text("raise ImportError('none here')\n")
        def check():
            r = subprocess.run([sys.executable, str(SCRIPT), "--check"], cwd=tmp, capture_output=True, text=True,
                               env={**os.environ, "PYTHONPATH": fake}, timeout=60)
            return r.returncode, r.stdout
        rc, out = check()
        assert rc == 4 and "READY: no" in out, out
        for words in ("python3 -m playwright install chromium", "still a placeholder", "Run", "clicking is off"):
            assert words in out, (words, out)
        project(tmp, data="none")
        assert "`- Data: fake`" in check()[1]
        Path(tmp, ".uno", "project-profile.md").write_text("## Preview\n- URL: none\n")
        rc, out = check()
        assert rc == 0 and "READY: yes" in out and "no screens" in out, out
        assert not Path(tmp, ".uno", "evidence").exists(), "a check writes nothing"


def case_scrub_removes_hosts():
    s = dc.scrub("GET https://api.realcorp.example.invalid/patients?id=1 failed")
    assert "realcorp" not in s and "<url>" in s, s


def case_no_playwright_exit_4():
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as fake:
        project(tmp)
        Path(fake, "playwright.py").write_text("raise ImportError('none here')\n")
        env = {**os.environ, "PYTHONPATH": fake}
        r = subprocess.run([sys.executable, str(SCRIPT), "--task", "T1", "--shot", "a=/"], cwd=tmp,
                           capture_output=True, text=True, env=env, timeout=60)
        assert r.returncode == 4 and "REASON: no-browser" in r.stdout, (r.returncode, r.stdout)


def case_never_acts():
    src = SCRIPT.read_text()
    for verb in (".click(", ".fill(", ".type(", ".press(", ".check(", ".select_option(", ".set_input_files(",
                 ".dispatch_event(", ".submit("):
        assert verb not in src, f"doc_capture must not act: {verb}"


# --- with a browser ---------------------------------------------------------------------

PAGES = {
    "index.html": "<!DOCTYPE html><html><body><h1>Home</h1><footer>v0.1.0</footer></body></html>",
    "about.html": "<html><body><p>About</p><img src='https://cdn.example.invalid/x.png'>"
                  "<script>console.error('boom at https://api.realcorp.example.invalid/x')</script></body></html>",
    "login.html": "<html><body><form><input type='password'></form></body></html>",
}


def with_site(fn):
    @functools.wraps(fn)
    def wrapper():
        if not BROWSER:
            raise Skip()
        with tempfile.TemporaryDirectory() as tmp:
            site = os.path.join(tmp, "site")
            os.makedirs(site)
            for name, html in PAGES.items():
                Path(site, name).write_text(html)
            with serve(site) as port:
                project(tmp, port=port)
                fn(tmp)
    return wrapper


class Skip(Exception):
    pass


@with_site
def case_browser_capture_and_manifest(tmp):
    rc, out = run(tmp, "--task", "T1", "--smoke", "--viewport", "375,1280")
    assert rc == 0, out
    ev = Path(tmp, ".uno", "evidence", "T1")
    for f in ("smoke-home-375.png", "smoke-home-1280.png", "smoke-about-html-375.png"):
        assert (ev / "raw" / f).is_file(), f
    m = json.loads((ev / "manifest.json").read_text())
    assert len(m["images"]) == 4, m
    img = next(i for i in m["images"] if i["file"] == "raw/smoke-about-html-1280.png")
    assert set(img) == {"file", "path", "viewport", "status", "console_errors", "errors", "blocked_requests",
                        "page_errors", "sha256", "time", "preview"}, img
    assert img["preview"] == "already running", img
    assert img["path"] == "/about.html" and img["viewport"] == 1280 and img["status"] == 200
    assert img["console_errors"] >= 1 and img["blocked_requests"] == 1, img
    assert "realcorp" not in (ev / "manifest.json").read_text() and "localhost" not in (ev / "manifest.json").read_text()
    import hashlib
    assert img["sha256"] == hashlib.sha256((ev / img["file"]).read_bytes()).hexdigest()
    rc, _ = run(tmp, "--task", "T1", "--shot", "smoke-home=/")  # same file again: replaced, not added
    m = json.loads((ev / "manifest.json").read_text())
    assert rc == 0 and len(m["images"]) == 4, m


@with_site
def case_browser_query_values_dropped(tmp):
    Path(tmp, "site", "q.html").write_text("<html><body><script>console.error('no visit for ' + location.search)</script></body></html>")
    pages(tmp, "`/q.html?hn=TEST0001&usr=nurse1`")
    rc, out = run(tmp, "--task", "T1", "--smoke")
    ev = Path(tmp, ".uno", "evidence", "T1")
    stored = out + (ev / "manifest.json").read_text() + (ev / "screen.json").read_text() + " ".join(p.name for p in (ev / "raw").iterdir())
    assert rc == 0 and "/q.html?hn&usr" in stored and "TEST0001" not in stored and "nurse1" not in stored, stored


@with_site
def case_browser_smoke_result_file(tmp):
    assert run(tmp, "--task", "T1", "--smoke")[0] == 0
    r = smoke_result(tmp)
    assert r["result"] == "pass" and r["pages"][0] == {"path": "/", "viewport": 1280, "status": 200, "console_errors": 0, "page_errors": 0}, r
    pages(tmp, "/gone.html")
    rc, out = run(tmp, "--task", "T1", "--smoke")
    assert smoke_result(tmp)["result"] == "fail" and "SMOKE: fail" in out, out
    Path(tmp, "site", "index.html").write_text("<html><body><script>nope()</script></body></html>")
    p = Path(tmp, ".uno", "project-profile.md")
    p.write_text(p.read_text().replace("/gone.html", "/"))
    run(tmp, "--task", "T1", "--smoke")
    assert smoke_result(tmp)["result"] == "fail", "an uncaught error on the page"
    p.write_text(p.read_text().replace("- Main pages: /", "- Main pages: /login.html"))
    run(tmp, "--task", "T1", "--smoke")
    assert (smoke_result(tmp)["result"], smoke_result(tmp)["reason"]) == ("not-done", "login-needed")


@with_site
def case_browser_check_is_ready(tmp):
    rc, out = run(tmp, "--check")
    assert rc == 0 and "READY: yes" in out, out


@with_site
def case_browser_password_field_stops(tmp):
    rc, out = run(tmp, "--task", "T1", "--shot", "home=/", "--shot", "login=/login.html", "--shot", "about=/about.html")
    assert rc == 1 and "REASON: login-needed" in out, out
    raw = Path(tmp, ".uno", "evidence", "T1", "raw")
    assert (raw / "home-1280.png").is_file() and not (raw / "login-1280.png").exists()
    assert not (raw / "about-1280.png").exists(), "must stop at the password field"
    m = json.loads(Path(tmp, ".uno", "evidence", "T1", "manifest.json").read_text())
    assert [i["file"] for i in m["images"]] == ["raw/home-1280.png"], m


def case_browser_other_hosts_never_reached():
    """A page that loads from a host that is not allowed (127.0.0.2 is not localhost): the request is aborted."""
    if not BROWSER:
        raise Skip()
    hits = []

    class Count(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    other = http.server.ThreadingHTTPServer(("0.0.0.0", 0), Count)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            site = os.path.join(tmp, "site")
            os.makedirs(site)
            Path(site, "index.html").write_text(
                f"<html><body><img src='http://127.0.0.2:{other.server_address[1]}/track.png'></body></html>")
            with serve(site) as port:
                project(tmp, port=port)
                rc, out = run(tmp, "--task", "T1", "--shot", "a=/")
        assert rc == 0 and "blocked requests to other hosts: 1" in out, out
        assert hits == [], f"a host that is not allowed was reached: {hits}"
    finally:
        other.shutdown()
        other.server_close()


@with_site
def case_browser_assets_copy(tmp):
    rc, out = run(tmp, "--task", "T1", "--shot", "guide-step1=/", "--viewport", "768", "--assets", "guide")
    assert rc == 0, out
    assert Path(tmp, "docs", "user-guide", "assets", "guide", "guide-step1-768.png").is_file()


@with_site
def case_browser_not_running(tmp):
    prof = Path(tmp, ".uno", "project-profile.md")
    port = socket.socket()
    port.bind(("127.0.0.1", 0))
    free = port.getsockname()[1]
    port.close()
    text = prof.read_text()
    import re
    prof.write_text(re.sub(r"localhost:\d+", f"localhost:{free}", text))
    rc, out = run(tmp, "--task", "T1", "--shot", "a=/")
    assert rc == 1 and "add --start" in out and "no-preview" in out, out


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def site_project(tmp, port, run_line=None):
    site = os.path.join(tmp, "site")
    os.makedirs(site, exist_ok=True)
    for name, html in PAGES.items():
        Path(site, name).write_text(html)
    project(tmp, port=port)
    if run_line is not None:
        prof = Path(tmp, ".uno", "project-profile.md")
        prof.write_text(re.sub(r"^- Run:.*$", f"- Run: {run_line}", prof.read_text(), count=1, flags=re.M))


def case_start_runs_the_profile_command_and_stops_it():
    if not BROWSER:
        raise Skip()
    with tempfile.TemporaryDirectory() as tmp:
        port = free_port()
        site_project(tmp, port, f"`{sys.executable} -m http.server {port} --bind 127.0.0.1 --directory site` (static)")
        rc, out = run(tmp, "--task", "T1", "--shot", "home=/", "--start")
        assert rc == 0, out
        m = json.loads(Path(tmp, ".uno", "evidence", "T1", "manifest.json").read_text())
        assert m["images"][0]["preview"] == "started by doc_capture", m
        assert not dc.answers(f"http://127.0.0.1:{port}/"), "the preview it started is still running"


def case_start_stops_the_preview_after_a_refusal():
    if not BROWSER:
        raise Skip()
    with tempfile.TemporaryDirectory() as tmp:
        port = free_port()
        site_project(tmp, port, f"`{sys.executable} -m http.server {port} --bind 127.0.0.1 --directory site`")
        rc, out = run(tmp, "--task", "T1", "--shot", "login=/login.html", "--start")
        assert rc == 1 and "login-needed" in out, out
        assert not dc.answers(f"http://127.0.0.1:{port}/"), "the preview must be stopped after a refusal"


def case_start_refused_without_a_run_command():
    try:
        import playwright  # noqa: F401
    except Exception:
        raise Skip()
    with tempfile.TemporaryDirectory() as tmp:
        port = free_port()
        site_project(tmp, port, "none (static files)")
        rc, out = run(tmp, "--task", "T1", "--shot", "a=/", "--start")
        assert rc == 1 and "REASON: no-preview" in out and "Run: none" in out, out


def case_start_refuses_free_text_run():
    """v0.5.38: a Run line without backticks is never run as a command."""
    try:
        import playwright  # noqa: F401
    except Exception:
        raise Skip()
    with tempfile.TemporaryDirectory() as tmp:
        port = free_port()
        site_project(tmp, port, "touch ran-it")   # free text: must not run
        rc, out = run(tmp, "--task", "T1", "--shot", "a=/", "--start")
        assert rc == 1 and "in backticks" in out, out
        assert not Path(tmp, "ran-it").exists(), "free text was run as a command"


def case_start_gives_up_when_run_never_answers():
    try:
        import playwright  # noqa: F401
    except Exception:
        raise Skip()
    with tempfile.TemporaryDirectory() as tmp:
        port = free_port()
        site_project(tmp, port, f"`{sys.executable} -c \"import time; time.sleep(2)\"`")
        rc, out = run(tmp, "--task", "T1", "--shot", "a=/", "--start")
        assert rc == 1 and "did not answer" in out, out


def case_run_command_parsing():
    with tempfile.TemporaryDirectory() as tmp:
        project(tmp)
        prof = Path(tmp, ".uno", "project-profile.md")
        for line, want in (("`npm run dev:uat` (local app against UAT)", "npm run dev:uat"), ("none (CLI app)", None),
                           ("npm start", None), ("<e.g. npm run dev>", None),          # v0.5.38: backticks only
                           ("Xcode / iOS Simulator only. [unknown]", None), ("`none`", None)):
            prof.write_text(re.sub(r"^- Run:.*$", f"- Run: {line}", PROFILE.format(port=1, hosts="x", data="fake"),
                                   count=1, flags=re.M))
            assert dc.run_command(tmp) == want, (line, dc.run_command(tmp))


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
            print(f"FAIL capture: {name}: {e.__class__.__name__}: {e}")
    note = f", {skipped} skipped (no browser)" if skipped else ""
    print(f"UNO capture tests: {len(CASES) - failed - skipped}/{len(CASES)} passed{note}")
    if skipped and os.environ.get("UNO_REQUIRE_BROWSER") == "1":
        print(f"FAIL capture: {skipped} checks need a browser and none was found: python3 -m pip install playwright, "
              "then python3 -m playwright install chromium")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
