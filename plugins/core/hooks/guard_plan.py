#!/usr/bin/env python3
"""PreToolUse hook: no code edit without a plan the owner approved.

Active only in onboarded projects (`.uno/zones` exists). For Edit/Write/MultiEdit/NotebookEdit:
  - edits inside `.uno/` are allowed, except adding an `Approved-by:` line to a plan
    (only the owner approves, with the `approve <task-id>` chat message)
  - any other edit needs the current branch to carry a task id (e.g. fix/T7-slug) and
    `.uno/plans/<task-id>.md` to end with an `Approved-by:` line whose sha256 matches the plan text.
    Changing the plan after approval voids the approval.
  - `- Interact: allowed` in the project profile is the owner's to set, and only the capture scripts
    write `screen.json` (v0.5.59); nobody else may, by an edit or from the shell
Exit 2 blocks and tells Claude what to do. Never blocks on its own errors.
"""
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
TASK_RE = re.compile(r"(?:^|[/_-])(T\d+)(?:[/_-]|$)", re.IGNORECASE)
APPROVAL = "Approved-by:"


def plan_hash(text):
    body = "\n".join(l for l in text.splitlines() if not l.startswith(APPROVAL)).strip()
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def approval_status(plan_path):
    """Return None if approved and current, else a reason."""
    try:
        text = open(plan_path, encoding="utf-8").read()
    except OSError:
        return "missing"
    lines = [l for l in text.splitlines() if l.startswith(APPROVAL)]
    if not lines:
        return "not approved"
    m = re.search(r"sha256:([0-9a-f]{12})", lines[-1])
    if not m or m.group(1) != plan_hash(text):
        return "changed after approval"
    return None


def branch(root):
    try:
        out = subprocess.run(["git", "-C", root, "rev-parse", "--abbrev-ref", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def inside(path, folder):
    try:
        return os.path.commonpath([os.path.realpath(path), os.path.realpath(folder)]) == os.path.realpath(folder)
    except ValueError:
        return False


def new_text(tool_input):
    parts = [tool_input.get(k, "") for k in ("content", "new_string", "new_source")]
    for e in tool_input.get("edits", []) or []:
        parts.append(e.get("new_string", ""))
    return "\n".join(p for p in parts if isinstance(p, str))


ALLOWS = re.compile(r"^\s*-\s*Interact:\W*allowed", re.M | re.I)
OWNER_ALLOWS = ("UNO: only the owner allows clicking and typing in the app. Tell the owner which line to change in "
                ".uno/project-profile.md (`- Interact: allowed`) and why; they edit the file themselves.")
SCRIPTS_WRITE = "UNO: screen.json is written by doc_capture.py and screen_steps.py only. Run the script again."


def allows(text):
    return bool(ALLOWS.search(re.sub(r"<!--.*?(-->|\Z)", "", text, flags=re.S)))


def owner_only(target, tool_input):
    """Why this edit inside .uno/ is not for Claude to make, or None."""
    name = os.path.basename(os.path.realpath(target)).lower()
    if name == "screen.json":
        return SCRIPTS_WRITE
    if name != "project-profile.md":
        return None
    try:
        with open(target, encoding="utf-8") as fh:
            old = fh.read()
    except OSError:
        old = ""
    new = tool_input.get("content")
    if not isinstance(new, str):
        new = old
        for e in tool_input.get("edits") or [tool_input]:
            a, b = e.get("old_string") or "", e.get("new_string") or ""
            new = new.replace(a, b) if a and e.get("replace_all") else new.replace(a, b, 1) if a else new + b
    return OWNER_ALLOWS if allows(new) and not allows(old) else None


def check(root, tool_input):
    target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not target:
        return None
    if not os.path.isabs(target):
        target = os.path.join(root, target)
    uno = os.path.join(root, ".uno")
    if inside(target, uno):
        if inside(target, os.path.join(uno, "plans")) and APPROVAL in new_text(tool_input):
            return ("UNO: only the owner approves a plan. Show the plan and ask the owner to send "
                    "`approve <task-id>` as a chat message.")
        return owner_only(target, tool_input)
    if not inside(target, root):
        return None
    br = branch(root)
    m = TASK_RE.search(br)
    if not m:
        return (f"UNO: branch '{br}' has no task id. Start the change with /core:work <task-id> "
                f"on a branch like fix/T7-short-name, write .uno/plans/<task-id>.md, and get it approved.")
    task = m.group(1).upper()
    status = approval_status(os.path.join(uno, "plans", f"{task}.md"))
    if status is None:
        return None
    return (f"UNO: plan for {task} is {status}. Write or update .uno/plans/{task}.md "
            f"(template: work/templates/plan.md), show it to the owner, and stop until they send "
            f"`approve {task}` as a chat message. No code edits before that.")


# Commands that add, remove or upgrade a dependency, per ecosystem. Installing from an existing
# lock file (npm ci, npm install, composer install, cargo build, uv sync, pip install -r) is allowed.
INSTALL_RE = re.compile(
    r"\b(npm\s+(install|i|add|uninstall|remove|update)|pnpm\s+(add|install|remove|update)|yarn\s+(add|remove|upgrade)"
    r"|bun\s+(add|remove)|pip3?\s+install|python3?\s+-m\s+pip\s+install|uv\s+(add|remove|pip\s+install)"
    r"|poetry\s+(add|remove)|pipenv\s+install|conda\s+install"
    r"|cargo\s+(add|remove|install)|composer\s+(require|remove|update)|go\s+get|go\s+install"
    r"|gem\s+install|bundle\s+add|dotnet\s+add\s+\S*\s*package"
    r"|flutter\s+pub\s+(add|remove|upgrade)|dart\s+pub\s+(add|remove|upgrade)|deno\s+(add|install)"
    r"|npx\s+expo\s+install|mix\s+deps\.update|swift\s+package\s+(add-dependency|update))\b")
# Words after the install verb that are not package names.
NOT_PACKAGES = {"package", "add", "require", "remove", "install", "get", "pip", "-m", "update", "upgrade", "i"}
# Flags whose next word is a file or path, not a package.
FILE_FLAGS = {"-r", "--requirement", "-c", "--constraint", "-e", "--editable", "--path", "--manifest-path", "-f", "--file"}


SAFE_WITH_INSTALL = (
    "cd", "pwd", "ls", "cat", "grep", "echo", "mkdir", "test", "true",
    "npm run", "npm test", "npm ci", "npm ls", "npm audit", "npm outdated", "npm view",
    "npx tsc", "npx vitest", "npx eslint", "npx prettier",
    "git status", "git diff", "git log", "git add", "git commit", "git show",
    "pip list", "pip show", "python3 -m pytest", "python -m pytest", "pytest", "ruff", "mypy",
    "uv run", "uv sync", "poetry run", "poetry install",
    "cargo build", "cargo test", "cargo check", "cargo clippy", "cargo fmt",
    "composer install", "composer dump-autoload", "vendor/bin/phpunit", "php artisan test", "php -l",
    "go build", "go test", "go vet", "go mod tidy",
    "dotnet build", "dotnet test", "dotnet restore",
    "mvn test", "mvn -q test", "mvn package", "mvn verify", "./mvnw", "gradle test", "gradle build", "./gradlew",
    "flutter test", "flutter analyze", "flutter pub get", "dart test", "dart analyze", "dart pub get",
    "swift build", "swift test", "pod install", "bundle install", "bundle exec", "mix test", "mix deps.get",
    "deno test", "deno lint", "deno check",
)
HIDDEN = ("`", "$(", "<(", ">(", "| sh", "| bash", "|sh", "|bash", "eval ")


def _packages(part):
    import shlex
    try:
        tok = shlex.split(part)
    except ValueError:
        return None
    out, skip = [], False
    for t in tok[1:]:
        if skip:
            skip = False
            continue
        if t in FILE_FLAGS:
            skip = True  # e.g. pip install -r requirements.txt: from a file, like a lock file
            continue
        if t.startswith("-") or t in NOT_PACKAGES or t in ("npm", "pnpm", "yarn", "bun", "pip", "pip3", "python", "python3",
                                                            "uv", "poetry", "pipenv", "conda", "cargo", "composer",
                                                            "go", "gem", "bundle", "dotnet", "flutter", "dart", "pub",
                                                            "deno", "npx", "expo", "mix", "swift", "add-dependency"):
            continue
        if t.endswith((".csproj", ".fsproj")):
            continue
        out.append(t)
    return out


def _plan_deps(root):
    m = TASK_RE.search(branch(root))
    if not m:
        return None, "UNO: package changes only happen inside a task (/core:work) with an approved plan."
    task = m.group(1).upper()
    plan = os.path.join(root, ".uno", "plans", f"{task}.md")
    status = approval_status(plan)
    if status is not None:
        return None, f"UNO: plan for {task} is {status}; no package changes before the owner approves it."
    deps, on = [], False
    for line in open(plan, encoding="utf-8").read().splitlines():
        if line.startswith("## "):
            on = line.lower().startswith("## dependencies")
        elif on:
            deps.append(line.lower())
    return (task, "\n".join(deps)), None


def _bare(p):
    n = p.rsplit("@", 1)[0] if p.rfind("@") > 0 else p      # npm, cargo, go: name@version
    n = re.split(r"[=<>~!\[]", n)[0]                          # python: name==1.2, name[extra]
    n = n.split(":")[0]                                       # composer: vendor/pkg:^1.0
    return n.lower()


def install_check(root, cmd):
    """Installs need an approved plan listing every package. A chained command is allowed
    only if every other part is a known, harmless command; anything unfamiliar is blocked."""
    if not INSTALL_RE.search(cmd):
        return None
    if any(h in cmd for h in HIDDEN):
        return "UNO: install chained with a hidden or piped command (backticks, $(), | sh, eval) is blocked."
    parts = [p.strip() for p in re.split(r"&&|\|\||;|\n", cmd) if p.strip()]
    if any("|" in p for p in parts):
        return "UNO: install chained with a pipe is blocked; run the install as its own command."
    info = None
    for part in parts:
        if INSTALL_RE.search(part):
            pkgs = _packages(part)
            if pkgs is None:
                return "UNO: could not read this install command; run it as a plain command."
            if not pkgs:
                continue  # npm install / npm ci from the lock file
            if info is None:
                info, err = _plan_deps(root)
                if err:
                    return err
            task, text = info
            missing = [p for p in pkgs if _bare(p) not in text]
            if missing:
                return (f"UNO: {', '.join(missing)} not in the Dependencies of the approved plan {task}. "
                        f"This is a PLAN CHANGE: ask the owner, update the plan, get it re-approved.")
        elif not part.startswith(SAFE_WITH_INSTALL):
            return (f"UNO: '{part[:60]}' is not a known safe command to chain with an install. "
                    f"Run the install on its own, and the other command separately.")
    return None


WRITE_CMDS = re.compile(r"(^|[;&|]\s*|\s)(sed\s+(-[a-zA-Z]*i|--in-place)|perl\s+-[a-zA-Z]*i|tee\b|cp\b|mv\b|rm\b|touch\b|truncate\b|git\s+apply\b|patch\b|git\s+restore\b|git\s+checkout\s+\S*\s*--\s)")
REDIRECT = re.compile(r"(?<![0-9&>])>{1,2}\s*([^\s;&|]+)")


def writes_files(cmd):
    """True if a shell command looks like it writes or deletes files outside .uno/ and /tmp."""
    if WRITE_CMDS.search(cmd):
        return True
    for target in REDIRECT.findall(cmd):
        if target in ("/dev/null", "/dev/stderr", "/dev/stdout"):
            continue
        if target.startswith((".uno/", "/tmp/", "$TMPDIR")) or "/.uno/" in target:
            continue
        return True
    return False


READ_HEADS = {"grep", "cat", "head", "tail", "wc"}
READ_GIT = {"log", "show", "diff"}
SHELL_SYNTAX = re.compile(r"[;&|<>`\n]|\$\(")


def read_only_lookup(cmd):
    """True for one plain read-only command (v0.5.35): reading an Approved-by line is not approving."""
    if SHELL_SYNTAX.search(cmd):
        return False
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return False
    if not parts:
        return False
    if parts[0] in READ_HEADS:
        return True
    return parts[0] == "git" and len(parts) > 1 and parts[1] in READ_GIT and \
        not any(p.startswith("--output") for p in parts)


MAY_WRITE = re.compile(r"\b(python3?|node|deno|perl|ruby|php|awk|dd|install|ln)\b|<<")


# One plain read of a file by inline code (v0.5.60): only these imports, and every `open` is `open('<path>')`.
PY_IMPORT = re.compile(r"\bimport\s+([\w, ]+)")
PLAIN_OPEN = re.compile(r"""\bopen\(\s*(['"])[^'"]*\1\s*\)""")
PY_NO = re.compile(r"__|\b(from|exec|eval|compile|getattr|globals|locals|vars|input|breakpoint|modules)\b")
JS_REQUIRE = re.compile(r"""\brequire\(\s*(['"])[^'"]*\.json\1\s*\)""")
JS_NO = re.compile(r"\b(import|process|eval|Function|constructor|globalThis|global|module|exports)\b|`|\[")


def _reads_only(words):
    if words[:1] and words[0] in READ_HEADS:
        return True
    if words[:3] == ["python3", "-m", "json.tool"]:
        return len(words) == 4 and not words[3].startswith("-")  # a second file is its output
    if len(words) != 3:
        return False
    code = words[2]
    if words[:2] == ["python3", "-c"]:
        names = {n.strip() for m in PY_IMPORT.findall(code) for n in m.split(",")}
        return names <= {"json", "sys", "collections"} and not PY_NO.search(code) and len(re.findall(r"\bopen\b", code)) == len(PLAIN_OPEN.findall(code))
    if words[:2] == ["node", "-e"]:
        return not JS_NO.search(code) and len(re.findall(r"\brequire\b", code)) == len(JS_REQUIRE.findall(code))
    return False


def plain_read(cmd):
    """True for one read-only command, or a pipe of them: no redirect, chain, variable or substitution outside the code."""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split, lex.commenters = True, ""
        words = list(lex)
        quoted = shlex.split(cmd)
    except ValueError:
        return False
    if "$" in cmd or "`" in cmd or "\n" in cmd:
        return False
    parts, seg = [], []
    for w in words:
        if w == "|":
            parts.append(seg)
            seg = []
        elif w and set(w) <= set("();<>|&") and w not in quoted:
            return False
        else:
            seg.append(w)
    return all(_reads_only(p) for p in parts + [seg])


def bash_owner_only(cmd):
    if not (MAY_WRITE.search(cmd) or WRITE_CMDS.search(cmd) or REDIRECT.search(cmd)):
        return None
    if "screen.json" in cmd.lower() and not plain_read(cmd):
        return SCRIPTS_WRITE
    if "allowed" in cmd.lower() and re.search(r"interact|project-profile", cmd, re.I):
        return OWNER_ALLOWS
    return None


def bash_write_check(root, cmd):
    if not writes_files(cmd):
        return None
    m = TASK_RE.search(branch(root))
    if not m:
        return ("UNO: this shell command writes files, and the branch has no task id. "
                "Start with /core:work <task-id>; use the Edit/Write tools for code changes.")
    task = m.group(1).upper()
    status = approval_status(os.path.join(root, ".uno", "plans", f"{task}.md"))
    if status is not None:
        return (f"UNO: plan for {task} is {status}; no file changes (shell or editor) before the owner approves it.")
    return None


def who(event):
    """Who made this call, names only: the subagent type (e.g. core:developer), or "uno" for the main thread."""
    kind = event.get("agent_type")
    if event.get("agent_id") and isinstance(kind, str) and kind:
        return {"name": kind[:64]}
    return {"name": "uno"}


def main():
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    tool = event.get("tool_name")
    if tool not in EDIT_TOOLS and tool != "Bash":
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    if not os.path.exists(os.path.join(root, ".uno", "zones")):
        return 0
    if tool == "Bash":
        cmd = (event.get("tool_input") or {}).get("command", "")
        try:
            rule = "owner-only"
            why = bash_owner_only(cmd)
            if not why:
                rule, why = "install", install_check(root, cmd)
            if not why:
                rule, why = "plan-gate", bash_write_check(root, cmd)
        except Exception:  # never block on our own bug
            import hook_log
            hook_log.crashed("guard_plan", event)
            return 0
        if why:
            import hook_log
            hook_log.refused(event, rule)
            print(why, file=sys.stderr)
            return 2
        if "approve_plan" in cmd or ("Approved-by" in cmd and not read_only_lookup(cmd)):
            print("UNO: only the owner approves a plan. Show the plan, stop, and ask the owner to send "
                  "`approve <task-id>` as a chat message. Never write an Approved-by line or run approve_plan.",
                  file=sys.stderr)
            try:
                with open(os.path.join(root, ".uno", "audit.log"), "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                         "session": event.get("session_id"), **who(event), "tool": "Bash",
                                         "command": cmd[:200], "action": "blocked",
                                         "rule": "self-approval"}, ensure_ascii=False) + "\n")
            except OSError:
                pass
            return 2
        return 0
    try:
        reason = check(root, event.get("tool_input") or {})
    except Exception:  # never block on our own bug
        import hook_log
        hook_log.crashed("guard_plan", event)
        return 0
    if not reason:
        return 0
    try:
        with open(os.path.join(root, ".uno", "audit.log"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                 "session": event.get("session_id"), **who(event), "tool": event.get("tool_name"),
                                 "file": (event.get("tool_input") or {}).get("file_path", ""),
                                 "action": "blocked", "rule": "plan-gate"}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    print(reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
