#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# 1. flags from .env (base64, no plaintext in git)
[ -f .env ] || cp .env.example .env
mkdir -p flags
mkdir -p flags/ledger flags/toolbox
base64 -d <<< "$(grep '^FLAG_LOCAL_B64=' .env | cut -d= -f2-)" > flags/ledger/local.flag
base64 -d <<< "$(grep '^FLAG_PROOF_B64=' .env | cut -d= -f2-)" > flags/toolbox/proof.flag
find flags -type f -exec chmod 0644 {} +

# 2. rebuild + restart
docker compose down --remove-orphans 2>/dev/null || true
docker compose up -d --build

# 3. wait healthy
for i in $(seq 1 30); do
  st=$(docker compose ps --format '{{.Health}}' 2>/dev/null | head -1 || true)
  [ "$st" = "healthy" ] && break
  sleep 2
done
echo "state: $(docker compose ps --format '{{.Name}} {{.Status}}' 2>/dev/null | head -1)"
