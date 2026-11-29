#!/usr/bin/env python3
"""Check Theta's HTML user documents (v0.5.32, phase 4; proposal §E step 6).

    python3 <plugin>/scripts/doc_check.py docs/user-guide/index.html docs/user-guide/export.html

Rules, per file:
- well-formed: every opened element is closed in order (void elements excepted);
- a `<meta name="viewport">` tag; exactly one `h1`; headings never skip a level going down;
- every `img` has an `alt` attribute and its `src` is a relative file that exists;
- nothing is loaded from the internet (`src`, stylesheet `href` must be relative);
- relative links resolve to a file, and `#anchors` to an `id` in the target page;
- no absolute local paths (`/Users/…`, `/home/…`, `C:\\…`, `file://`);
- no e-mail addresses (except example domains), 13-digit ID numbers, long secret-like tokens,
  IP addresses other than loopback, or URLs to hosts other than localhost / example domains;
- with Playwright: no horizontal scroll at 375, 768 and 1280 px.
A warning (not a failure) when `<doc>.md` beside the HTML was changed after it (v0.5.35).

Exit codes: 0 all rules pass · 1 a rule fails · 2 pass, but the layout was not checked (no Playwright:
report `conditionally-complete — no-browser` only if the plan needs the layout check) · 3 bad input.
Standard library plus optional Playwright; nothing is installed.
"""
import os
import re
import sys
from html.parser import HTMLParser
from urllib.parse import unquote, urlparse

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
        "track", "wbr"}
OPTIONAL_END = {"p", "li", "dt", "dd", "tr", "td", "th", "thead", "tbody", "tfoot", "option", "colgroup",
                "rt", "rp", "optgroup", "caption"}
# Same patterns as scripts/check_no_company_data.py (kept in sync by tests/test_doc_check.py).
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
THAI_ID = re.compile(r"(?<!\d)\d{13}(?!\d)")
SECRET = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]{40,}(?![A-Za-z0-9+/=_-])")
IPV4 = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])")
URL = re.compile(r"\b[a-z][a-z0-9+.-]*://([^/\s'\"<>:]+)", re.I)
LOCAL_PATH = re.compile(r"(/Users/|/home/[a-z]|[A-Za-z]:\\|file://)")
SAFE_DOMAINS = ("example.com", "example.org", "example.net", "example.invalid", "example", "invalid", "test",
                "localhost")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
WIDTHS = (375, 768, 1280)


def safe_domain(host):
    host = host.lower().rstrip(".")
    return host in LOCAL_HOSTS or any(host == d or host.endswith("." + d) for d in SAFE_DOMAINS)


class Doc(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.problems = [], []
        self.headings, self.imgs, self.links, self.loads, self.ids = [], [], [], [], set()
        self.viewport = False
        self.text = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append((int(tag[1]), self.getpos()[0]))
        if tag == "meta" and (a.get("name") or "").lower() == "viewport":
            self.viewport = True
        if tag == "img":
            self.imgs.append((a, self.getpos()[0]))
        if tag == "a" and a.get("href") is not None:
            self.links.append((a["href"], self.getpos()[0]))
        for key in ("src", "srcset", "poster", "data"):
            if a.get(key) and tag != "img":
                self.loads.append((a[key], self.getpos()[0]))
        if tag == "link" and a.get("href"):
            self.loads.append((a["href"], self.getpos()[0]))
        for v in a.values():
            if v:
                self.text.append((v, self.getpos()[0]))
        if tag not in VOID:
            self.stack.append((tag, self.getpos()[0]))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack and self.stack[-1][0] != tag and self.stack[-1][0] in OPTIONAL_END:
            self.stack.pop()
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
        else:
            self.problems.append(f"line {self.getpos()[0]}: </{tag}> does not close an open <{tag}>")

    def handle_data(self, data):
        self.text.append((data, self.getpos()[0]))

    def handle_comment(self, data):
        self.text.append((data, self.getpos()[0]))


def parse(path):
    d = Doc()
    d.feed(open(path, encoding="utf-8").read())
    d.close()
    return d


def is_remote(ref):
    return bool(re.match(r"(?i)([a-z][a-z0-9+.-]*:)?//", ref)) and not ref.lower().startswith("data:")


def check_file(path, cache):
    problems = []
    try:
        d = cache.setdefault(os.path.realpath(path), parse(path))
    except (OSError, UnicodeDecodeError) as e:
        return [f"cannot read: {e.__class__.__name__}"]
    problems += d.problems
    for tag, line in d.stack:
        if tag not in OPTIONAL_END and tag not in ("html", "body", "head"):
            problems.append(f"line {line}: <{tag}> is never closed")
    if not d.viewport:
        problems.append('no <meta name="viewport"> tag')
    h1 = [ln for lvl, ln in d.headings if lvl == 1]
    if len(h1) != 1:
        problems.append(f"{len(h1)} h1 headings (want exactly one)")
    prev = 0
    for lvl, ln in d.headings:
        if prev and lvl > prev + 1:
            problems.append(f"line {ln}: h{lvl} after h{prev} skips a level")
        prev = lvl
    here = os.path.dirname(os.path.abspath(path))
    for a, ln in d.imgs:
        if "alt" not in a:
            problems.append(f"line {ln}: img without alt")
        src = a.get("src") or ""
        if not src:
            problems.append(f"line {ln}: img without src")
        elif src.startswith("data:"):
            pass
        elif is_remote(src) or src.startswith("/"):
            problems.append(f"line {ln}: img src is not relative")
        elif not os.path.isfile(os.path.join(here, unquote(urlparse(src).path))):
            problems.append(f"line {ln}: image not found: {src}")
    for ref, ln in d.loads:
        if is_remote(ref):
            problems.append(f"line {ln}: loads from the internet: {ref[:60]}")
    for href, ln in d.links:
        if is_remote(href) or re.match(r"(?i)(mailto|tel|javascript):", href):
            continue
        target, _, anchor = href.partition("#")
        target = unquote(urlparse(target).path) if target else ""
        if target.startswith("/"):
            problems.append(f"line {ln}: link is not relative: {href}")
            continue
        file = os.path.join(here, target) if target else os.path.abspath(path)
        if os.path.isdir(file):
            file = os.path.join(file, "index.html")
        if not os.path.isfile(file):
            problems.append(f"line {ln}: link target not found: {href}")
        elif anchor and file.endswith((".html", ".htm")):
            try:
                ids = cache.setdefault(os.path.realpath(file), parse(file)).ids
            except (OSError, UnicodeDecodeError):
                ids = set()
            if unquote(anchor) not in ids:
                problems.append(f"line {ln}: anchor not found: {href}")
    for text, ln in d.text:
        problems += content_problems(text, ln)
    return sorted(set(problems), key=lambda p: (int(re.match(r"line (\d+)", p).group(1)) if p.startswith("line ") else 0, p))


def content_problems(text, ln):
    out = []
    if LOCAL_PATH.search(text):
        out.append(f"line {ln}: absolute local path")
    for m in EMAIL.finditer(text):
        if not safe_domain(m.group(0).rsplit("@", 1)[1]):
            out.append(f"line {ln}: e-mail address")
    if THAI_ID.search(text):
        out.append(f"line {ln}: 13-digit ID number")
    if not text.lstrip().startswith("data:"):  # an inline image is not a secret
        for m in SECRET.finditer(text):
            token = m.group(0)
            if re.search(r"\d", token) and re.search(r"[A-Za-z]", token):
                out.append(f"line {ln}: secret-like token")
                break
    for m in IPV4.finditer(text):
        parts = [int(x) for x in m.groups()]
        if all(p <= 255 for p in parts) and parts[0] != 127 and parts != [0, 0, 0, 0]:
            out.append(f"line {ln}: IP address")
    for m in URL.finditer(text):
        if not safe_domain(m.group(1)):
            out.append(f"line {ln}: URL to a real host")
    return out


def layout_problems(paths):
    """None when Playwright is unavailable; else a dict path → problems."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    out = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                for path in paths:
                    for w in WIDTHS:
                        ctx = browser.new_context(viewport={"width": w, "height": 800})
                        ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(("file:", "data:"))
                                  else r.abort())
                        page = ctx.new_page()
                        page.goto("file://" + os.path.abspath(path), wait_until="load")
                        wide = page.evaluate("document.documentElement.scrollWidth > "
                                             "document.documentElement.clientWidth + 1")
                        if wide:
                            out.setdefault(path, []).append(f"horizontal scroll at {w}px")
                        ctx.close()
            finally:
                browser.close()
    except Exception:
        return None
    return out


def markdown_newer(path):
    """The `<doc>.md` beside `<doc>.html` when it was modified after the HTML, else None (v0.5.35).
    A warning only: file times are not reliable after a checkout."""
    md = os.path.splitext(path)[0] + ".md"
    try:
        if os.path.getmtime(md) > os.path.getmtime(path) + 1:
            return md
    except OSError:
        pass
    return None


def main(argv=None):
    paths = list(sys.argv[1:] if argv is None else argv)
    if not paths or any(p.startswith("-") for p in paths):
        print("usage: doc_check.py <file.html> [<file.html> …]")
        return 3
    missing = [p for p in paths if not (os.path.isfile(p) and p.lower().endswith((".html", ".htm")))]
    if missing:
        print(f"DOC CHECK: bad input — not an HTML file: {', '.join(missing)}")
        return 3
    cache, failed = {}, False
    results = {p: check_file(p, cache) for p in paths}
    layout = layout_problems(paths)
    for p in paths:
        probs = results[p] + ((layout or {}).get(p) or [])
        failed = failed or bool(probs)
        print(f"- {p}: " + ("ok" if not probs else f"{len(probs)} problem(s)"))
        for pr in probs:
            print(f"    {pr}")
        stale = markdown_newer(p)
        if stale:
            print(f"    warning: {stale} changed after the HTML: regenerate the HTML from the Markdown")
    if failed:
        print("DOC CHECK: fail")
        return 1
    if layout is None:
        print("DOC CHECK: pass — layout not checked (no-browser)")
        return 2
    print("DOC CHECK: pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
