#!/usr/bin/env python3
"""The project's short memory, `.uno/NOTES.md` (v0.6.0).

  notes.py start      create it when there is none
  notes.py archive    move the oldest entries to notes-archive.md until it is small again

load_notes.py puts the file in front of Uno when a session starts, resumes or was compacted, so it stays small: LIMIT
bytes, checked by guard_notes.py at every edit. Sections: Now, Decided, Learned, Did not work. An entry is a line that
starts with `- `; newest first. Uno alone writes it. Never patient data, passwords or tokens.
"""
import os
import re
import sys
import tempfile

LIMIT = 8192
SMALL = 5120
KEEP = 3
TEMPLATE = """# UNO notes

## Now
<!-- the task, the step, what comes next. Rewrite this, do not add to it. -->

## Decided
<!-- newest first: - YYYY-MM-DD T7: what, and why in a few words -->

## Learned
<!-- newest first: - YYYY-MM-DD T7: a fact about this code that saves reading it again — file:line -->

## Did not work
<!-- newest first: - YYYY-MM-DD T7: what was tried, and what it showed -->
"""
PRIVATE = [(name, re.compile(rx)) for name, rx in (
    ("a 13-digit ID number", r"(?<![\w-])\d(?:-?\d{4})(?:-?\d{5})(?:-?\d{2})-?\d(?![\w-])"),
    ("a hospital number", r"(?i)\b[HAV]N\s*[:#=.]?\s*(?!0+\b)\d{5,}"),
    ("a phone number", r"(?<![\w.-])0[689]\d-?\d{3}-?\d{4}(?![\w-])"),
    ("a key or token", r"-----BEGIN|\b(?:sk-|ghp_|gho_|github_pat_|xox[abp]-|AKIA)[A-Za-z0-9_-]{8,}|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    ("a password", r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|รหัสผ่าน)\s*[:=]\s*[^\s<`]{4,}"),
)]


def private(text):
    """What must not be in notes, by name, or ""."""
    return next((name for name, rx in PRIVATE if rx.search(text)), "")


def archive(text, old):
    """-> (short text, archive text, number moved). The last entry of the longest list goes first; KEEP stay in each."""
    lines, moved = text.split("\n"), []
    while len("\n".join(lines).encode()) > SMALL:
        part, found = "", {}
        for i, line in enumerate(lines):
            if line.startswith("## "):
                part = line[3:].strip()
            elif line.startswith("- ") and part != "Now":
                found.setdefault(part, []).append(i)
        part = max(found, key=lambda p: len(found[p]), default="")
        if not part or len(found[part]) <= KEEP:
            break
        at = found[part][-1]
        end = at + 1
        while end < len(lines) and lines[end].startswith((" ", "\t")):
            end += 1
        moved.append((part, "\n".join(lines[at:end])))
        del lines[at:end]
    if not moved:
        return text, old, 0
    old = old or "# UNO notes, older entries\n"
    return "\n".join(lines), old.rstrip("\n") + "\n" + "".join(f"\n[{p}] {e[2:]}" for p, e in reversed(moved)) + "\n", len(moved)


def write(path, text):
    fd, tmp = tempfile.mkstemp(prefix=".notes-", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main(argv):
    uno = os.path.realpath(".uno")
    path, older = os.path.join(uno, "NOTES.md"), os.path.join(uno, "notes-archive.md")
    if argv[1:] not in (["start"], ["archive"]) or not os.path.isfile(os.path.join(uno, "zones")):
        print("usage, in an onboarded project: notes.py start | archive", file=sys.stderr)
        return 2
    if not os.path.exists(path):
        write(path, TEMPLATE)
        print("created .uno/NOTES.md")
        return 0
    if argv[1] == "start":
        print("there already")
        return 0
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    old = open(older, encoding="utf-8").read() if os.path.exists(older) else ""
    kept, new, n = archive(text, old)
    if n:
        write(older, new)  # first, so that nothing is lost
        write(path, kept)
    print(f"moved {n} entries to notes-archive.md · NOTES.md {len(kept.encode())} bytes (limit {LIMIT})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
