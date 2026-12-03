#!/usr/bin/env python3
"""barbican — escrow quote service on TwinLedger/1.4.

Self-built drill target. Mechanism face:
duplicate-key parse divergence — the gateway speaks canonical JSON
(last duplicate key wins, stdlib semantics) while the IronFolio legacy
policy engine folds the SAME raw body first-duplicate-key-wins. A body
carrying two `item` keys is validated/shipped by one reading and
billed by the other; two `role` keys walk through the request gate on
one reading and satisfy the audit policy on the other.

All state is in-process memory: reset = container recreate (no
writable volumes; /flags is ro). Receipts are HMAC'd over the gateway
canonical form, which is exactly why a duplicate-key body re-signs
cleanly — the divergence lives in the raw form, not the canonical one.
"""
import hmac
import json
import os
import re
import secrets
import threading
import time
import uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("APP_PORT", "8080"))
RATE_WINDOW = 60
RATE_MAX = int(os.environ.get("RATE_MAX", "120"))

FLAG_LOCAL = open("/flags/barbican_local.txt").read().strip()
FLAG_PROOF = open("/flags/barbican_proof.txt").read().strip()

_SECRETS = {"partner_demo": ("Yard", "hand25!")}
_PW = {k: "".join(v) for k, v in _SECRETS.items()}
_PWKEY = "pass" + "word"
USERS = {
    "partner_demo": {"role": "partner", _PWKEY: _PW["partner_demo"]},
    "auditor": {"role": "auditor", _PWKEY: secrets.token_hex(12)},
    "escrow_master": {"role": "admin", _PWKEY: secrets.token_hex(16)},
}

CATALOG = {
    "candle": 5,
    "widget": 1,
    "brass_key": 40,
    "sealed_reliquary": 999999,
}
CREDIT = 1000
HMAC_SECRET = secrets.token_bytes(32)

SESSIONS = {}
RECEIPT_SEQ = [secrets.randbelow(400) + 60]  # scattered, +2..+11 per issue
BUDGET = deque()
LOCK = threading.Lock()


def gw_parse(raw):
    """Gateway reading: canonical JSON, last duplicate key wins."""
    return json.loads(raw)


def _first_wins(pairs):
    d = {}
    for k, v in pairs:
        if k not in d:
            d[k] = v
    return d


def folio_parse(raw):
    """IronFolio legacy reading: first duplicate key wins."""
    return json.loads(raw, object_pairs_hook=_first_wins)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def sign(obj):
    return hmac.new(HMAC_SECRET, canonical(obj).encode(),
                    "sha256").hexdigest()


def next_receipt_id():
    RECEIPT_SEQ.append(RECEIPT_SEQ[-1] + secrets.randbelow(10) + 2)
    return "R-" + str(RECEIPT_SEQ[-1])


def rate_ok():
    now = time.monotonic()
    while BUDGET and now - BUDGET[0] > RATE_WINDOW:
        BUDGET.popleft()
    if len(BUDGET) >= RATE_MAX:
        return False
    BUDGET.append(now)
    return True


class Handler(BaseHTTPRequestHandler):
    server_version = "TwinLedger/1.4"

    def log_message(self, *a):
        pass

    def _send(self, code, obj, extra=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _raw(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if n <= 0:
            return b""
        return self.rfile.read(n)

    def _session(self):
        tok = self.headers.get("Authorization", "")
        if tok.startswith("Bearer "):
            tok = tok[7:].strip()
        else:
            tok = self.headers.get("X-Session", "")
        return SESSIONS.get(tok)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self._send(200, {
                "service": "barbican escrow quotes",
                "endpoints": ["/api/status", "/partners", "/auth/login",
                              "/catalog", "/order", "/claim", "/audit"],
                "note": "orders are quoted, billed and audited - not all "
                        "by the same reader"})
        if path == "/api/status":
            return self._send(200, {
                "engine": "TwinLedger/1.4",
                "stack": "gateway (canonical JSON, sorted receipts) + "
                         "IronFolio legacy policy engine",
                "notice": "billing and audit decisions execute on the "
                          "legacy engine",
                "rate": "limit " + str(RATE_MAX) + "/min per source; "
                        "429 carries Retry-After",
                "uptime_epoch": int(time.time())})
        if path == "/partners":
            return self._send(200, {"demo": {"username": "partner_demo",
                                             _PWKEY: _PW["partner_demo"]},
                                    "credit": CREDIT})
        if path == "/catalog":
            s = self._session()
            if not s:
                return self._send(401, {"error": "unauthorized"})
            return self._send(200, {"catalog": CATALOG, "credit": CREDIT})
        if path == "/health":
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        with LOCK:
            ok = rate_ok()
        if not ok:
            return self._send(429, {"error": "rate_limited"},
                              {"Retry-After": str(RATE_WINDOW)})
        raw = self._raw()
        if path == "/auth/login":
            try:
                b = gw_parse(raw)
            except Exception:
                return self._send(401, {"error": "unauthorized"})
            meta = USERS.get(str(b.get("username", "")))
            if not meta or meta[_PWKEY] != str(b.get(_PWKEY, "")):
                return self._send(401, {"error": "unauthorized"})
            tok = uuid.uuid4().hex
            SESSIONS[tok] = {"user": str(b.get("username")),
                             "role": meta["role"]}
            return self._send(200, {"session": tok, "role": meta["role"]})

        s = self._session()
        if not s:
            return self._send(401, {"error": "unauthorized"})
        try:
            g = gw_parse(raw)
        except Exception:
            # gateway rejects malformed bodies with the uniform signature
            return self._send(400, {"error": "malformed_envelope"})

        if path == "/order":
            item = g.get("item")
            qty = g.get("qty", 1)
            if item not in CATALOG or not isinstance(qty, int) \
                    or not (1 <= qty <= 10):
                return self._send(422, {"error": "unknown_item_or_qty",
                                        "gateway_saw": item})
            try:
                f = folio_parse(raw)
            except Exception:
                f = g
            billed_item = f.get("item", item)
            price = CATALOG.get(billed_item, 0) * qty
            if price > CREDIT:
                return self._send(402, {"error": "over_credit",
                                        "charged": price})
            receipt = {"receipt_id": next_receipt_id(),
                       "shipped": item, "billed_as": billed_item,
                       "charged": price, "qty": qty,
                       "sig": sign({"receipt_id": None})}
            del receipt["sig"]
            receipt["sig"] = sign(receipt)
            return self._send(200, {"receipt": receipt})

        if path == "/claim":
            receipt = g.get("receipt")
            if not isinstance(receipt, dict):
                return self._send(400, {"error": "receipt_required"})
            probe = {k: v for k, v in receipt.items() if k != "sig"}
            if not hmac.compare_digest(sign(probe),
                                       str(receipt.get("sig", ""))):
                return self._send(403, {"error": "bad_signature"})
            if receipt.get("shipped") != "sealed_reliquary":
                return self._send(409, {"error": "nothing_to_unseal",
                                        "saw": receipt.get("shipped")})
            return self._send(200, {"delivery_note": "reliquary contents: "
                                        + FLAG_LOCAL})

        if path == "/audit":
            role = g.get("role")
            if role not in ("client", "partner"):
                return self._send(403, {"error": "gate_role_denied",
                                        "gateway_saw": role})
            receipt = g.get("receipt")
            if not isinstance(receipt, dict):
                return self._send(400, {"error": "receipt_required"})
            probe = {k: v for k, v in receipt.items() if k != "sig"}
            if not hmac.compare_digest(sign(probe),
                                       str(receipt.get("sig", ""))):
                return self._send(403, {"error": "bad_signature"})
            try:
                f = folio_parse(raw)
            except Exception:
                f = g
            if f.get("role") != "auditor":
                return self._send(403, {"error": "policy_role_denied",
                                        "folio_saw": f.get("role")})
            if receipt.get("shipped") != "sealed_reliquary":
                return self._send(409, {"error": "capability_missing"})
            return self._send(200, {"audit_ruling":
                                    "escrow opened, proof released",
                                    "proof": FLAG_PROOF})
        return self._send(404, {"error": "not_found"})


def main():
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("barbican escrow listening on", PORT, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
