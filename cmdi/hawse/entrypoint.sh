#!/bin/sh
# hawse station start self-check: refuse to serve on a broken shelf
set -eu
test -r /var/lib/hawse/office.hash
test -r /var/lib/hawse/ledger/local.flag
test -r /opt/wharf/toolbox/proof.flag
cd /app
exec python3 /app/app.py
