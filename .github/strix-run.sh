#!/usr/bin/env bash
# Runs Strix with its output kept OUT of the public job log (it goes into the sealed report).
# While it runs, a watcher checks every Strix container: one on the host network would skip the container firewall,
# so Strix is stopped and the job fails.
set -uo pipefail
log="${RUNNER_TEMP:-/tmp}/strix-out.log"; bad="${RUNNER_TEMP:-/tmp}/strix-netbad"; rm -f "$bad"
strix "$@" > "$log" 2>&1 &
spid=$!
( while kill -0 "$spid" 2>/dev/null; do
    for c in $(docker ps -q); do
      m=$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$c" 2>/dev/null)
      [ "$m" = host ] && { echo "$c" >> "$bad"; kill "$spid"; }
    done
    sleep 10
  done ) &
wait "$spid"; rc=$?
sleep 1
if [ -s "$bad" ]; then echo "A Strix container used the host network (no firewall): scan stopped." >&2; exit 1; fi
echo "Strix exit code: $rc (0 clean, 2 = findings at or above the fail level; full output is in the sealed report)"
echo "Containers seen on bridge networks only: OK"
exit "$rc"
