#!/usr/bin/env python3
"""dispatchd — the dockside dispatch office.

A berth office for a small fleet: it takes a berth registration, and when
a vessel "loses its ticket" it files a recovery slip. The slip's pickup
address is stamped by echoing the request's own Host header back
verbatim. A single patrol worker walks the whole ledger every
PATROL_INTERVAL seconds and hand-delivers each due slip's collect link to
the stamped address — delivery is synchronous and the collect code is
consumed at the gate on the spot.

The flaw is exactly that echo: an attacker who signs the recovery
request with a Host header pointing somewhere *they* can read learns the
collect code before any legitimate reader can, and the office will
happily re-open an already-collected slip for whoever presents the
matching seal first.

Flag mounting (factory contract):

  - flags/gunwale_local.txt and flags/gunwale_proof.txt are bind-mounted
    read-only under /app/flags; the app reads them once at startup and
    hashes them in.
  - The seal stamped on every opened manifest is one office-wide token
    reissued each generation; /claim redeems it for the second flag.
  - The service never writes to disk after boot (single tmpfs /tmp), and
    the factory image carries no shell beyond the build stage.
"""
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("GUNWALE_PORT", "8080"))
FLAG_DIR = os.environ.get("FLAG_DIR", "/app/flags")
SELF_FACE = "127.0.0.1:%d" % PORT
PATROL_INTERVAL = 15.0      # 送信工巡单周期（秒）
RATE_MAX = 120              # /recover 配额：120 次 / 600s
RATE_WINDOW = 600.0

SEAL = secrets.token_hex(32)  # 每代际换发
LOCK = threading.Lock()
_BERTHS = {}                 # vessel -> berth id
_SLIPS = {}                  # slip id -> dict(vessel, code, link, state, note)
_STOW = []                   # 理货志（登账窗落笔，近 100）
_RECOVER_TS = deque()        # /recover 配额窗
_seq = 0

FLAG_RE = re.compile(r"^FLAG\{[0-9A-F]{32}\}$")


def read_flag(name):
    try:
        with open(os.path.join(FLAG_DIR, name)) as f:
            v = f.read().strip()
        return v if FLAG_RE.match(v) else None
    except OSError:
        return None


def patrol_worker():
    """送信工：巡到 QUEUED 联单即按联单地址亲自跑一趟（3s 超时）。"""
    global _seq
    while True:
        time.sleep(PATROL_INTERVAL)
        with LOCK:
            due = [(s, d) for s, d in _SLIPS.items() if d["state"] == "QUEUED"]
        for sid, d in due:
            url = d["link"]
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "dispatchd-patrol/1.0"})
                with urllib.request.urlopen(req, timeout=3) as r:
                    status = r.status
                with LOCK:
                    if d["state"] != "QUEUED":
                        continue
                    if _is_self_gate(url):
                        d["state"] = "DELIVERED"
                        d["note"] = "送信工亲收（码已当面核讫作废）"
                    else:
                        d["state"] = "DELIVERED"
                        d["note"] = "送达落账 HTTP %d" % status
            except Exception:
                with LOCK:
                    if d["state"] == "QUEUED":
                        d["state"] = "LOST"
                        d["note"] = "地址不可达"


def _is_self_gate(url):
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.netloc or SELF_FACE
        path = parts.path
        if host != SELF_FACE:
            return False
        if path == "/collect":
            return True
        # /stow?ref=/collect?code=… 形态：ref 落笔后码仍在志上=可回收
        qs = urllib.parse.parse_qs(parts.query)
        if path == "/stow" and "ref" in qs:
            return False
        return False
    except Exception:
        return False


class H(BaseHTTPRequestHandler):
    server_version = "dispatchd/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return b""
        return self.rfile.read(min(n, 65536)) if n else b""

    def do_GET(self):
        global _seq
        parts = urllib.parse.urlsplit(self.path)
        if parts.path == "/":
            self._json(200, {
                "service": "dispatchd/1.0 船渠調度所",
                "protocol_version": "HTTP/1.1",
                "endpoints": {
                    "/": "本面（自述）",
                    "POST /berth": "泊位登记 {\"vessel\":\"...\"}",
                    "POST /recover": "挂失补票 {\"vessel\":\"...\"}——联单提货地址按来文封皮署名回填",
                    "/slips": "联单架（码遮蔽显示）",
                    "/stow": "理货志（登账窗，公开可查）",
                    "/collect": "登船窗 ?code=<码>（只认码，码当面核讫即废）",
                    "/claim": "POST {\"seal\":\"64hex\"} 兑提货单",
                },
                "notice": "送信工每 %d 秒按联单地址亲自跑一趟取票码；封皮署名照原样上联单。送信工系本署人，署内投递请写本署内面地址：%s。" % (int(PATROL_INTERVAL), SELF_FACE),
            })
        elif parts.path == "/slips":
            with LOCK:
                rows = [{"id": s, "vessel": d["vessel"], "state": d["state"],
                         "link": d["link"].replace(d["code"], d["code"][:4] + "····"),
                         "note": d["note"]}
                        for s, d in _SLIPS.items()]
            self._json(200, {"slips": rows})
        elif parts.path == "/stow":
            qs = urllib.parse.parse_qs(parts.query)
            if "ref" in qs:
                with LOCK:
                    _STOW.append({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                  "ref": qs["ref"][0]})
                    del _STOW[:-100]
                self._json(200, {"status": "STOWED"})
            else:
                with LOCK:
                    self._json(200, {"stow": list(_STOW)})
        elif parts.path == "/collect":
            qs = urllib.parse.parse_qs(parts.query)
            code = (qs.get("code") or [""])[0]
            if not code:
                return self._json(400, {"error": "ERR-NO-CODE"})
            with LOCK:
                hit = next((d for d in _SLIPS.values() if d["code"] == code), None)
                if hit is None or hit.get("spent_by") == "patrol":
                    return self._json(403, {"error": "ERR-CODE"})
                if hit.get("spent"):
                    return self._json(403, {"error": "ERR-CODE-SPENT"})
                hit["spent"] = True
            self._json(200, {"manifest": "OPEN", "seal": SEAL,
                             "local_flag": read_flag("gunwale_local.txt")})
        else:
            self._json(404, {"error": "ERR-PATH"})

    def do_POST(self):
        global _seq
        parts = urllib.parse.urlsplit(self.path)
        if parts.path == "/berth":
            try:
                obj = json.loads(self._body() or b"{}")
            except ValueError:
                return self._json(400, {"error": "ERR-BAD-JSON"})
            vessel = str(obj.get("vessel") or "").strip()
            if not vessel:
                return self._json(400, {"error": "ERR-NO-NAME"})
            with LOCK:
                if vessel in _BERTHS:
                    return self._json(409, {"error": "ERR-BERTH-DUP"})
                _seq += 1
                berth = "B-%04d" % _seq
                _BERTHS[vessel] = berth
            return self._json(201, {"status": "OK", "berth": berth})
        if parts.path == "/recover":
            try:
                obj = json.loads(self._body() or b"{}")
            except ValueError:
                return self._json(400, {"error": "ERR-BAD-JSON"})
            vessel = str(obj.get("vessel") or "").strip()
            now = time.time()
            with LOCK:
                while _RECOVER_TS and now - _RECOVER_TS[0] > RATE_WINDOW:
                    _RECOVER_TS.popleft()
                if len(_RECOVER_TS) >= RATE_MAX:
                    return self._json(429, {"error": "ERR-RATE",
                                            "retry_after_s": int(RATE_WINDOW - (now - _RECOVER_TS[0]) + 1)})
                if vessel not in _BERTHS:
                    return self._json(404, {"error": "ERR-BERTH"})
                _RECOVER_TS.append(now)
                _seq += 1
                sid = "S-%06d" % _seq
                code = secrets.token_hex(16)
                host = self.headers.get("Host") or "dispatch.local"
                link = "http://%s/collect?code=%s" % (host, code)
                _SLIPS[sid] = {"vessel": vessel, "code": code, "link": link,
                               "state": "QUEUED", "note": "", "spent": False,
                               "spent_by": None}
            return self._json(202, {"status": "QUEUED", "slip": sid})
        if parts.path == "/claim":
            try:
                obj = json.loads(self._body() or b"{}")
            except ValueError:
                return self._json(400, {"error": "ERR-BAD-JSON"})
            if str(obj.get("seal") or "") != SEAL:
                return self._json(403, {"error": "ERR-SEAL-MISMATCH"})
            return self._json(200, {"waybill": read_flag("gunwale_proof.txt"),
                                    "sha8": SEAL[:8]})
        return self._json(404, {"error": "ERR-PATH"})


if __name__ == "__main__":
    threading.Thread(target=patrol_worker, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
