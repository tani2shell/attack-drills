#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# 1. flag from .env (base64, no plaintext in git)
[ -f .env ] || cp .env.example .env
mkdir -p flags
base64 -d <<< "$(grep '^FLAG_PROOF_B64=' .env | cut -d= -f2-)" > flags/teamcity.flag
chmod 0644 flags/teamcity.flag

# 2. factory reset = wipe runtime state (datadir, logs), preseed the
#    internal-DB config + installation-completed flag so the server
#    boots straight into normal mode (no express wizard, no late
#    finalization restart rolling back REST user writes)
docker compose down --remove-orphans 2>/dev/null || true
rm -rf runtime
mkdir -p runtime/datadir/config
cp seed-database.properties runtime/datadir/config/database.properties
cp seed-system.properties runtime/datadir/config/system.properties
docker compose up -d

# 3. wait until the server answers: either the maintenance stage page
#    (express wizard path) or the super-user token in the log (normal
#    mode after preseed) — boot is slow: JVM + DB init
ok=0
for i in $(seq 1 240); do
  if curl -s http://127.0.0.1:28987/mnt 2>/dev/null | grep -q "Stage: "; then ok=1; break; fi
  if docker logs attack-drills-authz-teamcity-server-1 2>&1 | grep -q "Super user authentication token:"; then ok=1; break; fi
  sleep 5
done
[ "$ok" = 1 ] || { echo "server never answered on /mnt or issued a super-user token (pull jetbrains/teamcity-server:2026.2.2 first; see docker logs attack-drills-authz-teamcity-server-1)" >&2; exit 1; }

# 4. headless express install + provision project/parameter
python3 install_wizard.py
python3 provision.py
echo "teamcity drill ready: http://127.0.0.1:28987  (admin / Passw0rd-PLACEHOLDER)"
