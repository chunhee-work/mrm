#!/usr/bin/env bash
# Quick and deep scans (strix-security.yml and strix-deep.yml). Two layers, then a quick check (the full proof is .github/strix-prove-block.sh, run after the app is up):
# 1) Containers (the Strix sandbox) FAIL CLOSED: in DOCKER-USER only replies, DNS and private Docker/runner
#    addresses are allowed; every other outbound connection is dropped (IPv4 and IPv6).
# 2) The runner itself: the live site, Vercel, payment, email and Merimen names point to 0.0.0.0 in /etc/hosts and
#    their addresses are rejected in OUTPUT. (The runner must still reach the AI model API for Strix itself.)
set -euo pipefail
HOSTS=$(cat .github/strix-blocked-hosts.txt)
LIVE_IP=$( (getent ahostsv4 autopilotclaim.com || true) | awk 'NR==1{print $1}')
[ -n "$LIVE_IP" ] || { echo "cannot resolve autopilotclaim.com" >&2; exit 1; }
V4=""; V6=""
for h in $HOSTS; do   # resolve first (a name that does not resolve is skipped), then point the name nowhere
  V4="$V4 $( (getent ahostsv4 "$h" || true) | awk '{print $1}' | sort -u | tr '\n' ' ')"
  V6="$V6 $( (getent ahostsv6 "$h" || true) | awk '{print $1}' | grep ':' | sort -u | tr '\n' ' ' || true)"
done
for h in $HOSTS; do printf '0.0.0.0 %s\n:: %s\n' "$h" "$h" | sudo tee -a /etc/hosts >/dev/null; done
for ip in $(echo $V4 | tr ' ' '\n' | sort -u); do sudo iptables -I OUTPUT -d "$ip" -j REJECT; done
for ip in $(echo $V6 | tr ' ' '\n' | sort -u); do sudo ip6tables -I OUTPUT -d "$ip" -j REJECT || true; done
echo "Runner: blocked $(echo $V4 $V6 | wc -w) addresses of $(echo $HOSTS | wc -w) host names."

# Containers: fail closed. Rules are appended in order, so the final DROP catches everything not allowed above it.
sudo iptables -N DOCKER-USER 2>/dev/null || true
sudo iptables -F DOCKER-USER
sudo iptables -A DOCKER-USER -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
sudo iptables -A DOCKER-USER -p udp --dport 53 -j ACCEPT
sudo iptables -A DOCKER-USER -p tcp --dport 53 -j ACCEPT
for net in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16; do sudo iptables -A DOCKER-USER -d "$net" -j ACCEPT; done
sudo iptables -A DOCKER-USER -j DROP
sudo ip6tables -P FORWARD DROP || true
echo "Containers: outbound internet dropped except DNS and private addresses."

# Quick check now; the full check runs again just before the scan.
if timeout 8 bash -c "exec 3<>/dev/tcp/$LIVE_IP/443" 2>/dev/null; then echo "BLOCK FAILED on the runner" >&2; exit 1; fi
if docker run --rm alpine:3.20 nc -z -w 5 "$LIVE_IP" 443; then echo "BLOCK FAILED in a container" >&2; exit 1; fi
c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 https://api.openai.com/v1/models || echo 000)
[ "$c" != 000 ] || { echo "the AI API is unreachable from the runner after the block" >&2; exit 1; }
echo "OK: live site unreachable from runner and containers; the AI API still answers the runner."
