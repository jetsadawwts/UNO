#!/usr/bin/env python3
"""Capture screenshots of the project's fake-data preview. Looks, never acts (v0.5.32, phase 4 D1/D2).

Run from the repo root by Delta (verify), Gamma (BEFORE/AFTER) and Theta (user-doc images):

    python3 <plugin>/scripts/doc_capture.py --task T1 --shot footer-after=/ --viewport 375,1280
    python3 <plugin>/scripts/doc_capture.py --task T1 --smoke
    python3 <plugin>/scripts/doc_capture.py --task T1 --shot export-step1=/export --assets export
    python3 <plugin>/scripts/doc_capture.py --check      (is this machine and profile ready? opens nothing)

What it does
- reads `## Preview` in .uno/project-profile.md: `URL` (the base), `Main pages` (for --smoke),
  `Allowed hosts`, `Data` and `User docs`;
- opens each path at each viewport in headless Chromium, waits for load, and records the HTTP
  status and console errors; saves `<name>-<viewport>.png` (full page) in
  .uno/evidence/<task>/raw/ and adds one entry per image to .uno/evidence/<task>/manifest.json
  (file, URL path, viewport, status, console errors, sha256, time). No host or full URL is stored;
- a path may carry a query with fake test values (v0.5.59); only the names of the query are stored;
- --smoke also writes the `smoke` part of .uno/evidence/<task>/screen.json: pass, fail or not done;
- with --assets <doc>, also copies the images to <User docs>/assets/<doc>/ for Theta;
- with --start (v0.5.37), when nothing answers on the URL: runs the profile's `Run` command, waits up
  to 60 s for the URL, captures, then stops everything it started (the process group), even on error.
  This is the only way UNO starts a preview: guard_danger blocks starting a server from the shell.
  Each manifest entry says `"preview": "already running"` or `"started by doc_capture"`.

What it refuses
- no `- Data: fake` in the profile, or a base URL that is not localhost / an Allowed host;
- no preview running and no --start, or `Run: none`, or a Run command that never answers (`no-preview`);
- requests from the page to any other host are aborted (only their count goes in the manifest);
- a page that redirects to another host;
- a page with a password field: stops at once, saves nothing for it (`login-needed`);
- it never clicks, types or submits anything.

Exit codes: 0 captured · 1 refused (reason code on the last line) · 3 bad input · 4 no Playwright
or no browser (`no-browser`). Standard library plus Playwright; nothing is installed.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import unquote, urljoin, urlparse

import screen_plan as sp

LOCAL = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,79}\Z")
TASK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}\Z")
VIEWPORTS = (320, 3840)
HEIGHT = 800
TIMEOUT_MS = 20000
MAX_ERRORS = 5
START_TIMEOUT = 60
INSTALL_HINT = ("Playwright or its Chromium is missing. The owner runs: python3 -m pip install --user playwright "
                "(with --break-system-packages if pip says externally-managed), then python3 -m playwright install chromium")


def launch(pw, allowed):
    """Headless Chromium that cannot look up any host but localhost and the allowed ones. The page's own
    requests are also checked one by one; this covers what those checks cannot see, such as a WebSocket
    in a Web Worker or a redirect."""
    hosts = {h.rsplit(":", 1)[0] if re.search(r":\d+$", h) else h for h in allowed} | {"localhost", "127.0.0.1", "0.0.0.0"}
    rules = ", ".join(["MAP * ~NOTFOUND"] + [f"EXCLUDE {h}" for h in sorted(hosts) if re.fullmatch(r"[a-z0-9.-]+", h)])
    return pw.chromium.launch(args=[f"--host-resolver-rules={rules}", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])


class Refused(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


class BadInput(Exception):
    pass


class BadProfile(BadInput):
    """The profile's ## Preview cannot be used as it is written."""


def preview(root):
    """The `## Preview` section as a dict of lowercase keys → raw values (placeholders dropped)."""
    try:
        text = open(os.path.join(root, ".uno", "project-profile.md"), encoding="utf-8").read()
    except OSError:
        raise BadInput("no .uno/project-profile.md here (run from the repo root of an onboarded project)")
    text = re.sub(r"<!--.*?(-->|\Z)", "", text, flags=re.S)  # a commented-out line sets nothing
    m = re.search(r"^## Preview\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    out = {}
    for line in (m.group(1) if m else "").splitlines():
        lm = re.match(r"^- ([A-Za-z ]+):\s*(.*?)\s*(<!--.*)?$", line)
        if lm:
            value = lm.group(2).strip().strip("`")
            if value and not value.startswith("<"):
                out[lm.group(1).strip().lower()] = value
    return out


def host_list(value):
    hosts = set()
    for h in re.split(r"[,\s]+", value or ""):
        h = h.strip().strip("`").lower()
        if h and not h.startswith("<") and h != "none":
            hosts.add(re.sub(r"^https?://", "", h).split("/")[0])
    return hosts


def host_ok(url, allowed):
    p = urlparse(url)
    host = (p.hostname or "").lower()
    hostport = host + (f":{p.port}" if p.port else "")
    return host in LOCAL or host in allowed or hostport in allowed


def settings(root):
    pv = preview(root)
    if (pv.get("data") or "").split()[0:1] != ["fake"]:
        raise Refused("no-preview", "the profile's ## Preview does not say `- Data: fake` (owner-confirmed)")
    base = (pv.get("url") or "").split()[0] if pv.get("url") else ""
    if not base or base.lower() == "none":
        raise Refused("no-preview", "the profile's ## Preview has no URL")
    if not re.match(r"https?://", base):
        base = "http://" + base
    allowed = host_list(pv.get("allowed hosts"))
    if not host_ok(base, allowed):
        raise Refused("no-preview", "the preview URL is not localhost or an Allowed host")
    pages = [p for p in (q.strip("`") for q in re.split(r"[,\s]+", pv.get("main pages") or "")) if p.startswith("/")]
    return base, allowed, pages, pv.get("user docs")


def run_command(root):
    """The profile's `Run` command: the first `backticked` part only; None for none or free text."""
    try:
        text = open(os.path.join(root, ".uno", "project-profile.md"), encoding="utf-8").read()
    except OSError:
        return None
    sec = re.search(r"^## Preview\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    line = re.search(r"^- Run:\s*(.+)$", sec.group(1), re.M) if sec else None
    if not line:
        return None
    value = re.sub(r"<!--.*", "", line.group(1))
    m = re.search(r"`([^`]+)`", value)
    cmd = m.group(1).strip() if m else ""  # only a command in backticks is run (v0.5.38)
    return None if not cmd or cmd.startswith("<") or re.match(r"(?i)none\b", cmd) else cmd


def answers(url, timeout=2):
    """True when something answers HTTP on url (any status). No proxy: the preview is local or allowed."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        opener.open(url, timeout=timeout).close()
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def ensure_preview(root, base, start):
    """Returns (source, process). Uses a running preview; with start, runs the profile's Run command."""
    if answers(base):
        return "already running", None
    if not start:
        raise Refused("no-preview", "the preview is not running; add --start to run the profile's Run command")
    cmd = run_command(root)
    if not cmd:
        raise Refused("no-preview", "the profile's ## Preview has no Run command in backticks (Run: none, or free "
                                    "text): put the exact command in backticks in the profile")
    proc = subprocess.Popen(cmd, shell=True, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    deadline = time.time() + START_TIMEOUT
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        if answers(base, timeout=1):
            return "started by doc_capture", proc
        time.sleep(0.5)
    stop_preview(proc)
    raise Refused("no-preview", "the profile's Run command did not answer on the preview URL")


def stop_preview(proc):
    """Stop what --start started: the whole process group, politely first."""
    if proc is None:
        return
    for sig, wait in ((signal.SIGTERM, 5), (signal.SIGKILL, 2)):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        try:
            proc.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            continue


def parse_shots(args, pages):
    shots = []
    for s in args.shot or []:
        name, sep, path = s.partition("=")
        if not sep or not NAME.match(name) or sp.check_path(path):
            raise BadInput(f"--shot must be <name>=<path>, name in a-z 0-9 -, path starting with /: {name[:80]}")
        shots.append((name, path))
    if args.smoke:
        if not pages:
            raise BadProfile("--smoke needs `- Main pages:` in the profile's ## Preview")
        for path in pages:
            why = sp.check_path(path)
            if why:
                raise BadProfile(f"Main pages in the profile's ## Preview: {sp.safe_path(path)}: {why}")
            slug = re.sub(r"[^a-z0-9]+", "-", sp.safe_path(path).lower()).strip("-") or "home"
            name = f"smoke-{slug}"[:76]
            same = sum(1 for n, _ in shots if n == name or re.fullmatch(re.escape(name) + r"-\d+", n))
            shots.append((f"{name}-{same + 1}" if same else name, path))
    if not shots:
        raise BadInput("nothing to capture: give --shot <name>=<path> or --smoke")
    if len({n for n, _ in shots}) != len(shots):
        raise BadInput("two shots share a name")
    return shots


def parse_viewports(value):
    try:
        vps = [int(v) for v in value.split(",") if v]
    except ValueError:
        raise BadInput(f"--viewport takes widths like 375,768,1280: {value}")
    if not vps or any(not VIEWPORTS[0] <= v <= VIEWPORTS[1] for v in vps):
        raise BadInput(f"viewport widths must be {VIEWPORTS[0]}–{VIEWPORTS[1]}")
    return sorted(set(vps))


def inside(root, rel):
    real_root = os.path.realpath(root)
    real = os.path.realpath(os.path.join(root, rel))
    return real == real_root or real.startswith(real_root + os.sep)


def load_manifest(path):
    try:
        data = json.load(open(path, encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("images"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "images": []}


def capture(root, task, shots, viewports, assets=None, start=False):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        raise Refused("no-browser", INSTALL_HINT)
    base, allowed, _, user_docs = settings(root)
    ev = os.path.join(root, ".uno", "evidence", task)
    raw = os.path.join(ev, "raw")
    copy_to = None
    if assets:
        folder = (user_docs or "docs/user-guide/").split()[0]
        rel = os.path.join(folder, "assets", assets)
        if os.path.isabs(folder) or not inside(root, rel):
            raise BadInput("the User docs folder must be inside the repo")
        copy_to = os.path.join(root, rel)
    os.makedirs(raw, exist_ok=True)
    manifest_path = os.path.join(ev, "manifest.json")
    manifest = load_manifest(manifest_path)
    done, stopped = [], None
    source, proc = ensure_preview(root, base, start)
    try:
        try:
            pw = sync_playwright().start()
        except Exception:
            raise Refused("no-browser", "Playwright could not start")
        try:
            try:
                browser = launch(pw, allowed)
            except Exception:
                raise Refused("no-browser", INSTALL_HINT)
            try:
                for name, path in shots:
                    url = urljoin(base, path)
                    for vp in viewports:
                        done.append({**one_shot(browser, url, path, name, vp, allowed, raw), "preview": source})
            except Refused as e:
                stopped = e  # keep what was captured before the stop in the manifest
            finally:
                browser.close()
        finally:
            pw.stop()
    finally:
        stop_preview(proc)
    if stopped and not done:
        raise stopped
    files = {d["file"] for d in done}
    manifest["images"] = [i for i in manifest["images"] if i.get("file") not in files] + done
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    if copy_to:
        os.makedirs(copy_to, exist_ok=True)
        for d in done:
            shutil.copyfile(os.path.join(ev, d["file"]), os.path.join(copy_to, os.path.basename(d["file"])))
    if stopped:
        stopped.done = done
        raise stopped
    return done, copy_to


def scrub(text, path=""):
    """Console text without hosts, query strings or the values of the opened path's query."""
    out = re.sub(r"[a-z][a-z0-9+.-]*://[^\s'\"<>]+", "<url>", str(text), flags=re.I)
    values = {v for part in path.partition("?")[2].split("&") for v in (part.partition("=")[2],) if len(v) > 1}
    for v in sorted(values | {unquote(v) for v in values}, key=len, reverse=True):
        out = out.replace(v, "<value>")
    return out[:200]


def one_shot(browser, url, path, name, vp, allowed, raw):
    shown = sp.safe_path(path)
    ctx = browser.new_context(viewport={"width": vp, "height": HEIGHT}, accept_downloads=False,
                              service_workers="block")
    errors, blocked, uncaught = [], [], []

    def on_page_error(e):
        uncaught.append(1)
        errors.append(scrub(str(e), path))

    def route(r):
        if host_ok(r.request.url, allowed) or r.request.url.startswith(("data:", "blob:", "about:")):
            r.continue_()
        else:
            blocked.append(1)
            r.abort()

    try:
        ctx.route("**/*", route)
        ctx.route_web_socket(re.compile(".*"), lambda ws: ws.connect_to_server() if host_ok(ws.url, allowed) else blocked.append(1))
        page = ctx.new_page()
        page.on("console", lambda m: m.type == "error" and errors.append(scrub(m.text, path)))
        page.on("pageerror", on_page_error)
        page.on("dialog", lambda d: d.dismiss())
        try:
            resp = page.goto(url, wait_until="load", timeout=TIMEOUT_MS)
        except Exception:
            raise Refused("no-preview", f"{shown} did not load (is the app running? profile `Run`)")
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        if not host_ok(page.url, allowed):
            raise Refused("no-preview", f"{shown} redirected to a host that is not allowed")
        if page.locator("input[type=password]").count():
            raise Refused("login-needed", f"{shown} shows a password field; the owner signs in by hand")
        file = f"{name}-{vp}.png"
        out = os.path.join(raw, file)
        page.screenshot(path=out, full_page=True)
        digest = hashlib.sha256(open(out, "rb").read()).hexdigest()
        return {
            "file": f"raw/{file}",
            "path": shown,
            "viewport": vp,
            "status": resp.status if resp else None,
            "console_errors": len(errors),
            "page_errors": len(uncaught),
            "errors": errors[:MAX_ERRORS],
            "blocked_requests": len(blocked),
            "sha256": digest,
            "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    finally:
        ctx.close()


def known_task(root, task):
    """True when .uno/tasks/<task>/ exists or .uno/tasks.md has a row for it (Gamma's design mode
    captures BEFORE before approval, when the folder does not exist yet)."""
    if os.path.isdir(os.path.join(root, ".uno", "tasks", task)):
        return True
    try:
        text = open(os.path.join(root, ".uno", "tasks.md"), encoding="utf-8").read()
    except OSError:
        return False
    return re.search(rf"^\|\s*{re.escape(task)}\s*\|", text, re.M) is not None


def check(root):
    """--check: everything that would stop a screen test later, named now. Returns the exit code."""
    pv = preview(root)
    if (pv.get("url") or "").split()[:1] == ["none"]:
        print("- no screens: the profile's ## Preview says `URL: none`\nREADY: yes")
        return 0
    problems, code, running = [], 0, False
    try:
        base, _, pages, _ = settings(root)
        running = answers(base)
        if not pages:
            problems.append("no `- Main pages:` in the profile's ## Preview, so the smoke check has nothing to open")
        problems += [f"Main pages: {sp.safe_path(p)}: {why}" for p in pages for why in (sp.check_path(p),) if why]
    except Refused as e:
        problems.append(str(e))
    if not running and not run_command(root):
        problems.append("no `- Run:` command in backticks: UNO cannot start the app, and it is not running now")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
    except Exception:
        problems.append(INSTALL_HINT)
        code = 4
    for p in problems:
        print(f"- {p}")
    if (pv.get("interact") or "").split()[:1] != ["allowed"]:
        print("- note: clicking is off (`- Interact: allowed` is missing), so plans can use smoke or by-hand, not steps")
    print(f"READY: {'no' if problems else 'yes'}")
    return code or (1 if problems else 0)


def smoke_outcome(done):
    """("pass" or "fail", pages) of the smoke shots: a page fails on HTTP 400+ or an uncaught error."""
    pages = [{k: d[k] for k in ("path", "viewport", "status", "console_errors", "page_errors")}
             for d in done if d["file"].startswith("raw/smoke-")]
    bad = any((p["status"] or 0) >= 400 or p["page_errors"] for p in pages)
    return ("fail" if bad else "pass"), pages


def main(argv=None):
    ap = argparse.ArgumentParser(prog="doc_capture.py", description=__doc__.split("\n")[0])
    ap.add_argument("--task")
    ap.add_argument("--check", action="store_true", help="say whether this machine and the profile are ready; opens nothing")
    ap.add_argument("--shot", action="append", help="<name>=<path>, e.g. footer-after=/")
    ap.add_argument("--smoke", action="store_true", help="one shot per `Main pages` entry")
    ap.add_argument("--viewport", default="1280", help="widths, e.g. 375,768,1280")
    ap.add_argument("--assets", help="also copy the images to <User docs>/assets/<doc>/")
    ap.add_argument("--start", action="store_true",
                    help="if the preview is not running, run the profile's Run command and stop it afterwards")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 3 if e.code else 0
    root = os.getcwd()
    known = False
    try:
        if args.check:
            return check(root)
        if not args.task or not TASK.match(args.task):
            raise BadInput("--task must be a task id like T1")
        if not known_task(root, args.task):
            raise BadInput(f"{args.task} is not in .uno/tasks.md or .uno/tasks/ (wrong task id, or not the repo root)")
        if args.assets is not None and not NAME.match(args.assets):
            raise BadInput("--assets takes a document name in a-z 0-9 -")
        known = True
        _, _, pages, _ = settings(root)
        shots = parse_shots(args, pages)
        viewports = parse_viewports(args.viewport)
        done, copy_to = capture(root, args.task, shots, viewports, args.assets, args.start)
    except BadInput as e:
        if known and args.smoke and isinstance(e, BadProfile):
            sp.write_result(root, args.task, "smoke", {"result": "not-done", "reason": "bad-profile", "pages": []})
        print(f"CAPTURE: bad input — {e}")
        return 3
    except Refused as e:
        for d in getattr(e, "done", []):
            print(f"- .uno/evidence/{args.task}/{d['file']} — {d['path']} @{d['viewport']} — HTTP {d['status']}")
        if args.smoke:
            sp.write_result(root, args.task, "smoke", {"result": "not-done", "reason": e.code, "pages": smoke_outcome(getattr(e, "done", []))[1]})
        print(f"CAPTURE: refused — {e}")
        print(f"REASON: {e.code}")
        return 4 if e.code == "no-browser" else 1
    for d in done:
        print(f"- .uno/evidence/{args.task}/{d['file']} — {d['path']} @{d['viewport']} — HTTP {d['status']} — "
              f"console errors: {d['console_errors']}" + (f" — blocked requests to other hosts: {d['blocked_requests']}"
                                                         if d["blocked_requests"] else ""))
    if args.smoke:
        result, pages = smoke_outcome(done)
        sp.write_result(root, args.task, "smoke", {"result": result, "reason": None, "pages": pages})
        print(f"SMOKE: {result}")
    if copy_to:
        print(f"copied to {os.path.relpath(copy_to, root)}/")
    print(f"CAPTURE: ok — {len(done)} image(s), manifest .uno/evidence/{args.task}/manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
