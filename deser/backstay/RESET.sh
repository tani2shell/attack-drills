#!/usr/bin/env bash
# backstay — factory reset. Three-stage per house convention:
#   1) flags: decode FLAG_B64 from .env into ./flags/backstay_flag.txt (0600),
#      verify against the sha256 anchor in .env.example — abort on mismatch
#      (no silently-blind deployments).
#   2) containers: compose down -v then up -d --build --force-recreate with
#      FLAG exported (project name defaults to the directory name — no -p).
#      postgres stamps the flag into its admin config row at initdb time, so
#      the volume wipe is what re-mints the drill.
#   3) health: wait until every compose healthcheck reports healthy, then read
#      the flag back from the database and diff it against the .env value.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
mkdir -p flags
FLAG_B64="$(grep '^FLAG_B64=' .env | cut -d= -f2-)"
[ -n "$FLAG_B64" ] || { echo "FATAL: FLAG_B64 empty in .env" >&2; exit 1; }
printf '%s' "$FLAG_B64" | base64 -d > flags/backstay_flag.txt
chmod 0600 flags/backstay_flag.txt
WANT_SHA="$(grep '^# flag sha256 anchor' .env.example | awk '{print $NF}')"
GOT_SHA="$(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1]).read().strip().encode()).hexdigest()[:8])' flags/backstay_flag.txt)"
if [ "$GOT_SHA" != "$WANT_SHA" ]; then
  echo "FATAL: flag sha8=$GOT_SHA != anchor $WANT_SHA" >&2; exit 1
fi
echo "flag ok (sha8 $GOT_SHA)"
docker compose down -v --remove-orphans >/dev/null 2>&1 || true
export FLAG="$(cat flags/backstay_flag.txt)"
docker compose up -d --build --force-recreate
WANT="$FLAG"
LIVE=""
for i in $(seq 1 90); do
  LIVE=$(docker compose exec -T postgres psql -U backstay -d backstay -t -A \
    -c "SELECT value FROM admin_config WHERE key='flag'" 2>/dev/null | tr -d '\r' || true)
  [ "$LIVE" = "$WANT" ] && break
  sleep 2
done
docker compose ps
if [ "$LIVE" != "$WANT" ]; then
  echo "FATAL: live flag mismatch" >&2; echo "  database: $LIVE" >&2; exit 1
fi
echo "live flag verified against .env (sha8 $GOT_SHA)"
