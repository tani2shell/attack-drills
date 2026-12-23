#!/bin/sh
# Fail fast on a missing flag mount instead of serving a live-looking
# instance with no capture.
for f in /app/flags/muntin_local.txt /app/flags/muntin_proof.txt; do
  [ -r "$f" ] || { echo "FATAL: $f missing — run ./RESET.sh first" >&2; exit 1; }
done
# Re-mint the window signing key into tmpfs every start — a forged
# token from a previous session dies with the old key.
umask 077
python3 - <<'PYEOF'
import secrets
open("/app/state/validation_key", "w").write(secrets.token_hex(128))
PYEOF
exec python3 /app/app.py
