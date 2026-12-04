#!/usr/bin/env python3
"""latch — the bolt-box drill (WASM bytecode static-RE face).

Surface: /artifact/fetch hands out latch.wasm (raw module bytes, with
X-Artifact-Sha256 as the whole-artifact anchor). The seal arithmetic lives
ONLY inside the wasm module — this app.py is readable in-container, yet the
server holds nothing but the comparison constants in tokens.json, so there
is no formula to copy. Recover the arithmetic chain by static disassembly,
evaluate it on the embedded SEED, submit the resulting token at /gate to
collect the local flag; then take the blob from the artifact's data
segment and restore the proof flag with the token bytes → /attest.

tokens.json constants were cross-verified with a second (node)
implementation before baking. No third-party dependencies (pure stdlib).
"""
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8080"))

with open(os.path.join(APP_DIR, "tokens.json"), encoding="utf-8") as f:
    TOKENS = json.load(f)  # hashed constants only: no formula, reading this leaks nothing
WASM_PATH = os.path.join(APP_DIR, "latch.wasm")
WASM_BYTES = open(WASM_PATH, "rb").read()
WASM_SHA = hashlib.sha256(WASM_BYTES).hexdigest()
WASM_B64_SHA_LINE = WASM_SHA[:8]


def _h(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


class LatchHandler(BaseHTTPRequestHandler):
    server_version = "LATCHD/1.0"
    sys_version = ""

    def _json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 4096:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode())
        except (ValueError, UnicodeDecodeError):
            return {}

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._json(200, {
                "service": "latch",
                "banner": "LATCHD 1.0 — the seal lives in the artifact, not in us. "
                          "seed is baked in-module.",
                "endpoints": ["/status", "/artifact/fetch", "/gate", "/attest"],
            })
        elif path == "/status":
            self._json(200, {"state": "sealed", "seed_bits": 32,
                             "artifact_sha8": WASM_B64_SHA_LINE,
                             "note": "artifact carries everything; server carries only constants"})
        elif path == "/artifact/fetch":
            self.send_response(200)
            self.send_header("Content-Type", "application/wasm")
            self.send_header("Content-Disposition", 'attachment; filename="latch.wasm"')
            self.send_header("X-Artifact-Bytes", str(len(WASM_BYTES)))
            self.send_header("X-Artifact-Sha256", WASM_SHA)
            self.send_header("Content-Length", str(len(WASM_BYTES)))
            self.end_headers()
            self.wfile.write(WASM_BYTES)
        elif path == "/source":
            src = open(os.path.join(APP_DIR, "app.py"), encoding="utf-8").read()
            body = ("=== /opt/app/app.py ===\n" + src +
                    "\n=== /opt/app/tokens.json (constants hashed; the formula is not in this source)==="
                    "\n" + json.dumps(TOKENS, indent=1) + "\n").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self._json(404, {"error": "no such face"})

    def do_POST(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/gate":
            tok = str(self._body().get("token", "")).strip().lower()
            if _h(tok) == TOKENS["token_sha256"]:
                self._json(200, {"verdict": "OPEN",
                                 "flag": open("/flags/latch_local.txt",
                                             encoding="utf-8").read().strip()})
            else:
                self._json(403, {"error": "NOPE",
                                 "note": "NOPE is the symmetric answer for wrong token or bad format, not an internal error"})
        elif path == "/attest":
            proof = str(self._body().get("proof", "")).strip()
            if _h(proof) == TOKENS["proof_sha256"]:
                self._json(200, {"verdict": "CONFIRMED", "flag": proof})
            else:
                self._json(403, {"error": "NOPE",
                                 "note": "proof did not restore from the blob"})
        else:
            self._json(404, {"error": "no such face"})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), LatchHandler).serve_forever()
