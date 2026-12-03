#!/usr/bin/env bash
# RESET - rebuild and re-inject this drill's flags from .env, then wait for
# the TCP banner (this drill speaks a bare line protocol, not HTTP).
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "missing .env (cp .env.example .env)"; exit 1; }
mkdir -p flags
LOC_B64="$(grep -E '^FLAG_LOCAL_B64=' .env | cut -d= -f2-)"
PRF_B64="$(grep -E '^FLAG_PROOF_B64=' .env | cut -d= -f2-)"
[ -n "$LOC_B64" ] && [ -n "$PRF_B64" ] || { echo "FLAG_*_B64 not set in .env"; exit 1; }
DRILL="$(basename "$PWD")"
printf '%s' "$LOC_B64" | base64 -d > "flags/${DRILL}_local.txt"
printf '%s' "$PRF_B64" | base64 -d > "flags/${DRILL}_proof.txt"
chmod 600 "flags/${DRILL}_local.txt" "flags/${DRILL}_proof.txt"

docker compose -f docker-compose.yml down --volumes --remove-orphans || true
docker compose -f docker-compose.yml build
docker compose -f docker-compose.yml up -d

PORT="$(grep -E '^HOST_PORT=' .env | cut -d= -f2)"
for i in $(seq 1 80); do
  if python3 -c "
import socket, sys
try:
    s = socket.create_connection(('127.0.0.1', $PORT), timeout=3)
    banner = s.recv(200)
    s.close()
    sys.exit(0 if b'HASPD 1.0' in banner else 1)
except Exception:
    sys.exit(1)
" 2>/dev/null; then
    echo "RESET-OK ${DRILL} tcp://localhost:${PORT}/"
    exit 0
  fi
  sleep 3
done
echo "RESET-WARN ${DRILL} no HASPD banner on ${PORT} after 240s (check: docker compose logs)"
exit 1
