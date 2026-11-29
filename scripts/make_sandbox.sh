#!/bin/sh
# UNO sandbox for dry runs of /core:work (flow redesign, phase 3 onward).
# Creates a tiny onboarded project with a local bare "origin", so nothing leaves this Mac:
#   ~/UNO/sandbox/uno-sandbox            the repo (open Claude Code here)
#   ~/UNO/sandbox/uno-sandbox-origin.git  its origin
#   ~/UNO/data/uno-sandbox                its .uno data (the repo's .uno links here)
# Task T1 (ready): add a --version flag. It touches code, a test and the README, so route.py
# should name Mu, Delta, Theta, Epsilon and Lambda.
# Usage: sh ~/UNO/uno/scripts/make_sandbox.sh [--reset]
set -eu
NAME=uno-sandbox
UNO="$HOME/UNO/uno"
BOX="$HOME/UNO/sandbox"
REPO="$BOX/$NAME"
ORIGIN="$BOX/$NAME-origin.git"
DATA="$HOME/UNO/data/$NAME"

if [ -e "$REPO" ] || [ -e "$DATA" ]; then
  if [ "${1:-}" != "--reset" ]; then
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

## Preview
- Run: none (command line app)
- URL: none
- Data: none
- User docs: docs/user-guide/
EOF
cat > "$DATA/tasks.md" <<'EOF'
# UNO tasks: uno-sandbox

Statuses: `proposed` (needs a human) · `ready` · `in-progress` · `in-review` · `done` · `escalated` · `dropped`

| ID | Task | Level | Mode | Zones touched | Acceptance check | depends_on | Status | Branch | PR | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| T1 | Add a `--version` flag that prints the version from `sandbox_app/__init__.py`; mention it in the README | L1 | small | normal | `python3 -m sandbox_app.cli --version` prints `0.1.0`; tests pass | — | ready | | | dry run of the flow redesign |

## Escalations

## Done log
EOF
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
