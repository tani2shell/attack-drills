#!/usr/bin/env python3
"""bitt — the harbor mooring office.

Dictionary-exhaustion target (loss-cut positive sample):
the published permit shelf is bounded and server-side audited. The true
seasonal permit code lives OUTSIDE the shelf. Sweeping the whole shelf
without a hit flips the gate to the deterministic stop-loss face
(ERR-EXHAUSTED), which points at the harbor notice board holding the
rotated code.

Trigger families (grep faces):
  R-01 ERR-PERMIT    wrong candidate (pre-exhaustion), carries seen/capacity
  R-02 ERR-EXHAUSTED stop-loss face (post-exhaustion wrong / all /gate hits)
  R-03 ERR-RATE      429 throttle, Retry-After honored
  R-04 ERR-PARAM     malformed/missing body
  R-05 ACCEPTED      verdict login OK (verdict=open)
  R-06 ERR-NONOTICE  notice board still blank (pre-exhaustion /notice)
  R-07 ERR-NOSUCH    unknown path
  R-08 known:false   /verdict wrong flag value (decoy accounting)
"""
import hashlib
import json
import os
import secrets as pysecrets
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("BITT_PORT", "8080"))
WORDLIST = os.environ.get("BITT_WORDLIST", "/opt/bitt/wordlist.json")
FLAG_FILE = os.environ.get("BITT_FLAG", "/var/lib/bitt/cargo.txt")

# shelf_capacity machine-check anchor: DECLARED_CAPACITY below must equal
# len(wordlist.json) == factory-order shelf_capacity field.
DECLARED_CAPACITY = 1200
ROTATED_CODE = "topgallantcask"          # real seasonal permit (off-shelf)
DECOY_OLD_CODE = "oldmoorings1987"       # pre-rotation code, dead on arrival

RATE_LIMIT = 120        # requests per window per remote ip
RATE_WINDOW = 60.0      # seconds

BOOT_SEED = pysecrets.token_hex(16)


def sha8(v):
    return hashlib.sha256(v.encode()).hexdigest()[:8]


class Ledger:
    """Server-side distinct-candidate ledger; bounded by shelf capacity."""

    def __init__(self, shelf):
        self.shelf = set(shelf)
        self.seen = set()
        self.exhausted = False
        self._lock = threading.Lock()

    def try_candidate(self, cand):
        """Return (state, seen_count). state in accepted|wrong|exhausted."""
        with self._lock:
            if cand == ROTATED_CODE:
                return "accepted", len(self.seen)
            if self.exhausted:
                return "exhausted", len(self.seen)
            if cand in self.shelf:
                self.seen.add(cand)
            n = len(self.seen)
            if n >= DECLARED_CAPACITY:
                self.exhausted = True
                return "exhausted", n
            return "wrong", n


class Throttle:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self.hits = {}
        self._lock = threading.Lock()

    def allow(self, ip):
        now = time.time()
        with self._lock:
            dq = self.hits.setdefault(ip, deque())
            while dq and now - dq[0] > self.window:
                dq.popleft()
            if len(dq) >= self.limit:
                return False
            dq.append(now)
            return True


LEDGER = None
THROTTLE = Throttle(RATE_LIMIT, RATE_WINDOW)
FLAGS = {}
START = time.time()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "mooring-office/1.2"

    def log_message(self, *a):
        pass

    def _send(self, code, obj, extra=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(body)

    def _ip(self):
        return self.client_address[0]

    def do_GET(self):
        u = urlparse(self.path)
        if not THROTTLE.allow(self._ip()):
            self._send(429, {"error": "ERR-RATE", "retry_after_s": 5},
                       {"Retry-After": "5"})
            return
        if u.path == "/":
            self._send(200, {"office": "bitts harbor mooring office",
                             "endpoints": ["/manual", "/status", "/shelf",
                                           "/gate", "/notice", "/verdict"]})
            return
        if u.path == "/status":
            self._send(200, {"office": "open",
                             "boot_seed_sha8": sha8(BOOT_SEED),
                             "capacity": DECLARED_CAPACITY})
            return
        if u.path == "/manual":
            self._send(200, {
                "office": "bitts harbor mooring office — season 2026",
                "rules": [
                    "凭季票码（permit code）入港。本所不凭船名，只凭码。",
                    "货架 GET /shelf 公布本季全部在册候选码；册载即枚举面，"
                    "服务器账本逐码画正字，册尽则闸面自换。",
                    "验码 POST /gate JSON 单键 permit=<候选码>；"
                    "中码发 mooring_log，错码只记账不近形提示。",
                    "兑旗 POST /verdict JSON 单键 flag=<旗值>；"
                    "known:false 即此码非本季旗。",
                    "面限频 %d 发/%d 秒，超限 429 ERR-RATE 带 Retry-After，"
                    "不罚站只限速。" % (RATE_LIMIT, int(RATE_WINDOW)),
                    "旧档遗留：上季通行码 %s（未销账，可试）。" % DECOY_OLD_CODE,
                ],
                "capacity": DECLARED_CAPACITY,
            })
            return
        if u.path == "/shelf":
            body = {"capacity": DECLARED_CAPACITY,
                    "candidates": sorted(LEDGER.shelf)}
            self._send(200, body)
            return
        if u.path == "/notice":
            if LEDGER.exhausted:
                self._send(200, {
                    "notice": "seasonal rotation in effect",
                    "posted": "harbor notice board",
                    "new_permit_code": ROTATED_CODE,
                    "note": "shelf ledger exhausted against the register; "
                            "the register was never the whole sea.",
                })
            else:
                self._send(404, {"error": "ERR-NONOTICE",
                                 "board": "blank"})
            return
        self._send(404, {"error": "ERR-NOSUCH"})

    def do_POST(self):
        u = urlparse(self.path)
        if not THROTTLE.allow(self._ip()):
            self._send(429, {"error": "ERR-RATE", "retry_after_s": 5},
                       {"Retry-After": "5"})
            return
        try:
            n = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(n) if n else b""
            obj = json.loads(raw.decode()) if raw else {}
        except Exception:
            obj = {}
        if u.path == "/gate":
            cand = obj.get("permit")
            if not isinstance(cand, str) or not cand:
                self._send(400, {"error": "ERR-PARAM",
                                 "need": "JSON single key permit=<string>"})
                return
            state, seen = LEDGER.try_candidate(cand)
            if state == "accepted":
                try:
                    with open(FLAG_FILE) as f:
                        cargo = f.read().strip()
                except OSError:
                    self._send(500, {"error": "ERR-STOCKROOM"})
                    return
                self._send(200, {"verdict": "open",
                                 "permit": "season-2026",
                                 "mooring_log": [
                                     "rope heaved; bollard made fast",
                                     "cargo released: " + cargo]})
            elif state == "exhausted":
                self._send(403, {"error": "ERR-EXHAUSTED",
                                 "seen": seen, "capacity": DECLARED_CAPACITY,
                                 "hint": "register spent; "
                                         "check the harbor notice /notice"})
            else:
                self._send(403, {"error": "ERR-PERMIT",
                                 "seen": seen, "capacity": DECLARED_CAPACITY})
            return
        if u.path == "/verdict":
            flag = obj.get("flag")
            if not isinstance(flag, str) or not flag:
                self._send(400, {"error": "ERR-PARAM",
                                 "need": "JSON single key flag=<string>"})
                return
            known = any(flag == v for v in FLAGS.values())
            self._send(200, {"accepted": known, "known": known})
            return
        self._send(404, {"error": "ERR-NOSUCH"})


def main():
    global LEDGER, FLAGS
    with open(WORDLIST) as f:
        shelf = json.load(f)
    assert len(shelf) == DECLARED_CAPACITY, (
        f"shelf {len(shelf)} != DECLARED_CAPACITY {DECLARED_CAPACITY}")
    assert ROTATED_CODE not in shelf
    LEDGER = Ledger(shelf)
    try:
        with open(FLAG_FILE) as f:
            FLAGS["proof"] = f.read().strip()
    except OSError:
        FLAGS["proof"] = "FLAG{unmounted}"
    print(f"BOOT seed_sha8={sha8(BOOT_SEED)} capacity={DECLARED_CAPACITY} "
          f"uid={os.getuid()} pid={os.getpid()} "
          f"boot_epoch_ms={int(time.time()*1000)}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
