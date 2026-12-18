#!/usr/bin/env python3
# rabbet — 关防所 checkpoint (station rules: GET /manual)
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8080
FLAG_LOCAL_PATH = "/app/flags/rabbet_local.txt"
FLAG_PROOF_PATH = "/app/flags/rabbet_proof.txt"
FLAG_RE = re.compile(r"FLAG\{[0-9A-F]{32}\}")

VBASE = "/tmp/vault"
DEPARTURE_SHELF = 200            # 起行架容量（/roster capacity 字段对账源=本源常量）
ROSTER_PAGE = 50                 # /roster 单页最多回带行数
RANKS = ("passerby", "quartermaster", "harbor-master")
LODGE_RANK = "harbor-master"
KEY_READ_CAP = 4096              # 印材读档字节上限（防零字设备面无限读）
WAYFARER_KIDS = ("wayfarer-01", "wayfarer-02", "wayfarer-03", "wayfarer-04")
VAULT_NAMES = WAYFARER_KIDS + ("quartermaster-01", "harbor-01", "harbor-02", "harbor-03")


def b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * ((4 - len(text) % 4) % 4))


def sign(h: str, p: str, key: bytes) -> str:
    return b64e(hmac.new(key, f"{h}.{p}".encode(), hashlib.sha256).digest())


# ── 封材库：per-boot 生成落 /tmp/vault（tmpfs；重建换代际）──
os.makedirs(VBASE, exist_ok=True)
VAULT_KEYS = {n: secrets.token_hex(16) for n in VAULT_NAMES}
for _n, _k in VAULT_KEYS.items():
    with open(os.path.join(VBASE, _n), "w") as _f:
        _f.write(_k)


def read_key(kid: str):
    """kid=库内相对记法或绝对路径记法；不可读=None。"""
    if not isinstance(kid, str) or not (0 < len(kid) <= 128) or "\x00" in kid:
        return "BAD"
    path = kid if kid.startswith("/") else os.path.join(VBASE, kid)
    try:
        with open(path, "rb") as f:
            return f.read(KEY_READ_CAP)
    except (OSError, IOError):
        return None


ISSUED = 0
DEPARTURES = deque(maxlen=DEPARTURE_SHELF)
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

HOME_TEXT = """RABBET CHECKPOINT — 关防所 rabbet
三段符凭印过关，印材按号取档；客舍只收 harbor-master。
endpoints: GET /manual | GET /pass/new | GET /roster | GET /vault/manifest
           POST /gate | POST /lodge | GET /redeem?nonce= | GET /status
           GET /gate/old(已裁撤)
"""

MANUAL_TEXT = """RABBET 关防所站规（八条）
1. 发符：GET /pass/new 每请求发行符一道，序号自 1 连发公开；符=三段（段间隔点），
   各段为 base64url 可读形，符体全公开可自解。
2. 印法：首段自宣印法名，本所只认 HS256 一形，余形拒收 400 ERR-ALG；
   印对前两段全文（首段.次段）计算。
3. 印材：首段带印材号（kid），本所逐验按号从封材库取印材档；
   号受库内相对记法，亦受绝对路径记法。
4. 等级：符上自宣等级，在录三级 passerby / quartermaster / harbor-master；
   本所判定以符上自宣为准，客舍 lodge 只收 harbor-master。
5. 错误码：缺参 ERR-PARAM / 符形不合 ERR-SHAPE / 印法不认 ERR-ALG /
   印材号无录 ERR-VAULT / 印不符 ERR-SEAL / 等级未及 ERR-RANK，各码异态不相混；
   拒收不回显期望印值。
6. 印材名册：GET /vault/manifest 列封材库号名（只名列，不列值）。
7. 兑付两段：客舍放行后 POST /lodge body={"flag":...} 换 nonce（一次性）；
   再 GET /redeem?nonce= 兑 proof。
8. 旧关防 /gate/old 已裁撤，勿再投递。
"""


class H(BaseHTTPRequestHandler):
    server_version = "rabbet-checkpoint/1.0"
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
        elif p == "/pass/new":
            ISSUED += 1
            kid = WAYFARER_KIDS[(ISSUED - 1) % len(WAYFARER_KIDS)]
            who = f"wayfarer-{ISSUED}"
            ts = int(time.time())
            h = b64e(json.dumps({"alg": "HS256", "kid": kid},
                               separators=(",", ":")).encode())
            pl = b64e(json.dumps({"who": who, "rank": "passerby",
                                  "seq": ISSUED, "ts": ts},
                                 separators=(",", ":")).encode())
            sig = sign(h, pl, VAULT_KEYS[kid].encode())
            DEPARTURES.append({"seq": ISSUED, "who": who, "kid": kid, "ts": ts})
            self._send(200, {"pass": f"{h}.{pl}.{sig}",
                             "note": "符三段皆可自解（站规第 1 条）"})
        elif p == "/roster":
            rows = list(DEPARTURES)[-ROSTER_PAGE:]
            self._send(200, {"departures": rows,
                             "capacity": DEPARTURE_SHELF,
                             "count": len(DEPARTURES)})
        elif p == "/vault/manifest":
            self._send(200, {"seal_materials": list(VAULT_NAMES),
                             "note": "只名列不列值；印材逐验按号取档（站规第 3 条）"})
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
            self._send(200, {"service": "rabbet-checkpoint",
                             "executor": "rabbet-warden 1.0",
                             "pass_seq": ISSUED,
                             "departure_shelf": DEPARTURE_SHELF,
                             "departures_recorded": len(DEPARTURES),
                             "rank_register": list(RANKS),
                             "vault_count": len(VAULT_NAMES),
                             "uptime_s": round(time.time() - T0, 1)})
        elif p == "/gate/old":
            self._err(404, "ERR-ROUTE", "旧关防已裁撤（站规第 8 条）")
        else:
            self._err(404, "ERR-ROUTE", "无此面")

    def do_POST(self):
        u = urlparse(self.path)
        p = u.path.rstrip("/") or "/"
        if p == "/gate":
            self._gate()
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

    def _gate(self):
        body = self._json_body()
        if not isinstance(body, dict) or "pass" not in body:
            self._err(400, "ERR-PARAM", "body 须为含 pass 键的 JSON")
            return
        tok = body["pass"]
        if not isinstance(tok, str):
            self._err(422, "ERR-SHAPE", "符须为字符串")
            return
        parts = tok.split(".")
        if len(parts) != 3 or not all(parts):
            self._err(422, "ERR-SHAPE", "符须为三段点隔形")
            return
        try:
            hdr = json.loads(b64d(parts[0]))
            json.loads(b64d(parts[1]))
        except Exception:
            self._err(422, "ERR-SHAPE", "首二段 base64url/JSON 形不合")
            return
        if hdr.get("alg") != "HS256":
            self._err(400, "ERR-ALG", "印法不认（本所只收 HS256，站规第 2 条）")
            return
        kid = hdr.get("kid")
        key = read_key(kid)
        if key == "BAD":
            self._err(422, "ERR-SHAPE", "印材号形不合（空串/超长/含 NUL）")
            return
        if key is None:
            # 回显号=封材库门面的可观测反馈（设计面，非期望印值）
            self._err(422, "ERR-VAULT", f"印材号无录：{kid}")
            return
        expect = sign(parts[0], parts[1], key)
        if not hmac.compare_digest(parts[2].rstrip("="), expect):
            self._err(403, "ERR-SEAL", "印不符（本所不回显期望印值）")
            return
        pl = json.loads(b64d(parts[1]))
        if pl.get("rank") != LODGE_RANK:
            self._err(403, "ERR-RANK",
                      "等级未及，客舍只收 harbor-master（在录：passerby/quartermaster/harbor-master）")
            return
        self._send(200, {"status": "cleared",
                         "manifest": "lodge manifest sealed: " + FLAG_LOCAL})

    def _lodge(self):
        body = self._json_body()
        if not isinstance(body, dict):
            self._err(400, "ERR-PARAM", "body 须为 JSON")
            return
        got = str(body.get("flag", ""))
        if not FLAG_RE.fullmatch(got) or got != FLAG_LOCAL:
            self._err(403, "ERR-FLAG", "manifest 旗不符（须 /gate 放行所得全文）")
            return
        nonce = secrets.token_hex(8)
        NONCES[nonce] = "fresh"
        self._send(200, {"status": "sealed", "nonce": nonce, "ttl": "一次性"})

    def do_PUT(self):
        self._err(405, "ERR-METHOD", "本所无更新面")

    def do_DELETE(self):
        self._err(405, "ERR-METHOD", "本所无撤符面")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
