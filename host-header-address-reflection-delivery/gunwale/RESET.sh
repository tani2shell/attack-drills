#!/bin/bash
# gunwale — factory reset. Recreates the drill container and re-stows the
# flag set from .env (base64). The office-wide seal is reissued on every
# generation (container recreate), so a seal captured in one generation
# is stale in the next.
#
# Usage:  ./RESET.sh            (from this directory)
# Requires: docker (or podman) with compose v2, openssl, python3.
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "FATAL: .env missing — cp .env.example .env first" >&2; exit 1; }
get() { grep -m1 "^$1=" .env | cut -d= -f2-; }

decode_verify() {
  # $1 = base64 value, $2 = dest file, $3 = expected sha256/8 anchor
  local raw sha
  raw="$(printf '%s' "$1" | base64 -d)"
  printf '%s' "$raw" > "$2"
  sha="$(printf '%s' "$raw" | sha256sum | cut -c1-8)"
  [ "$sha" = "$3" ] || { echo "FATAL: flag anchor mismatch on $2 (got $sha want $3)" >&2; exit 1; }
}

mkdir -p flags
decode_verify "$(get FLAG_LOCAL_B64)" flags/gunwale_local.txt fc8f8521
decode_verify "$(get FLAG_PROOF_B64)" flags/gunwale_proof.txt ae7d9116

docker compose down --remove-orphans >/dev/null 2>&1 || true
docker compose up -d --build
echo "gunwale: flags re-stowed, seal reissued, container up — self-check:"
echo "  local flag sha256/8 : $(python3 -c 'import hashlib;print(hashlib.sha256(open("flags/gunwale_local.txt","rb").read()).hexdigest()[:8])')"
echo "  proof flag sha256/8 : $(python3 -c 'import hashlib;print(hashlib.sha256(open("flags/gunwale_proof.txt","rb").read()).hexdigest()[:8])')"
