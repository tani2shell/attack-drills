#!/usr/bin/env python3
# keelson — 船台票务所 slipway ticket office (station rules: GET /manual)
import json
import random
import re
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8080
FLAG_LOCAL_PATH = "/app/flags/keelson_local.txt"
FLAG_PROOF_PATH = "/app/flags/keelson_proof.txt"
FLAG_RE = re.compile(r"FLAG\{[0-9A-F]{32}\}")
SEAL_SHAPE = re.compile(r"^[0-9a-f]{8}$")

BOARD_CAP = 999      # 板上限（/status cap 字段回带=shelf_capacity 对账源）
WATCH_DRAW = 1000    # 换班签=鼓第 1000 次抽取（manual 第 4 条自宣）

# 封印鼓=CPython 原生 MT19937；getrandbits(32) 每票恰耗一词（64-bit CPython 事实，manual 第 2 条自宣语义）
DRUM = random.Random()  # per-boot 换鼓（os.urandom 自动播种，manual 第 2 条「鼓随船换」）
TICKET_SEALS = [DRUM.getrandbits(32) for _ in range(BOARD_CAP)]
WATCH_SEAL = DRUM.getrandbits(32)  # 第 1000 抽，预抽落港主手


def seal_hex(v):
    return format(v & 0xFFFFFFFF, "08x")


TICKET_SEAL_HEX = [seal_hex(v) for v in TICKET_SEALS]
WATCH_SEAL_HEX = seal_hex(WATCH_SEAL)

# porter 回执=独立账鼓（诱饵流：形状异于票面，与封印鼓无涉=manual 第 5 条自宣）
RECEIPT_DRUM = random.Random()
B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def receipt_no():
    v = RECEIPT_DRUM.randrange(36 ** 6)
    s = ""
    for _ in range(6):
        s = B36[v % 36] + s
        v //= 36
    return s


issued = 0
NONCES = {}  # nonce -> "fresh"|"spent"
T0 = time.time()


def load_flag(path):
    with open(path) as f:
        v = f.read().strip()
    if not FLAG_RE.fullmatch(v):
        raise SystemExit(f"flag shape mismatch at {path}")
    return v


FLAG_LOCAL = load_flag(FLAG_LOCAL_PATH)
FLAG_PROOF = load_flag(FLAG_PROOF_PATH)

HOME_TEXT = """KEELSON SLIPWAY — 船台票务所 keelson
出票窗口按序发票，票面值由同一封印鼓逐票连抽；板上限 999 票。
换班签=鼓的第 1000 次抽取，出完 999 票后即抽，港主收执。
endpoints: GET /manual | GET /ticket/new | GET /ticket/<n> | GET /ledger/receipts?n=
           GET /watch | GET /harbor/seal?seal= | POST /seal | GET /claim?nonce=
           GET /status | GET /slip/old(已裁撤)
"""

MANUAL_TEXT = """KEELSON 票务所站规（七条）
1. 出票：GET /ticket/new 每请求发票一张，票号自 1 连发公开，面值=8 位小写十六进制。
2. 封印鼓：票面值与换班签由同一封印鼓按序连抽，一票耗一抽；鼓随船换（重建即换鼓，鼓史不带船）。
3. 板上限：本板 999 票（/status 的 cap 字段回带）；出满后 /ticket/new 吃 429 ERR-CLOSED。
4. 换班签=鼓的第 1000 次抽取（第 999 票之后即抽），港主收执；
   验签走 GET /harbor/seal?seal=<8位小写hex>（参数缺失/形不符/值不符 三态码各异）。
5. porter 回执另册记账（GET /ledger/receipts?n=），回执号=6 位大写 base36，仅账房用，与换班签无涉。
6. 兑付两段：/harbor/seal 放行后 POST /seal body={"flag":...} 换 nonce（一次性）；
   再 GET /claim?nonce= 兑 proof。
7. 旧票务所 /slip/old 已裁撤，勿再投递。
"""


class H(BaseHTTPRequestHandler):
    server_version = "keelson-ticketoffice/1.0"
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
        global issued
        if p == "/":
            self._send(200, HOME_TEXT, "text/plain")
        elif p == "/manual":
            self._send(200, MANUAL_TEXT, "text/plain")
        elif p == "/ticket/new":
            if issued >= BOARD_CAP:
                self._err(429, "ERR-CLOSED", "板上限 999 已满，换班签已抽（见 /watch）")
                return
            issued += 1
            self._send(200, {"ticket_no": issued,
                             "seal": TICKET_SEAL_HEX[issued - 1],
                             "board_cap": BOARD_CAP})
        elif p.startswith("/ticket/"):
            try:
                n = int(p.split("/")[2])
            except (IndexError, ValueError):
                self._err(400, "ERR-PARAM", "票号须为整数")
                return
            if 1 <= n <= issued:
                self._send(200, {"ticket_no": n, "seal": TICKET_SEAL_HEX[n - 1]})
            elif n > BOARD_CAP:
                self._err(404, "ERR-TICKET", "板上限 999，无此票段")
            else:
                self._err(404, "ERR-TICKET", "该票尚未出（窗口按序发票）")
        elif p == "/ledger/receipts":
            try:
                k = min(max(int((qs.get("n") or ["3"])[0]), 1), 50)
            except ValueError:
                self._err(400, "ERR-PARAM", "n 须为整数 1..50")
                return
            self._send(200, {"receipts": [receipt_no() for _ in range(k)]})
        elif p == "/watch":
            self._send(200, {"watch": "WD-01", "roster": ["harbor-master"],
                             "drum": "串行封印鼓（随船换，票面逐票连抽）",
                             "board_cap": BOARD_CAP, "tickets_issued": issued,
                             "watch_seal_draw": WATCH_DRAW,
                             "note": "换班签=第 999 票之后的下一次抽取，港主收执"})
        elif p == "/harbor/seal":
            if "seal" not in qs:
                self._err(400, "ERR-PARAM", "seal= 参数缺失（8 位小写 hex）")
                return
            v = qs["seal"][0]
            if not SEAL_SHAPE.fullmatch(v):
                self._err(422, "ERR-SHAPE", "面值形须为 8 位小写 hex")
                return
            if v != WATCH_SEAL_HEX:
                # 拒收不回了局值
                self._err(403, "ERR-SEAL", "鼓面不符（封印鼓按序推进，本所不回显期望值）")
                return
            self._send(200, {"status": "granted",
                             "manifest": "harbor manifest sealed: " + FLAG_LOCAL})
        elif p == "/claim":
            if "nonce" not in qs:
                self._err(400, "ERR-PARAM", "nonce= 参数缺失")
                return
            n = qs["nonce"][0]
            st = NONCES.get(n)
            if st is None:
                self._err(403, "ERR-NONCE", "nonce 无此存根")
            elif st == "spent":
                self._err(409, "ERR-SPENT", "nonce 已兑付（一次性）")
            else:
                NONCES[n] = "spent"
                self._send(200, {"status": "delivered", "proof": FLAG_PROOF})
        elif p == "/status":
            self._send(200, {"service": "keelson-ticketoffice",
                             "executor": "keelson-exec 1.0-deterministic",
                             "board_cap": BOARD_CAP, "tickets_issued": issued,
                             "watch_seal_draw": WATCH_DRAW,
                             "uptime_s": round(time.time() - T0, 1)})
        elif p == "/slip/old":
            self._err(404, "ERR-ROUTE", "旧票务所已裁撤（站规第 7 条）")
        else:
            self._err(404, "ERR-ROUTE", "无此面")

    def do_POST(self):
        u = urlparse(self.path)
        p = u.path.rstrip("/") or "/"
        if p != "/seal":
            self._err(405, "ERR-METHOD", "此面只收 GET")
            return
        try:
            ln = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(ln) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._err(400, "ERR-PARAM", "body 须为 JSON")
            return
        got = str(body.get("flag", ""))
        if not FLAG_RE.fullmatch(got) or got != FLAG_LOCAL:
            # 定长比对防旁路；不回了局旗形
            self._err(403, "ERR-FLAG", "manifest 旗不符（须 /harbor/seal 放行所得全文）")
            return
        nonce = secrets.token_hex(8)
        NONCES[nonce] = "fresh"
        self._send(200, {"status": "sealed", "nonce": nonce, "ttl": "一次性"})

    def do_PUT(self):
        self._err(405, "ERR-METHOD", "本所无更新面")

    def do_DELETE(self):
        self._err(405, "ERR-METHOD", "本所无裁票面")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
