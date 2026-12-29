#!/bin/sh
# keckle reset: decode published flag from .env, verify anchor, rebuild, health-wait.
set -eu
cd "$(dirname "$0")"

FLAG_ANCHOR="a974e098"
HOST_PORT="${HOST_PORT:-29001}"

[ -f .env ] || { echo "no .env — run: cp .env.example .env" >&2; exit 1; }
FLAG_B64=$(grep '^FLAG_B64=' .env | cut -d= -f2-)
[ -n "$FLAG_B64" ] || { echo "FLAG_B64 missing in .env" >&2; exit 1; }
FLAG=$(printf '%s' "$FLAG_B64" | base64 -d)
case "$FLAG" in
  FLAG{*}) ;;
  *) echo "decoded flag has wrong shape" >&2; exit 1 ;;
esac
SHA=$(printf '%s' "$FLAG" | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')
case "$SHA" in
  a974e09864e8e564e1c89f77fbf85ffe539ddb8bfb834c60b9538323fef53b37) ;;
  *) echo "flag sha256 anchor mismatch (got ${SHA:0:8}, want $FLAG_ANCHOR)" >&2; exit 1 ;;
esac
mkdir -p flags
echo "$FLAG" > flags/keckle_seal.txt
chmod 0600 flags/keckle_seal.txt

docker compose down --remove-orphans
docker compose up -d --build

echo "waiting for health on :$HOST_PORT ..."
for i in $(seq 1 40); do
  if python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:$HOST_PORT/health', timeout=2).status==200 else 1)" 2>/dev/null; then
    echo "healthy."
    echo "$FLAG"
    exit 0
  fi
  sleep 3
done
echo "health timeout" >&2
exit 1
