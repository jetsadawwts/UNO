#!/usr/bin/env python3
"""UserPromptSubmit hook (v0.5.64): tell the owner when this chat has grown long.

Uno re-reads the whole chat at every step, so a long chat is the largest cost of UNO (56% of the tokens in one
project, one session with 62% of them). UNO keeps plans, evidence and tasks in `.uno`, so a new session loses nothing
between two tasks. The size is what the last answer of the main thread read: input + cache read + cache write, from the
transcript. At FIRST tokens and again after every STEP more, one line is shown to the owner; the model does not get it.
Only in onboarded projects. Stores one number per session, no text. Never blocks.
"""
import json
import os
import re
import sys

FIRST, STEP = 150_000, 100_000
TAIL = 4 * 1024 * 1024
KEEP = 20
SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")


def context_size(path):
    """Tokens the last main-thread answer read, or 0. Only the end of the transcript is read."""
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        fh.seek(max(0, size - TAIL))
        lines = fh.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue  # the first line may be cut
        if not isinstance(e, dict) or e.get("isSidechain") or e.get("type") != "assistant":
            continue
        u = (e.get("message") or {}).get("usage") if isinstance(e.get("message"), dict) else None
        if not isinstance(u, dict):
            continue
        n = sum(v for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
                if isinstance(v := u.get(k), int) and not isinstance(v, bool))
        if n > 0:
            return n
    return 0


def level(n):
    """0 below FIRST, then 1, and one more for every STEP."""
    return 0 if n < FIRST else 1 + (n - FIRST) // STEP


def hint(event):
    """-> the line to show, or None."""
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    uno = os.path.join(root, ".uno")
    session, path = event.get("session_id"), event.get("transcript_path")
    if not os.path.isfile(os.path.join(uno, "zones")) or not isinstance(session, str) or not SAFE_ID.fullmatch(session) \
            or not isinstance(path, str) or not os.path.isfile(path):
        return None
    n = context_size(path)
    store = os.path.join(uno, "session-hint.json")
    try:
        with open(store, encoding="utf-8") as fh:
            seen = json.load(fh)
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}
    now, before = level(n), seen.get(session, 0) if isinstance(seen.get(session, 0), int) else 0
    if now == before:
        return None
    seen.pop(session, None)
    seen[session] = now  # also when it went down: after a compact the line may come again
    while len(seen) > KEEP:
        seen.pop(next(iter(seen)))
    tmp = f"{store}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(seen, fh)
    os.replace(tmp, store)
    if now < before:
        return None
    k = round(n / 1000)
    return (f"UNO: แชตนี้ยาว {k}k โทเคนแล้ว Uno อ่านซ้ำทุกขั้น ถ้างานนี้จบแล้ว ปิดแล้วเปิด `uno` ใหม่ก่อนเริ่มงานถัดไป (แผนและสถานะอยู่ใน .uno ไม่หาย)\n"
            f"UNO: this chat holds {k}k tokens and Uno re-reads them at every step. When this task is done, open a new `uno` for the next one; .uno keeps the plan and status.")


def main():
    event = None
    try:
        event = json.load(sys.stdin)
        line = hint(event)
        if line:
            print(json.dumps({"systemMessage": line}, ensure_ascii=False))
    except Exception:
        import hook_log
        hook_log.crashed("hint_session", event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
