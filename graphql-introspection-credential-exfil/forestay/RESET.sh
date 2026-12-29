#!/usr/bin/env bash
# forestay — factory reset. Three-stage per house convention:
#   1) flags: decode FLAG_B64 from .env into ./flags/forestay_flag.txt (0600),
#      verify against the sha256 anchor in .env.example — abort on mismatch
#      (no silently-blind deployments).
#   2) containers: wipe the bind-backed object store dir + named volumes, then
#      compose up -d --build --force-recreate with FLAG exported so the seed
#      sidecar stamps the flag object fresh (project name = directory name, no -p).
#   3) health: wait for the portal healthcheck + the object store's
#      /minio/health/live probe (host-side — the storage image has no shell),
#      then read the flag back out of the restricted object with a plain
#      SigV4 GET and diff it against the .env value.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
mkdir -p flags
FLAG_B64="$(grep '^FLAG_B64=' .env | cut -d= -f2-)"
[ -n "$FLAG_B64" ] || { echo "FATAL: FLAG_B64 empty in .env" >&2; exit 1; }
printf '%s' "$FLAG_B64" | base64 -d > flags/forestay_flag.txt
chmod 0600 flags/forestay_flag.txt
WANT_SHA="$(grep '^# flag sha256 anchor' .env.example | awk '{print $NF}')"
GOT_SHA="$(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1]).read().strip().encode()).hexdigest()[:8])' flags/forestay_flag.txt)"
if [ "$GOT_SHA" != "$WANT_SHA" ]; then
  echo "FATAL: flag sha8=$GOT_SHA != anchor $WANT_SHA" >&2; exit 1
fi
echo "flag ok (sha8 $GOT_SHA)"
docker compose down -v --remove-orphans >/dev/null 2>&1 || true
rm -rf storage-data
mkdir -p storage-data
export FLAG="$(cat flags/forestay_flag.txt)"
docker compose up -d --build --force-recreate
STORAGE_PORT="$(grep '^STORAGE_PORT=' .env | cut -d= -f2-)"
STORAGE_PORT="${STORAGE_PORT:-29008}"
WANT="$FLAG"
LIVE=""
for i in $(seq 1 120); do
  if curl -sf "http://127.0.0.1:${STORAGE_PORT}/minio/health/live" >/dev/null 2>&1 \
     && curl -sf "http://127.0.0.1:${HOST_PORT:-29006}/health" >/dev/null 2>&1; then
    LIVE=$(python3 sigfetch.py "127.0.0.1:${STORAGE_PORT}" medical-records restricted/flag.dcm \
      forestay_admin fs_m1n10_s3cr3t_2025 2>/dev/null | grep -o 'FLAG{[^}]*}' || true)
    [ "$LIVE" = "$WANT" ] && break
  fi
  sleep 2
done
docker compose ps
if [ "$LIVE" != "$WANT" ]; then
  echo "FATAL: live flag mismatch (object store read-back: '$LIVE')" >&2; exit 1
fi
echo "live flag verified against .env via signed object fetch (sha8 $GOT_SHA)"
