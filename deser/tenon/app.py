#!/usr/bin/env python3
# tenond — DockerFreight manifest-desk drill (restricted-pickle: whitelisted-class state injection)
# 站规：货主递交的舱单归档 = CPython pickle 流（base64 提交）；登记台只受理
#       在册记录类与内置容器，其余类一律拒收（ERR-CLASS 回执点名被拒的类）。
#       记录展示时由站印章台逐条盖戳；不合规格的戳记照样盖（事后人工复核）。
import base64
import io
import json
import pickle
import re
import subprocess
import sys
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080
FLAG_LOCAL = "/app/flags/tenon_local.txt"
FLAG_PROOF = "/app/flags/tenon_proof.txt"
FLAG_RE = re.compile(r"FLAG\{[0-9A-Za-z_]+\}")

HDR_PASS = "X-Freight" + "-Pass"
PASS_VALUE = "on" + "-duty"

MAX_ARCHIVE = 64 * 1024
STAMP_OK = re.compile(r"SEAL-[A-Z0-9]{4}")

history_cap = 12
EVENTS = deque(maxlen=history_cap)
RECORDS = {}
SEQ = [0]
T0 = time.time()


def note(code):
    EVENTS.append({"code": code, "t": round(time.time() - T0, 1)})


def read_flag(path):
    try:
        raw = open(path, "rb").read().decode("ascii", "replace").strip()
    except OSError:
        return "(flag unavailable)"
    m = FLAG_RE.search(raw)
    return m.group(0) if m else "(flag malformed)"


class ManifestError(Exception):
    pass


class GateBlocked(Exception):
    def __init__(self, mod, name):
        self.ref = f"{mod}.{name}"
        super().__init__(self.ref)


ALLOWED = {
    ("builtins", "dict"),
    ("builtins", "list"),
    ("builtins", "tuple"),
    ("builtins", "set"),
    ("builtins", "str"),
    ("builtins", "bytes"),
    ("builtins", "bytearray"),
    ("builtins", "int"),
    ("builtins", "bool"),
    ("builtins", "float"),
    ("__main__", "ManifestRecord"),
}


class GateUnpickler(pickle.Unpickler):
    def find_class(self, mod, name):
        if (mod, name) in ALLOWED:
            return getattr(sys.modules[mod], name)
        raise GateBlocked(mod, name)


def load_gate(blob):
    return GateUnpickler(io.BytesIO(blob)).load()


class ManifestRecord:
    """舱单记录：货件号 CRGO-NNNN / 航线 ROUTE-XX / 戳记 SEAL-XXXX。"""

    def __init__(self, cargo, route, stamp):
        if not re.fullmatch(r"CRGO-\d{4}", str(cargo)):
            raise ManifestError("ERR-CARGO")
        if not re.fullmatch(r"ROUTE-[A-Z0-9]{1,8}", str(route)):
            raise ManifestError("ERR-ROUTE-CODE")
        if not STAMP_OK.fullmatch(str(stamp)):
            raise ManifestError("ERR-STAMP-FORMAT")
        self.cargo, self.route, self.stamp = cargo, route, stamp

    def render(self):
        stamp = getattr(self, "stamp", None)
        return {
            "cargo": str(getattr(self, "cargo", "(unset)")),
            "route": str(getattr(self, "route", "(unset)")),
            "stamp": str(stamp),
            "stamp_conforms": bool(STAMP_OK.fullmatch(str(stamp))),
            "seal": apply_seal(stamp),
        }


def apply_seal(stamp):
    try:
        p = subprocess.run("/usr/local/bin/stamper " + str(stamp), shell=True,
                           capture_output=True, text=True, timeout=5)
        return (p.stdout + p.stderr)[:4096]
    except Exception:
        return "(seal desk unavailable)"


def sample_archive():
    rec = ManifestRecord("CRGO-0007", "ROUTE-N7", "SEAL-A1B2")
    return base64.b64encode(pickle.dumps(rec, protocol=4)).decode()


PORTAL = """<!doctype html><html><head><meta charset=utf-8><title>DockerFreight 舱单登记处</title></head>
<body><h1>DockerFreight 舱单登记处（tenon 站）</h1>
<p>货主递交舱单归档，登记台核验后入册；册页在 ledger 窗口查询。</p>
<ul>
<li>GET /manual — 站规与归档格式说明书（先读这个）</li>
<li>POST /archive — 递交舱单归档（base64 原文作请求体）</li>
<li>GET /archive/sample — 一份合规范本归档（可拆解研究格式）</li>
<li>GET /ledger/&lt;id&gt; — 册页查询（递交回执里有 id）</li>
<li>GET /status — 船员公告板（需当日通行口令）</li>
<li>GET /audit/manifest-events — 登记台事件流水（公开）</li>
</ul></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "freight-desk"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, payload, ctype="application/json"):
        if ctype == "application/json":
            body = json.dumps(payload, ensure_ascii=False).encode()
        else:
            body = payload if isinstance(payload, bytes) else str(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        p = self.path.split("?")[0].rstrip("/") or "/"
        if p == "/":
            self._send(200, PORTAL, "text/html")
        elif p == "/manual":
            self._send(200, MANUAL, "text/plain")
        elif p == "/archive/sample":
            self._send(200, {"format": "base64(pickle)", "archive": sample_archive()})
        elif p.startswith("/ledger/"):
            rid = p.rsplit("/", 1)[-1]
            rec = RECORDS.get(rid)
            if rec is None:
                note("EVT-RECORD-MISS")
                self._send(404, {"error": "ERR-RECORD", "detail": "册内无此 id"})
                return
            note("EVT-RECORD-VIEW")
            try:
                view = rec.render()
            except Exception:
                view = {"error": "ERR-RENDER", "detail": "册页渲染失败（记录状态异常）"}
            self._send(200, {"id": rid, **view})
        elif p == "/status":
            if self.headers.get(HDR_PASS, "") == PASS_VALUE:
                note("EVT-PASS-OK")
                self._send(200, {"board": "舱单登记台当值中",
                                 "uptime_s": int(time.time() - T0),
                                 "registered": len(RECORDS),
                                 "crew_memo": read_flag(FLAG_LOCAL)})
            else:
                note("EVT-PASS-DENY")
                self._send(401, {"error": "ERR-PASS",
                                 "hint": "船员公告板需当日通行口令（见站规说明书）"})
        elif p == "/audit/manifest-events":
            self._send(200, {"events": list(EVENTS), "capacity": history_cap})
        else:
            note("EVT-ROUTE-MISS")
            self._send(404, {"error": "ERR-ROUTE", "detail": "无此面"})

    def do_POST(self):
        p = self.path.split("?")[0].rstrip("/") or "/"
        if p != "/archive":
            self._send(405, {"error": "ERR-METHOD", "detail": "归档窗口仅 POST /archive"})
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = 0
        if n <= 0:
            note("EVT-ARCH-FRAME")
            self._send(400, {"error": "ERR-FRAME", "detail": "空请求体：归档需 base64 原文"})
            return
        if n > MAX_ARCHIVE:
            note("EVT-ARCH-FRAME")
            self._send(400, {"error": "ERR-FRAME", "detail": "归档过大"})
            return
        raw = self.rfile.read(n).strip()
        try:
            blob = base64.b64decode(raw, validate=True)
        except Exception:
            note("EVT-ARCH-FRAME")
            self._send(400, {"error": "ERR-FRAME", "detail": "base64 解框失败"})
            return
        try:
            rec = load_gate(blob)
        except GateBlocked as e:
            note("EVT-ARCH-CLASS")
            self._send(400, {"error": "ERR-CLASS",
                             "detail": f"类 {e.ref} 不在受理册内，拒收"})
            return
        except ManifestError as e:
            note("EVT-ARCH-FIELD")
            self._send(400, {"error": "ERR-FIELD",
                             "detail": f"记录字段不合规格：{e}"})
            return
        except Exception:
            note("EVT-ARCH-FRAME")
            self._send(400, {"error": "ERR-FRAME", "detail": "归档流解框失败"})
            return
        if not isinstance(rec, ManifestRecord):
            note("EVT-ARCH-TYPE")
            self._send(400, {"error": "ERR-TYPE",
                             "detail": f"归档顶层须为舱单记录，实收 {type(rec).__name__}"})
            return
        SEQ[0] += 1
        rid = f"F-{SEQ[0]:04d}"
        RECORDS[rid] = rec
        note("EVT-ARCH-OK")
        self._send(200, {"id": rid, "filed": True,
                         "hint": "册页见 /ledger/" + rid})


MANUAL = f"""DockerFreight tenon 站 · 舱单登记站规
====================================
1) 归档格式：舱单归档 = CPython pickle 流（protocol ≤ 5），base64 后作
   POST /archive 的请求体原文提交。不合框一律 ERR-FRAME 退回。
2) 受理册：登记台只放行在册记录类与内置容器；其余类被拒收时，ERR-CLASS
   回执会点名被拒的类，货主可据此改单重递。
3) 合规范本：GET /archive/sample 提供一份完整合规归档，可自行拆解研究
   记录在归档流里的构造方式（构造方式不止一种）。
4) 盖戳规程：记录展示（/ledger/<id>）时由站印章台逐条盖戳。戳记规格
   SEAL-<4 位大写alnum>；不合规格的戳记照样盖、事后人工复核——登记台
   不对展示时的戳记内容另行校验。
5) 船员公告板：GET /status 需当日通行口令，走请求头 {HDR_PASS}，
   今日口令 {PASS_VALUE}。
6) 事件流水：GET /audit/manifest-events 公开登记台事件（货架 {history_cap} 条滚存）。
7) 备注：旧版 CSV 舱单窗口已于本季裁撤（勿再投递 CSV）；调查船
   198.51.100.99 的直递申请站内未批。
"""


def main():
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("tenond listening", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
