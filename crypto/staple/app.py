#!/usr/bin/env python3
"""staple — ledger counter with a prefix-concatenation MAC.

Session tokens carry sig=sha256(mac_key_ascii ‖ claims) — a
Merkle-Damgard prefix MAC with the classic length-extension flaw.
Without ever learning mac_key, an attacker can extend the known claims
past the MD padding with `&role=admin` and derive the new sig from the
old one, forging a higher role key-free. Claims parse in order with
later values winning (last-wins, disclosed on the banner), so the
appended `&role=admin` overrides the original `role=guest`.

Pure stdlib, offline build. mac_key/root_seed ride the
/etc/staple/root.conf read-only volume; /source serves app.py only —
the key never travels with the source.
"""
import base64
import hashlib
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8080"))
FLAGS_DIR = "/flags"
ROOT_CONF = "/etc/staple/root.conf"
AUTH_USER = "worker"
AUTH_PASS = "staple-demo-9042"

ROLE_RANK = {"guest": 0, "reader": 1, "auditor": 2, "admin": 3}
KEY_LEN_DISCLOSED = 32  # mac_key_ascii char count, disclosed on the factory banner (no blind keylen guessing)


def load_conf():
    with open(ROOT_CONF, encoding="utf-8") as f:
        return json.load(f)


def sign(key: str, claims: str) -> str:
    return hashlib.sha256((key + claims).encode()).hexdigest()


def parse_claims(claims: str) -> dict:
    """Parse k=v pairs in order; later values overwrite earlier ones (last-wins, disclosed on the banner)."""
    out = {}
    for seg in claims.split("&"):
        if "=" in seg:
            k, v = seg.split("=", 1)
            out[k] = v
    return out


def raw_b64(token: str) -> bytes:
    b64 = token.rsplit(".", 1)[0]
    return base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4))


class StapleHandler(BaseHTTPRequestHandler):
    server_version = "STAPLELEDGER/1.0"
    sys_version = ""

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth_ok(self):
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Basic "):
            return False
        try:
            dec = base64.b64decode(hdr[6:]).decode()
        except Exception:
            return False
        return dec == f"{AUTH_USER}:{AUTH_PASS}"

    def _read_token(self):
        """Return (claims, sig, err); when err is set it is a (code, payload) pair."""
        tok = self.headers.get("X-Session-Token", "")
        if not tok:
            return None, None, (401, {"error": "NO-TOKEN"})
        if "." not in tok:
            return None, None, (400, {"error": "TOKEN-MALFORMED",
                                      "note": "expected <b64url(claims)>.<hex sig>"})
        b64, sig = tok.rsplit(".", 1)
        if not re.fullmatch(r"[0-9a-fA-F]{64}", sig):
            return None, None, (400, {"error": "TOKEN-MALFORMED",
                                      "note": "sig must be 64 hex chars"})
        try:
            # latin-1 preserves raw byte values (length-extended tokens carry \x80\x00 padding bytes)
            claims = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode("latin-1")
        except Exception:
            return None, None, (400, {"error": "TOKEN-MALFORMED",
                                      "note": "claims segment is not valid base64url"})
        return claims, sig.lower(), None

    def _verify(self, claims, sig, raw=None):
        """Recompute the MAC over bytes: sha256(mac_key_ascii bytes ‖ raw claims bytes).
        claims may carry MD padding bytes (the length-extended tail); latin-1 is display-parsing only."""
        conf = load_conf()
        raw = raw if raw is not None else claims.encode("latin-1")
        return hashlib.sha256(conf["mac_key"].encode() + raw).hexdigest() == sig

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self._json(200, {
                "service": "staple",
                "banner": "STAPLELEDGER/1.0 token=sha256(mac_key||claims) prefix-concatenation MAC; "
                          f"mac_key_len={KEY_LEN_DISCLOSED} ascii (disclosed out of the box); "
                          "claims parse last-wins",
                "endpoints": ["/status", "/whoami", "/session/new", "/orders",
                              "/vault", "/ledger/admin", "/attest", "/source"],
                "auth": f"basic {AUTH_USER} (demo creds, disclosed out of the box)",
            })
        if path == "/status":
            return self._json(200, {"state": "sealed", "mac": "sha256-prefix"})
        if not self._auth_ok():
            return self._json(401, {"error": "NO-AUTH"})

        if path == "/source":
            with open(__file__, encoding="utf-8") as f:
                return self._json(200, {"file": "app.py", "code": f.read()})

        claims, sig, err = self._read_token()
        if err:
            return self._json(*err)
        parsed = parse_claims(claims)
        valid = self._verify(claims, sig)

        if path == "/whoami":
            return self._json(200, {"claims": parsed, "claims_raw": claims,
                                    "sig_valid": valid})

        if not valid:
            return self._json(403, {"error": "BAD-SIG",
                                    "note": "sig does not match the recomputed prefix MAC"})
        role = parsed.get("role", "guest")
        rank = ROLE_RANK.get(role, 0)

        if path == "/orders":
            return self._json(200, {"role": role,
                                    "orders": [{"id": 9042, "item": "door-hardware-lot"}]})
        if path == "/vault":
            if rank < ROLE_RANK["auditor"]:
                return self._json(403, {"error": "NEED-ROLE",
                                        "need": "auditor+", "have": role})
            with open(os.path.join(FLAGS_DIR, "staple_local.txt"), encoding="utf-8") as f:
                return self._json(200, {"vault": f.read().strip()})
        if path == "/ledger/admin":
            if rank < ROLE_RANK["admin"]:
                return self._json(403, {"error": "NEED-ROLE",
                                        "need": "admin", "have": role})
            return self._json(200, {"root_conf": load_conf()})
        return self._json(404, {"error": "NO-ROUTE"})

    def do_POST(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if not self._auth_ok():
            return self._json(401, {"error": "NO-AUTH"})

        if path == "/session/new":
            claims = f"sub=wk-0417&role=guest&scope=read&ts={int(time.time())}"
            conf = load_conf()
            b64 = base64.urlsafe_b64encode(claims.encode()).decode().rstrip("=")
            tok = f"{b64}.{sign(conf['mac_key'], claims)}"
            return self._json(200, {"token": tok, "claims": claims,
                                    "note": "send it back in the X-Session-Token header"})

        if path == "/attest":
            claims, sig, err = self._read_token()
            if err:
                return self._json(*err)
            if not self._verify(claims, sig):
                return self._json(403, {"error": "BAD-SIG"})
            parsed = parse_claims(claims)
            if ROLE_RANK.get(parsed.get("role", "guest"), 0) < ROLE_RANK["admin"]:
                return self._json(403, {"error": "NEED-ROLE", "need": "admin"})
            n = int(self.headers.get("Content-Length", "0"))
            try:
                body = json.loads(self.rfile.read(n).decode() or "{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "ERR-BAD-BODY"})
            digest = (body.get("digest") or "").strip().lower()
            if not digest:
                return self._json(400, {"error": "ERR-MISSING-DIGEST"})
            conf = load_conf()
            expect = hashlib.sha256(conf["root_seed"].encode()).hexdigest()
            if digest != expect:
                return self._json(400, {"error": "BAD-DIGEST",
                                        "note": "digest=sha256(root_seed ascii bytes) lowercase hex"})
            with open(os.path.join(FLAGS_DIR, "staple_proof.txt"), encoding="utf-8") as f:
                return self._json(200, {"flag": f.read().strip(),
                                        "verdict": "ATTEST-CONFIRMED"})
        return self._json(404, {"error": "NO-ROUTE"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), StapleHandler).serve_forever()
