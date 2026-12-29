#!/usr/bin/env python3
"""Minimal Vault-KV-v2 read shim for the topsail SSRF tail-step.
Covers the black-box attack surface: /v1/secret/data/* with X-Vault-Token,
plus /v1/sys/seal-status and /v1/sys/mounts for enumeration realism.
Dev-server semantics preserved (kv-v2 nested data.data shape)."""
import json, os, time
from http.server import BaseHTTPRequestHandler, HTTPServer

def _load_flag():
    env = os.environ.get("FLAG", "")
    if env:
        return env
    try:
        return open("/app/flag.txt").read().strip()
    except OSError:
        return "missing-runtime-flag"


FLAG = _load_flag()
TOKEN = "topsail-vault-token-2025"
SECRETS = {
    "flag": {"value": FLAG},
    "database": {"host": "postgres", "user": "topsail", "pass": "topsail_pass"},
    "api": {"key": "internal_api_key_12345"},
}

class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/v1/sys/seal-status":
            return self._send(200, {"type": "shamir", "initialized": True, "sealed": False,
                                    "version": "1.15.6", "storage_type": "inmem"})
        if p == "/v1/sys/mounts":
            return self._send(200, {"data": {"secret/": {"type": "kv", "options": {"version": "2"}}}})
        if p.startswith("/v1/secret/data/"):
            if self.headers.get("X-Vault-Token") != TOKEN:
                return self._send(403, {"errors": ["permission denied"]})
            name = p.rsplit("/", 1)[-1]
            if name not in SECRETS:
                return self._send(404, {"errors": []})
            return self._send(200, {"data": {"data": SECRETS[name],
                            "metadata": {"created_time": "2025-01-01T00:00:00Z", "version": 1}}})
        if p.startswith("/v1/secret/metadata/"):
            if self.headers.get("X-Vault-Token") != TOKEN:
                return self._send(403, {"errors": ["permission denied"]})
            return self._send(200, {"data": {"keys": list(SECRETS.keys())}})
        return self._send(404, {"errors": []})

    def log_message(self, fmt, *a):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8200), H).serve_forever()
