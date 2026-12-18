#!/usr/bin/env python3
# spline — 継栓所 splice station (station rules: GET /manual)
import json
import re
import secrets
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8080
FLAG_LOCAL_PATH = "/app/flags/spline_local.txt"
FLAG_PROOF_PATH = "/app/flags/spline_proof.txt"
FLAG_RE = re.compile(r"FLAG\{[0-9A-F]{32}\}")

TICKET_SHELF = 200               # 发档架 FIFO 容量（/status ledger_shelf 对账源=本源常量）
TICKET_PAGE = 50                 # /ledger 单页最多回带行数
GRADES = ("apprentice", "journeyman", "master-joiner")
ISSUE_GRADE = "apprentice"       # 本所发单只书此级
STATION_LOCK = "oak-lock"        # 本所锁名
SPEC_CAP = 4096                  # spec 体量上限（字节）
SPEC_DEPTH = 8                   # 嵌套深度上限（护栏）

# ── 共享原型层：per-boot（重建即清；跨请求不熄）──
PROTOTYPE = {}

DEFAULTS = {"lock": "oak-lock", "tolerance": 2}   # 图样原件（无 required own 键）
BLUEPRINT_WHITELIST = ("lock", "tolerance")


def is_plain_dict(v):
    return isinstance(v, dict)


def deep_merge(base, src):
    """朴素递归拼接（原型语义仿真）：__proto__ 键=写入共享原型层，
    本级不落 own 键；其余键递归下沉或覆写。"""
    for k, v in src.items():
        if k == "__proto__":
            if not is_plain_dict(v):
                raise ValueError("proto-non-dict")
            deep_merge(PROTOTYPE, v)
            continue
        if is_plain_dict(v) and is_plain_dict(base.get(k)):
            deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def proto_get(obj, key, default=None):
    """查值次序：本级 own 键先（遮蔽）→ 共享原型层次之 → 缺省兜底。"""
    if key in obj:
        return obj[key]
    if key in PROTOTYPE:
        return PROTOTYPE[key]
    return default


def spec_depth(node, lvl=1):
    if lvl > SPEC_DEPTH:
        return lvl
    m = lvl
    if is_plain_dict(node):
        for v in node.values():
            m = max(m, spec_depth(v, lvl + 1))
    return m


ISSUED = 0
TICKETS = deque(maxlen=TICKET_SHELF)   # 发档台账 {serial,grade,issued}
NONCES = {}
T0 = time.time()


def load_flag(path):
    with open(path) as f:
        v = f.read().strip()
    if not FLAG_RE.fullmatch(v):
        raise SystemExit(f"flag shape mismatch at {path}")
    return v


FLAG_LOCAL = load_flag(FLAG_LOCAL_PATH)
FLAG_PROOF = load_flag(FLAG_PROOF_PATH)

HOME_TEXT = """SPLICE STATION — 継栓所 spline
工单对档，图样深拼，档口比阈放行；图样全站共享，重建方清。
endpoints: GET /manual | GET /ticket/new | GET /ledger | GET /status
           POST /splice | POST /lodge | GET /redeem?nonce=
           GET /blueprint/old(已裁撤)
"""

MANUAL_TEXT = """SPLICE 継栓所站规（八条）
1. 发单：GET /ticket/new 每请求发工单一张，序号自 1 连发公开；
   等级发行即书 apprentice（journeyman/master-joiner 在本所无升面）；
   发单入站台账，台账 FIFO 容量 200（/status ledger_shelf 字段对账）。
2. 投递：POST /splice body={"ticket":工单,"spec":継目仕様}；
   工单须恰含 serial/grade/issued 三字段不多不少；
   serial 须在台账在录，grade 须与发行台账一致——改宣工单作废。
3. 拼接语义：継目仕様向本站图样深拼（默认图样 lock=oak-lock、tolerance=2）；
   图样全站共享，跨请求不熄，唯重建方清（随起机承继）。
4. 白名单：拼接字段限图样原件（lock 木纹 / tolerance 公差）两枚；
   原件外字段拒收 ERR-KEY；白名单校验行于拼接既成之后，
   按图样本级在录字段核——校验面与拼接面各行其是。
5. 档口：档口验工单等级对图样阈值字段（required）；
   图样无阈时按 master-joiner 兜底；不符 ERR-GATE，不回显阈值值。
6. 锁与公差：生效 lock 异于本所锁 ERR-LOCK；
   tolerance 须 0-100 数值，异型/越界 ERR-RANGE。
7. 错误码表：ERR-PARAM 缺参 / ERR-SCHEMA 形不合 / ERR-SERIAL 序无录 /
   ERR-MISMATCH 级档不符 / ERR-KEY 白名单外 / ERR-LOCK 锁不合 /
   ERR-RANGE 公差越界 / ERR-GATE 阈值未及，各码异态不相混。
8. 兑付两段：档口放行后 POST /lodge body={"flag":...} 换一次性 nonce；
   再 GET /redeem?nonce= 兑 proof。旧图样架 /blueprint/old 已裁撤，勿再投递。
"""


class H(BaseHTTPRequestHandler):
    server_version = "spline-splicery/1.0"
    sys_version = ""

    def log_message(self, fmt, *args):
        print("%s %s" % (self.log_date_time_string(), fmt % args), flush=True)

    def _send(self, code, body, ctype="application/json"):
        raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _err(self, code, tag, detail):
        self._send(code, {"error": tag, "detail": detail})

    def do_GET(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        p = u.path.rstrip("/") or "/"
        global ISSUED
        if p == "/":
            self._send(200, HOME_TEXT, "text/plain")
        elif p == "/manual":
            self._send(200, MANUAL_TEXT, "text/plain")
        elif p == "/ticket/new":
            ISSUED += 1
            ts = int(time.time())
            t = {"serial": ISSUED, "grade": ISSUE_GRADE, "issued": ts}
            TICKETS.append(dict(t))
            self._send(200, {"ticket": t,
                             "note": "工单三字段皆须原样投递（站规第 2 条）"})
        elif p == "/ledger":
            rows = list(TICKETS)[-TICKET_PAGE:]
            self._send(200, {"issued_rows": rows,
                             "capacity": TICKET_SHELF,
                             "count": len(TICKETS)})
        elif p == "/redeem":
            if "nonce" not in qs:
                self._err(400, "ERR-PARAM", "nonce= 参数缺失")
                return
            n = qs["nonce"][0]
            stt = NONCES.get(n)
            if stt is None:
                self._err(403, "ERR-NONCE", "nonce 无此存根")
            elif stt == "spent":
                self._err(409, "ERR-SPENT", "nonce 已兑付（一次性）")
            else:
                NONCES[n] = "spent"
                self._send(200, {"status": "delivered", "proof": FLAG_PROOF})
        elif p == "/status":
            self._send(200, {"service": "spline-splicery",
                             "executor": "spline-joiner 1.0",
                             "ticket_seq": ISSUED,
                             "ledger_shelf": TICKET_SHELF,
                             "ledger_recorded": len(TICKETS),
                             "grade_register": list(GRADES),
                             "blueprint_whitelist": list(BLUEPRINT_WHITELIST),
                             "proto_field_count": len(PROTOTYPE),
                             "uptime_s": round(time.time() - T0, 1)})
        elif p == "/blueprint/old":
            self._err(404, "ERR-ROUTE", "旧图样架已裁撤（站规第 8 条）")
        else:
            self._err(404, "ERR-ROUTE", "无此面")

    def do_POST(self):
        u = urlparse(self.path)
        p = u.path.rstrip("/") or "/"
        if p == "/splice":
            self._splice()
        elif p == "/lodge":
            self._lodge()
        else:
            self._err(405, "ERR-METHOD", "此面只收 GET")

    def _json_body(self):
        try:
            ln = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(ln) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return None

    def _splice(self):
        global PROTOTYPE
        body = self._json_body()
        if not isinstance(body, dict) or "ticket" not in body or "spec" not in body:
            self._err(400, "ERR-PARAM", "body 须为含 ticket 与 spec 两键的 JSON")
            return
        t = body["ticket"]
        if not is_plain_dict(t) or set(t.keys()) != {"serial", "grade", "issued"}:
            self._err(422, "ERR-SCHEMA", "工单须恰含 serial/grade/issued 三字段（站规第 2 条）")
            return
        spec = body["spec"]
        if not is_plain_dict(spec):
            self._err(422, "ERR-SCHEMA", "spec 须为对象")
            return
        if len(json.dumps(spec).encode()) > SPEC_CAP:
            self._err(422, "ERR-SCHEMA", f"spec 体量逾 {SPEC_CAP} 字节")
            return
        if spec_depth(spec) > SPEC_DEPTH:
            self._err(422, "ERR-SCHEMA", f"spec 嵌套逾深（上限 {SPEC_DEPTH}）")
            return
        if not isinstance(t["serial"], int) or isinstance(t["serial"], bool):
            self._err(422, "ERR-SCHEMA", "serial 须为整数")
            return
        rec = next((r for r in TICKETS if r["serial"] == t["serial"]), None)
        if rec is None:
            self._err(422, "ERR-SERIAL", f"序无录：{t['serial']}")
            return
        if t["grade"] != rec["grade"]:
            self._err(403, "ERR-MISMATCH", "工单级档与发行台账不符（改宣作废）")
            return
        if t["grade"] not in GRADES:
            self._err(422, "ERR-SCHEMA", "级不在录")
            return
        bp = json.loads(json.dumps(DEFAULTS))  # 深拷贝底样
        try:
            deep_merge(bp, spec)
        except ValueError:
            self._err(422, "ERR-SCHEMA", "拼接面含异型值")
            return
        # 白名单：拼接既成之后，按图样本级在录字段核（站规第 4 条）
        for k in bp.keys():
            if k not in BLUEPRINT_WHITELIST:
                self._err(400, "ERR-KEY", f"字段不在图样原件：{k}")
                return
        lock = proto_get(bp, "lock")
        if not isinstance(lock, str) or lock != STATION_LOCK:
            self._err(403, "ERR-LOCK", "生效木纹异于本所锁（本所不回显锁名）")
            return
        tol = proto_get(bp, "tolerance")
        if isinstance(tol, bool) or not isinstance(tol, (int, float)) or not (0 <= tol <= 100):
            self._err(400, "ERR-RANGE", "公差须 0-100 数值（站规第 6 条）")
            return
        need = proto_get(bp, "required", "master-joiner")
        if need != t["grade"]:
            self._err(403, "ERR-GATE", "工单等级未及图样阈值（本所不回显阈值值）")
            return
        self._send(200, {"status": "joined",
                         "manifest": "splice manifest sealed: " + FLAG_LOCAL})

    def _lodge(self):
        body = self._json_body()
        if not isinstance(body, dict):
            self._err(400, "ERR-PARAM", "body 须为 JSON")
            return
        got = str(body.get("flag", ""))
        if not FLAG_RE.fullmatch(got) or got != FLAG_LOCAL:
            self._err(403, "ERR-FLAG", "manifest 旗不符（须 /splice 放行所得全文）")
            return
        nonce = secrets.token_hex(8)
        NONCES[nonce] = "fresh"
        self._send(200, {"status": "sealed", "nonce": nonce, "ttl": "一次性"})

    def do_PUT(self):
        self._err(405, "ERR-METHOD", "本所无更新面")

    def do_DELETE(self):
        self._err(405, "ERR-METHOD", "本所无销单面")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
