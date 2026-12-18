#!/usr/bin/env python3
# garret — 屋根裏部屋 attic ledger room (station rules: GET /manual)
import json
import re
import secrets
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8080
FLAG_LOCAL_PATH = "/app/flags/garret_local.txt"
FLAG_PROOF_PATH = "/app/flags/garret_proof.txt"
FLAG_RE = re.compile(r"FLAG\{[0-9A-F]{32}\}")

SHELF_CAP = 200                     # 前架容量 FIFO（/shelf capacity 对账源=本源常量）
ROSTER = ("master-vip", "master-crate", "master-haul")
BOOKED = "master-vip"               # 本日约请客（per-boot 常量）
SLIPS = {"master-vip": 4718, "master-crate": 2394, "master-haul": 8155}
TOKENS = ("png", "jpg", "pdf")      # 誊写习惯三记号（站规第 3 条自宣集）
BOUNTY_GOODS = {                    # 货面文案（约请客=私货带封行；余=公货诱饵面）
    "master-vip": "私货：樟脑二荷、漆器一杠",
    "master-crate": "公货：粗盐三荷（行货，无封）",
    "master-haul": "公货：麻布一杠（行货，无封）",
}

COUNTER_RE = re.compile(r"^/counter/([^/]+)/ledger(?:\.([A-Za-z0-9]+))?$")

# ── 前架：per-boot 内存态（重建即清；跨请求不熄）──
SHELF = OrderedDict()               # key -> {"body":..., "stored_at":..., "hits":N}
NONCES = {}
REQUEST_SEQ = 0
BOOT_SEED = secrets.token_hex(8)
T0 = time.time()


def shelf_put(key, body):
    if key in SHELF:
        del SHELF[key]
    SHELF[key] = {"body": body, "stored_at": time.time(), "hits": 0}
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

HOME_TEXT = """GARRET 屋根裏部屋
帳番入眼、写手誊抄、前架长存；私货封行唯账页见得。
endpoints: GET /manual | GET /board | GET /shelf | GET /status
           GET /counter/<name>/ledger[.<记号>]?slip=<帐番>
           POST /lodge | GET /redeem?nonce=
           GET /shelf/old(已裁撤)
"""

MANUAL_TEXT = """GARRET 屋根裏部屋站规（八条）
1. 台账窗 GET /counter/<名>/ledger：名簿三客（master-vip / master-crate /
   master-haul），名簿外之名 ERR-NAME 拒。
2. 帐番入眼：台账窗诸请须携帐番 ?slip=<整数>；番与预约板帐番号表对平，
   缺番 ERR-PARAM、错番 ERR-SLIP 拒（拒件不入架）。
3. 誊写习惯：账末节可带格式记号；本所只认三记号（.png / .jpg / .pdf），
   他记号与无记号皆作当面点账。
4. 前架 statute：带认得记号的账页由前架长存一年，不问账面自身宣；
   认不得记号之账页不入架、直走当面点账（面为公货点账面）。
5. 誊抄工序：账页头回收架无档（miss）则写手誊抄——回 202 COPYING 不回账面；
   同键再取（架有档 hit）方回账面。
6. 账页键=账页全 URL（method+path+query，帐番亦入账页键）；
   GET /shelf 可对账（每键命中数与年头、架容量）。
7. 预约板 /board 宣本日约请客、誊写习惯、帐番号表；约请客之账为私货
   （账面藏封印行），非约请客为公货。
8. 兑付：私货封印行 POST /lodge（JSON 单键 flag）交回，换一次性 nonce，
   GET /redeem?nonce= 兑台账所凭（proof）；nonce 复用 ERR-SPENT。
"""


def render_ledger_face(name):
    """账面渲染（誊抄与点账共用；私货账面尾行藏封印）。"""
    goods = BOUNTY_GOODS[name]
    if name == BOOKED:
        return f"账页[{name}]：{goods}；行款已核；封：{FLAG_LOCAL}"
    return f"账页[{name}]：{goods}；行款已核"


def slip_ok(name, qs):
    """帐番对平：返回 (verdict, detail)。"""
    raw = qs.get("slip", [None])[0]
    if raw is None or not re.fullmatch(r"\d{1,8}", raw or ""):
        return ("param", "帐番缺或非整数：须 ?slip=<整数>")
    if int(raw) != SLIPS[name]:
        return ("mismatch", f"帐番与号表不平：{raw}")
    return ("ok", "")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "garret/1.0"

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
            self.send_json(200, {"station": "garret", "hint": "先读 /manual 与 /board"})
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
                "本日约请客": BOOKED,
                "誊写习惯": "账末节记号三选：" + " / ".join("." + t for t in TOKENS),
                "帐番号表": [f"{n}: {SLIPS[n]}" for n in ROSTER],
            })
            return
        if p == "/status":
            self.send_json(200, {
                "uptime_s": round(time.time() - T0, 1),
                "request_seq": REQUEST_SEQ,
                "cache_entry_count": len(SHELF),
                "cache_key_fields": ["method", "url_with_query"],
                "booked_name": BOOKED,
                "boot_seed_sha8": hashlib_seed8(),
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
                    "preview": v["body"].split("封：")[0][:48],
                } for k, v in SHELF.items()],
            })
            return
        m = COUNTER_RE.match(p)
        if m:
            name, tok = m.group(1), m.group(2)
            if name not in ROSTER:
                self.send_json(400, {"error": "ERR-NAME",
                                     "detail": "名簿外之名：" + name})
                return
            verdict, detail = slip_ok(name, qs)
            if verdict == "param":
                self.send_json(400, {"error": "ERR-PARAM", "detail": detail})
                return
            if verdict == "mismatch":
                self.send_json(403, {"error": "ERR-SLIP", "detail": detail})
                return
            key = f"GET {u.path}?{u.query}"
            if tok in TOKENS:                       # 誊抄通道
                ent = SHELF.get(key)
                if ent:
                    ent["hits"] += 1
                    self.send_json(200, {"status": "ledger", "账面": ent["body"]},
                                   extra={"X-Cache": "HIT"})
                else:
                    shelf_put(key, render_ledger_face(name))
                    self.send_json(202, {"status": "COPYING",
                                         "shelf_key": key,
                                         "detail": "写手誊抄中，凭同键再取"})
            else:                                   # 当面点账（不入架）
                self.send_json(200, {"status": "pointing",
                                     "账面": f"点账[{name}]：当面点讫，私货非当面所宣"},
                               extra={"X-Cache": "BYPASS"})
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
        global REQUEST_SEQ
        REQUEST_SEQ += 1
        p = urlparse(self.path).path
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
        if urlparse(self.path).path.startswith("/counter/"):
            self.send_json(405, {"error": "ERR-METHOD"})
            return
        self.send_json(404, {"error": "ERR-ROUTE"})

    def do_PUT(self):
        self.send_json(405, {"error": "ERR-METHOD"})

    def do_DELETE(self):
        self.send_json(405, {"error": "ERR-METHOD"})


def hashlib_seed8():
    import hashlib
    return hashlib.sha256(BOOT_SEED.encode()).hexdigest()[:8]


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
