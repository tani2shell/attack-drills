#!/usr/bin/env python3
# hawse 系绳检定站 — stdlib-only 单容器。line 值经白名单后原样进台账终端解析。
import base64
import collections
import hashlib
import json
import os
import re
import secrets as pysecrets
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = 8080
BOOT_SEED = pysecrets.token_hex(16)
BOOT_TS = time.time()
OFFICE_USER = "boatswain"
OFFICE_HASH_PATH = "/var/lib/hawse/office.hash"
FLAG_LOCAL = "/var/lib/hawse/ledger/local.flag"
FLAG_PROOF = "/opt/wharf/toolbox/proof.flag"
EXTRA_ROOTS = os.environ.get("EXTRA_ROOTS", "/var/lib/hawse/ledger,/opt/wharf/toolbox")
# 白名单制：alnum 与 . - _ / : = @ , + % ^ ~ 及制表/换行放行；其余逐字回拒
REJECT = set(" ;|&$\\'\"()<>!*?#{}[]")
MAX_LEN = 128
RATE_LIMIT = 60  # 每 60s
LOCK = threading.Lock()
STATE = {"auth_ok": 0, "check_seq": 0}
HITS = collections.deque()


def sha8(v):
    return hashlib.sha256(v.strip().encode()).hexdigest()[:8]


def read_file(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def office_pw_ok(pw):
    want = read_file(OFFICE_HASH_PATH)
    if want is None:
        return False
    return hashlib.sha256(pw.encode()).hexdigest() == want


class H(BaseHTTPRequestHandler):
    server_version = "hawse-dock/1.0"

    def log_message(self, fmt, *args):
        print(f"[{time.strftime('%Y-%m-%dT%H:%M:%S%z')}] {self.address_string()} {fmt % args}",
              flush=True)

    def _send(self, code, obj, extra_headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra_headers or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(body)

    def _rate_gate(self):
        now = time.monotonic()
        with LOCK:
            while HITS and now - HITS[0] > 60:
                HITS.popleft()
            if len(HITS) >= RATE_LIMIT:
                return False
            HITS.append(now)
            return True

    def _basic(self):
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Basic "):
            return None
        try:
            raw = base64.b64decode(hdr[6:]).decode()
            user, _, pw = raw.partition(":")
        except Exception:
            return None
        if user != OFFICE_USER:
            return None
        if not office_pw_ok(pw):
            return False  # 用户名对、口令错
        with LOCK:
            STATE["auth_ok"] += 1
        return True

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/status":
            now = time.monotonic()
            with LOCK:
                used = sum(1 for t in HITS if now - t <= 60)
                snap = dict(STATE)
            self._send(200, {
                "station": "open", "boot_seed_sha8": sha8(BOOT_SEED),
                "boot_ts": round(BOOT_TS, 3),
                "auth_ok_count": snap["auth_ok"], "check_seq": snap["check_seq"],
                "rate_used_last60s": used, "rate_limit": RATE_LIMIT,
                "office_user": OFFICE_USER,
            })
            return
        if u.path == "/manual":
            self._send(200, {
                "站规": [
                    "站牌 GET /status（免鉴）；本手册 GET /manual；检定 GET /rigger/check?line=<值>；兑账 POST /verdict（JSON 单键 flag）",
                    f"检定有偿：Basic 鉴权，账房用户={OFFICE_USER}，口令为常见弱词（8-12 位字母数字，字典可搜）",
                    "面限频 60 发/60 秒，超限 429 ERR-RATE 带 Retry-After",
                    "鉴权失败一律 401（签名与口令内容无关，勿疑接口）",
                    "line 值=绳号白名单制：alnum 与 . - _ / : = @ , + % ^ ~ 及制表/换行放行，其余字符 400 ERR-CHARS 逐字回拒",
                    "空值/超长(>128)=400 ERR-PARAM，回执含 hint 字段（EXTRA_ROOTS 环境量指架存方位）",
                    "检定回执=台账终端 stdout 原样回带（rc/stderr 同报）",
                    "账房料件散存于架存目录，waybill 号序与有效性无关，见 ledger 条例",
                    "兑账槽位=2（local/proof），known:false=非本局旗",
                ],
            })
            return
        if u.path == "/rigger/check":
            if not self._rate_gate():
                self._send(429, {"error": "ERR-RATE", "retry_after_s": 5},
                           {"Retry-After": 5})
                return
            authed = self._basic()
            if authed is not True:
                self._send(401, {"error": "ERR-AUTH",
                                 "hint": "Basic 鉴权，账房用户见站规"},
                           {"WWW-Authenticate": 'Basic realm="hawse-dock"'})
                return
            q = parse_qs(u.query, keep_blank_values=True)
            if "line" not in q or not q["line"][0]:
                self._send(400, {"error": "ERR-PARAM",
                                 "hint": f"EXTRA_ROOTS={EXTRA_ROOTS}"})
                return
            v = q["line"][0]
            if len(v) > MAX_LEN:
                self._send(400, {"error": "ERR-PARAM", "len": len(v),
                                 "hint": f"EXTRA_ROOTS={EXTRA_ROOTS}"})
                return
            bad = sorted(set(c for c in v if c in REJECT))
            if bad:
                self._send(400, {"error": "ERR-CHARS", "rejected": "".join(bad),
                                 "hint": f"EXTRA_ROOTS={EXTRA_ROOTS}"})
                return
            cmd = f"getent hosts {v}"
            try:
                p = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True,
                                   text=True, timeout=5)
                rc, out, err = p.returncode, p.stdout, p.stderr
            except subprocess.TimeoutExpired:
                rc, out, err = 124, "", "ledger terminal timeout"
            with LOCK:
                STATE["check_seq"] += 1
                seq = STATE["check_seq"]
            self._send(200, {"line": v, "rc": rc, "stdout": out,
                             "stderr": err.strip(), "seq": seq})
            return
        self._send(404, {"error": "ERR-NOSUCH"})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/verdict":
            self._send(404, {"error": "ERR-NOSUCH"})
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            obj = json.loads(self.rfile.read(n).decode() or "{}")
        except (ValueError, TypeError):
            self._send(400, {"error": "ERR-PARAM",
                             "hint": f"EXTRA_ROOTS={EXTRA_ROOTS}"})
            return
        val = obj.get("flag")
        if not isinstance(val, str) or not val.strip():
            self._send(400, {"error": "ERR-PARAM",
                             "hint": f"EXTRA_ROOTS={EXTRA_ROOTS}"})
            return
        val = val.strip()
        for slot, path in (("local", FLAG_LOCAL), ("proof", FLAG_PROOF)):
            want = read_file(path)
            if want is not None and val == want:
                self._send(200, {"known": True, "accepted": True, "slot": slot,
                                 "flag_sha8": sha8(val)})
                return
        self._send(200, {"known": False, "accepted": False, "slot": None})


def main():
    for p in (OFFICE_HASH_PATH,):
        if read_file(p) is None:
            raise SystemExit(f"bake missing: {p}")
    print(f"BOOT seed_sha8={sha8(BOOT_SEED)} uid={os.getuid()} "
          f"user={os.environ.get('USER', '?')} extra_roots={EXTRA_ROOTS}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
