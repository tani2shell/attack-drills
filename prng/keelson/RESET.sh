#!/usr/bin/env bash
# keelson — reset to pristine state (rebuild + re-inject flags + verify)
set -euo pipefail
cd "$(dirname "$0")"

# 1. flags from .env.example (base64, no plaintext in git)
[ -f .env ] || cp .env.example .env
mkdir -p flags
base64 -d <<< "$(grep '^FLAG_LOCAL_B64=' .env | cut -d= -f2)" > flags/keelson_local.txt
base64 -d <<< "$(grep '^FLAG_PROOF_B64=' .env | cut -d= -f2)" > flags/keelson_proof.txt
chmod 0644 flags/*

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
