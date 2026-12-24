#!/usr/bin/env python3
"""Local AI and model launcher (v0.5.55, v0.5.61): runs from the owner's `uno` shell function before `claude` starts.

  local_ai.py launch     probe LiteLLM, write ~/UNO/data/local-ai-state.json, set each member's model, print exports

Models set in Settings > Team (v0.5.61): a member set to opus, sonnet or haiku gets that `model:` line at every start,
with or without Local AI, so a call that names no model runs on it. The members whose file now carries such an alias are
printed as `export UNO_TEAM_PINS='{"<id>": "<alias>"}'`; `guard_model.py` lets this session call them without `model`.

With `UNO_LOCAL_AI_URL` unset or blank it probes nothing, and with no such member it prints nothing. If an earlier launch left
`<home>/UNO/data/local-ai-originals.json`, it puts every agent file back to its original `model:` line (under the lock,
silently, best effort), so turning Local AI off really turns it off for every session that shares the plugin copy.
Without that file and without such a member it writes nothing. With the URL set:
- It reads the LiteLLM master key from `<home>/UNO/litellm/master.key` (a regular file owned by the user, mode 0600,
  not a symlink, one printable line of at most 200 characters). A missing or loose key file means Local AI is down.
- It probes `GET <url>/health/liveliness` (2 s, HTTP 200 = up; redirects are not followed, so the key header is never
  sent elsewhere) and `GET <url>/model/info`, both with `x-litellm-api-key: Bearer <key>`.
- Under an fcntl lock on `<home>/UNO/data/local-ai.lock` it writes the state file (atomic, 0600; never the key) and
  rewrites the `model:` line of the installed plugin's agent files (installPath of `core@uno` in
  `<home>/.claude/plugins/installed_plugins.json`): a Local AI member gets `model: <Name>` when up and the fallback
  when down (`inherit` = no `model:` line); everyone else gets the original line back. When up, a pin whose name is
  not in `/model/info` (or the list could not be read) or whose model cannot use tools also gets the fallback, with
  one warning that names those members and models (never the key). Originals are kept in
  `<home>/UNO/data/local-ai-originals.json` keyed by `<plugin version>/<agent id>`; a new plugin version takes its
  files as found as the originals. Only the frontmatter `model:` line ever changes.
- When up, stdout also holds three lines for the shell to eval: ANTHROPIC_BASE_URL, ANTHROPIC_CUSTOM_HEADERS (the key
  header) and CLAUDE_CODE_MAX_CONTEXT_TOKENS. When down, they are missing and a warning goes to stderr. On any error it
  rewrites the state file with `up: false` and restores the originals if it can, warns with its own fixed message (members use their original model; never the
  exception text) and exits 0: uno always starts. It never sets ANTHROPIC_MODEL or ANTHROPIC_DEFAULT_*_MODEL.
Home is the passwd home, never $HOME (tests inject it).
"""
import contextlib
import datetime
import json
import os
import pwd
import re
import shlex
import stat
import sys
import tempfile
import urllib.parse
import urllib.request

try:
    import fcntl
except ImportError:  # not on macOS/Linux: no lock
    fcntl = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import team_models  # noqa: E402

PLUGIN_KEY = "core@uno"
MAX_MODELS = 50
MAX_KEY = 200
MAX_BODY = 4 * 1024 * 1024
KEY_WARNING = ("⚠ Local AI: ~/UNO/litellm/master.key missing or not private (chmod 600) / "
               "~/UNO/litellm/master.key ไม่มีหรือไม่เป็นส่วนตัว (chmod 600)")
ALIASES = ("opus", "sonnet", "haiku")
MODEL_LINE = re.compile(r"model:")


def default_home():
    return pwd.getpwuid(os.getuid()).pw_dir


def down_warning(fallback):
    return ("⚠ Local AI ใช้ไม่ได้ สมาชิก Local AI ใช้ %s / Local AI unavailable; Local AI members use %s"
            % (fallback, fallback))


# --- master key -------------------------------------------------------------------------------------------------

def read_key(path):
    """The key, or None when the file is missing, not a private regular file of ours, or not one printable line."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            return None
        raw = os.read(fd, MAX_KEY + 3)
    except OSError:
        return None
    finally:
        os.close(fd)
    for end in (b"\r\n", b"\n"):
        if raw.endswith(end):
            raw = raw[:-len(end)]
            break
    if not 1 <= len(raw) <= MAX_KEY or not all(0x21 <= b <= 0x7e for b in raw):
        return None
    return raw.decode("ascii")


# --- probe -------------------------------------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # a 3xx is "not 200": the key header is never re-sent to another URL


def _default_opener(req, timeout):
    # No proxies: the key goes only to the URL the owner set.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect).open(req, timeout=timeout)


def valid_url(url):
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return u.scheme in ("http", "https") and bool(u.hostname) and not re.search(r"[\s\x00-\x1f\x7f]", url)


def _get(url, key, timeout, opener):
    """-> (status, body bytes) or (None, b"") on any failure."""
    req = urllib.request.Request(url, headers={"x-litellm-api-key": "Bearer " + key} if key else {})
    try:
        with opener(req, timeout) as resp:
            return getattr(resp, "status", None), resp.read(MAX_BODY)
    except Exception:  # HTTPError (non-2xx, 3xx), URLError, timeout, ...: never carries the key out
        return None, b""


def parse_models(body):
    """LiteLLM /model/info -> [{name, model, tools}], claude* dropped, sorted by name, at most 50."""
    try:
        data = json.loads(body.decode("utf-8")).get("data")
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    seen = {}
    for item in data:
        if not isinstance(item, dict):
            continue
        name = item.get("model_name")
        if not team_models.valid_local_name(name) or name in seen:
            continue
        params = item.get("litellm_params") if isinstance(item.get("litellm_params"), dict) else {}
        info = item.get("model_info") if isinstance(item.get("model_info"), dict) else {}
        model = params.get("model") if isinstance(params.get("model"), str) else ""
        for prefix in ("ollama_chat/", "ollama/"):
            if model.startswith(prefix):
                model = model[len(prefix):]
                break
        seen[name] = {"name": name, "model": model[:200], "tools": info.get("supports_function_calling") is True}
    return [seen[n] for n in sorted(seen)][:MAX_MODELS]


def probe(url, timeout=2.0, key=None, opener=None):
    """-> (up, models). Up = /health/liveliness answered 200. Never raises."""
    opener = opener or _default_opener
    base = url.rstrip("/")
    status, _ = _get(base + "/health/liveliness", key, timeout, opener)
    if status != 200:
        return False, []
    status, body = _get(base + "/model/info", key, timeout, opener)
    return True, (parse_models(body) if status == 200 else [])


# --- files -------------------------------------------------------------------------------------------------------

def atomic_write(path, data, mode):
    """Write bytes to a temp file beside `path`, then rename over it (a symlink at `path` is replaced, not followed)."""
    fd, tmp = tempfile.mkstemp(prefix=".local-ai-", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def write_private_json(path, doc):
    """Atomic 0600 JSON; refuses a symlink or non-file at the final path (O_NOFOLLOW check)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        pass
    else:
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError("not a regular file")
        finally:
            os.close(fd)
    atomic_write(path, (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("utf-8"), 0o600)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


@contextlib.contextmanager
def locked(path):
    if fcntl is None:
        yield
        return
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)  # closing releases the lock


def installed_plugin_dir(home):
    """installPath of core@uno from <home>/.claude/plugins/installed_plugins.json, or None."""
    doc = read_json(os.path.join(home, ".claude", "plugins", "installed_plugins.json"))
    try:
        path = doc["plugins"][PLUGIN_KEY][0]["installPath"]
    except Exception:
        return None
    return path if isinstance(path, str) and os.path.isdir(path) else None


def plugin_version(plugin_dir):
    doc = read_json(os.path.join(plugin_dir, ".claude-plugin", "plugin.json"))
    v = doc.get("version") if isinstance(doc, dict) else None
    return v if isinstance(v, str) and v else "unknown"


# --- frontmatter -------------------------------------------------------------------------------------------------

def split_frontmatter(text):
    """-> (frontmatter lines with their line ends, rest) or None. The frontmatter is between the first two `---` lines."""
    if not text.startswith("---\n"):
        return None
    lines = text.splitlines(keepends=True)
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r\n") == "---":
            return lines[1:i], "".join(lines[i:])
    return None


def model_of(fm):
    for line in fm:
        if MODEL_LINE.match(line):
            return line[len("model:"):].strip()
    return None


def set_model(fm, value):
    """Frontmatter lines with the model: line set to `value` (None = removed); other lines untouched."""
    out = [l for l in fm if not MODEL_LINE.match(l)] if value is None else list(fm)
    if value is None:
        return out
    new = "model: %s\n" % value
    for i, line in enumerate(out):
        if MODEL_LINE.match(line):
            out[i] = new
            return out
    at = 0
    for i, line in enumerate(out):
        if line.startswith(("name:", "description:")):
            at = i + 1
            while at < len(out) and out[at][:1] in (" ", "\t"):  # a folded description's continuation lines
                at += 1
    out.insert(at if at else len(out), new)
    return out


def apply(plugin_dir, pins, fallback, up, originals_path, aliases=None):
    """Set each agent file's model: line. `pins` = {agent id: Local AI name, or None for "use the fallback"};
    `aliases` = {agent id: opus|sonnet|haiku} from Settings. Caller holds the lock.
    -> {agent id: alias} of the files that now carry an alias the owner chose (directly or as the fallback).

    Two passes: first every missing original is read and `local-ai-originals.json` is saved, and only then are agent
    files rewritten. So a failed save or an interrupted run never lets a rewritten `model:` be taken as an original."""
    version = plugin_version(plugin_dir)
    prefix = version + "/"
    stored = read_json(originals_path)
    stored = stored if isinstance(stored, dict) else {}
    originals = {k: v for k, v in stored.items() if k.startswith(prefix) and (v is None or isinstance(v, str))}
    found = []
    for aid in team_models.AGENT_IDS:
        path = os.path.join(plugin_dir, "agents", aid + ".md")
        try:
            st = os.lstat(path)
            if not stat.S_ISREG(st.st_mode):
                continue
            with open(path, encoding="utf-8", newline="") as fh:
                text = fh.read()
        except (OSError, ValueError):
            continue
        parts = split_frontmatter(text)
        if parts is None:
            continue
        fm, rest = parts
        current = model_of(fm)
        originals.setdefault(prefix + aid, current)
        found.append((aid, path, stat.S_IMODE(st.st_mode), fm, rest, current))
    if originals != stored:
        write_private_json(originals_path, originals)  # before any agent file changes
    aliases, loaded = aliases or {}, {}
    for aid, path, mode, fm, rest, current in found:
        if aid in pins:
            want = pins[aid] if up and pins[aid] else (None if fallback == "inherit" else fallback)
        else:
            want = aliases.get(aid, originals[prefix + aid])
        if want != current:
            atomic_write(path, ("---\n" + "".join(set_model(fm, want)) + rest).encode("utf-8"), mode)
        if (aid in pins or aid in aliases) and want in ALIASES:
            loaded[aid] = want
    return loaded


def restore(plugin_dir, data):
    """Put every agent file back to its original model: line (best effort, under the lock)."""
    with contextlib.suppress(Exception):
        with locked(os.path.join(data, "local-ai.lock")):
            apply(plugin_dir, {}, team_models.DEFAULT_FALLBACK, False, os.path.join(data, "local-ai-originals.json"))


# --- launch ------------------------------------------------------------------------------------------------------

def export_lines(url, key, context_tokens):
    return "\n".join((
        "export ANTHROPIC_BASE_URL=" + shlex.quote(url),
        "export ANTHROPIC_CUSTOM_HEADERS=" + shlex.quote("x-litellm-api-key: Bearer " + key),
        "export CLAUDE_CODE_MAX_CONTEXT_TOKENS=%d" % context_tokens,
    ))


ERROR_WARNING = ("⚠ Local AI ขัดข้อง สมาชิก Local AI ใช้โมเดลเดิมของตัวเอง / "
                 "Local AI error; Local AI members use their original model")


def _warn(text):
    with contextlib.suppress(Exception):
        print(text, file=sys.stderr)


def unusable_warning(bad, fallback):
    """One line for the pins that get the fallback while Local AI is up: `bad` = [(agent id, name)]."""
    who = ", ".join("%s (%s)" % (team_models.GREEK.get(aid, aid), name) for aid, name in bad)
    return ("⚠ Local AI: %s ไม่อยู่ในรายการ LiteLLM หรือใช้ tools ไม่ได้ จึงใช้ %s / "
            "Local AI: %s not in the LiteLLM list or cannot use tools; uses %s" % (who, fallback, who, fallback))


def pins_line(loaded):
    """What this session's agent files carry, for guard_model.py; no line when there is nothing to say."""
    return ["export UNO_TEAM_PINS=" + shlex.quote(json.dumps(loaded, sort_keys=True))] if loaded else []


def launch_without_local_ai(home, aliases):
    """UNO_LOCAL_AI_URL unset: write the models set in Settings, and put the other files back when an earlier launch
    changed them. Silent, never raises; on an error the originals come back and nothing is claimed."""
    data, plugin_dir = os.path.join(home, "UNO", "data"), None
    originals = os.path.join(data, "local-ai-originals.json")
    try:
        if not aliases and not os.path.isfile(originals):
            return ""
        plugin_dir = installed_plugin_dir(home)
        if not plugin_dir:
            return ""
        with locked(os.path.join(data, "local-ai.lock")):
            return "\n".join(pins_line(apply(plugin_dir, {}, team_models.DEFAULT_FALLBACK, False, originals, aliases)))
    except Exception:
        if plugin_dir:
            restore(plugin_dir, data)
        return ""


def mark_down(data, models, context_tokens):
    """Best effort after a failed launch: the state file says down, so nothing reads a stale `up` (never the key)."""
    path = os.path.join(data, "local-ai-state.json")
    doc = {"version": 1, "up": False, "models": models, "context_tokens": context_tokens,
           "checked": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    try:
        with locked(os.path.join(data, "local-ai.lock")):
            write_private_json(path, doc)
    except Exception:  # the lock itself may be what failed: the atomic write alone never leaves a half file
        with contextlib.suppress(Exception):
            write_private_json(path, doc)


def launch(env, home):
    """-> the text for the shell to eval ("" when there is nothing to export). Never raises."""
    url = (env.get("UNO_LOCAL_AI_URL") or "").strip()
    data = os.path.join(home, "UNO", "data")
    cfg = team_models.load(os.path.join(data, "team-models.json"))
    aliases = {aid: v for aid, v in cfg.members.items() if v in ALIASES}
    if not url:
        return launch_without_local_ai(home, aliases)
    plugin_dir, models, loaded = None, [], {}
    try:
        key = read_key(os.path.join(home, "UNO", "litellm", "master.key"))
        up = False
        if key is None:
            _warn(KEY_WARNING)
        elif valid_url(url):
            up, models = probe(url, key=key)
        pins = {aid: v[len("local:"):] for aid, v in cfg.members.items() if v.startswith("local:")}
        usable = {m["name"] for m in models if m["tools"]}
        bad = sorted((aid, name) for aid, name in pins.items() if up and name not in usable)
        for aid, _ in bad:
            pins[aid] = None  # not listed, or cannot use tools: the fallback answers instead of a failing name
        os.makedirs(data, mode=0o700, exist_ok=True)
        with locked(os.path.join(data, "local-ai.lock")):
            write_private_json(os.path.join(data, "local-ai-state.json"), {
                "version": 1, "up": up, "models": models, "context_tokens": cfg.context_tokens,
                "checked": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
            plugin_dir = installed_plugin_dir(home)
            if plugin_dir:
                loaded = apply(plugin_dir, pins, cfg.fallback, up, os.path.join(data, "local-ai-originals.json"), aliases)
        if not up:
            _warn(down_warning(cfg.fallback))
            return "\n".join(pins_line(loaded))
        if bad:
            _warn(unusable_warning(bad, cfg.fallback))
        return "\n".join([export_lines(url, key, cfg.context_tokens)] + pins_line(loaded))
    except Exception:  # never print the exception: it could carry anything, including the key
        with contextlib.suppress(Exception):
            if os.path.isdir(data):
                mark_down(data, models, cfg.context_tokens)
        with contextlib.suppress(Exception):
            plugin_dir = plugin_dir or installed_plugin_dir(home)
            if plugin_dir and os.path.isdir(data):
                restore(plugin_dir, data)
        _warn(ERROR_WARNING)
        return ""


def main(argv):
    if len(argv) != 2 or argv[1] != "launch":
        _warn("usage: local_ai.py launch")
        return 2
    try:
        out = launch(os.environ, default_home())
    except BaseException:
        _warn(ERROR_WARNING)
        return 0
    if out:
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
