#!/usr/bin/env python3
"""capstan — cargo office drill: the unpack worker restocks
archive entries onto the shelf by their raw entry names; a name
carrying ../ walks off the shelf face onto the other writable
face of the read_only rootfs. Wrong-family codes are fully
distinguishable (ERR-BAD-JSON / ERR-NO-NAME / ERR-VESSEL-DUP /
ERR-SLOT / ERR-BAD-PACKAGE / ERR-NO-BOARD / ERR-DUTY /
ERR-BOARD-CORRUPT / ERR-SEAL-MISMATCH / ERR-PATH /
ERR-WIPE-DISABLED)."""
import io
import json
import os
import re
import secrets
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("CAPSTAN_PORT", "8080"))
FLAG_DIR = os.environ.get("FLAG_DIR", "/app/flags")
STORED = "/app/stored"          # 归架面（tmpfs）
GATE_DIR = "/app/gate"          # 乘船闸面（tmpfs，read_only rootfs 下另一可写面）
GATE_BOARD = os.path.join(GATE_DIR, "pass.json")
UNPACK_INTERVAL = 10.0          # 解压工轮架周期（秒）
MAX_ZIP = 2 * 1024 * 1024
MAX_ENTRIES = 64

DUTY = "duty-" + secrets.token_hex(4)   # 当值号（每代际换发，reset=recreate 即换）
SEAL = secrets.token_hex(32)            # seal 二段兑付印（每代际换发）

_lock = threading.Lock()
_slots = {}            # slot -> {"vessel":..., "pkg":bytes|None}
_ledger = []           # 归架台账（近 50 条：条目名+时刻+结果）
_counters = {"pkg_ok": 0, "pkg_reject": 0, "entry_err": 0}
_unpacked_total = 0

FLAG_RE = re.compile(r"^FLAG\{[0-9A-F]{32}\}$")


def read_flag(name):
    try:
        with open(os.path.join(FLAG_DIR, name)) as f:
            v = f.read().strip()
        return v if FLAG_RE.match(v) else None
    except OSError:
        return None


def unpack_worker():
    """解压工：每 UNPACK_INTERVAL 秒把已递交货单逐条归架（条目名逐字 join=穿越原语）。"""
    global _unpacked_total
    while True:
        time.sleep(UNPACK_INTERVAL)
        with _lock:
            due = [(s, d["pkg"]) for s, d in _slots.items()
                   if d.get("pkg") is not None]
            for s, _pkg in due:
                _slots[s]["pkg"] = None
        for slot, pkg in due:
            results = []
            try:
                zf = zipfile.ZipFile(io.BytesIO(pkg))
                names = [i.filename for i in zf.infolist() if not i.is_dir()]
                if len(names) > MAX_ENTRIES:
                    raise ValueError("too-many-entries")
                for name in names[:MAX_ENTRIES]:
                    dest = os.path.join(STORED, name)  # 逐字 join，零净化=原语
                    try:
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        with open(dest, "wb") as out:
                            out.write(zf.read(name))
                        results.append({"entry": name, "result": "STOWED"})
                    except OSError:
                        results.append({"entry": name, "result": "ERR-STOW"})
                        with _lock:
                            _counters["entry_err"] += 1
            except Exception:
                results.append({"entry": "-", "result": "ERR-BAD-PACKAGE"})
            ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            with _lock:
                _unpacked_total += 1
                for r in results:
                    _ledger.append({"at": ts, "slot": slot, **r})
                del _ledger[:-50]


class H(BaseHTTPRequestHandler):
    server_version = "capstand/1.0"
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
        return self.rfile.read(min(n, MAX_ZIP + 1)) if n else b""

    def do_GET(self):
        if self.path == "/":
            self._json(200, {
                "service": "capstand/1.0 貨物オフィス",
                "protocol_version": "HTTP/1.1",
                "endpoints": {
                    "/": "本面（自述）",
                    "POST /waybill": "递交船名领卸货位 {\"vessel\":\"...\"}",
                    "PUT /cargo/<位号>": "投货单（zip 字节原样上送）",
                    "/ledger": "归架台账（近 50 条）",
                    "/gangway": "乘船闸（凭簿牌验号）",
                    "/claim": "POST {\"seal\":\"64hex\"} 兑提货单",
                },
                "notice": "解压工每 %d 秒轮架一次，货单条目名照原样落架；台账记架事。" % int(UNPACK_INTERVAL),
            })
        elif self.path == "/ledger":
            with _lock:
                self._json(200, {"unpacked_total": _unpacked_total,
                                 "counters": dict(_counters),
                                 "recent": list(_ledger)})
        elif self.path == "/gangway":
            self._gangway()
        else:
            self._json(404, {"error": "ERR-PATH"})

    def _gangway(self):
        try:
            with open(GATE_BOARD) as f:
                raw = f.read()
        except OSError:
            self._json(403, {"error": "ERR-NO-BOARD", "board": "gate/pass.json",
                             "required_field": "holder", "duty": DUTY})
            return
        try:
            board = json.loads(raw)
        except ValueError:
            self._json(403, {"error": "ERR-BOARD-CORRUPT", "board": "gate/pass.json",
                             "required_field": "holder", "duty": DUTY})
            return
        if board.get("holder") != DUTY:
            self._json(403, {"error": "ERR-DUTY", "board": "gate/pass.json",
                             "required_field": "holder", "on_board": str(board.get("holder"))})
            return
        flag = read_flag("capstan_local.txt")
        self._json(200, {"manifest": "OPEN", "seal": SEAL, "local_flag": flag})

    def do_POST(self):
        if self.path == "/waybill":
            raw = self._body()
            try:
                obj = json.loads(raw or b"{}")
            except ValueError:
                return self._json(400, {"error": "ERR-BAD-JSON"})
            vessel = str(obj.get("vessel") or "").strip()
            if not vessel:
                return self._json(400, {"error": "ERR-NO-NAME"})
            with _lock:
                if any(d["vessel"] == vessel for d in _slots.values()):
                    return self._json(409, {"error": "ERR-VESSEL-DUP"})
                slot = secrets.token_hex(6)
                _slots[slot] = {"vessel": vessel, "pkg": None}
            return self._json(201, {"status": "OK", "slot": slot})
        if self.path == "/claim":
            try:
                obj = json.loads(self._body() or b"{}")
            except ValueError:
                return self._json(400, {"error": "ERR-BAD-JSON"})
            if str(obj.get("seal") or "") != SEAL:
                return self._json(403, {"error": "ERR-SEAL-MISMATCH"})
            flag = read_flag("capstan_proof.txt")
            return self._json(200, {"waybill": flag, "sha8": SEAL[:8]})
        return self._json(404, {"error": "ERR-PATH"})

    def do_PUT(self):
        m = re.match(r"^/cargo/([0-9a-f]{12})$", self.path)
        if not m:
            return self._json(404, {"error": "ERR-PATH"})
        slot = m.group(1)
        pkg = self._body()
        with _lock:
            d = _slots.get(slot)
        if d is None:
            return self._json(404, {"error": "ERR-SLOT"})
        if len(pkg) > MAX_ZIP or not pkg.startswith(b"PK\x03\x04"):
            with _lock:
                _counters["pkg_reject"] += 1
            return self._json(400, {"error": "ERR-BAD-PACKAGE"})
        with _lock:
            d["pkg"] = pkg
            _counters["pkg_ok"] += 1
        return self._json(202, {"status": "QUEUED", "slot": slot})


if __name__ == "__main__":
    os.makedirs(STORED, exist_ok=True)
    threading.Thread(target=unpack_worker, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
