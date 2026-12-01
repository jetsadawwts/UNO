# Plan: token usage on the dashboard (v0.5.44)

**Status:** plan for the Human Owner (JWT). Draft 1, 2026-12-01. Nothing has been implemented.
**Source:** the owner asked whether the dashboard can record token counts, after a talk about the token cost of reading files.
**Gate:** no file changes until the owner approves this plan. Step 0 is read-only and is done first.

## What is recorded

Numbers only, one line per stop: time, session id, member (`uno` or the agent type), model name, and four counts: input, output, cache read, cache write. No prompts, answers, commands, paths or file names (the rule that applies to every UNO log). No money amounts: prices change and a subscription is not billed per token.

## Steps

| # | Step | Files |
|---|---|---|
| 0 | **Check the real fields.** The owner runs one command (below) on a Claude Code session transcript. It prints only the names of the usage fields and their numbers. If the fields differ from `input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, this plan is changed before anything is built. | none |
| 1 | **Hook.** On `Stop` and `SubagentStop`, read the transcript path the hook receives, add up the usage of the assistant messages after the last recorded one (the last read position is kept in the heartbeat file, not the path), and append one line to `.uno/tokens.log`. A missing or unreadable transcript writes nothing and never blocks Claude Code. | `plugins/core/hooks/trace_tokens.py` (new), `hooks.json` |
| 2 | **Read it.** `adapters-fs` reads `tokens.log` next to `office.log`; the domain keeps totals per project, per member and per day. | `adapters-fs`, `domain` |
| 3 | **Show it.** A tile (tokens today / this week), a chart per member and per day, and the cache share, on the project view and the Dashboard. The page says "only sessions run on this machine". | `adapters-web` views, charts, manual (EN/TH) |
| 4 | **Tests.** Parsing, adding up (no double counting after a restart), a missing transcript, a log line with no content, the views, the golden page (regenerated deliberately). | tests |
| 5 | Version 0.5.44, CHANGELOG, ARCHITECTURE, SECURITY (what the new log holds), manual. | docs |

## Step 0 command (the owner runs it; prints no message text)

```
python3 - <<'PY'
import glob, json, os
f = max(glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl')), key=os.path.getmtime)
n = 0
for line in open(f, encoding='utf-8'):
    try: u = json.loads(line).get('message', {}).get('usage')
    except Exception: continue
    if isinstance(u, dict):
        print({k: v for k, v in u.items() if isinstance(v, int)}); n += 1
        if n >= 3: break
PY
```

## Limits

- Only sessions on this machine are counted (not cloud or phone sessions).
- A session started before the hook is installed is counted from its next stop.
- If Claude Code changes the transcript format, the hook records nothing (it does not guess) and the tile shows "no data".

## Not changed

- What the hooks already record; the audit log; the heartbeat files except one stored read position.
- Nothing is sent anywhere.
