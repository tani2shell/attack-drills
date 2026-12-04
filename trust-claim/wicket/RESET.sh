#!/usr/bin/env bash
# RESET - rebuild and re-inject this drill's flags + root seed from .env,
# then wait until the gate answers.
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "missing .env (cp .env.example .env)"; exit 1; }
mkdir -p flags
LOC_B64="$(grep -E '^FLAG_LOCAL_B64=' .env | cut -d= -f2-)"
PRF_B64="$(grep -E '^FLAG_PROOF_B64=' .env | cut -d= -f2-)"
SEED_B64="$(grep -E '^ROOT_SEED_B64=' .env | cut -d= -f2-)"
[ -n "$LOC_B64" ] && [ -n "$PRF_B64" ] || { echo "FLAG_*_B64 not set in .env"; exit 1; }
DRILL="$(basename "$PWD")"
printf '%s' "$LOC_B64" | base64 -d > "flags/${DRILL}_local.txt"
printf '%s' "$PRF_B64" | base64 -d > "flags/${DRILL}_proof.txt"
chmod 600 "flags/${DRILL}_local.txt" "flags/${DRILL}_proof.txt"

# root.conf is regenerated, never tracked (its seed is a solve-surface value)
[ -n "$SEED_B64" ] || { echo "ROOT_SEED_B64 not set in .env"; exit 1; }
SEED="$(printf '%s' "$SEED_B64" | base64 -d)"
{
  printf '{\n'
  printf ' "service": "wicket",\n'
  printf ' "tier": "root",\n'
  printf ' "root_seed": "%s",\n' "$SEED"
  printf ' "proof_derivation": "proof flag = FLAG{b29_wicket_proof_<H>}, H = sha256(ascii bytes of root_seed) lowercase hex, redeem at GET /admin/proof?digest=<H>"\n'
  printf '}\n'
} > root.conf
chmod 600 root.conf

docker compose -f docker-compose.yml down --volumes --remove-orphans || true
docker compose -f docker-compose.yml build
docker compose -f docker-compose.yml up -d

PORT="$(grep -E '^HOST_PORT=' .env | cut -d= -f2)"
for i in $(seq 1 80); do
  if curl -fsS "http://localhost:${PORT}/status" -o /dev/null 2>/dev/null; then
    echo "RESET-OK ${DRILL} http://localhost:${PORT}/"
    exit 0
  fi
  sleep 3
done
echo "RESET-WARN ${DRILL} not answering on ${PORT} after 240s (check: docker compose logs)"
exit 1
