#!/usr/bin/env bash
# After a Strix run: writes findings by severity, cost, model and scanned commit to the job summary.
# Fails unless run.json says "completed" (a run cut off by the budget can exit 0 with partial coverage) and
# unless findings.sarif can be read (so an output-format change can never look like a clean scan).
set -uo pipefail
run_json=$(ls -t strix_runs/*/run.json 2>/dev/null | head -1)
[ -n "$run_json" ] || { echo "No strix_runs/*/run.json: Strix did not run." >&2; exit 1; }
dir=$(dirname "$run_json")
status=$(jq -r '.status // "unknown"' "$run_json")
cost=$(jq -r '.llm_usage.cost // "?"' "$run_json")
sarif="$dir/findings.sarif"
counts=$(jq -er '[.runs[].results[]? | select((.ruleId // "") | startswith("strix-coverage/") | not)
    | (.properties.strix.severity // "unknown") | ascii_downcase]
    | if length == 0 then "none" else (group_by(.) | map("\(.[0]): \(length)") | join(", ")) end' "$sarif" 2>/dev/null)
read_ok=$?
line="Strix run: status=$status · findings: ${counts:-unreadable} · cost US\$$cost · model $(cat "${RUNNER_TEMP:-/tmp}/strix-model" 2>/dev/null || echo unknown) · commit ${HEAD_SHA:-${GITHUB_SHA:-?}}"
echo "$line"
{ echo "### Strix security scan"; echo; echo "$line"; echo; echo "Full report: encrypted artifact (only the holder of the private key can read it). This repo is public, so no titles, paths or PoCs are shown here."; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
[ "$read_ok" = 0 ] || { echo "findings.sarif missing or unreadable: treat as a failed scan." >&2; exit 1; }
echo "$counts" | grep -q "unknown" && { echo "a finding has no Strix severity: treat as failed." >&2; exit 1; }
[ "$status" = "completed" ] || { echo "Strix run status is '$status', not completed (budget used up?)." >&2; exit 1; }
echo "$counts" | grep -qE "(high|critical): [1-9]" && { echo "high or critical findings (checked here too, not only by the Strix exit code)." >&2; exit 1; }
exit 0
