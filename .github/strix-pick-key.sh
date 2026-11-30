#!/usr/bin/env bash
# Picks the first AI key secret that really works and writes STRIX_LLM + LLM_API_KEY to $GITHUB_ENV.
# Order: STRIX_LLM/LLM_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY, XAI_API_KEY. Prints secret NAMES only, never values.
set -u
ok() { [ "$1" = 200 ]; }
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$@"; }
use() { echo "Using secret $1 with model $2"; { echo "LLM_API_KEY=$3"; echo "STRIX_LLM=$2"; } >> "$GITHUB_ENV"; exit 0; }

if [ -n "${S_KEY:-}" ]; then use "LLM_API_KEY (+ STRIX_LLM)" "${S_LLM:-anthropic/claude-sonnet-4-5}" "$S_KEY"; fi
if [ -n "${A_KEY:-}" ]; then
  c=$(code https://api.anthropic.com/v1/models -H "x-api-key: $A_KEY" -H "anthropic-version: 2023-06-01")
  ok "$c" && use ANTHROPIC_API_KEY anthropic/claude-sonnet-4-5 "$A_KEY"; echo "ANTHROPIC_API_KEY does not work (HTTP $c)"
fi
if [ -n "${O_KEY:-}" ]; then
  c=$(code https://api.openai.com/v1/models -H "Authorization: Bearer $O_KEY")
  ok "$c" && use OPENAI_API_KEY openai/gpt-5 "$O_KEY"; echo "OPENAI_API_KEY does not work (HTTP $c)"
fi
if [ -n "${X_KEY:-}" ]; then
  c=$(code https://api.x.ai/v1/models -H "Authorization: Bearer $X_KEY")
  ok "$c" && use XAI_API_KEY xai/grok-4 "$X_KEY"; echo "XAI_API_KEY does not work (HTTP $c)"
fi
echo "No working AI key secret. Add repo secrets STRIX_LLM + LLM_API_KEY." >&2
exit 1
