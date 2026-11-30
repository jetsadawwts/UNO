#!/bin/sh
# UNO smoke test — run after updating Claude Code, Ollama or UNO.
# Usage:  sh ~/UNO/uno/scripts/smoke_test.sh <onboarded-project-folder> [local]
#   local = also test the Ollama session (same settings as the uno-local shell function)
# Checks: hook logic, routing, acceptance, capture, doc_check, agent and skill instruction tests pass; the installed core@uno plugin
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
python3 "$UNO/tests/test_capture.py" >/tmp/uno-smoke-capture.txt 2>&1 && pass "capture tests ($(tail -1 /tmp/uno-smoke-capture.txt))" || fail "capture tests — see /tmp/uno-smoke-capture.txt"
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
if [ "${2:-}" = "local" ]; then
  : "${UNO_LOCAL_URL:?set UNO_LOCAL_URL to your Ollama address}"
  m="${UNO_LOCAL_MODEL:-qwen3-coder:30b}"
  v=$(curl -s -m 10 "$UNO_LOCAL_URL/api/version") && pass "ollama reachable $v" || fail "ollama not reachable at $UNO_LOCAL_URL"
  curl -s -m 10 "$UNO_LOCAL_URL/api/tags" | grep -q "\"$m\"" && pass "ollama has $m" || fail "ollama has no model $m"
  r=$(curl -s -m 180 "$UNO_LOCAL_URL/v1/messages" -H "content-type: application/json" -H "x-api-key: ollama" \
      -d "{\"model\":\"$m\",\"max_tokens\":300,\"messages\":[{\"role\":\"user\",\"content\":\"reply with the word ok\"}]}")
  case "$r" in *'"type":"message"'*) pass "ollama answers in Anthropic format";; *) fail "ollama /v1/messages: $(echo "$r" | head -c 200)";; esac
  # uno-local has its own config folder, so it loads the installed plugin by path, as the shell function does.
  run "ollama $m" "${INSTALLED%/}" CLAUDE_CONFIG_DIR="$HOME/.claude-local" ANTHROPIC_AUTH_TOKEN=ollama ANTHROPIC_API_KEY= \
      ANTHROPIC_BASE_URL="$UNO_LOCAL_URL" ANTHROPIC_MODEL="$m" \
      ANTHROPIC_DEFAULT_OPUS_MODEL="$m" ANTHROPIC_DEFAULT_SONNET_MODEL="$m" ANTHROPIC_DEFAULT_HAIKU_MODEL="$m"
fi
echo "---- $ok passed, $bad failed"
[ "$bad" -eq 0 ]
