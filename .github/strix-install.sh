#!/usr/bin/env bash
# Installs a pinned Strix version from a checksum-checked copy of the official installer. Runs with no AI key in env.
set -euo pipefail
STRIX_VERSION=1.7.1
INSTALLER_SHA256=229c30a3c5f6038c9a0c190b12741cf411b47e6cf6dedc4ecdee70302b3f16b0
curl -sSLo /tmp/strix-install.sh https://strix.ai/install
echo "$INSTALLER_SHA256  /tmp/strix-install.sh" | sha256sum -c - || {
  echo "The Strix installer changed upstream. Read it, then update INSTALLER_SHA256 in .github/strix-install.sh." >&2; exit 1; }
VERSION="$STRIX_VERSION" bash /tmp/strix-install.sh
echo "$HOME/.strix/bin" >> "$GITHUB_PATH"
v=$("$HOME/.strix/bin/strix" --version 2>&1 | tail -1)
echo "$v"
case "$v" in *"$STRIX_VERSION"*) ;; *) echo "Installed Strix is not $STRIX_VERSION: stopping." >&2; exit 1;; esac
