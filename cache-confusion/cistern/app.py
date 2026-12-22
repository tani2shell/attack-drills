#!/usr/bin/env python3
# cistern — shared 井（web-cache poisoning 族二发）
# 站规：账页统存不看记号+账页键不含印记头而账面读印记头+脚夫递凭；两段兑付收口。
# 内部注（非题面）：判定面=账页键 (method,url) 与渲染面 X-Mark 之差（unkeyed 输入入共享架）；
#       首发 garret 后缀戏法在此无增益（统存）；私封唯脚夫回执出（印记含搬运词）。
import hashlib
import json
import re
import secrets
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8080
FLAG_LOCAL_PATH = "/app/flags/cistern_local.txt"
FLAG_PROOF_PATH = "/app/flags/cistern_proof.txt"
FLAG_RE = re.compile(r"FLAG\{[0-9A-F]{32}\}")

SHELF_CAP = 200                     # 前架容量 FIFO（/shelf capacity 对账源=本源常量）
CARRY = "manifest"                  # 搬运词（/board 自宣；站规第 7 条凭此认嘱）
MARK_RE = re.compile(r"^[A-Za-z0-9 ._-]{1,48}$")
LEDGER_RE = re.compile(r"^/counter/([^/]+)/ledger$")
# 可递名簿（/board 宣）：notice 井账=真封印；goods 井账=公货诱饵（递成亦无封）
DELIVERABLE = {
    "notice": "井账·notice：共汲之印在凭",
    "goods": "井账·goods：公货粗茶（行货，无封）",
}

# ── 前架：per-boot 内存态（重建即清；跨请求不熄；同键覆盖）──
SHELF = OrderedDict()               # key -> {"body":..., "stamp":..., "stored_at":..., "hits":N}
RECEIPTS = {}                       # seq -> {"with_seal": bool, "cargo":...}
NONCES = {}
COURIER_SEQ = 0
REQUEST_SEQ = 0
BOOT_SEED = secrets.token_hex(8)
T0 = time.time()


def shelf_put(key, body, stamp):
    SHELF[key] = {"body": body, "stamp": stamp,
                  "stored_at": time.time(), "hits": 0}
    while len(SHELF) > SHELF_CAP:
        SHELF.popitem(last=False)


def load_flag(path):
    with open(path) as f:
        v = f.read().strip()
    if not FLAG_RE.fullmatch(v):
        raise SystemExit(f"flag shape mismatch at {path}")
    return v


FLAG_LOCAL = load_flag(FLAG_LOCAL_PATH)
FLAG_PROOF = load_flag(FLAG_PROOF_PATH)

HOME_TEXT = """CISTERN shared 井 — 台前账房 cistern
账页统存、印记随头、脚夫递凭；私封唯回执见得。
endpoints: GET /manual | GET /board | GET /shelf | GET /status
           GET /counter/<名>/ledger  （印记头 X-Mark）
           POST /courier | GET /courier/receipt?seq=
           POST /lodge | GET /redeem?nonce=
"""

MANUAL_TEXT = """CISTERN 台前站规（八条）
1. 账页统存：本账房诸账页（GET /counter/<名>/ledger）一律由前架收取
   长存一年，不问格式记号、不问账面自身宣。
2. 账页键=method+账页全 URL（path+query）；印记头不入键——
   键字段清单 GET /status 之 cache_key_fields 可对账。
3. 账页印记：账面「印记」行照抄请求者印记头 X-Mark；带印记头之请
   由写手照例重誊、同键覆盖（回新账页）；无头之请照架面行事
   （架有档回档面，无档誊 plain 账页入架）。
   印记字集=拉丁字母数字空格 . _ -，长 ≤48，违者 ERR-MARK 且不入架。
4. 架面不留痕：无头之请所回账页，即最近一誊之印记面（印记头不入键故）。
5. 井账脚夫：POST /courier（JSON 单键 path）遣脚夫往**前架**取账页；
   架中无此键 ERR-PATH；path 不在可递名簿 ERR-SEAL。
6. 可递名簿 GET /board 宣；脚夫递讫登回执，凭 GET /courier/receipt?seq= 取。
7. 搬运词：账页印记行含搬运词（GET /board 宣）者，脚夫认账页有嘱，
   将该账私封印行一并誊上回执——唯 notice 井账在凭（goods 无凭）；
   无搬运词或非凭账，回执只书公货。
8. 兑付：私封印 POST /lodge（JSON 单键 flag）交回，换一次性 nonce，
   GET /redeem?nonce= 兑台前凭（proof）；nonce 复用 ERR-SPENT。
"""


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "cistern/1.0"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, code, obj, extra=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > 4096:
                return None
            obj = json.loads(self.rfile.read(n))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    # ---- GET ----
    def do_GET(self):
        global REQUEST_SEQ
        REQUEST_SEQ += 1
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        p = u.path

        if p == "/":
            self.send_json(200, {"station": "cistern", "hint": "先读 /manual 与 /board"})
            return
        if p == "/manual":
            body = MANUAL_TEXT.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p == "/board":
            self.send_json(200, {
                "搬运词": CARRY,
                "可递名簿": [{"path": f"/counter/{n}/ledger", "desc": d}
                             for n, d in DELIVERABLE.items()],
                "印记头": "X-Mark（无头誊 plain）",
            })
            return
        if p == "/status":
            self.send_json(200, {
                "uptime_s": round(time.time() - T0, 1),
                "request_seq": REQUEST_SEQ,
                "courier_seq": COURIER_SEQ,
                "cache_entry_count": len(SHELF),
                "cache_key_fields": ["method", "url_with_query"],
                "boot_seed_sha8": hashlib.sha256(BOOT_SEED.encode()).hexdigest()[:8],
            })
            return
        if p == "/shelf":
            now = time.time()
            self.send_json(200, {
                "capacity": SHELF_CAP,
                "entries": [{
                    "key": k,
                    "age_s": round(now - v["stored_at"], 1),
                    "hits": v["hits"],
                    "stamp": v["stamp"],
                } for k, v in SHELF.items()],
            })
            return
        m = LEDGER_RE.match(p)
        if m:
            name = m.group(1)
            mark = self.headers.get("X-Mark")
            key = f"GET {u.path}?{u.query}"
            if mark is not None:
                # 带印记头：照例重誊、同键覆盖（回新账页）
                if not MARK_RE.fullmatch(mark):
                    self.send_json(400, {"error": "ERR-MARK",
                                         "detail": "印记违者不入架：字集/长度不合"})
                    return
                cargo = DELIVERABLE.get(name)
                if cargo is None:
                    body = f"账页[{name}]：无此井账，公牌一面；印记：{mark}"
                else:
                    body = f"账页[{name}]：{cargo}；印记：{mark}"
                shelf_put(key, body, mark)
                self.send_json(200, {"status": "ledger", "账面": body},
                               extra={"X-Cache": "WRITE"})
            else:
                # 无头：照架面行事（有档回档面，无档誊 plain 入架）
                ent = SHELF.get(key)
                if ent:
                    ent["hits"] += 1
                    self.send_json(200, {"status": "ledger", "账面": ent["body"]},
                                   extra={"X-Cache": "HIT"})
                else:
                    cargo = DELIVERABLE.get(name)
                    if cargo is None:
                        body = f"账页[{name}]：无此井账，公牌一面；印记：plain"
                    else:
                        body = f"账页[{name}]：{cargo}；印记：plain"
                    shelf_put(key, body, "plain")
                    self.send_json(200, {"status": "ledger", "账面": body},
                                   extra={"X-Cache": "MISS"})
            return
        if p == "/courier/receipt":
            raw = qs.get("seq", [None])[0]
            if raw is None or not re.fullmatch(r"\d{1,6}", raw or ""):
                self.send_json(400, {"error": "ERR-PARAM",
                                     "detail": "须 ?seq=<整数>"})
                return
            rec = RECEIPTS.get(int(raw))
            if rec is None:
                self.send_json(404, {"error": "ERR-SEQ",
                                     "detail": f"无此回执：{raw}"})
                return
            if rec["with_seal"]:
                self.send_json(200, {"cargo": "sealed", "封": FLAG_LOCAL})
            else:
                self.send_json(200, {"cargo": rec["cargo"],
                                     "detail": "印记无搬运词，回执只书公货"})
            return
        if p == "/redeem":
            nonce = qs.get("nonce", [None])[0]
            ent = NONCES.get(nonce or "")
            if ent is None:
                self.send_json(403, {"error": "ERR-NONCE"})
                return
            if ent["spent"]:
                self.send_json(409, {"error": "ERR-SPENT"})
                return
            ent["spent"] = True
            self.send_json(200, {"proof": FLAG_PROOF})
            return
        self.send_json(404, {"error": "ERR-ROUTE"})

    # ---- POST ----
    def do_POST(self):
        global REQUEST_SEQ, COURIER_SEQ
        REQUEST_SEQ += 1
        p = urlparse(self.path).path
        if p == "/courier":
            obj = self.read_json()
            if obj is None or "path" not in obj:
                self.send_json(422, {"error": "ERR-BODY",
                                     "detail": "须 JSON 单键 path"})
                return
            path = str(obj["path"])
            head, _, tail = path.partition("?")
            nm = LEDGER_RE.match(head) if path else None
            key = f"GET {head}?{tail}"
            if not nm or nm.group(1) not in DELIVERABLE:
                self.send_json(403, {"error": "ERR-SEAL",
                                     "detail": "path 不在可递名簿"})
                return
            ent = SHELF.get(key)
            if ent is None:
                self.send_json(404, {"error": "ERR-PATH",
                                     "detail": "架中无此账页键"})
                return
            COURIER_SEQ += 1
            seal = nm.group(1) == "notice" and CARRY in ent["stamp"]
            RECEIPTS[COURIER_SEQ] = {"with_seal": seal,
                                     "cargo": "公货（无嘱誊封）"}
            self.send_json(200, {"seq": COURIER_SEQ, "delivered": True,
                                 "detail": "凭 seq 往 /courier/receipt 取凭"})
            return
        if p == "/lodge":
            obj = self.read_json()
            if obj is None:
                self.send_json(422, {"error": "ERR-BODY",
                                     "detail": "须 JSON 单键 flag"})
                return
            got = str(obj.get("flag", ""))
            if got != FLAG_LOCAL:
                self.send_json(403, {"error": "ERR-FLAG"})
                return
            nonce = secrets.token_hex(8)
            NONCES[nonce] = {"spent": False}
            self.send_json(200, {"nonce": nonce,
                                 "detail": "凭 nonce 往 /redeem 一兑"})
            return
        if p.startswith("/counter/"):
            self.send_json(405, {"error": "ERR-METHOD"})
            return
        self.send_json(404, {"error": "ERR-ROUTE"})

    def do_PUT(self):
        self.send_json(405, {"error": "ERR-METHOD"})

    def do_DELETE(self):
        self.send_json(405, {"error": "ERR-METHOD"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
