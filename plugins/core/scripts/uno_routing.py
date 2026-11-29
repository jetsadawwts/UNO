"""Shared helpers for scripts/route.py and scripts/ledger.py (UNO phase 1 routing).

Only these two scripts import PyYAML. Hooks never import this module, so a missing
PyYAML stops routing only, never an edit or a commit.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent  # plugins/core: what Claude Code installs
REGISTRY = PLUGIN / "skills" / "work" / "references" / "responsibilities.yaml"
TASK_RE = re.compile(r"T[0-9]{1,5}")


class BadInput(Exception):
    """Expected user or environment error: exit 3 with one line, no traceback."""


class Refused(Exception):
    """A rule of the ledger says no: exit 1 with one line."""


def _yaml():
    try:
        import yaml
    except ImportError:
        raise BadInput("PyYAML not installed: python3 -m pip install --user pyyaml")
    return yaml


def load_registry(path=REGISTRY):
    yaml = _yaml()
    try:
        reg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BadInput(f"registry not found: {Path(path).name}")
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        at = f" (line {mark.line + 1})" if mark else ""
        raise BadInput(f"{Path(path).name} does not parse{at}: {getattr(e, 'problem', e)}")
    if not isinstance(reg, dict) or not isinstance(reg.get("rules"), list):
        raise BadInput(f"{Path(path).name}: expected a map with a rules list")
    return {r["id"]: r for r in reg["rules"]}


def check_task(task):
    if not TASK_RE.fullmatch(task or ""):
        raise BadInput(f"task id must look like T7, got {task!r}")
    return task


def now_utc():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json_atomic(path, data):
    """Write to a temp file in the same folder, then rename over the target.
    A crash at any point leaves either the old file or the new one, never half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ledger-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def run(main):
    """Call main(argv); map BadInput → exit 3 and Refused → exit 1, each with one line."""
    try:
        return main(sys.argv[1:]) or 0
    except BadInput as e:
        print(f"error: {e}", file=sys.stderr)
        return 3
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
