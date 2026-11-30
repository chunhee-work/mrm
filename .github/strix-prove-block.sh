#!/usr/bin/env bash
# Deep scan only: run right before Strix starts, after the local copy is up.
# Proves, by host NAME, that the live site / Vercel / payment / email / Merimen cannot be reached from the runner or
# from a container, that a container cannot reach ANY outside site (fail closed), and that it CAN reach the local copy.
set -uo pipefail
: "${TARGET:?TARGET not set}"
HOSTS=$(cat .github/strix-blocked-hosts.txt)
host_port=${TARGET#http://}; t_ip=${host_port%:*}; t_port=${host_port##*:}
fail=0
for h in $HOSTS; do
  if curl -s -o /dev/null --max-time 8 "https://$h/"; then echo "FAIL runner reached $h"; fail=1; else echo "ok   runner cannot reach $h"; fi
done
# Inside a container, names resolve through public DNS (not /etc/hosts), so this tests the address-level block.
# An unlisted *.vercel.app name and example.com must fail too: that is the fail-closed part.
out=$(docker run --rm alpine:3.20 sh -c '
  for h in "$@"; do
    case "$h" in *[!0-9.]*) nslookup "$h" >/dev/null 2>&1 || { echo "skip $h does not resolve (nothing to reach)"; continue; };; esac
    if nc -z -w 5 "$h" 443 2>/dev/null; then echo "FAIL container reached $h"; else echo "ok   container cannot reach $h (name resolves, connect blocked)"; fi
  done
' sh $HOSTS some-other-project.vercel.app example.com 1.1.1.1)
echo "$out"; echo "$out" | grep -q '^FAIL' && fail=1
# The fail-closed check must really have tested something: example.com and the live site must have resolved.
echo "$out" | grep -q '^ok   container cannot reach example.com' || { echo "FAIL example.com was not tested"; fail=1; }
echo "$out" | grep -q '^ok   container cannot reach app.autopilotclaim.com' || { echo "FAIL app.autopilotclaim.com was not tested"; fail=1; }
# Positive check with the same tool: proves nc -z works here, so the "cannot reach" lines above are real.
if docker run --rm alpine:3.20 nc -z -w 5 "$t_ip" "$t_port"; then echo "ok   container reaches the local copy $t_ip:$t_port"
else echo "FAIL container cannot reach the local copy $t_ip:$t_port"; fail=1; fi
[ "$fail" = 0 ] || { echo "Block proof failed: the scan will not start." >&2; exit 1; }
echo "Block proof passed."
