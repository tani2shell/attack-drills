#!/bin/sh
# jemmy opening self-check: key, stock pages and cargo must all be on the shelf
set -eu
test -r /var/lib/jemmy/vault.key
python3 -c 'import json,os,sys; sys.exit(0 if os.path.exists(os.path.join(os.environ.get("EXTRA_ROOTS","/var/lib/jemmy/stock"),"page1.json")) else 1)'
test -r /var/lib/jemmy/cargo.txt
cd /app
exec python3 /app/app.py
