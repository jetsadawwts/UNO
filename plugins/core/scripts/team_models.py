#!/usr/bin/env python3
"""Read the owner's per-member model pins from ~/UNO/data/team-models.json (v0.5.53, version 2 in v0.5.55).

  team_models.py <agent id>      prints the pin (inherit|opus|sonnet|haiku), `local` for a Local AI pin, or `auto`
  team_models.py --fallback      prints the Local AI fallback (sonnet|opus|haiku|inherit; default sonnet)
  team_models.py --context-tokens  prints the context window for Local AI sessions (default 65536)
  team_models.py --session       prints `local-ai` when this session runs through Local AI (ANTHROPIC_BASE_URL equals
                                 UNO_LOCAL_AI_URL, a trailing / ignored), otherwise `claude` (v0.5.55)

The file is written by the UNO report's Settings page:
{"version": 2, "members": {"<id>": "<value>"}, "local_fallback": "sonnet", "context_tokens": 65536}.
A member value is inherit|opus|sonnet|haiku|local:<Name> (<Name> matches [A-Za-z0-9._:/-]{1,100}, does not
start with `claude` and is not `opus`, `sonnet` or `haiku`, any case). Only pinned members appear. A version 1 file (or no `version`) reads as before.
A blank or missing file means no pins. A wrong-shape or unparseable file, or one whose top-level `version` is
present and is not 1 or 2 (a newer format), means no pins plus an error flag (everyone is auto; work is never
blocked). Unknown ids and bad values inside a valid `members` object are dropped one by one, with no error flag;
a bad `local_fallback` (not one of the four) reads as sonnet and a bad `context_tokens` (not an int in
16384..262144) reads as 65536, each leaving the rest of the file intact. Same rules as the Rust reader. The file
is found through the passwd home, never $HOME or any environment variable (a project's settings can set env, so the
path must not be steerable from there).
"""
import collections
import json
import os
import pwd
import re
import sys

AGENT_IDS = ("advisor", "architect", "codebase-explorer", "data-engineer", "developer", "devops-engineer",
             "doc-writer", "incident-scribe", "intake-triager", "release-manager",
             "security-reviewer", "test-writer", "ui-designer", "worker")
VALUES = ("inherit", "opus", "sonnet", "haiku")
FALLBACKS = ("sonnet", "opus", "haiku", "inherit")
DEFAULT_FALLBACK = "sonnet"
DEFAULT_CONTEXT_TOKENS = 65536
CONTEXT_TOKENS_RANGE = (16384, 262144)
LOCAL_NAME = re.compile(r"[A-Za-z0-9._:/-]{1,100}")
GREEK = {"intake-triager": "Alpha", "codebase-explorer": "Beta", "ui-designer": "Gamma",
         "test-writer": "Delta", "security-reviewer": "Epsilon", "release-manager": "Zeta",
         "incident-scribe": "Eta", "doc-writer": "Theta", "devops-engineer": "Iota",
         "data-engineer": "Kappa", "architect": "Lambda", "developer": "Mu",
         "worker": "Worker", "advisor": "Advisor"}

TeamModels = collections.namedtuple("TeamModels", "members fallback context_tokens error")


def default_path():
    return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, "UNO", "data", "team-models.json")


def valid_local_name(name):
    """A Local AI name (LiteLLM model_name): the allowed characters, not claude-prefixed, not a Claude alias (any case)."""
    return (isinstance(name, str) and LOCAL_NAME.fullmatch(name) is not None
            and not name.lower().startswith("claude") and name.lower() not in ("opus", "sonnet", "haiku"))


def valid_value(v):
    """A member value: an alias, or local:<Name> with a valid Local AI name."""
    if not isinstance(v, str):
        return False
    if v in VALUES:
        return True
    return v.startswith("local:") and valid_local_name(v[len("local:"):])


def local_ai_session(env=None):
    """True when this session talks to the `uno` launcher's LiteLLM: ANTHROPIC_BASE_URL equals UNO_LOCAL_AI_URL
    (both set, a trailing / ignored). The same test as approve_on_prompt.backend()."""
    env = os.environ if env is None else env
    url = (env.get("ANTHROPIC_BASE_URL") or "").strip().rstrip("/")
    local = (env.get("UNO_LOCAL_AI_URL") or "").strip().rstrip("/")
    return bool(url) and url == local


def load(path):
    """-> TeamModels(members, fallback, context_tokens, error). Never raises."""
    bad = TeamModels({}, DEFAULT_FALLBACK, DEFAULT_CONTEXT_TOKENS, True)
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        return bad._replace(error=False)
    except (OSError, ValueError):
        return bad
    if not text.strip():
        return bad._replace(error=False)
    try:
        doc = json.loads(text)
    except Exception:  # ValueError, RecursionError (deeply nested), MemoryError ...: never raise
        return bad
    members = doc.get("members") if isinstance(doc, dict) else None
    if not isinstance(members, dict):
        return bad
    if "version" in doc and not (type(doc["version"]) is int and doc["version"] in (1, 2)):
        return bad  # a newer file: an older reader neither reads nor rewrites it
    fallback = doc.get("local_fallback")
    if not (isinstance(fallback, str) and fallback in FALLBACKS):
        fallback = DEFAULT_FALLBACK
    tokens = doc.get("context_tokens")
    if not (type(tokens) is int and CONTEXT_TOKENS_RANGE[0] <= tokens <= CONTEXT_TOKENS_RANGE[1]):
        tokens = DEFAULT_CONTEXT_TOKENS
    return TeamModels({k: v for k, v in members.items() if k in AGENT_IDS and valid_value(v)},
                      fallback, tokens, False)


def main(argv):
    cfg = load(default_path())
    arg = argv[1] if len(argv) > 1 else ""
    if arg == "--fallback":
        print(cfg.fallback)
    elif arg == "--context-tokens":
        print(cfg.context_tokens)
    elif arg == "--session":
        print("local-ai" if local_ai_session() else "claude")
    else:
        pin = cfg.members.get(arg, "auto")
        print("local" if pin.startswith("local:") else pin)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
