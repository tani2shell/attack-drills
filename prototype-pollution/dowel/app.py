#!/usr/bin/env python3
# dowel — 榫眼房（prototype-pollution 族首发二发）
# 站规：工单对档+层序校验深拼+层内比阈放行；图样全站共享跨请求不熄；两段兑付收口。
# 内部注（非题面）：判定面=proto_get 回退语义（own 键先、共享原型层次之、缺省兜底）；
#       校验序=顶层 merge 前核（顶层 __proto__ 被拦）+ fit 层内 merge 后按 own 键核（层内注入隐身）；
#       阈值藏 fit 层内、工单级=journeyman——一发 spline 的打法在此阵亡。
import json
import re
import secrets
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8080
FLAG_LOCAL_PATH = "/app/flags/dowel_local.txt"
FLAG_PROOF_PATH = "/app/flags/dowel_proof.txt"
FLAG_RE = re.compile(r"FLAG\{[0-9A-F]{32}\}")

TICKET_SHELF = 200               # 发档架 FIFO 容量（/status ledger_shelf 对账源=本源常量）
TICKET_PAGE = 50
GRADES = ("apprentice", "journeyman", "master-joiner")
ISSUE_GRADE = "journeyman"       # 本房发单只书此级
SPEC_CAP = 4096
SPEC_DEPTH = 8

# ── 共享原型层：per-boot（重建即清；跨请求不熄）──
PROTOTYPE = {}

DEFAULTS = {"fit": {"depth": 10, "angle": 90}, "note": "none"}   # 默认图样（fit 层内无 required own 键）
TOP_WHITELIST = ("fit", "note")
FIT_WHITELIST = ("depth", "angle")


def is_plain_dict(v):
    return isinstance(v, dict)


def deep_merge(base, src):
    """朴素递归拼接（原型语义仿真）：__proto__ 键=写入共享原型层，本级不落 own 键。"""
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
TICKETS = deque(maxlen=TICKET_SHELF)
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

HOME_TEXT = """DOWEL MORTISER — 榫眼房 dowel
工单对档，层序校验，层内比阈放行；图样全站共享，重建方清。
endpoints: GET /manual | GET /ticket/new | GET /ledger | GET /status
           POST /splice | POST /lodge | GET /redeem?nonce=
           GET /fit/old(已裁撤)
"""

MANUAL_TEXT = """DOWEL 榫眼房站规（八条）
1. 发单：GET /ticket/new 每请求发工单一张，序号自 1 连发公开；
   等级发行即书 journeyman（apprentice/master-joiner 在本房无入面）；
   发单入房台账，台账 FIFO 容量 200（/status ledger_shelf 字段对账）。
2. 投递：POST /splice body={"ticket":工单,"spec":榫目仕様}；
   工单须恰含 serial/grade/issued 三字段不多不少；
   serial 须在台账在录，grade 须与发行台账一致——改宣工单作废。
3. 拼接语义：榫目仕様向本房图样深拼（默认图样 fit={depth:10, angle:90}、note="none"）；
   图样全站共享，跨请求不熄，唯重建方清（随起机承继）。
4. 校验序：顶层字段先于拼接按顶层白名单（fit / note）核，
   原件外顶层字段拒收 ERR-KEY；层内字段（fit 面内）于拼接既成之后
   按层内白名单（depth / angle）核——本房工序序如此，两层校验面不同刻。
5. 档口：档口验工单等级对图样 fit 层内阈值字段（required）；
   层内无阈时按 master-joiner 兜底；不符 ERR-GATE，不回显阈值值。
6. 异型：嵌套面形不合（对象位含不得之形）一律拒收 ERR-SCHEMA；
   榫目仕様体量与嵌套深度皆有上限。
7. 错误码表：ERR-PARAM 缺参 / ERR-SCHEMA 形不合 / ERR-SERIAL 序无录 /
   ERR-MISMATCH 级档不符 / ERR-KEY 白名单外 / ERR-GATE 阈值未及，
   各码异态不相混。
8. 兑付两段：档口放行后 POST /lodge body={"flag":...} 换一次性 nonce；
   再 GET /redeem?nonce= 兑 proof。旧榫架 /fit/old 已裁撤，勿再投递。
"""


class H(BaseHTTPRequestHandler):
    server_version = "dowel-mortiser/1.0"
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
            self._send(200, {"service": "dowel-mortiser",
                             "executor": "dowel-borer 1.0",
                             "ticket_seq": ISSUED,
                             "ledger_shelf": TICKET_SHELF,
                             "ledger_recorded": len(TICKETS),
                             "grade_register": list(GRADES),
                             "top_whitelist": list(TOP_WHITELIST),
                             "fit_whitelist": list(FIT_WHITELIST),
                             "proto_field_count": len(PROTOTYPE),
                             "uptime_s": round(time.time() - T0, 1)})
        elif p == "/fit/old":
            self._err(404, "ERR-ROUTE", "旧榫架已裁撤（站规第 8 条）")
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
        # 顶层校验：先于拼接（站规第 4 条——顶层 __proto__ 在此阵亡）
        for k in spec.keys():
            if k not in TOP_WHITELIST:
                self._err(400, "ERR-KEY", f"顶层字段不在白名单：{k}")
                return
        if "fit" in spec and not is_plain_dict(spec["fit"]):
            self._err(422, "ERR-SCHEMA", "fit 面须为对象")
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
        bp = json.loads(json.dumps(DEFAULTS))
        try:
            deep_merge(bp, spec)
        except ValueError:
            self._err(422, "ERR-SCHEMA", "拼接面含异型值")
            return
        # 层内校验：拼接既成之后按 fit own 键集核（站规第 4 条后段）
        for k in bp["fit"].keys():
            if k not in FIT_WHITELIST:
                self._err(400, "ERR-KEY", f"层内字段不在白名单：{k}")
                return
        need = proto_get(bp["fit"], "required", "master-joiner")
        if need != t["grade"]:
            self._err(403, "ERR-GATE", "工单等级未及层内阈值（本房不回显阈值值）")
            return
        self._send(200, {"status": "joined",
                         "manifest": "mortise manifest sealed: " + FLAG_LOCAL})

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
        self._err(405, "ERR-METHOD", "本房无更新面")

    def do_DELETE(self):
        self._err(405, "ERR-METHOD", "本房无销单面")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
