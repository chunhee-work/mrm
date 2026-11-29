#!/bin/bash
# Run in the background (Bash run_in_background). Exits as soon as Merimen needs a login:
#  - a script is stuck waiting (tools/batch/mrm.py wait_login writes ~/mrm-bot/state/NEED_LOGIN), or
#  - (user 2026-11-19) the idle PASSIVE check (chklogin_passive.mjs: the window's own tab, never kicks a login out)
#    says LOGGEDOUT twice in a row, every 10 min, so a logout is noticed even when no batch is running.
# Claude then sends a push notification "Merimen 要登录" and starts it again with `login_watch.sh rearm`:
# rearm first waits (silently) until the user has logged in, then watches again -> one notification per logout.
F="$HOME/mrm-bot/state/NEED_LOGIN"; cd "$HOME/mrm-bot" || exit 1
chk() { CDP=http://127.0.0.1:9222 node chklogin_passive.mjs 2>/dev/null | tail -1; }
if [ "$1" = "rearm" ]; then
  while [ -f "$F" ] || [ "$(chk)" = "LOGGEDOUT" ]; do sleep 60; done
  echo "login OK $(date +%H:%M), watching again"
fi
bad=0; n=0
while true; do
  [ -f "$F" ] && { echo "NEED_LOGIN since $(cat "$F")"; exit 0; }
  n=$((n+1))
  if [ $((n % 40)) -eq 0 ]; then
    if [ "$(chk)" = "LOGGEDOUT" ]; then bad=$((bad+1)); else bad=0; fi
    [ $bad -ge 2 ] && { echo "LOGGEDOUT (idle check) $(date +%H:%M)"; exit 0; }
  fi
  sleep 15
done
