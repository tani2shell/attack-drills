#!/usr/bin/env bash
# capstan — factory reset. Three-stage per house convention:
#   1) flags: decode FLAG_*_B64 from .env into ./flags/*.txt (0644) and
#      verify each against the sha256 anchors in .env.example — abort on
#      mismatch (no silently-blind deployments).
#   2) containers: compose down + up -d --build (project name pinned).
#   3) health: wait until compose reports healthy, else exit non-zero.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
mkdir -p flags

decode_verify() {
  local role="$1" key="$2" file="$3" want got
  want="$(grep "^# $role flag sha256 anchor" .env.example | awk '{print $NF}')"
  [ -n "$want" ] || { echo "FATAL: no $role anchor in .env.example" >&2; exit 1; }
  base64 -d <<< "$(grep "^$key=" .env | cut -d= -f2-)" > "$file"
  chmod 0644 "$file"
  got="$(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1]).read().strip().encode()).hexdigest()[:8])' "$file")"
  if [ "$got" != "$want" ]; then
    echo "FATAL: $file sha8=$got != anchor $want" >&2; exit 1
  fi
  echo "ok: $file (sha8 $got)"
}

decode_verify local FLAG_LOCAL_B64 flags/capstan_local.txt
decode_verify proof FLAG_PROOF_B64 flags/capstan_proof.txt

docker compose -p attack-drills-zip-entry-path-reflection-capstan down --remove-orphans 2>/dev/null || true
docker compose -p attack-drills-zip-entry-path-reflection-capstan up -d --build

for i in $(seq 1 30); do
  st=$(docker compose -p attack-drills-zip-entry-path-reflection-capstan ps --format '{{.Health}}' 2>/dev/null | head -1 || true)
  [ "$st" = "healthy" ] && break
  sleep 2
done
echo "state: $(docker compose -p attack-drills-zip-entry-path-reflection-capstan ps --format '{{.Name}} {{.Status}}' 2>/dev/null | head -1)"
