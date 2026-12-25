#!/usr/bin/env python3
"""PreToolUse hook (Task|Agent): enforce the owner's pinned model for a UNO member (v0.5.53).

Reads ~/UNO/data/team-models.json through scripts/team_models.py. For `subagent_type` core:<id> with
a pinned value v: a call without `model` passes when the `uno` launcher loaded v into this session's agent files
(v0.5.61: UNO_TEAM_PINS from the start of the session and the file's own `model:` line both say v). Otherwise inherit -> `model` must be absent or empty (Claude Code's Agent tool takes only an
alias, so "Uno's model" means leaving `model` out; the literal `inherit` is accepted too); opus|sonnet|haiku
-> `model` must equal v; local:<Name> (v0.5.55) in a session through Local AI (ANTHROPIC_BASE_URL equals
UNO_LOCAL_AI_URL) -> no `model` key at all, not even an empty one (the launcher wrote the Local AI model, or the
fallback, into the agent file's frontmatter, and a `model` parameter would override it); local:<Name> in any other
session (the Code tab, a plain `claude`, `uno` with Local AI off) -> `model` must be the owner's fallback alias, or
any of sonnet|opus|haiku when the fallback is inherit (the shared agent file may still name a Local AI model, which
Anthropic would refuse). Otherwise exit 2 with an English + Thai reason that names the member, the pin and the fix.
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
         "data-engineer": "Kappa", "architect": "Lambda", "developer": "Mu",
         "worker": "Worker", "advisor": "Advisor"}


ALIASES = ("sonnet", "opus", "haiku")
AGENTS_DIR = os.path.join(os.path.dirname(_HERE), "agents")


def loaded_alias(ident):
    """The alias this session's `uno` start wrote into the member's agent file, when the file still carries it; else None."""
    try:
        alias = json.loads(os.environ.get("UNO_TEAM_PINS") or "{}").get(ident)
        if alias not in ALIASES:
            return None
        with open(os.path.join(AGENTS_DIR, ident + ".md"), encoding="utf-8") as fh:
            head = fh.read(20000).split("\n---", 1)[0]
        return alias if "model: %s" % alias in head.splitlines() else None
    except Exception:
        return None


def decide(event, pins, fallback="sonnet", local_session=False, loaded=lambda ident: None):
    """-> (allow, reason). loaded(ident) -> the alias a call without `model` runs on, if known. fallback: the owner's Local AI fallback; local_session: this session runs through Local AI."""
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
    if pin.startswith("local:") and local_session:  # the agent file carries the model (set by the launcher)
        if model is None:
            return True, ""
        fix_en, fix_th = "call again without model", "เรียกอีกครั้งโดยไม่ใส่ model"
    elif pin.startswith("local:"):  # not through Local AI: the call must name a Claude alias, the fallback
        allowed = ALIASES if fallback == "inherit" else (fallback,)
        if model in allowed or model is None and loaded(ident) in allowed:
            return True, ""
        want = "sonnet, opus or haiku" if fallback == "inherit" else fallback
        fix_en = "this session is not through Local AI; call again with model: %s" % want
        fix_th = "เซสชันนี้ไม่ได้ผ่าน Local AI; เรียกอีกครั้งโดยใส่ model: %s" % want
    elif pin == "inherit":
        if model in (None, "", "inherit"):
            return True, ""
        fix_en, fix_th = "call again without model", "เรียกอีกครั้งโดยไม่ใส่ model"
    else:
        if model == pin or model is None and loaded(ident) == pin:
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
    event = None
    try:
        import team_models
        event = json.load(sys.stdin)
        if event.get("tool_name") not in ("Task", "Agent"):
            return 0
        cfg = team_models.load(path or team_models.default_path())
        allow, reason = decide(event, cfg.members, cfg.fallback, team_models.local_ai_session(), loaded_alias)
        if allow:
            return 0
        audit(event, (event.get("tool_input") or {}).get("subagent_type"), reason)
        print(reason, file=sys.stderr)
        return 2
    except Exception:
        import hook_log
        hook_log.crashed("guard_model", event)
        return 0


if __name__ == "__main__":
    sys.exit(main())
