#!/usr/bin/env python3
"""Headless check of the Office tab's people (run by hand; needs Python Playwright + Chromium).

    python3 tools/uno-report/tests/e2e_office.py [path/to/uno-report] [seconds]

Builds the page from the fixtures and watches the Office for 20 s (default). Fails when:
- two standing people stay within 10 px of each other for 2 s or more (drawn on top of each other;
  passing someone for a moment is fine);
- a person stands inside a red area that is not furniture drawn over people (`occluders`),
  except at a place the walk graph puts there on purpose (server room, kitchen, massage chair);
- fewer than 3 people walk during the run (everyone frozen, e.g. no free place left to walk to);
- the page reports a script error.
Prints "e2e office: N/N passed".
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
BIN = sys.argv[1] if len(sys.argv) > 1 else str(HERE.parent / "target" / "release" / "uno-report")
SECONDS = float(sys.argv[2]) if len(sys.argv) > 2 else 20
LAYOUT = json.loads((HERE.parent / "assets" / "office" / "layout.json").read_text())


def inside(pt, poly):
    x, y = pt
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def main():
    nodes = dict(LAYOUT["walk"]["nodes"])
    walls = {k: v for k, v in LAYOUT["blocked"].items() if k not in set(LAYOUT.get("occluders", []))}
    on_purpose = [nodes[k] for k in nodes if any(inside(nodes[k], p) for p in walls.values())]
    out = Path(tempfile.mkdtemp()) / "office.html"
    subprocess.run([BIN, "--data", str(HERE / "fixtures" / "data"), "--out", str(out)], check=True,
                   capture_output=True)
    results, errors, stacked, in_walls, close, moved = [], [], set(), set(), {}, set()
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1400, "height": 1000})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(out.as_uri())
        page.click('nav button:has-text("Office")')
        prev = None
        for _ in range(int(SECONDS / 0.5)):
            page.wait_for_timeout(500)
            people = page.evaluate("""() => [...document.querySelectorAll('.ofc-man')].map(m => ({
                away: m.classList.contains('away'), x: parseFloat(m.style.left) + parseFloat(m.style.width) / 2,
                feet: parseFloat(m.style.top) + parseFloat(m.style.height), h: parseFloat(m.style.height)}))""")
            # standing = same place as half a second ago, full height (not seated at a desk)
            standing = [(i, q) for i, q in enumerate(people) if not q["away"] and q["h"] >= LAYOUT["ph"]
                        and prev and abs(prev[i]["x"] - q["x"]) < 0.5 and abs(prev[i]["feet"] - q["feet"]) < 0.5]
            now = set()
            for (i, a) in standing:
                for (j, c) in standing:
                    if i < j and math.dist((a["x"], a["feet"]), (c["x"], c["feet"])) < 10:
                        now.add((i, j))
                        close[(i, j)] = close.get((i, j), 0) + 1
                        if close[(i, j)] >= 4:  # 4 samples of 0.5 s
                            stacked.add((round(a["x"]), round(a["feet"])))
            close = {k: v for k, v in close.items() if k in now}
            for (i, a) in standing:
                pt = (a["x"], a["feet"])
                if any(inside(pt, poly) for poly in walls.values()) and min(math.dist(pt, n) for n in on_purpose) > 6:
                    in_walls.add((round(pt[0]), round(pt[1])))
            if prev:
                moved |= {i for i, q in enumerate(people) if abs(prev[i]["x"] - q["x"]) + abs(prev[i]["feet"] - q["feet"]) > 0.5}
            prev = people
        b.close()
    results.append(("no script errors", not errors, errors[:3]))
    results.append(("nobody stands on top of someone else", not stacked, sorted(stacked)[:5]))
    results.append(("people keep moving (at least 3 walked during the run)", len(moved) >= 3, f"only {len(moved)} moved"))
    results.append(("nobody stands inside a wall or room", not in_walls, sorted(in_walls)[:5]))
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {detail}"))
    passed = sum(ok for _, ok, _ in results)
    print(f"e2e office: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
