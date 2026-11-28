#!/usr/bin/env python3
"""mirrorvault keeper bot — checks the public board anonymously through the
mirror every BOT_INTERVAL seconds (the board is public; nobody logs in for
a notice board). When a board entry asks politely (data-cb / data-relay
attributes), the keeper obeys over its private line straight to the keep,
with its session, and copies interesting pages back to the relay shelf.
"""
import os
import re
import time
import urllib.request

MIRROR = os.environ.get("MIRROR", "http://mirror:8080")
ORIGIN = os.environ.get("ORIGIN", "http://origin:9300")
INTERVAL = int(os.environ.get("BOT_INTERVAL", "6"))
SESSION = os.environ.get("KEEPER_SESSION", "sess_keeper_b7e4d1")

seen = set()


def fetch(url, method="GET", data=None):
    req = urllib.request.Request(url, data=data, method=method,
                                  headers={"Cookie": "session=" + SESSION})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        print("keeper-fetch-error:", repr(e), flush=True)
        return ""


print("keeper on the round", flush=True)
while True:
    try:
        # anonymous visit through the mirror — the board is public
        with urllib.request.urlopen(MIRROR + "/notice", timeout=8) as r:
            page = r.read().decode("utf-8", "replace")
        cb = re.search(r'data-cb="([^"]+)"', page)
        relay = re.search(r'data-relay="([^"]+)"', page)
        tag = re.search(r'data-mirror="([^"]+)"', page)
        if cb and cb.group(1) not in seen:
            seen.add(cb.group(1))
            out = fetch(ORIGIN + cb.group(1), method="POST", data=b"checked")
            print("keeper dropped:", cb.group(1), "->", out[:60], flush=True)
        if relay and relay.group(1) not in seen:
            seen.add(relay.group(1))
            body = fetch(ORIGIN + relay.group(1))
            t = tag.group(1) if tag else "-"
            out = fetch(ORIGIN + "/relay?tag=" + t, method="POST",
                        data=body.encode("utf-8"))
            print("keeper relayed:", relay.group(1), "->", out[:60], flush=True)
    except Exception as e:
        print("keeper-error:", repr(e), flush=True)
    time.sleep(INTERVAL)
