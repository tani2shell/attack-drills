#!/usr/bin/env python3
"""portcullis courier — the staff bot. Every few seconds it walks through
the gate to the dashboard carrying the keeper's session. It never lies,
it never waits, and it always walks the same road."""
import time
import urllib.request

GATE = "http://gate:8080"
INTERVAL = float(__import__("os").environ.get("BOT_INTERVAL", "6"))

def once():
    req = urllib.request.Request(GATE + "/dashboard",
                                 headers={"Cookie": "session=sess_admin_9f2c71",
                                          "User-Agent": "courier-bot/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            r.read()
    except Exception:
        pass

if __name__ == "__main__":
    while True:
        once()
        time.sleep(INTERVAL)
