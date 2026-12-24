#!/bin/sh
# UNO smoke test — run after updating Claude Code, LiteLLM, Ollama or UNO.
# Usage:  sh ~/UNO/uno/scripts/smoke_test.sh <onboarded-project-folder> [local-ai]
#   local-ai = also test Local AI: UNO_LOCAL_AI_URL must be set; runs the launcher (as the uno shell function does),
#   checks LiteLLM is up, one Ollama model answers through it, and a real session through LiteLLM loads UNO's hooks.
#   Like a `uno` start, it rewrites the shared agent files (under any open `uno` session too).
# Checks: hook logic, routing, acceptance, capture, screen steps, doc_check, agent and skill instruction tests pass; the installed core@uno plugin
#   has the repo's version (since v0.5.40 the one source for Terminal and the Claude app); a real Claude Code
#   session with that plugin loads UNO's hooks.
# Sends "uno-smoke <nonce>" per backend; the UNO hook blocks it before any model call and logs the nonce.
set -u
PROJ="${1:?give the path of an onboarded project}"
UNO="$HOME/UNO/uno"; ok=0; bad=0
# The installed core@uno, as Claude Code records it (~/.claude/plugins/installed_plugins.json).
# Not the newest cache folder: older version folders are touched when sessions still use them.
INSTALLED="$(python3 -c 'import json,os
d = json.load(open(os.path.expanduser("~/.claude/plugins/installed_plugins.json")))
e = d.get("plugins", {}).get("core@uno", [])
e = [x for x in e if x.get("scope") == "user"] or e
print(e[0]["installPath"] if e else "")' 2>/dev/null)"
version_of() { python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['version'])" "$1/.claude-plugin/plugin.json" 2>/dev/null; }
pass() { echo "PASS  $1"; ok=$((ok+1)); }
fail() { echo "FAIL  $1"; bad=$((bad+1)); }

echo "claude: $(claude --version 2>/dev/null || echo 'not found')"
python3 "$UNO/tests/test_hooks.py" >/tmp/uno-smoke-tests.txt 2>&1 && pass "hook logic tests ($(tail -1 /tmp/uno-smoke-tests.txt))" || fail "hook logic tests — see /tmp/uno-smoke-tests.txt"
python3 "$UNO/tests/test_agents.py" >/tmp/uno-smoke-agents.txt 2>&1 && pass "agent instruction tests ($(tail -1 /tmp/uno-smoke-agents.txt))" || fail "agent instruction tests — see /tmp/uno-smoke-agents.txt"
python3 "$UNO/tests/test_skills.py" >/tmp/uno-smoke-skills.txt 2>&1 && pass "skill instruction tests ($(tail -1 /tmp/uno-smoke-skills.txt))" || fail "skill instruction tests — see /tmp/uno-smoke-skills.txt"
python3 "$UNO/tests/test_route.py" >/tmp/uno-smoke-route.txt 2>&1 && pass "routing tests ($(tail -1 /tmp/uno-smoke-route.txt))" || fail "routing tests — see /tmp/uno-smoke-route.txt (needs PyYAML: python3 -m pip install --user pyyaml)"
python3 "$UNO/tests/test_acceptance.py" >/tmp/uno-smoke-acceptance.txt 2>&1 && pass "acceptance tests ($(tail -1 /tmp/uno-smoke-acceptance.txt))" || fail "acceptance tests — see /tmp/uno-smoke-acceptance.txt"
export UNO_REQUIRE_BROWSER=1  # a missing browser is a failure here, never a silent skip (v0.5.59)
python3 "$UNO/tests/test_capture.py" >/tmp/uno-smoke-capture.txt 2>&1 && pass "capture tests ($(tail -1 /tmp/uno-smoke-capture.txt))" || fail "capture tests — see /tmp/uno-smoke-capture.txt"
python3 "$UNO/tests/test_screen_steps.py" >/tmp/uno-smoke-screens.txt 2>&1 && pass "screen step tests ($(tail -1 /tmp/uno-smoke-screens.txt))" || fail "screen step tests — see /tmp/uno-smoke-screens.txt"
python3 "$UNO/tests/test_doc_check.py" >/tmp/uno-smoke-doccheck.txt 2>&1 && pass "doc_check tests ($(tail -1 /tmp/uno-smoke-doccheck.txt))" || fail "doc_check tests — see /tmp/uno-smoke-doccheck.txt"
want=$(version_of "$UNO/plugins/core"); have=$( [ -n "$INSTALLED" ] && version_of "${INSTALLED%/}" )
[ -n "$have" ] && [ "$have" = "$want" ] && pass "installed core@uno $have matches the repo" \
  || fail "installed core@uno is ${have:-missing}, repo is $want: push, then claude plugin marketplace update uno && claude plugin update core@uno"
[ -L "$PROJ/.uno" ] && [ -f "$PROJ/.uno/zones" ] && pass ".uno link and zones present" || fail ".uno is not a link to ~/UNO/data or zones missing"

run() {  # $1 label, $2 plugin dir ("" = the installed plugin), rest: env assignments.
  # The hook blocks the prompt, so no model call is made.
  label="$1"; dir="$2"; shift 2
  nonce="smoke-$(date +%s)-$$"
  if [ -n "$dir" ]; then
    (cd "$PROJ" && env "$@" perl -e "alarm shift; exec @ARGV" 60 claude -p "uno-smoke $nonce" --plugin-dir "$dir" >/dev/null 2>&1)
  else
    (cd "$PROJ" && env "$@" perl -e "alarm shift; exec @ARGV" 60 claude -p "uno-smoke $nonce" >/dev/null 2>&1)
  fi
  if grep -q "\"nonce\": \"$nonce\"" "$PROJ/.uno/audit.log" 2>/dev/null; then
    be=$(grep "\"nonce\": \"$nonce\"" "$PROJ/.uno/audit.log" | sed 's/.*"backend": "\([^"]*\)".*/\1/')
    pass "$label: session runs UNO hooks (backend $be)"
  else
    fail "$label: UNO hook did not run in a real session"
  fi
}
run "claude" "" UNO_SMOKE=1
if [ "${2:-}" = "local-ai" ]; then
  : "${UNO_LOCAL_AI_URL:?set UNO_LOCAL_AI_URL to your LiteLLM address}"
  # The same launcher call as the uno shell function. It prints the exports only when LiteLLM is up (and the key file is private).
  e=$(python3 "${INSTALLED%/}/scripts/local_ai.py" launch)
  if ! printf '%s' "$e" | grep -q "^export ANTHROPIC_BASE_URL="; then  # UNO_TEAM_PINS alone does not mean Local AI is up
    fail "Local AI is down (launcher printed no Local AI exports): LiteLLM not reachable at $UNO_LOCAL_AI_URL, or ~/UNO/litellm/master.key is missing or not mode 0600"
  else
    pass "LiteLLM up; launcher printed its exports"
    eval "$e"   # ANTHROPIC_BASE_URL, ANTHROPIC_CUSTOM_HEADERS (holds the key: never echoed here), CLAUDE_CODE_MAX_CONTEXT_TOKENS
    m=$(python3 -c 'import json,os,sys
try:
    d = json.load(open(os.path.expanduser("~/UNO/data/local-ai-state.json")))
except Exception:
    d = {}
print(next((x["name"] for x in d.get("models", []) if x.get("tools")), ""))' 2>/dev/null)
    if [ -z "$m" ]; then
      fail "no Local AI model with tool use in ~/UNO/data/local-ai-state.json"
    else
      # The key header goes to curl on stdin (printf is a shell builtin), never as an argument that `ps` would show.
      r=$(printf '%s\n' "$ANTHROPIC_CUSTOM_HEADERS" | curl -s -m 180 "$ANTHROPIC_BASE_URL/v1/messages" -H "content-type: application/json" -H @- \
          -d "{\"model\":\"$m\",\"max_tokens\":300,\"messages\":[{\"role\":\"user\",\"content\":\"reply with the word ok\"}]}")
      case "$r" in *'"type":"message"'*) pass "Local AI model $m answers through LiteLLM";; *) fail "LiteLLM /v1/messages with $m: $(echo "$r" | head -c 200)";; esac
    fi
    # The exports above are already in this shell, so this real session goes through LiteLLM; the hook blocks it before a model call.
    run "local-ai" "" UNO_SMOKE=1
  fi
fi
echo "---- $ok passed, $bad failed"
[ "$bad" -eq 0 ]
