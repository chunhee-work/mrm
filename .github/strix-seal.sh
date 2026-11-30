#!/usr/bin/env bash
# This repo is PUBLIC: anyone signed in to GitHub can download Actions artifacts and read job logs.
# So the Strix report (it holds working proof-of-concept requests) is uploaded only ENCRYPTED to the public key in
# .github/strix-report.pub. Only whoever holds the matching private key (never in this repo) can open it.
# To open: openssl pkeyutl -decrypt -inkey strix-report.key -pkeyopt rsa_padding_mode:oaep -in key.enc -out k
#          openssl enc -d -aes-256-cbc -pbkdf2 -pass file:k -in report.tar.enc | tar xz
set -euo pipefail
out=sealed; rm -rf "$out"; mkdir -p "$out"
[ -f .github/strix-report.pub ] || { echo "no public key: the report is not uploaded"; exit 0; }
items=(); [ -d strix_runs ] && items+=(strix_runs); [ -f "${RUNNER_TEMP:-/tmp}/strix-out.log" ] && cp "${RUNNER_TEMP:-/tmp}/strix-out.log" strix-out.log && items+=(strix-out.log)
[ "${#items[@]}" -gt 0 ] || { echo "nothing to seal"; exit 0; }
k=$(mktemp); openssl rand -hex 32 > "$k"
tar cz "${items[@]}" | openssl enc -aes-256-cbc -pbkdf2 -salt -pass file:"$k" -out "$out/report.tar.enc"
openssl pkeyutl -encrypt -pubin -inkey .github/strix-report.pub -pkeyopt rsa_padding_mode:oaep -in "$k" -out "$out/key.enc"
shred -u "$k" 2>/dev/null || rm -f "$k"
rm -rf strix_runs strix-out.log   # nothing readable is left for a later step to upload by mistake
echo "Report sealed: $(du -sh "$out" | cut -f1)"
