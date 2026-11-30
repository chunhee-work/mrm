#!/usr/bin/env bash
# After a Strix run: writes findings by severity + cost to the job summary, and fails unless run.json says "completed"
# (a run cut off by the budget can exit 0 with partial coverage).
set -uo pipefail
run_json=$(ls -t strix_runs/*/run.json 2>/dev/null | head -1)
[ -n "$run_json" ] || { echo "No strix_runs/*/run.json: Strix did not run." >&2; exit 1; }
dir=$(dirname "$run_json")
status=$(jq -r '.status // "unknown"' "$run_json")
cost=$(jq -r '.llm_usage.cost // "?"' "$run_json")
counts="none"
if [ -f "$dir/vulnerabilities.json" ]; then
  counts=$(jq -r '(if type=="array" then . else (.vulnerabilities // []) end)
    | map((.severity // "unknown") | ascii_downcase) | group_by(.) | map("\(.[0]): \(length)") | join(", ")' \
    "$dir/vulnerabilities.json" 2>/dev/null || echo "unreadable")
  [ -n "$counts" ] || counts="none"
fi
line="Strix run: status=$status, findings: $counts, cost: US\$$cost"
echo "$line"
{ echo "### Strix security scan"; echo; echo "$line"; echo; echo "Full report: the strix report artifact of this run."; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
[ "$status" = "completed" ] || { echo "Strix run status is '$status', not completed (budget used up?)." >&2; exit 1; }
