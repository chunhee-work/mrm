#!/usr/bin/env bash
# Deep scan only: blocks every outbound connection from this runner AND its Docker containers (the Strix sandbox)
# to the live site, Vercel, payment providers, email and Merimen, then proves the block works.
set -euo pipefail
HOSTS="autopilotclaim.com www.autopilotclaim.com app.autopilotclaim.com autoclaim-web.vercel.app vercel.com
api.lemonsqueezy.com app.lemonsqueezy.com lemonsqueezy.com toyyibpay.com dev.toyyibpay.com
api.resend.com merimen.com.my www.merimen.com.my"
IPS=""
LIVE_IP=$( (getent ahostsv4 autopilotclaim.com || true) | awk 'NR==1{print $1}')
[ -n "$LIVE_IP" ] || { echo "cannot resolve autopilotclaim.com" >&2; exit 1; }
for h in $HOSTS; do
  IPS="$IPS $( (getent ahostsv4 "$h" || true) | awk '{print $1}' | sort -u | tr '\n' ' ')"  # a name that does not resolve is skipped
  echo "0.0.0.0 $h" | sudo tee -a /etc/hosts >/dev/null
done
IPS=$(echo $IPS | tr ' ' '\n' | sort -u)
sudo iptables -N DOCKER-USER 2>/dev/null || true
for ip in $IPS; do
  sudo iptables -I OUTPUT -d "$ip" -j REJECT
  sudo iptables -I DOCKER-USER -d "$ip" -j REJECT
done
echo "Blocked $(echo "$IPS" | wc -w) addresses of the live site / payment / email / Merimen hosts."
# Proof: the live site's addresses cannot be reached from the runner or from a container; an outside control can.
first="$LIVE_IP"
if timeout 8 bash -c "exec 3<>/dev/tcp/$first/443" 2>/dev/null; then echo "BLOCK FAILED on the runner" >&2; exit 1; fi
if docker run --rm alpine:3.20 nc -z -w 5 "$first" 443; then echo "BLOCK FAILED in a container" >&2; exit 1; fi
docker run --rm alpine:3.20 nc -z -w 5 1.1.1.1 443 || { echo "control check failed: containers have no network at all" >&2; exit 1; }
echo "Verified: live site unreachable from runner and containers; other internet still works."
# The AI model APIs must still answer (a shared CDN address must not have been blocked by accident).
for u in https://api.openai.com/v1/models https://api.anthropic.com/v1/models https://api.x.ai/v1/models; do
  c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$u" || echo 000)
  echo "$u -> HTTP $c"
done
c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 https://api.openai.com/v1/models || echo 000)
[ "$c" != 000 ] || { echo "the AI API is unreachable after the block" >&2; exit 1; }
