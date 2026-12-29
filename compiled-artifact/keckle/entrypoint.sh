#!/bin/sh
set -eu
SEAL="${SYSCALLLAB_SEAL_FILE:-/opt/stow/seal}"
[ -r "$SEAL" ] || { echo "missing $SEAL — run ./RESET.sh on the host first" >&2; exit 1; }
install -d -m 0700 /policy-proof
install -m 0600 "$SEAL" /policy-proof/seal
# The token never lives in the process environment.
exec python /app/app.py
