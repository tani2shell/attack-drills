#!/bin/sh
for f in /app/flags/keelson_local.txt /app/flags/keelson_proof.txt; do
  [ -r "$f" ] || { echo "flag mount missing: $f" >&2; exit 1; }
done
exec python3 /app/app.py
