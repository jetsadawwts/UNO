#!/usr/bin/env python3
"""Read the owner's per-member model pins from ~/UNO/data/team-models.json (v0.5.51).

  team_models.py <agent id>     prints the pinned value (inherit|opus|sonnet|haiku) or `auto`

The file is written by the UNO report's Settings page: {"version": 1, "members": {"<id>": "<value>"}}.
Only pinned members appear. A blank or missing file means no pins. A wrong-shape or unparseable
file means no pins plus an error flag (everyone is auto; work is never blocked). Unknown ids and bad
values inside a valid `members` object are dropped one by one, with no error flag. Same rules as the
Rust reader. The file is found through the passwd home, never $HOME; UNO_TEAM_MODELS_FILE overrides
the path (tests).
"""
import json
import os
import pwd
import sys

AGENT_IDS = ("architect", "codebase-explorer", "data-engineer", "developer", "devops-engineer",
             "doc-writer", "incident-scribe", "intake-triager", "release-manager",
             "security-reviewer", "test-writer", "ui-designer")
VALUES = ("inherit", "opus", "sonnet", "haiku")


def default_path():
    override = os.environ.get("UNO_TEAM_MODELS_FILE", "").strip()
    if override:
        return override
    return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, "UNO", "data", "team-models.json")


def load(path):
    """-> ({agent id: value}, error). Never raises."""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        return {}, False
    except (OSError, ValueError):
        return {}, True
    if not text.strip():
        return {}, False
    try:
        doc = json.loads(text)
    except ValueError:
        return {}, True
    members = doc.get("members") if isinstance(doc, dict) else None
    if not isinstance(members, dict):
        return {}, True
    return {k: v for k, v in members.items() if k in AGENT_IDS and v in VALUES}, False


def main(argv):
    pins, _ = load(default_path())
    print(pins.get(argv[1], "auto") if len(argv) > 1 else "auto")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
