#!/bin/bash
# Sets up the owner's Mac batch scripts on the worker host, for WORKER_MAC_SCRIPTS=on (plan egm-mac). Run once per host, and again
# after a pull that changed tools/mrm-bot:   bash worker/mac_host/setup.sh
# It copies tools/mrm-bot to ~/mrm-bot (sync.sh install), adds the Merimen model lists, and checks what the scripts need.
# Never touches Merimen, never logs in, never prints a session (the worker's own login is read from its Chrome tab by the scripts).
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"; LIVE="$HOME/mrm-bot"; fail=0
# the scripts come from the owner's rules checkout when RULES_DIR is set (worker/autopilot_worker/rules.py), else from this repo
RULES="${RULES_DIR:-$REPO}"
ok() { echo "  OK    $*"; }; bad() { echo "  FIX   $*"; fail=1; }

bash "$RULES/tools/mrm-bot/sync.sh" install | grep -v "relogin.mjs" || true   # relogin.mjs is not used here: the worker logs in itself
mkdir -p "$LIVE/s2" "$LIVE/state"
[ -s "$LIVE/model_opts_sinar.json" ] || { cp "$REPO/worker/mac_host/model_opts_sinar.json" "$LIVE/"; echo "installed model_opts_sinar.json"; }

echo "Checks"
if [ -n "${RULES_DIR:-}" ]; then
  [ -f "$RULES/CLAUDE.md" ] && git -C "$RULES" rev-parse --short HEAD >/dev/null 2>&1 && ok "rules checkout $RULES at $(git -C "$RULES" rev-parse --short HEAD)" || bad "RULES_DIR=$RULES is not a clone of the rules repo"
else ok "rules: this repo (RULES_DIR not set)"; fi
command -v node >/dev/null && ok "node $(node -v)" || bad "Node.js 18+ is not installed"
[ -d "$LIVE/node_modules/playwright-core" ] && ok "playwright-core" || bad "cd ~/mrm-bot && npm install"
python3 -c "import fitz" 2>/dev/null && ok "PyMuPDF" || bad "pip3 install pymupdf"
python3 -c "import PIL" 2>/dev/null && ok "Pillow (naming page thumbnails)" || bad "pip3 install pillow"
command -v "${WORKER_PLANNER_CMD:-claude}" >/dev/null && ok "Step 2 planner: ${WORKER_PLANNER_CMD:-claude}" || bad "the Claude Code CLI (claude) is not installed: the Step 2 plan cannot be made"
[ -s "$LIVE/model_opts_sinar.json" ] && ok "model_opts_sinar.json" || bad "model_opts_sinar.json missing"
# 2026-12-06: the one-tab Step 2 (APPLYALL=1) and the Select Parts read-back need these two in ~/mrm-bot (new files: sync.sh installs them)
for f in applyall.mjs selcheck.mjs; do
  if [ ! -e "$LIVE/$f" ]; then cp "$RULES/tools/mrm-bot/$f" "$LIVE/$f" && echo "installed $f"; fi
  cmp -s "$RULES/tools/mrm-bot/$f" "$LIVE/$f" && ok "$f" || bad "$f differs from the repo (FORCE=1 bash tools/mrm-bot/sync.sh install)"
done
n=$(bash "$RULES/tools/mrm-bot/sync.sh" diff | tail -1); [[ "$n" == 0* ]] && ok "~/mrm-bot = repo copy" || bad "$n (FORCE=1 bash tools/mrm-bot/sync.sh install)"
# only the scripts the repo ships (the ones the worker runs): the owner's own extra files in ~/mrm-bot (old debug / Mac copies, not
# in the repo, never run by the worker) are listed, not a FIX (owner's setup.sh 2026-12-06: dbgsel, gs, inspph ... made it "Not ready")
mac=""; extra=""
for f in $(grep -l "/Users/" "$LIVE"/*.mjs 2>/dev/null | grep -v grabsess.mjs); do
  b=$(basename "$f"); if [ -e "$RULES/tools/mrm-bot/$b" ]; then mac="$mac$b "; else extra="$extra$b "; fi
done
[ -z "$mac" ] && ok "no Mac-only paths in the scripts the worker runs" || bad "Mac-only paths in: $mac"
[ -z "$extra" ] || echo "  NOTE  not from the repo, never run by the worker (Mac-only paths, left alone): $extra"
port="${CDP_PORT:-9222}"
curl -s --max-time 3 "http://127.0.0.1:$port/json/version" >/dev/null && ok "worker Chrome on $port" || bad "no Chrome on port $port"
[ "$fail" = 0 ] && echo "Ready: set WORKER_MAC_SCRIPTS=on and restart the worker." || echo "Not ready: fix the lines marked FIX."
exit $fail
