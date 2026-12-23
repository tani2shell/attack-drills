#!/bin/sh
# Fail fast on a missing flag mount instead of serving a live-looking
# instance with no capture.
for f in /app/flags/capstan_local.txt /app/flags/capstan_proof.txt; do
  [ -r "$f" ] || { echo "FATAL: $f missing — run ./RESET.sh first" >&2; exit 1; }
done
exec python3 /app/app.py
