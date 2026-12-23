#!/usr/bin/env python3
"""Tests for plugins/core/scripts/doc_check.py (v0.5.32, phase 4): a good page passes and every rule
fails on its own bad fixture. The layout case needs Playwright and Chromium and is skipped otherwise.
Run: python3 tests/test_doc_check.py
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins" / "core" / "scripts" / "doc_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import doc_check as dcheck  # noqa: E402

# A 1x1 PNG. Fixtures that look like personal data are built at runtime so the repo data check
# (scripts/check_no_company_data.py) does not flag this file.
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000" "1f15c489"
                    "0000000d49444154789c636000000200015" "4a24f5d" "000000004945" "4e44ae426082")
AT = "@"

GOOD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Guide</title>
<style>img{{max-width:100%}}</style></head>
<body>
<h1>Export a report</h1>
<p>Open the page.<p>Then press Export.
<h2 id="steps">Steps</h2>
<ol><li>Go to <a href="#steps">the steps</a><li>See <a href="other.html#top">the other guide</a>
<li>Back to <a href="./">the index</a></ol>
<img src="assets/guide/guide-step1-1280.png" alt="The export page">
<p>Questions: help@example.com · preview at http://localhost:8000/</p>
<h3>Detail</h3><h2>Next</h2><br/>{extra}
</body></html>
"""
OTHER = '<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width"></head><body><h1 id="top">Other</h1></body></html>'

# one bad fixture per rule: (label, replacement for {extra} or a function on the page, expected problem)
BAD = [
    ("unclosed element", "<div><span>x</div>", "does not close"),
    ("stray end tag", "</section>", "does not close"),
    ("no viewport", lambda p: p.replace('<meta name="viewport" content="width=device-width, initial-scale=1">', ""), "viewport"),
    ("two h1", "<h1>Again</h1>", "2 h1"),
    ("no h1", lambda p: p.replace("<h1>Export a report</h1>", "<h2>Export</h2>"), "0 h1"),
    ("heading skips", "<h4>Deep</h4>", "skips a level"),
    ("img without alt", '<img src="assets/guide/guide-step1-1280.png">', "img without alt"),
    ("missing image", '<img src="assets/nope.png" alt="x">', "image not found"),
    ("remote image", '<img src="https://cdn.example.com/x.png" alt="x">', "not relative"),
    ("root-relative image", '<img src="/assets/x.png" alt="x">', "not relative"),
    ("remote stylesheet", '<link rel="stylesheet" href="https://cdn.example.com/a.css">', "loads from the internet"),
    ("remote script", '<script src="//cdn.example.com/a.js"></script>', "loads from the internet"),
    ("broken link", '<a href="missing.html">x</a>', "link target not found"),
    ("broken anchor", '<a href="#nowhere">x</a>', "anchor not found"),
    ("broken anchor in other page", '<a href="other.html#nowhere">x</a>', "anchor not found"),
    ("root-relative link", '<a href="/docs/a.html">x</a>', "not relative"),
    ("mac path", "<p>Saved in /Users/someone/Desktop</p>", "absolute local path"),
    ("windows path", "<p>C:\\Users\\someone</p>", "absolute local path"),
    ("file url", '<a href="file:///tmp/x.html">x</a>', "absolute local path"),
    ("real e-mail", "<p>ask staff.member" + AT + "hospital-corp.co.th</p>", "e-mail"),
    ("13-digit id", "<p>ID " + "110370" + "0012345</p>", "13-digit"),
    ("secret token", "<p>key: ghp_" + "a1B2" * 10 + "</p>", "secret-like"),
    ("ip address", "<p>server 10.20.30.40</p>", "IP address"),
    ("real host url", "<p>open https://his.hospital-corp.co.th/login</p>", "URL to a real host"),
]


def write(tmp, page):
    t = Path(tmp)
    (t / "assets" / "guide").mkdir(parents=True, exist_ok=True)
    (t / "assets" / "guide" / "guide-step1-1280.png").write_bytes(PNG)
    (t / "other.html").write_text(OTHER)
    (t / "index.html").write_text(OTHER.replace("Other", "Index"))
    (t / "guide.html").write_text(page)
    return str(t / "guide.html")


def run(*paths):
    r = subprocess.run([sys.executable, str(SCRIPT), *paths], capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


def case_good_page_passes():
    with tempfile.TemporaryDirectory() as tmp:
        path = write(tmp, GOOD.format(extra=""))
        assert dcheck.check_file(path, {}) == [], dcheck.check_file(path, {})
        rc, out = run(path)
        assert rc in (0, 2) and "DOC CHECK: pass" in out, (rc, out)


def case_inline_image_is_not_a_secret():
    with tempfile.TemporaryDirectory() as tmp:
        data = "data:image/png;base64," + ("iVBORw0KGgoAAAANSUhE" + "UgAAAAEAAAABCAYAAAAfFcSJ") * 3
        path = write(tmp, GOOD.format(extra=f'<img src="{data}" alt="dot">'))
        assert dcheck.check_file(path, {}) == [], dcheck.check_file(path, {})


def case_each_rule_fails_alone():
    bad = []
    for label, change, want in BAD:
        page = change(GOOD.format(extra="")) if callable(change) else GOOD.format(extra=change)
        with tempfile.TemporaryDirectory() as tmp:
            probs = dcheck.check_file(write(tmp, page), {})
        if not any(want in p for p in probs):
            bad.append(f"{label}: want {want!r}, got {probs}")
    assert not bad, "; ".join(bad)


def case_cli_fail_and_bad_input():
    with tempfile.TemporaryDirectory() as tmp:
        path = write(tmp, GOOD.format(extra="<h1>Again</h1>"))
        rc, out = run(path)
        assert rc == 1 and "DOC CHECK: fail" in out and "2 h1" in out, (rc, out)
        assert run()[0] == 3
        assert run(str(Path(tmp) / "nope.html"))[0] == 3
        Path(tmp, "a.md").write_text("# x")
        assert run(str(Path(tmp) / "a.md"))[0] == 3


def case_markdown_newer_is_a_warning():
    """v0.5.35: a .md changed after the HTML gives a warning; the exit code does not change."""
    import os
    import time
    with tempfile.TemporaryDirectory() as tmp:
        path = write(tmp, GOOD.format(extra=""))
        rc0, out0 = run(path)
        assert "warning" not in out0, out0                              # no .md
        md = os.path.splitext(path)[0] + ".md"
        Path(md).write_text("# Export a report")
        old = time.time() - 100
        os.utime(md, (old, old))
        assert dcheck.markdown_newer(path) is None                      # HTML is newer
        os.utime(md, (time.time() + 100, time.time() + 100))
        rc, out = run(path)
        assert "warning:" in out and "regenerate the HTML" in out and rc == rc0, (rc, rc0, out)


def case_patterns_match_the_data_check():
    """doc_check reuses the repo data-check patterns; the plugin cannot import scripts/, so they are copied."""
    src = (ROOT / "scripts" / "check_no_company_data.py").read_text()
    for name in ("EMAIL", "THAI_ID", "SECRET"):
        m = re.search(rf'^{name} = re\.compile\(r"(.+)"\)$', src, re.M)
        assert m, f"data check has no {name}"
        assert getattr(dcheck, name).pattern == m.group(1), f"{name} differs from scripts/check_no_company_data.py"


def case_layout_horizontal_scroll():
    if dcheck.layout_problems([]) is None:
        raise Skip()
    with tempfile.TemporaryDirectory() as tmp:
        wide = write(tmp, GOOD.format(extra='<div style="width:1500px">wide table</div>'))
        rc, out = run(wide)
        assert rc == 1 and "horizontal scroll at 375px" in out and "1280px" in out, (rc, out)
        ok = write(tmp, GOOD.format(extra=""))
        rc, out = run(ok)
        assert rc == 0 and out.strip().endswith("DOC CHECK: pass"), (rc, out)


class Skip(Exception):
    pass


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
            print(f"FAIL doc_check: {name}: {e.__class__.__name__}: {e}")
    note = f", {skipped} skipped (no browser)" if skipped else ""
    print(f"UNO doc_check tests: {len(CASES) - failed - skipped}/{len(CASES)} passed{note}")
    if skipped and os.environ.get("UNO_REQUIRE_BROWSER") == "1":
        print(f"FAIL doc_check: {skipped} checks need a browser and none was found: python3 -m pip install playwright, "
              "then python3 -m playwright install chromium")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
