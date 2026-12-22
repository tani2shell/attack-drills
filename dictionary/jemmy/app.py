#!/usr/bin/env python3
# jemmy 旧货铺 — stdlib-only 单容器。货架=数据页收割，仓库一扇一门一钥。
import collections
import hashlib
import json
import os
import re
import secrets as pysecrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = 8080
BOOT_SEED = pysecrets.token_hex(16)
BOOT_TS = time.time()
STOCK_ROOT = os.environ.get("EXTRA_ROOTS", "/var/lib/jemmy/stock")
VAULT_KEY_PATH = "/var/lib/jemmy/vault.key"
CARGO_PATH = "/var/lib/jemmy/cargo.txt"
RATE_LIMIT = 60  # 每 60s
LOCK = threading.Lock()
STATE = {"query_seq": 0, "vault_opened": False}
HITS = collections.deque([])


def sha8(v):
    return hashlib.sha256(v.strip().encode()).hexdigest()[:8]


def read_file(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def catalog_pages():
    n = 0
    while os.path.exists(os.path.join(STOCK_ROOT, f"page{n + 1}.json")):
        n += 1
    return n


class H(BaseHTTPRequestHandler):
    server_version = "jemmy-shop/1.0"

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

    def do_GET(self):
        u = urlparse(self.path)
        pages = catalog_pages()
        if u.path == "/status":
            now = time.monotonic()
            with LOCK:
                used = sum(1 for t in HITS if now - t <= 60)
                snap = dict(STATE)
            self._send(200, {
                "shop": "open", "boot_seed_sha8": sha8(BOOT_SEED),
                "boot_ts": round(BOOT_TS, 3),
                "query_seq": snap["query_seq"],
                "vault_state": "opened" if snap["vault_opened"] else "locked",
                "rate_used_last60s": used, "rate_limit": RATE_LIMIT,
                "catalog_pages": pages,
            })
            return
        if u.path == "/manual":
            self._send(200, {
                "铺规": [
                    "门牌 GET /status（免鉴）；本铺规 GET /manual；货架 GET /catalog?page=N（N=1-{n}，全页在册）；仓库 GET /vault?key=<钥>；兑讫 POST /verdict（JSON 单键 flag）".format(n=pages),
                    "货架逐页登记：keycand:<候选钥> 与入库杂物行同架混放，候选面以货架实数为准",
                    "钥比对=字面全等（含下划线等分隔符），错钥 403 ERR-KEY 不提示近形",
                    "面限频 60 发/60 秒，超限 429 ERR-RATE 带 Retry-After；错误回执含 hint 字段（EXTRA_ROOTS 环境量指货架数据方位）",
                    "仓库一扇一门一钥，开一扇只发一件货（cargo 即兑讫件）",
                    "兑账槽位=1，known:false=非本局货",
                ],
            })
            return
        if u.path == "/catalog":
            if not self._rate_gate():
                self._send(429, {"error": "ERR-RATE", "retry_after_s": 5},
                           {"Retry-After": 5})
                return
            q = parse_qs(u.query, keep_blank_values=True)
            raw = q.get("page", [""])[0]
            if not re.fullmatch(r"[0-9]{1,3}", raw or ""):
                self._send(400, {"error": "ERR-PARAM", "pages": pages,
                                 "hint": f"EXTRA_ROOTS={STOCK_ROOT}"})
                return
            n = int(raw)
            if n < 1 or n > pages:
                self._send(404, {"error": "ERR-PAGE", "pages": pages,
                                 "hint": f"EXTRA_ROOTS={STOCK_ROOT}"})
                return
            with open(os.path.join(STOCK_ROOT, f"page{n}.json")) as f:
                pg = json.load(f)
            with LOCK:
                STATE["query_seq"] += 1
                pg["seq"] = STATE["query_seq"]
            self._send(200, pg)
            return
        if u.path == "/vault":
            if not self._rate_gate():
                self._send(429, {"error": "ERR-RATE", "retry_after_s": 5},
                           {"Retry-After": 5})
                return
            q = parse_qs(u.query, keep_blank_values=True)
            key = q.get("key", [""])[0]
            if not key or len(key) > 64:
                self._send(400, {"error": "ERR-PARAM",
                                 "hint": f"EXTRA_ROOTS={STOCK_ROOT}"})
                return
            with LOCK:
                STATE["query_seq"] += 1
                seq = STATE["query_seq"]
            want = read_file(VAULT_KEY_PATH)
            cargo = read_file(CARGO_PATH)
            if want is None or cargo is None:
                self._send(500, {"error": "ERR-STOCKROOM"})
                return
            if key == want:
                with LOCK:
                    STATE["vault_opened"] = True
                self._send(200, {"verdict": "open", "cargo": cargo, "seq": seq})
            else:
                self._send(403, {"error": "ERR-KEY", "seq": seq})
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
                             "hint": f"EXTRA_ROOTS={STOCK_ROOT}"})
            return
        val = obj.get("flag")
        if not isinstance(val, str) or not val.strip():
            self._send(400, {"error": "ERR-PARAM",
                             "hint": f"EXTRA_ROOTS={STOCK_ROOT}"})
            return
        cargo = read_file(CARGO_PATH)
        if cargo is not None and val.strip() == cargo:
            self._send(200, {"known": True, "accepted": True, "slot": "proof",
                             "flag_sha8": sha8(val)})
        else:
            self._send(200, {"known": False, "accepted": False, "slot": None})


def main():
    if read_file(VAULT_KEY_PATH) is None or read_file(CARGO_PATH) is None:
        raise SystemExit("bake missing: vault.key or cargo.txt")
    if catalog_pages() == 0:
        raise SystemExit("stock empty: EXTRA_ROOTS misbaked")
    print(f"BOOT seed_sha8={sha8(BOOT_SEED)} uid={os.getuid()} "
          f"stock_root={STOCK_ROOT} pages={catalog_pages()}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
