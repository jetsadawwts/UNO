#!/bin/sh
# UNO sandbox for dry runs of /core:work (flow redesign, phase 3 onward).
# Creates a tiny onboarded project with a local bare "origin", so nothing leaves this Mac:
#   ~/UNO/sandbox/uno-sandbox            the repo (open Claude Code here)
#   ~/UNO/sandbox/uno-sandbox-origin.git  its origin
#   ~/UNO/data/uno-sandbox                its .uno data (the repo's .uno links here)
# Task T1 (ready): add a --version flag. It touches code, a test and the README, so route.py
# should name Mu, Delta, Theta, Epsilon and Lambda.
# With --web (v0.5.32, phase 4): the project also has a tiny static site in site/ with a fake-data
# preview (serve it with: python3 -m http.server 8000 --directory site), and T1 is instead
# "add a footer showing the version" (UI + user docs), so Gamma, Theta and Delta capture screens.
# With --web --no-preview (v0.5.37, phase 5 H6): the profile keeps Data: fake and the URL but says
# Run: none, so nobody can start the preview and every capture reports no-preview.
# Usage: sh ~/UNO/uno/scripts/make_sandbox.sh [--reset] [--web [--no-preview]]
set -eu
RESET=no; WEB=no; NOPREVIEW=no
for a in "$@"; do
  case "$a" in
    --reset) RESET=yes ;;
    --web) WEB=yes ;;
    --no-preview) NOPREVIEW=yes ;;
    *) echo "usage: make_sandbox.sh [--reset] [--web [--no-preview]]"; exit 2 ;;
  esac
done
if [ "$NOPREVIEW" = yes ] && [ "$WEB" != yes ]; then echo "--no-preview needs --web"; exit 2; fi
NAME=uno-sandbox
UNO="$HOME/UNO/uno"
BOX="$HOME/UNO/sandbox"
REPO="$BOX/$NAME"
ORIGIN="$BOX/$NAME-origin.git"
DATA="$HOME/UNO/data/$NAME"

if [ -e "$REPO" ] || [ -e "$DATA" ]; then
  if [ "$RESET" != yes ]; then
    echo "sandbox exists: $REPO (run again with --reset to rebuild it)"; exit 1
  fi
  rm -rf "$REPO" "$ORIGIN" "$DATA"
fi
mkdir -p "$BOX" "$DATA/plans"

# --- the project -------------------------------------------------------------------------
git init -q --bare -b main "$ORIGIN"
git init -q -b main "$REPO"
cd "$REPO"
mkdir -p sandbox_app tests
cat > sandbox_app/__init__.py <<'EOF'
__version__ = "0.1.0"
EOF
cat > sandbox_app/cli.py <<'EOF'
"""Tiny command line app used to dry-run UNO."""
import argparse


def greet(name):
    return f"Hello, {name}!"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sandbox-app")
    parser.add_argument("--name", default="world")
    args = parser.parse_args(argv)
    print(greet(args.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
EOF
printf '' > tests/__init__.py
cat > tests/test_cli.py <<'EOF'
import unittest

from sandbox_app.cli import greet, main


class CliTest(unittest.TestCase):
    def test_greet(self):
        self.assertEqual(greet("UNO"), "Hello, UNO!")

    def test_main_returns_zero(self):
        self.assertEqual(main(["--name", "UNO"]), 0)


if __name__ == "__main__":
    unittest.main()
EOF
cat > README.md <<'EOF'
# sandbox-app

A tiny command line app.

## Usage

    python3 -m sandbox_app.cli --name UNO

Prints `Hello, UNO!`.
EOF
printf '%s\n' '__pycache__/' > .gitignore
if [ "$WEB" = yes ]; then
  mkdir -p site
  cat > site/style.css <<'EOF'
body { font-family: system-ui, sans-serif; margin: 0; color: #1d2433; background: #f7f8fa; }
header { background: #23395b; color: #fff; padding: 1rem 1.5rem; }
header a { color: #fff; margin-right: 1rem; }
main { max-width: 40rem; margin: 2rem auto; padding: 0 1.5rem; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; padding: .4rem .6rem; border-bottom: 1px solid #d5d9e0; }
EOF
  cat > site/index.html <<'EOF'
<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sandbox clinic board</title><link rel="stylesheet" href="style.css"></head>
<body>
<header><a href="index.html">Board</a><a href="about.html">About</a></header>
<main>
<h1>Today's appointments</h1>
<p>All names below are invented for UNO dry runs.</p>
<table>
<tr><th>Time</th><th>Patient</th><th>Room</th></tr>
<tr><td>09:00</td><td>Test Patient A</td><td>1</td></tr>
<tr><td>09:30</td><td>Test Patient B</td><td>2</td></tr>
<tr><td>10:00</td><td>Test Patient C</td><td>1</td></tr>
</table>
<p><label>Find patient <input id="q"></label> <button id="find">Find</button> <button id="clear">Clear</button></p>
<p id="found"></p>
<script>
const rows = [...document.querySelectorAll('tr')].slice(1), $ = id => document.getElementById(id);
const show = word => {
  const hit = rows.filter(r => r.cells[1].textContent.includes(word));
  rows.forEach(r => { r.hidden = !hit.includes(r) });
  $('found').textContent = word ? hit.length + ' found' : '';
};
$('find').onclick = () => show($('q').value);
$('clear').onclick = () => { $('q').value = ''; show('') };
</script>
</main>
</body>
</html>
EOF
  cat > site/about.html <<'EOF'
<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>About the sandbox board</title><link rel="stylesheet" href="style.css"></head>
<body>
<header><a href="index.html">Board</a><a href="about.html">About</a></header>
<main>
<h1>About</h1>
<p>A static page used to dry-run UNO's screen capture. Every record is fake.</p>
</main>
</body>
</html>
EOF
  cat > tests/test_site.py <<'EOF'
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"


class SiteTest(unittest.TestCase):
    def test_pages_have_one_h1(self):
        for page in ("index.html", "about.html"):
            self.assertEqual((SITE / page).read_text().count("<h1>"), 1, page)


if __name__ == "__main__":
    unittest.main()
EOF
fi
git add -A
AT=@
git -c user.name="UNO sandbox" -c user.email="sandbox${AT}example.invalid" commit -q -m "chore: sandbox app"
git remote add origin "$ORIGIN"
git push -q -u origin main
git remote set-head origin main

# --- UNO files (outside the repo's history) ----------------------------------------------
if python3 -m pytest --version >/dev/null 2>&1; then TEST="python3 -m pytest -q tests"; else TEST="python3 -m unittest discover -s tests -q"; fi
cp "$UNO/plugins/core/skills/onboard/templates/zones" "$DATA/zones"
cat > "$DATA/project-profile.md" <<EOF
# Project profile: $NAME

> Tier: internal · Review: self · Owner: JWT · UNO release: sandbox · Last reviewed: $(date +%Y-%m-%d)

## 0. Purpose
- What the system does, for whom: a throwaway app for UNO dry runs [confirmed]

## Stack
| Part | Path | Language / framework | Install from lock | Build | Test | Lint / format | Run locally |
|---|---|---|---|---|---|---|---|
| app | \`/\` | Python 3 (standard library) | none | none | \`$TEST\` | none | \`python3 -m sandbox_app.cli\` |

EOF
if [ "$WEB" = yes ]; then
  if [ "$NOPREVIEW" = yes ]; then
    RUNLINE='- Run: none (phase 5 H6 run: no preview can be started)'
  else
    RUNLINE='- Run: `python3 -m http.server 8000 --directory site` (static site; members start it with doc_capture.py --start)'
  fi
  printf '%s\n' '## Preview' "$RUNLINE" >> "$DATA/project-profile.md"
  cat >> "$DATA/project-profile.md" <<'EOF'
- URL: http://localhost:8000/
- Main pages: /, /about.html
- Allowed hosts: none
- User docs: docs/user-guide/
- Data: fake
- Interact: allowed   <!-- a static page on this machine: nothing to write to -->
- Confirmed by: JWT, sandbox (make_sandbox.sh invents every record)
- Login: none
EOF
  T1='| T1 | Add a footer to every page in `site/` showing `Version 0.1.0` (the version in `sandbox_app/__init__.py`); add a short user guide for the board | L1 | full | normal | both pages show the footer at 375, 768 and 1280 px; `docs/user-guide/index.html` passes doc_check; tests pass | — | ready | | | phase-4 dry run (capture) |'
else
  cat >> "$DATA/project-profile.md" <<'EOF'
## Preview
- Run: none (command line app)
- URL: none
- Data: none
- User docs: docs/user-guide/
EOF
  T1='| T1 | Add a `--version` flag that prints the version from `sandbox_app/__init__.py`; mention it in the README | L1 | small | normal | `python3 -m sandbox_app.cli --version` prints `0.1.0`; tests pass | — | ready | | | dry run of the flow redesign |'
fi
cat > "$DATA/tasks.md" <<'EOF'
# UNO tasks: uno-sandbox

Statuses: `proposed` (needs a human) · `ready` · `in-progress` · `in-review` · `done` · `escalated` · `dropped`

| ID | Task | Level | Mode | Zones touched | Acceptance check | depends_on | Status | Branch | PR | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
EOF
printf '%s\n' "$T1" '' '## Escalations' '' '## Done log' >> "$DATA/tasks.md"
printf '%s\n' "- $(date +%Y-%m-%d): sandbox created by scripts/make_sandbox.sh; all phases n/a" > "$DATA/onboarding.md"
ln -s "$DATA" "$REPO/.uno"
cat > "$REPO/CLAUDE.md" <<'EOF'
# sandbox-app (UNO sandbox)
Throwaway project for UNO dry runs. Profile: `.uno/project-profile.md`. Tasks: `.uno/tasks.md`.
EOF
mkdir -p "$REPO/.claude"
sed -e "s#<home>#$HOME#g" -e "s#<uno-data-dir>#$DATA#g" -e "s#<default-branch>#main#g" \
  "$UNO/plugins/core/skills/new-project/templates/settings.internal.json" > "$REPO/.claude/settings.local.json"
printf '%s\n' ".uno" "CLAUDE.md" ".claude/settings.local.json" >> "$REPO/.git/info/exclude"

REG="$UNO/registry/projects.yaml"
if [ -f "$REG" ] && ! grep -q "name: $NAME" "$REG"; then
  cat >> "$REG" <<EOF

  - name: $NAME
    repo: local
    owner: JWT
    tier: internal
    wave: 0
    autonomy: L1
    plugins: [core]
    uno_release: sandbox
    onboarding: done
    notes: "dry-run sandbox from scripts/make_sandbox.sh"
EOF
fi

echo "sandbox ready: cd $REPO && claude   then: /core:work T1"
if [ "$NOPREVIEW" = yes ]; then
  echo "no preview in this sandbox (Run: none): do not start a server; every capture should report no-preview"
elif [ "$WEB" = yes ]; then
  echo "web preview: members start it with doc_capture.py --start (no second terminal needed)"
fi
