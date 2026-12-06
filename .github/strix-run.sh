#!/usr/bin/env bash
# Runs Strix with its output kept OUT of the public job log (it goes into the sealed report).
# While it runs, a watcher checks every Strix container: one on the host network would skip the container firewall,
# so Strix is stopped and the job fails.
set -uo pipefail
log="${RUNNER_TEMP:-/tmp}/strix-out.log"; bad="${RUNNER_TEMP:-/tmp}/strix-netbad"; rm -f "$bad"
strix "$@" > "$log" 2>&1 &
spid=$!
check() { m=$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$1" 2>/dev/null); [ "$m" = host ] && { echo "$1" >> "$bad"; kill "$spid" 2>/dev/null; }; }
# Every container that starts is inspected at once (docker events), with a 10 s poll as a backup.
( docker events --filter type=container --filter event=start --format '{{.Actor.ID}}' | while read -r id; do check "$id"; done ) &
epid=$!
( while kill -0 "$spid" 2>/dev/null; do for c in $(docker ps -q); do check "$c"; done; sleep 10; done ) &
wait "$spid"; rc=$?
kill "$epid" 2>/dev/null; pkill -f "docker events --filter type=container" 2>/dev/null
sleep 1
if [ -s "$bad" ]; then echo "A Strix container used the host network (no firewall): scan stopped." >&2; exit 1; fi
if [ "$rc" != 0 ] && [ "$rc" != 2 ]; then
  # the log stays sealed (public repo): print only WHICH known kind of start-up error it holds, never the text
  for k in insufficient_quota exceeded_quota billing rate_limit RateLimitError AuthenticationError invalid_api_key \
           model_not_found NotFoundError BadRequestError ContextWindow Timeout "Cannot connect to the Docker daemon" \
           "No such image" "pull access denied" "LLM" "Traceback"; do
    grep -qi -- "$k" "$log" && echo "Strix start-up log mentions: $k"
  done
  echo "Strix log lines: $(wc -l < "$log")"
fi
echo "Strix exit code: $rc (0 clean, 2 = findings at or above the fail level; full output is in the sealed report)"
echo "Containers seen on bridge networks only: OK"
exit "$rc"
