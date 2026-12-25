#!/usr/bin/env python3
"""Token counts for the dashboard (v0.5.44). Runs on Stop and SubagentStop.

Reads the new part of the session transcript that Claude Code already keeps and appends ONE line of
numbers to .uno/tokens.log: time, session, member (`uno` or the agent type), model and four counts.
Since v0.5.47 a line also has `expected`: the `model:` of the member's agent file in this plugin
(empty for Uno, for `inherit`, and for agents of other plugins), so the dashboard can flag a wrong model.
Since v0.5.55 a member pinned to Local AI (`local:<Name>`) expects `<Name>` while `~/UNO/data/local-ai-state.json` says Local AI is up,
and the Local AI fallback while it is down; with no state file nothing is compared.
It never copies a prompt, an answer, a command or a path. The place it has read up to is kept as a
byte position only (.uno/tokens_pos.json), never as a path.

Like every trace hook it prints nothing, always exits 0, and does nothing outside an onboarded
project (no .uno folder). A transcript without the usage numbers records nothing.
"""
import datetime
import json
import os
import re
import sys

SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
SAFE_NAME = re.compile(r"[A-Za-z0-9:_.-]{1,64}")
LOG_MAX_BYTES = 2 * 1024 * 1024
LOG_KEEP_LINES = 5000
POS_KEEP = 200
FIELDS = (("input", "input_tokens"), ("output", "output_tokens"),
          ("cache_read", "cache_read_input_tokens"), ("cache_write", "cache_creation_input_tokens"))


def num(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def read_new(path, pos):
    """Complete lines after byte `pos` -> (lines, new position). Restarts at 0 if the file shrank."""
    size = os.path.getsize(path)
    if pos > size:
        pos = 0
    with open(path, "rb") as f:
        f.seek(pos)
        data = f.read()
    end = data.rfind(b"\n")
    if end < 0:
        return [], pos
    return data[:end + 1].decode("utf-8", "replace").splitlines(), pos + end + 1


def usage_of(lines, skip_ids):
    """Per message id: the largest count seen (a message can be written more than once)."""
    best, model = {}, ""
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        m = e.get("message") if isinstance(e, dict) else None
        u = m.get("usage") if isinstance(m, dict) else None
        if not isinstance(u, dict):
            continue
        counts = [num(u.get(k)) for _, k in FIELDS]
        if all(c is None for c in counts):
            continue
        mid = m.get("id")
        if not isinstance(mid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", mid):
            mid = "line%d" % len(best)
        if mid in skip_ids:
            continue
        old = best.get(mid, [0, 0, 0, 0])
        best[mid] = [max(o, c or 0) for o, c in zip(old, counts)]
        if isinstance(m.get("model"), str) and SAFE_NAME.fullmatch(m["model"]):
            model = m["model"]
    return best, model


AGENT_ID = re.compile(r"[a-z0-9-]{1,64}")
AGENTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agents")


def safe_env(name):
    v = os.environ.get(name, "").strip()
    return v if SAFE_NAME.fullmatch(v) else ""


def pinned_model(ident):
    """The `model:` in the frontmatter of this plugin's agents/<ident>.md ("" = none or inherit)."""
    with open(os.path.join(AGENTS_DIR, ident + ".md"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        key, sep, value = line.partition(":")
        if sep and key.strip() == "model":
            value = value.strip().strip("\"'")
            return value if value != "inherit" and SAFE_NAME.fullmatch(value) else ""
    return ""


def team_config():
    """(members, fallback) from team-models.json; ({}, "sonnet") on any error."""
    try:
        scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import team_models
        cfg = team_models.load(team_models.default_path())
        return cfg.members, cfg.fallback
    except Exception:
        return {}, "sonnet"


def local_ai_state_path():
    """The launcher's state file, found through the passwd home (never $HOME or another env variable)."""
    import pwd
    return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, "UNO", "data", "local-ai-state.json")


def local_ai_up(path=None):
    """True/False from local-ai-state.json's `up`; None when the file is missing, unreadable or the wrong shape."""
    try:
        with open(path or local_ai_state_path(), encoding="utf-8") as fh:
            doc = json.load(fh)
    except Exception:
        return None
    up = doc.get("up") if isinstance(doc, dict) else None
    return up if isinstance(up, bool) else None


def alias_model(alias):
    """opus|sonnet|haiku through ANTHROPIC_DEFAULT_<ALIAS>_MODEL when set; anything else unchanged."""
    if alias.lower() in ("opus", "sonnet", "haiku"):
        return safe_env("ANTHROPIC_DEFAULT_%s_MODEL" % alias.upper()) or alias
    return alias


def expected_model(agent_type, pins=None, fallback=None, state_path=None):
    """What a `core:<id>` member should run on, in the order Claude Code resolves it, else "".

    0. a Local AI pin (local:<Name>, v0.5.55): <Name> when local-ai-state.json says up, else the Local AI fallback
       (same alias rule; `inherit` = step 3); no or bad state file = "" (nothing to compare against);
    1. the owner's alias pin from team-models.json (through ANTHROPIC_DEFAULT_<ALIAS>_MODEL when set);
       an `inherit` pin skips this step; 2. the agent file's `model:` (same alias rule);
    3. CLAUDE_CODE_SUBAGENT_MODEL; 4. "" (Uno's model). `pins`, `fallback` and `state_path` are for tests.
    """
    try:
        prefix, _, ident = agent_type.partition(":")
        if prefix != "core" or not AGENT_ID.fullmatch(ident):
            return ""
        if pins is None:
            pins, fallback = team_config()
        pin = pins.get(ident, "")
        if pin.startswith("local:"):
            up = local_ai_up(state_path)
            if up is None:
                return ""
            want = pin[len("local:"):] if up else (fallback or "sonnet")
            if want == "inherit":  # no model: line in the agent file
                return safe_env("CLAUDE_CODE_SUBAGENT_MODEL")
            want = alias_model(want)
            return want if SAFE_NAME.fullmatch(want) else ""
        if pin == "inherit":
            pin = ""
        if not pin:
            try:
                pin = pinned_model(ident)
            except OSError:
                pin = ""
        return alias_model(pin) if pin else safe_env("CLAUDE_CODE_SUBAGENT_MODEL")
    except (OSError, ValueError, AttributeError):
        return ""


def atomic_write(path, text):
    tmp = path + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def append_log(path, line):
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    if os.path.getsize(path) > LOG_MAX_BYTES:
        with open(path, encoding="utf-8", errors="replace") as f:
            keep = f.read().splitlines()[-LOG_KEEP_LINES:]
        atomic_write(path, "\n".join(keep) + "\n")


def record(event):
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    uno = os.path.join(root, ".uno")
    if not os.path.isdir(uno):
        return
    session = str(event.get("session_id") or "")
    if not SAFE_ID.fullmatch(session):
        return
    if event.get("hook_event_name") == "SubagentStop":
        agent = str(event.get("agent_id") or "")
        who = str(event.get("agent_type") or "")
        path = event.get("agent_transcript_path")
        if not SAFE_ID.fullmatch(agent) or not SAFE_NAME.fullmatch(who):
            return
        key = session + "." + agent
    else:
        who, path, key = "uno", event.get("transcript_path"), session
    if not isinstance(path, str) or not os.path.isfile(path):
        return
    pos_file = os.path.join(uno, "tokens_pos.json")
    try:
        with open(pos_file, encoding="utf-8") as f:
            state = json.load(f)
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    mine = state.get(key) if isinstance(state.get(key), dict) else {}
    pos = num(mine.get("pos")) or 0
    seen = mine.get("ids") if isinstance(mine.get("ids"), list) else []
    lines, new_pos = read_new(path, pos)
    best, model = usage_of(lines, set(seen))
    total = [sum(v[i] for v in best.values()) for i in range(4)]
    if any(total):
        row = {"time": datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds"),
               "action": "tokens", "session": session, "name": who, "model": model,
               "expected": expected_model(who) if who != "uno" else "", **where(root)}
        row.update({name: total[i] for i, (name, _) in enumerate(FIELDS)})
        append_log(os.path.join(uno, "tokens.log"), json.dumps(row))
    state.pop(key, None)
    state[key] = {"pos": new_pos, "ids": (list(best) or seen)[-100:]}
    while len(state) > POS_KEEP:
        state.pop(next(iter(state)))
    atomic_write(pos_file, json.dumps(state))


def where(root):
    """The task of the branch and the plugin version (v0.5.65), so tokens can be compared per task and per release."""
    try:
        import trace_heartbeat
        return {"task": trace_heartbeat.branch_task(root), "version": trace_heartbeat.plugin_version()}
    except Exception:
        return {}


def main():
    event = None
    try:
        event = json.load(sys.stdin)
        record(event)
    except Exception:
        import hook_log
        hook_log.crashed("trace_tokens", event)
    sys.exit(0)


if __name__ == "__main__":
    main()
