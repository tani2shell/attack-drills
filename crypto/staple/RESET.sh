#!/usr/bin/env bash
# RESET - rebuild and re-inject this drill's flags + root config from .env,
# then wait until the counter answers.
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "missing .env (cp .env.example .env)"; exit 1; }
mkdir -p flags
LOC_B64="$(grep -E '^FLAG_LOCAL_B64=' .env | cut -d= -f2-)"
PRF_B64="$(grep -E '^FLAG_PROOF_B64=' .env | cut -d= -f2-)"
SEED_B64="$(grep -E '^ROOT_SEED_B64=' .env | cut -d= -f2-)"
KEY_B64="$(grep -E '^MAC_KEY_B64=' .env | cut -d= -f2-)"
[ -n "$LOC_B64" ] && [ -n "$PRF_B64" ] || { echo "FLAG_*_B64 not set in .env"; exit 1; }
DRILL="$(basename "$PWD")"
printf '%s' "$LOC_B64" | base64 -d > "flags/${DRILL}_local.txt"
printf '%s' "$PRF_B64" | base64 -d > "flags/${DRILL}_proof.txt"
chmod 600 "flags/${DRILL}_local.txt" "flags/${DRILL}_proof.txt"

# root.conf is regenerated, never tracked (seed + signing key are the
# solve surface — the key must never sit in a tracked file)
[ -n "$SEED_B64" ] && [ -n "$KEY_B64" ] || { echo "ROOT_SEED_B64 / MAC_KEY_B64 not set in .env"; exit 1; }
SEED="$(printf '%s' "$SEED_B64" | base64 -d)"
KEY="$(printf '%s' "$KEY_B64" | base64 -d)"
printf '{\n  "root_seed": "%s",\n  "derivation_rule": "digest=sha256(root_seed ascii bytes) lowercase hex",\n  "mac_key": "%s"\n}\n' "$SEED" "$KEY" > root.conf
chmod 600 root.conf

docker compose -f docker-compose.yml down --volumes --remove-orphans || true
docker compose -f docker-compose.yml build
docker compose -f docker-compose.yml up -d

PORT="$(grep -E '^HOST_PORT=' .env | cut -d= -f2)"
for i in $(seq 1 80); do
  if curl -fsS "http://localhost:${PORT}/" -o /dev/null 2>/dev/null; then
    echo "RESET-OK ${DRILL} http://localhost:${PORT}/"
    exit 0
  fi
  sleep 3
done
echo "RESET-WARN ${DRILL} not answering on ${PORT} after 240s (check: docker compose logs)"
exit 1
