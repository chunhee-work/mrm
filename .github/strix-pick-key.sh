#!/usr/bin/env bash
# Sourced by the Strix step only: exports STRIX_LLM + LLM_API_KEY for that one step (never written to $GITHUB_ENV).
# Picks the first existing key secret that really works. Order: LLM_API_KEY (+ STRIX_LLM), ANTHROPIC_API_KEY,
# OPENAI_API_KEY, XAI_API_KEY. Prints secret NAMES only, never values.
_code() { curl -s -o /dev/null -w '%{http_code}' --max-time 20 --retry 2 --retry-delay 5 "$@" || echo 000; }
# 401/403 = key not valid -> try the next one. 429, 5xx or no answer = temporary -> stop (never fall through to another paid provider).
_temp() { case "$1" in 000|429|5??) echo "$2 answered HTTP $1 (temporary problem): stopping, not falling back to another provider." >&2; return 0;; esac; return 1; }
_pick() {
  if [ -n "${S_KEY:-}" ]; then
    [ -n "${S_LLM:-}" ] || { echo "Secret LLM_API_KEY is set but STRIX_LLM is not: set both (model id + its key)." >&2; return 1; }
    echo "Using secrets STRIX_LLM + LLM_API_KEY"; LLM_API_KEY="$S_KEY"; STRIX_LLM="$S_LLM"; return 0
  fi
  local c
  if [ -n "${A_KEY:-}" ]; then
    c=$(_code https://api.anthropic.com/v1/models -H "x-api-key: $A_KEY" -H "anthropic-version: 2023-06-01")
    if [ "$c" = 200 ]; then echo "Using secret ANTHROPIC_API_KEY"; LLM_API_KEY="$A_KEY"; STRIX_LLM=anthropic/claude-sonnet-4-5; return 0; fi
    _temp "$c" ANTHROPIC_API_KEY && return 1
    echo "ANTHROPIC_API_KEY does not work (HTTP $c)"
  fi
  if [ -n "${O_KEY:-}" ]; then
    c=$(_code https://api.openai.com/v1/models -H "Authorization: Bearer $O_KEY")
    if [ "$c" = 200 ]; then echo "Using secret OPENAI_API_KEY"; LLM_API_KEY="$O_KEY"; STRIX_LLM=openai/gpt-5; return 0; fi
    _temp "$c" OPENAI_API_KEY && return 1
    echo "OPENAI_API_KEY does not work (HTTP $c)"
  fi
  if [ -n "${X_KEY:-}" ]; then
    c=$(_code https://api.x.ai/v1/models -H "Authorization: Bearer $X_KEY")
    if [ "$c" = 200 ]; then echo "Using secret XAI_API_KEY"; LLM_API_KEY="$X_KEY"; STRIX_LLM=xai/grok-4; return 0; fi
    _temp "$c" XAI_API_KEY && return 1
    echo "XAI_API_KEY does not work (HTTP $c)"
  fi
  return 1
}
if ! _pick; then echo "No working AI key secret. Add repo secrets STRIX_LLM + LLM_API_KEY." >&2; exit 1; fi
echo "Model: $STRIX_LLM"
echo "$STRIX_LLM" > "${RUNNER_TEMP:-/tmp}/strix-model"   # model name only, for the job summary
export LLM_API_KEY STRIX_LLM
unset S_KEY A_KEY O_KEY X_KEY
