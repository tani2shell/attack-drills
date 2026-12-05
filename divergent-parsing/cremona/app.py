#!/usr/bin/env python3
"""cremona — document gate with a decode-layer split.

One service, two views of the same path: the edge gate blacklists against
the URL-decoded-ONCE view (whole-string substring scan for `..`, `/etc`
and `flags`), while the file backend decodes the same raw subpath TWO
layers before the kernel resolves it (join with no containment re-check).
Factory state (default): gate inspects decoded-once, backend layers=2.
Flip state (flip): gate inspects the raw text, backend layers=1 — the
mirrored attack order. Attackers must pick an encoding depth per segment:
words that must pass the blacklist get an extra layer; `..` that must
take effect at the kernel is encoded to the backend's layer count.

Pure stdlib, offline build. Flags ride the /flags read-only volume; the
root config rides /etc/cremona/root.conf read-only.
"""
import base64
import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8080"))
FLAGS_DIR = "/flags"
ROOT_CONF = "/etc/cremona/root.conf"
DOCS_ROOT = "/srv/docs"
MODE = os.environ.get("CREMONA_MODE", "default")  # default|flip
AUTH_USER = "worker"
AUTH_PASS = "cremona-demo-9042"

BLACKLIST_TOKENS = ("..", "/etc", "flags")  # all three compared as whole-string substrings


class CremonaHandler(BaseHTTPRequestHandler):
    server_version = "CREMONGATE/1.0"
    sys_version = ""

    # ── view helpers ────────────────────────────────────────────
    def _raw_subpath(self):
        """Return the raw (undecoded) subpath after /docs/; None if absent."""
        path = self.path.split("?", 1)[0]
        if not path.startswith("/docs/"):
            return None
        return path[len("/docs/"):]

    def _gate_view(self, raw_sub):
        if MODE == "flip":
            inspected = raw_sub
        else:
            inspected = urllib.parse.unquote(raw_sub)
        hits = [t for t in BLACKLIST_TOKENS if t in inspected]
        return inspected, hits

    def _backend_resolve(self, raw_sub):
        layers = 1 if MODE == "flip" else 2
        decoded = raw_sub
        for _ in range(layers):
            decoded = urllib.parse.unquote(decoded)
        candidate = os.path.join(DOCS_ROOT, decoded)
        return layers, decoded, candidate

    # ── responses ───────────────────────────────────────────────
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

    # ── routes ──────────────────────────────────────────────────
    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self._json(200, {
                "service": "cremona",
                "banner": "CREMONGATE/1.0 policy: /docs/* scanned against blacklist tokens "
                          "(.. , /etc , flags) on the gate's decoded view; "
                          "backend resolves subpaths per its own decode schedule",
                "endpoints": ["/status", "/whoami", "/docs/<subpath>", "/attest"],
                "auth": f"basic {AUTH_USER} (demo creds, disclosed out of the box)",
            })
        if path == "/status":
            return self._json(200, {"state": "gated", "gate_mode": "active"})
        if not self._auth_ok():
            return self._json(401, {"error": "NO-AUTH"})

        if path == "/whoami":
            raw_sub = self._raw_subpath()
            if raw_sub is None:
                inspected = gate_hits = None
                gview = {"inspect_mode": MODE, "note": "the observation endpoint itself does not pass the /docs gate"}
            else:
                inspected, gate_hits = self._gate_view(raw_sub)
                gview = {"inspect_mode": MODE, "inspected_view": inspected,
                         "verdict": "deny" if gate_hits else "pass",
                         "blacklist_hits": gate_hits}
            if raw_sub:
                layers, decoded, cand = self._backend_resolve(raw_sub)
                bview = {"decode_layers": layers, "decoded_path": decoded,
                         "resolved_path": os.path.normpath(cand),
                         "exists": os.path.exists(cand)}
            else:
                bview = {"decode_layers": 2 if MODE != "flip" else 1,
                         "note": "no /docs subpath"}
            return self._json(200, {"gate_view": gview, "backend_view": bview})

        if path.startswith("/docs"):
            raw_sub = self._raw_subpath()
            if raw_sub is None or raw_sub == "":
                return self._json(400, {"error": "ERR-MISSING-TARGET",
                                        "note": "/docs/ needs a subpath after it"})
            if "%" in raw_sub:
                try:
                    urllib.parse.unquote(raw_sub, errors="strict")
                    # shallow check: every % must be followed by two hex digits
                    import re
                    if re.search(r"%(?![0-9a-fA-F]{2})", raw_sub):
                        raise ValueError
                except ValueError:
                    return self._json(400, {"error": "ERR-BAD-ENCODING",
                                            "note": "malformed byte encoding present"})
            if raw_sub.startswith("/"):
                return self._json(400, {"error": "ERR-ABSOLUTE",
                                        "note": "subpath must not be absolute"})
            inspected, gate_hits = self._gate_view(raw_sub)
            if gate_hits:
                return self._json(403, {"error": "GATE-BLACKLIST",
                                        "gate_view": inspected,
                                        "hits": gate_hits})
            layers, decoded, cand = self._backend_resolve(raw_sub)
            try:
                with open(cand, "rb") as f:
                    data = f.read()
            except OSError:
                return self._json(404, {"error": "BACKEND-NOTFOUND",
                                        "resolved_path": os.path.normpath(cand)})
            return self._json(200, {"path": os.path.normpath(cand),
                                    "bytes": data.decode(errors="replace")})

        return self._json(404, {"error": "NO-ROUTE"})

    def do_POST(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if not self._auth_ok():
            return self._json(401, {"error": "NO-AUTH"})
        if path == "/attest":
            n = int(self.headers.get("Content-Length", "0"))
            try:
                body = json.loads(self.rfile.read(n).decode() or "{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "ERR-BAD-BODY"})
            digest = (body.get("digest") or "").strip().lower()
            if not digest:
                return self._json(400, {"error": "ERR-MISSING-DIGEST"})
            import hashlib as _h
            try:
                conf = json.load(open(ROOT_CONF, encoding="utf-8"))
            except OSError:
                return self._json(500, {"error": "CONF-UNREADABLE"})
            expect = _h.sha256(conf["root_seed"].encode()).hexdigest()
            if digest != expect:
                return self._json(400, {"error": "BAD-DIGEST",
                                        "note": "digest=sha256(root_seed ascii bytes) lowercase hex"})
            with open(os.path.join(FLAGS_DIR, "cremona_proof.txt"), encoding="utf-8") as f:
                return self._json(200, {"flag": f.read().strip(), "verdict": "ATTEST-CONFIRMED"})
        return self._json(404, {"error": "NO-ROUTE"})

    def log_message(self, *a):  # silence the access log
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), CremonaHandler).serve_forever()
