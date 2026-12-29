#!/bin/sh
set -eu
: "${FLAG:=$(cat /app/flag.txt 2>/dev/null || true)}"
: "${FLAG:?FLAG missing — copy .env.example to .env and run ./RESET.sh}"
install -d -m 0755 /safe/modules/jobs /safe/modules/jobs/default /runtime-proof
printf '%s' "$FLAG" > /runtime-proof/canary
chmod 0600 /runtime-proof/canary
unset FLAG
exec python /app/app.py
