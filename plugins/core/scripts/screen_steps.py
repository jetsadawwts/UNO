#!/usr/bin/env python3
"""Run the screen steps of an approved plan in headless Chromium (v0.5.59). Run by Delta (verify):

    python3 <plugin>/scripts/screen_steps.py --task T63 --start

What it does
- reads `## Screen steps` of .uno/plans/<task>.md (the language is in screen_plan.py): opens pages, clicks,
  types, waits, checks what the page shows and which requests it sent, and takes screenshots;
- each flow gets a new, empty browser; a failed step ends its flow and the next flow still runs;
- writes the `steps` part of .uno/evidence/<task>/screen.json and the images to raw/ and manifest.json.

What it refuses
- a plan the owner has not approved, or that changed after approval;
- a profile without `- Data: fake` and `- Interact: allowed` (clicking can write data: only the owner allows it);
- hosts other than localhost and `Allowed hosts`: requests and WebSockets to them are aborted;
- a page with a password field: everything stops (`login-needed`);
- a button or field that matches more than one element: it never picks one.

Never stored or printed: typed text, query values, request or answer bodies, host names.
Exit codes: 0 every flow passed · 1 a flow failed, or refused (reason on the last line) · 3 bad input ·
4 no Playwright or no browser. Standard library plus Playwright; nothing is installed.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl, unquote_plus, urljoin, urlparse

import doc_capture as dc
import screen_plan as sp

QUIET_S = 1.0
FIELD_VALUES = "els => els.filter(e => e.type !== 'password').map(e => e.tagName === 'SELECT' ? [...e.selectedOptions].map(o => o.text).join(' ') : e.value || '')"


class StepFailed(Exception):
    """A step that did not hold; the text never quotes the page, the plan's typed text or a request."""


class Session:
    """One flow's browser context and what it has sent since the last `open`."""

    def __init__(self, browser, base, allowed, viewport, timeout):
        self.base, self.allowed, self.timeout = base, allowed, timeout
        self.sent, self.pending, self.last = [], set(), time.time()
        self.noted, self.count = {}, 0  # noted values with the number of their request; `open` does not reset the count
        self.blocked = self.bad = 0
        self.ctx = browser.new_context(viewport={"width": viewport, "height": dc.HEIGHT}, accept_downloads=False,
                                       service_workers="block")
        self.ctx.route("**/*", self.on_route)
        self.ctx.route_web_socket(re.compile(".*"), self.on_socket)
        # on the context, so requests of a new tab count too
        self.ctx.on("dialog", lambda d: d.dismiss())
        self.ctx.on("request", self.on_request)
        self.ctx.on("requestfinished", self.on_done)
        self.ctx.on("requestfailed", self.on_done)
        self.ctx.on("response", self.on_response)
        self.page = self.ctx.new_page()

    def on_route(self, r):
        if dc.host_ok(r.request.url, self.allowed) or r.request.url.startswith(("data:", "blob:", "about:")):
            r.continue_()
        else:
            self.blocked += 1
            r.abort()

    def on_socket(self, ws):
        if dc.host_ok(ws.url, self.allowed):
            ws.connect_to_server()
        else:
            self.blocked += 1  # not connected: the page's socket never leaves the browser (ws.close() here hangs)

    def on_request(self, req):
        self.last = time.time()
        if not dc.host_ok(req.url, self.allowed):
            return
        if req.resource_type != "eventsource":  # a stream that stays open is not an answer to wait for
            self.pending.add(req)
        p = urlparse(req.url)
        try:
            body = (req.post_data_buffer or b"").decode("utf-8", "replace")
        except Exception:
            body = ""
        url = p.path + ("?" + p.query if p.query else "")
        self.count += 1
        self.sent.append((readable(url), readable(body) + "\n" + readable(p.query), (body, p.query), self.count))

    def on_done(self, req):
        self.last = time.time()
        self.pending.discard(req)

    def on_response(self, resp):
        if resp.status >= 500:
            self.bad += 1

    def settle(self):
        """Until every request has its answer and nothing was sent for a second. "It is not there" can only
        be said then, so a request that never ends is a failure."""
        end = time.time() + self.timeout
        while self.pending or time.time() - self.last < QUIET_S:
            if time.time() >= end:
                raise StepFailed("the page was still waiting for an answer, so this could not be checked")
            self.page.wait_for_timeout(100)

    def until(self, check, why):
        """Poll `check` until it is true or the step's time is over."""
        end = time.time() + self.timeout
        while True:
            if check():
                return
            if time.time() >= end:
                raise StepFailed(why)
            self.page.wait_for_timeout(100)

    def frames(self):
        return [f for p in self.ctx.pages for f in p.frames]

    def target(self, kind, name, nth=None):
        p = self.page
        loc = {"button": lambda: p.get_by_role("button", name=name, exact=True), "link": lambda: p.get_by_role("link", name=name, exact=True),
               "label": lambda: p.get_by_label(name, exact=True), "placeholder": lambda: p.get_by_placeholder(name, exact=True),
               "text": lambda: p.get_by_text(name, exact=True), "testid": lambda: p.get_by_test_id(name)}[kind]()
        loc = loc.filter(visible=True)
        self.until(loc.count, f"no visible {kind} with that name")
        if nth:
            self.until(lambda: loc.count() >= nth[1], f"fewer than {nth[1]} elements match")
        if loc.count() != (nth[1] if nth else 1):
            raise StepFailed(f"{loc.count()} elements match" + (f", not {nth[1]}" if nth else ""))
        loc = loc.nth(nth[0] - 1) if nth else loc
        if (loc.get_attribute("type", timeout=int(self.timeout * 1000)) or "").lower() == "password":
            raise dc.Refused("login-needed", "a step names a password field; the owner signs in by hand")
        return loc

    def shows(self, text):
        """On any open page, in any frame."""
        return any(f.get_by_text(text).filter(visible=True).count() for f in self.frames())

    def in_a_field(self, text):
        return any(text.lower() in v.lower() for f in self.frames()
                   for v in f.locator("input, textarea, select").filter(visible=True).evaluate_all(FIELD_VALUES))

    def do(self, step):
        a, ms = step.args, int(self.timeout * 1000)
        if step.verb == "open":
            self.sent, self.pending = [], set()
            try:
                self.page.goto(urljoin(self.base, a[0]), wait_until="load", timeout=max(ms, dc.TIMEOUT_MS))
            except Exception:
                raise StepFailed("the page did not load")
        elif step.verb == "click":
            self.target(*a).click(timeout=ms)
        elif step.verb == "fill":
            self.target(*a[:2], *a[3:]).fill(a[2], timeout=ms)
        elif step.verb == "select":
            self.target(*a[:2], *a[3:]).select_option(label=a[2], timeout=ms)
        elif step.verb == "press":
            self.page.keyboard.press(a[0])
        elif step.verb == "wait":
            self.page.wait_for_timeout(a[0] * 1000)
        elif step.verb == "text":
            self.until(lambda: self.shows(a[0]), "the text is not on the page")
        elif step.verb == "no-text":
            self.settle()
            if self.shows(a[0]):
                raise StepFailed("the text is on the page")
            if self.in_a_field(a[0]):
                raise StepFailed("the text is in a field on the page")
        elif step.verb == "url-has":
            self.until(lambda: a[0] in self.address(), "the address does not have it")
        elif step.verb == "url-without":
            self.settle()
            if a[0] in self.address():
                raise StepFailed("the address has it")
        elif step.verb == "requests":
            count = lambda: sum(a[0] in url for url, *_ in self.sent)
            if a[1]:
                self.until(lambda: count() >= a[1], f"sent {count()} times, not {a[1]}")
            self.settle()
            if count() != a[1]:
                raise StepFailed(f"sent {count()} times, not {a[1]}")
        elif step.verb in ("body-with", "body-without"):
            self.until(lambda: any(a[0] in url for url, *_ in self.sent), "no such request was sent")
            self.settle()
            has = a[1] in [body for url, body, *_ in self.sent if a[0] in url][-1]
            if has != (step.verb == "body-with"):
                raise StepFailed("the request does not have the field" if not has else "the request has the field")

        elif step.verb in ("note", "field-same", "field-other"):
            since = 0 if step.verb == "note" else self.noted[a[2]][1]
            self.until(lambda: any(a[0] in url and k > since for url, *_, k in self.sent),
                       "no new request was sent since the note" if since else "no such request was sent")
            self.settle()
            raw, number = [(raw, k) for url, _, raw, k in self.sent if a[0] in url][-1]
            value = field_value(*raw, a[1])
            if value is None:
                raise StepFailed("the request has no such field, or it is empty")
            if step.verb == "note":
                self.noted[a[2]] = value, number  # kept in memory for this flow only
            elif (value == self.noted[a[2]][0]) != (step.verb == "field-same"):
                raise StepFailed("the value is the noted one" if step.verb == "field-other" else "the value is not the noted one")

    def address(self):
        p = urlparse(self.page.url)
        return p.path + ("?" + p.query if p.query else "") + ("#" + p.fragment if p.fragment else "")

    def guard(self):
        """Before and after every step: still on allowed hosts, and no login page."""
        for f in self.frames():
            if not f.url.startswith(("about:", "blob:", "data:", "chrome-error:")) and f.url and not dc.host_ok(f.url, self.allowed):
                raise dc.Refused("no-preview", "the page moved to a host that is not allowed")
            if f.locator("input[type=password]").count():
                raise dc.Refused("login-needed", "a password field is shown; the owner signs in by hand")

    def shot(self, raw, name, viewport, source):
        file = f"{name}-{viewport}.png"
        self.page.screenshot(path=os.path.join(raw, file), full_page=True)
        with open(os.path.join(raw, file), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        return {"file": f"raw/{file}", "path": sp.safe_path(self.address()), "viewport": viewport, "status": None, "console_errors": 0,
                "errors": [], "blocked_requests": self.blocked, "sha256": digest,
                "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "preview": source}


def field_value(body, query, field):
    """A request field as text: JSON at any depth (nearest the top first), a form, or the query. None when missing,
    empty, or not a plain value."""
    try:
        level = [json.loads(body)]
    except ValueError:
        level = []
    while level:
        for d in level:
            if isinstance(d, dict) and field in d:
                v = d[field]
                return None if v is None or v == "" or isinstance(v, (dict, list)) else v if isinstance(v, str) else json.dumps(v)
        level = [c for d in level for c in (d.values() if isinstance(d, dict) else d if isinstance(d, list) else ())]
    part = re.search(r'name="' + re.escape(field) + r'"[^\r\n]*\r\n(?:[^\r\n]+\r\n)*\r\n(.*?)\r\n--', body, re.S)
    if part:
        return part.group(1) or None
    return next((v for text in (body, query) for k, v in parse_qsl(text) if k == field), None)


def readable(text):
    """The text as sent, plus its decoded forms, so Thai in a URL, a form or \\u-escaped JSON is found."""
    out = [text, unquote_plus(text)]
    try:
        out.append(json.dumps(json.loads(text), ensure_ascii=False))
    except ValueError:
        pass
    return "\n".join(dict.fromkeys(out))


def run_flow(browser, flow, base, allowed, viewport, timeout, raw, source):
    """(result dict, images, blocked count). A Refused passes through: it stops the whole run."""
    s, images = Session(browser, base, allowed, viewport, timeout), []
    out = {"name": flow.name, "scenarios": flow.scenarios, "result": "pass", "failed_step": None, "why": None}
    try:
        for n, step in enumerate(flow.steps, 1):
            try:
                s.guard()
                if step.verb == "shot":
                    images.append(s.shot(raw, f"steps-{flow.name}-{step.args[0]}", viewport, source))
                else:
                    s.do(step)
                    s.guard()
            except dc.Refused:
                raise
            except Exception as e:
                if not dc.answers(base):
                    raise dc.Refused("no-preview", "the app stopped answering during the test")
                why = str(e) if isinstance(e, StepFailed) else "the element could not be used"
                if s.bad:
                    why += f"; {s.bad} request(s) answered with a server error"
                out.update(result="fail", failed_step=n, why=why)
                s.guard()
                try:
                    images.append(s.shot(raw, f"steps-{flow.name}-failed", viewport, source))
                except Exception:
                    pass
                break
        return out, images, s.blocked
    finally:
        s.ctx.close()


def save_images(ev, images):
    path = os.path.join(ev, "manifest.json")
    manifest = dc.load_manifest(path)
    files = {i["file"] for i in images}
    manifest["images"] = [i for i in manifest["images"] if i.get("file") not in files] + images
    with open(path, "w", encoding="utf-8") as f:
        dc.json.dump(manifest, f, indent=2)
        f.write("\n")


def not_run(flow):
    return {"name": flow.name, "scenarios": flow.scenarios, "result": "not-run", "failed_step": None, "why": None}


def run_all(root, task, flows, only, viewport, timeout, start):
    """Runs the flows and writes the results; returns the flow results, the number of blocked requests and what stopped the run."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        raise dc.Refused("no-browser", dc.INSTALL_HINT)
    base, allowed, _, _ = dc.settings(root)
    ev = os.path.join(root, ".uno", "evidence", task)
    raw = os.path.join(ev, "raw")
    os.makedirs(raw, exist_ok=True)
    results, images, blocked, stopped = [], [], 0, None
    source, proc = dc.ensure_preview(root, base, start)
    try:
        try:
            pw = sync_playwright().start()
        except Exception:
            raise dc.Refused("no-browser", "Playwright could not start")
        try:
            try:
                browser = dc.launch(pw, allowed)
            except Exception:
                raise dc.Refused("no-browser", dc.INSTALL_HINT)
            try:
                for flow in flows:
                    if stopped or only and flow.name != only:
                        results.append(not_run(flow))
                        continue
                    try:
                        out, shots, n = run_flow(browser, flow, base, allowed, viewport, timeout, raw, source)
                    except dc.Refused as e:  # stops the run; what earlier flows showed is kept
                        stopped, out, shots, n = e, {**not_run(flow), "why": str(e)}, [], 0
                    results.append(out)
                    images += shots
                    blocked += n
            finally:
                browser.close()
        finally:
            pw.stop()
    finally:
        dc.stop_preview(proc)
        if images:
            save_images(ev, images)
    return results, blocked, stopped


def main(argv=None):
    ap = argparse.ArgumentParser(prog="screen_steps.py", description=__doc__.split("\n")[0])
    ap.add_argument("--task", required=True)
    ap.add_argument("--flow", help="run one flow only (the result is then not a pass for the task)")
    ap.add_argument("--viewport", default="1280", help="one width, e.g. 375")
    ap.add_argument("--timeout", type=int, default=20, help="seconds per step, 1 to 60")
    ap.add_argument("--start", action="store_true", help="if the preview is not running, run the profile's Run command and stop it afterwards")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 3 if e.code else 0
    root = os.getcwd()
    try:
        if not dc.TASK.match(args.task):
            raise dc.BadInput("--task must be a task id like T1")
        if not dc.known_task(root, args.task):
            raise dc.BadInput(f"{args.task} is not in .uno/tasks.md or .uno/tasks/ (wrong task id, or not the repo root)")
        viewports = dc.parse_viewports(args.viewport)
        if len(viewports) != 1 or not 1 <= args.timeout <= 60:
            raise dc.BadInput("--viewport takes one width and --timeout 1 to 60")
        plan = os.path.join(root, ".uno", "plans", f"{args.task}.md")
        try:
            with open(plan, encoding="utf-8") as f:
                flows = sp.parse_flows(f.read())
        except OSError:
            raise dc.BadInput(f"no plan .uno/plans/{args.task}.md")
        except sp.PlanError as e:
            raise dc.BadInput(f"plan {args.task}, {e}")
        if not flows:
            raise dc.BadInput(f"plan {args.task} has no flows in `## Screen steps`")
        if args.flow and args.flow not in [f.name for f in flows]:
            raise dc.BadInput(f"the plan has no flow named {args.flow}")
    except dc.BadInput as e:
        print(f"SCREEN: bad input — {e}")
        return 3
    try:
        problem = sp.approval_problem(plan)
        if problem:
            raise dc.Refused("plan-not-approved", f"the plan is {problem}: only the owner's `approve {args.task}` lets its steps run")
        dc.settings(root)  # Data: fake and the hosts, before anything is started
        if dc.preview(root).get("interact", "").split()[:1] != ["allowed"]:
            raise dc.Refused("interact-not-allowed", "the owner has not allowed clicking here. After checking that the app talks to a test "
                                                     "backend only, the owner adds `- Interact: allowed` to ## Preview in .uno/project-profile.md")
        results, blocked, stopped = run_all(root, args.task, flows, args.flow, viewports[0], args.timeout, args.start)
    except (dc.Refused, dc.BadInput) as e:
        code = getattr(e, "code", "no-preview")
        sp.write_result(root, args.task, "steps", {"result": "not-done", "reason": code, "steps": sp.steps_hash(flows),
                                                   "flows": [not_run(f) for f in flows]})
        print(f"SCREEN: not done — {e}")
        print(f"REASON: {code}")
        return 4 if code == "no-browser" else 1
    done = sp.write_result(root, args.task, "steps", {"result": "not-done", "reason": stopped.code if stopped else "other",
                                                      "steps": sp.steps_hash(flows), "flows": results})
    for r in results:
        tail = f" — step {r['failed_step']}: {r['why']}" if r["failed_step"] else f" — {r['why']}" if r["why"] else ""
        print(f"- {r['name']} ({', '.join(r['scenarios'])}): {r['result'].upper()}{tail}")
    if blocked:
        print(f"blocked requests to other hosts: {blocked}")
    if done["failed_before"] and done["result"] == "pass":
        print("note: these steps failed before on this same commit; the PR will say so")
    print(f"SCREEN: {done['result'].replace('-', ' ')} — .uno/evidence/{args.task}/screen.json")
    if stopped:
        print(f"REASON: {stopped.code}")
    return 1 if stopped or any(r["result"] == "fail" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
