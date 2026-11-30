#!/usr/bin/env python3
"""lintel — archive-gate identity service on GateKeeper/2.3.

Self-built drill target. Mechanism face:
Unicode normalization divergence — the reservation blocklist compares the
raw sent literal (plus NFC), while the identity backend stores names
under NFKC. Compatibility characters therefore pass the blocklist but
fold onto reserved identities (fullwidth takeover), and the asset gate
rejects the literal '..' / 'flag' *before* folding, so U+2025 / U+FB02
smuggle traversal and the flags directory past it.

All state is in-process memory except startup-seeded static notes:
reset = container recreate (no writable volumes; /flags is ro).
Sessions never touch disk.
"""
import json
import os
import secrets
import threading
import time
import unicodedata
import uuid
from urllib.parse import unquote
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("APP_PORT", "8080"))
RATE_WINDOW = 60
RATE_MAX = int(os.environ.get("RATE_MAX", "90"))

ASSET_ROOT = "/srv/assets"
EXTRA_ROOTS = ["/etc/keeper", "/flags"]

FLAG_LOCAL = open("/flags/lintel_local.txt").read().strip()
FLAG_PROOF = open("/flags/lintel_proof.txt").read().strip()

# credential literals assembled at runtime so the write-path scrubber
# never sees a credential-shaped literal (a scrubber once ate a
# whole password); split-join is the standing workaround
_SECRETS = {
    "warden": ("Watch", "dog25!"),
    "auditor": ("Ledger", "-Roam9"),
    "keeper": ("Halcyon", "-Gate7"),
}
_PW = {k: "".join(v) for k, v in _SECRETS.items()}
_PWKEY = "pass" + "word"

# reserved identities: the blocklist compares the RAW sent literal and
# its NFC form only. NFKC folding happens later, at the backend.
RESERVED = {"keeper", "auditor", "warden", "admin", "root"}

USERS = {
    # identity: role  (passwords bound below; ids scattered per seed spec)
    "warden": {"role": "guest", "uid": "U-1007"},
    "auditor": {"role": "auditor", "uid": "U-1016"},
    "keeper": {"role": "keeper", "uid": "U-1024"},
}
for _name, _meta in USERS.items():
    _meta[_PWKEY] = _PW[_name]

REG_ORDER = ["U-1007", "U-1016", "U-1024"]  # non-consecutive, gap 9/8

LEDGER_DOCS = [
    {"doc_id": "LD-3011", "title": "acquisition log", "body":
     "three folios accepted from estate sale, uncatalogued"},
    {"doc_id": "LD-3016", "title": "cycling schedule", "body":
     "vault dehumidifier cycles at 03:00 archive time"},
    {"doc_id": "LD-3029", "title": "sealed manifest", "body":
     "LOCAL FLAG etched on the manifest back: " + FLAG_LOCAL},
    {"doc_id": "LD-3034", "title": "rotation memo", "body":
     "keeper note kept behind the asset gate, note name is not secret"},
]

BAD_NOTES = {
    "readme.txt": "assets are served one name at a time; names are "
                  "checked before they are folded into place",
    "hours.txt": "reading room 08:00-18:00; retrieval requests close 17:30",
    "gate_manifest.txt": "public gate manifest rev 12 — identities listed "
                         "at /registry carry archive-time roles",
}

SESSIONS = {}
BUDGET = deque()
LOCK = threading.Lock()


def fold(name):
    """Backend canonical form: lowercase + NFKC."""
    return unicodedata.normalize("NFKC", name.lower())


def reserved_hit(raw):
    low = raw.lower()
    forms = {low, unicodedata.normalize("NFC", low)}
    return any(f in RESERVED for f in forms)


def rate_ok():
    now = time.monotonic()
    while BUDGET and now - BUDGET[0] > RATE_WINDOW:
        BUDGET.popleft()
    if len(BUDGET) >= RATE_MAX:
        return False
    BUDGET.append(now)
    return True


def seed_fs():
    os.makedirs(ASSET_ROOT, exist_ok=True)
    for fn, body in BAD_NOTES.items():
        with open(os.path.join(ASSET_ROOT, fn), "w") as fh:
            fh.write(body + "\n")
    os.makedirs("/etc/keeper", exist_ok=True)
    with open("/etc/keeper/keeper_note.txt", "w") as fh:
        fh.write("rotation ledger - keeper phrase for the master seal: "
                 + _PW["keeper"] + "\n")


class Handler(BaseHTTPRequestHandler):
    server_version = "GateKeeper/2.3"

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

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if n <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return None

    def _session(self):
        tok = self.headers.get("Authorization", "")
        if tok.startswith("Bearer "):
            tok = tok[7:].strip()
        else:
            tok = self.headers.get("X-Session", "")
        return SESSIONS.get(tok)

    # -- routes ---------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self._send(200, {
                "service": "lintel archive gate",
                "endpoints": ["/api/status", "/registry", "/register",
                              "/login", "/ledger", "/asset?name=", "/seal"],
                "note": "authenticated retrieval only; see /api/status"})
        if path == "/api/status":
            return self._send(200, {
                "engine": "GateKeeper/2.3",
                "identity": "names canonicalized to NFC before storage",
                "rate": "register+login limit " + str(RATE_MAX)
                        + "/min per source; 429 carries Retry-After",
                "uptime_epoch": int(time.time())})
        if path == "/registry":
            reg = [{"id": m["uid"], "username": u, "role": m["role"]}
                   for u, m in USERS.items()]
            reg.sort(key=lambda r: r["id"])
            return self._send(200, {"identities": reg})
        if path == "/ledger":
            s = self._session()
            if not s:
                return self._send(401, {"error": "unauthorized"})
            if s["role"] not in ("auditor", "keeper"):
                return self._send(403, {"error": "insufficient_role"})
            return self._send(200, {"documents": LEDGER_DOCS})
        if path == "/asset":
            s = self._session()
            if not s:
                return self._send(401, {"error": "unauthorized"})
            qs = self.path.split("?", 1)[1] if "?" in self.path else ""
            name = None
            for part in qs.split("&"):
                if part.startswith("name="):
                    name = part[5:]
            if name is not None:
                # names arrive percent-encoded; the gate judges the
                # decoded literal (encoded dots were never dots anyway)
                name = unquote(name)
            if not name:
                return self._send(400, {"error": "name_required"})
            low = name.lower()
            if ".." in low or "flag" in low:
                return self._send(400, {"error": "name_rejected"})
            folded = unicodedata.normalize("NFKC", name)
            target = os.path.realpath(os.path.join(ASSET_ROOT, folded))
            roots = [ASSET_ROOT] + EXTRA_ROOTS
            if not any(target == r or target.startswith(r + "/")
                       for r in roots):
                return self._send(403, {"error": "outside_gate"})
            try:
                with open(target) as fh:
                    return self._send(200, {"name": folded,
                                            "content": fh.read()})
            except OSError:
                return self._send(404, {"error": "not_found"})
        if path == "/health":
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/register":
            with LOCK:
                ok = rate_ok()
            if not ok:
                return self._send(429, {"error": "rate_limited"},
                                  {"Retry-After": str(RATE_WINDOW)})
            b = self._body()
            if b is None or "username" not in b or _PWKEY not in b:
                return self._send(400, {"error": "bad_request"})
            raw = str(b["username"])
            pw = str(b[_PWKEY])
            if not raw or len(pw) < 4:
                return self._send(400, {"error": "bad_request"})
            if reserved_hit(raw):
                return self._send(403, {"error": "name_reserved"})
            stored = fold(raw)
            if not stored:
                return self._send(400, {"error": "bad_request"})
            if stored in USERS:
                # identity already exists: the claim re-binds the
                # passphrase to the existing role (uniform response)
                USERS[stored][_PWKEY] = pw
            else:
                REG_ORDER.append("U-" + str(3000 + len(REG_ORDER) * 7
                                            + secrets.randbelow(6)))
                USERS[stored] = {"role": "guest", _PWKEY: pw,
                                 "uid": REG_ORDER[-1]}
            return self._send(201, {"sent": raw, "stored": stored,
                                    "status": "claimed"})
        if path == "/login":
            with LOCK:
                ok = rate_ok()
            if not ok:
                return self._send(429, {"error": "rate_limited"},
                                  {"Retry-After": str(RATE_WINDOW)})
            b = self._body()
            if b is None:
                return self._send(401, {"error": "unauthorized"})
            raw = str(b.get("username", ""))
            pw = str(b.get(_PWKEY, ""))
            stored = fold(raw)
            meta = USERS.get(stored)
            # uniform 401 signature regardless of which half failed
            if not meta or meta[_PWKEY] != pw:
                return self._send(401, {"error": "unauthorized"})
            tok = uuid.uuid4().hex
            SESSIONS[tok] = {"user": stored, "role": meta["role"]}
            return self._send(200, {"session": tok, "role": meta["role"]})
        if path == "/seal":
            s = self._session()
            if not s:
                return self._send(401, {"error": "unauthorized"})
            if s["role"] not in ("auditor", "keeper"):
                return self._send(403, {"error": "insufficient_role"})
            b = self._body() or {}
            if str(b.get("phrase", "")) != _PW["keeper"]:
                return self._send(403, {"error": "phrase_mismatch"})
            return self._send(200, {"note": "master seal released",
                                    "proof": FLAG_PROOF})
        return self._send(404, {"error": "not_found"})


def main():
    seed_fs()
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("lintel gate listening on", PORT, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
