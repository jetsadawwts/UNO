#!/usr/bin/env python3
"""PreToolUse hook (Task|Agent): enforce the owner's pinned model for a UNO member (v0.5.51).

Reads ~/UNO/data/team-models.json through scripts/team_models.py. For `subagent_type` core:<id> with
a pinned value v: inherit -> `model` must be `inherit`, or absent when the member's agent file has no
frontmatter `model:` (an absent model would run on that file's model); opus|sonnet|haiku -> `model`
must equal v. Otherwise exit 2 with an English + Thai reason that names the member, the pin and the fix.
Non-core or unpinned calls pass. Any error allows the call (exit 0). Denials go to .uno/audit.log.
"""
import json
import os
import sys
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(os.path.dirname(_HERE), "scripts"), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

GREEK = {"intake-triager": "Alpha", "codebase-explorer": "Beta", "ui-designer": "Gamma",
         "test-writer": "Delta", "security-reviewer": "Epsilon", "release-manager": "Zeta",
         "incident-scribe": "Eta", "doc-writer": "Theta", "devops-engineer": "Iota",
         "data-engineer": "Kappa", "architect": "Lambda", "developer": "Mu"}


def file_model(ident):
    """The member's frontmatter model ("" = none/inherit). Errors read as none (allow)."""
    try:
        import trace_tokens
        return trace_tokens.pinned_model(ident)
    except Exception:
        return ""


def decide(event, pins):
    """-> (allow, reason)."""
    params = event.get("tool_input") or {}
    kind = params.get("subagent_type") or params.get("agent")
    if not isinstance(kind, str) or not kind.startswith("core:"):
        return True, ""
    ident = kind[len("core:"):]
    pin = pins.get(ident)
    if pin is None:
        return True, ""
    model = params.get("model")
    if model is not None and not isinstance(model, str):
        model = str(model)
    if pin == "inherit":
        if model == "inherit" or (model in (None, "") and not file_model(ident)):
            return True, ""
        fix_en, fix_th = "call again with model: inherit", "เรียกอีกครั้งโดยใส่ model: inherit"
    else:
        if model == pin:
            return True, ""
        fix_en, fix_th = "call again with model: %s" % pin, "เรียกอีกครั้งโดยใส่ model: %s" % pin
    name = "%s (%s)" % (GREEK.get(ident, ident), ident)
    return False, ("The owner pinned %s to model '%s' (Settings > Team AI), but this call passed model '%s'. "
                   "Fix: %s.\n"
                   "เจ้าของตรึงโมเดลของ %s ไว้ที่ '%s' (Settings > Team AI) แต่การเรียกนี้ส่ง model '%s'. "
                   "วิธีแก้: %s."
                   % (name, pin, model or "(none)", fix_en, name, pin, model or "(ไม่มี)", fix_th))


def audit(event, kind, reason):
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    uno = os.path.join(root, ".uno")
    if not os.path.isdir(uno):
        return
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "session": event.get("session_id"), "tool": event.get("tool_name"), "kind": "agent",
             "name": kind, "action": "denied", "reason": reason.split("\n")[0][:200]}
    try:
        with open(os.path.join(uno, "audit.log"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main(path=None):
    """path: the pins file; None = the passwd-home default (tests pass their own)."""
    try:
        import team_models
        event = json.load(sys.stdin)
        if event.get("tool_name") not in ("Task", "Agent"):
            return 0
        pins, _ = team_models.load(path or team_models.default_path())
        allow, reason = decide(event, pins)
        if allow:
            return 0
        audit(event, (event.get("tool_input") or {}).get("subagent_type"), reason)
        print(reason, file=sys.stderr)
        return 2
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main())
