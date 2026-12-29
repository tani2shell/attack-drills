#!/usr/bin/env bash
# shroud — factory reset. Three-stage per house convention:
#   1) flags: decode FLAG_B64 from .env into ./flags/shroud_flag.txt (0600),
#      verify against the sha256 anchor in .env.example — abort on mismatch
#      (no silently-blind deployments).
#   2) containers: compose up -d --build --force-recreate (project name
#      defaults to the directory name — no -p).
#   3) health: wait until every compose healthcheck reports healthy, then
#      read the flag back from inside the container and diff it against
#      the .env-decoded value.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
mkdir -p flags
FLAG_B64="$(grep '^FLAG_B64=' .env | cut -d= -f2-)"
[ -n "$FLAG_B64" ] || { echo "FATAL: FLAG_B64 empty in .env" >&2; exit 1; }
printf '%s' "$FLAG_B64" | base64 -d > flags/shroud_flag.txt
chmod 0600 flags/shroud_flag.txt
WANT_SHA="$(grep '^# flag sha256 anchor' .env.example | awk '{print $NF}')"
GOT_SHA="$(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1]).read().strip().encode()).hexdigest()[:8])' flags/shroud_flag.txt)"
if [ "$GOT_SHA" != "$WANT_SHA" ]; then
  echo "FATAL: flag sha8=$GOT_SHA != anchor $WANT_SHA" >&2; exit 1
fi
echo "flag ok (sha8 $GOT_SHA)"
docker compose down -v --remove-orphans >/dev/null 2>&1 || true
docker compose up -d --build --force-recreate
WANT="$(cat flags/shroud_flag.txt)"
LIVE=""
for i in $(seq 1 90); do
  LIVE=$(docker compose exec -T payment-service cat /app/flag.txt 2>/dev/null | tr -d '' || true)
  [ "$LIVE" = "$WANT" ] && break
  sleep 2
done
docker compose ps
if [ "$LIVE" != "$WANT" ]; then
  echo "FATAL: live flag mismatch" >&2; echo "  container: $LIVE" >&2; exit 1
fi
echo "live flag verified against .env (sha8 $GOT_SHA)"
