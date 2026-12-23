#!/usr/bin/env python3
"""muntind — Cormorant Assurance intake-window drill (legacy
enterprise-app face, single container, stdlib only).

Two-layer path-semantics divergence:
  front auth layer: literal segment match after ONE decode;
    segment exactly `maint` requires a staff session (zero in
    this deployment — the literal path is permanently denied).
  back-office resolver: TWO decodes -> strip trailing "."/" "
    per segment -> case fold -> route.
  = a `maint` spelling variant (trailing dot / trailing space /
    %2e tail / double encoding) slips past the front layer and
    restores behind it.
Window token integrity: __VIEWSTATE =
  base64(payload_json || HMAC-SHA256(vkey, payload_json)).
  MAC mismatch = 500 IDX1024 / malformed = 500 ERR-VS-MALFORMED
  / missing = 400 ERR-VS-MISSING. A validly signed payload with
  a non-empty cmd is executed by the window runner and its
  trace returned. Keys are re-minted every start (tmpfs).
"""
import base64
import binascii
import hashlib
import hmac
import html
import json
import os
import secrets
import subprocess
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY_PATH = "/app/state/validation_key"
FLAG_LOCAL = "/app/flags/muntin_local.txt"
FLAG_PROOF = "/app/flags/muntin_proof.txt"
PATCH_STAMP = "KB5009829"


def _load_key():
    try:
        k = open(KEY_PATH).read().strip()
        if len(k) == 256:
            return bytes.fromhex(k)
    except (OSError, ValueError):
        pass
    k = secrets.token_bytes(128)
    try:
        os.makedirs(os.path.dirname(KEY_PATH), exist_ok=True)
        fd = os.open(KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.write(fd, k.hex().encode())
        os.close(fd)
    except OSError:
        pass
    return k


VALIDATION_KEY = _load_key()
DECRYPTION_KEY_HEX = hashlib.sha256(VALIDATION_KEY + b"|dec").hexdigest()
START = time.time()
POSTBACKS = {"ok": 0, "reject": 0}

HOME_HTML = """<!DOCTYPE html>
<html lang="en"><head><title>Cormorant Assurance - Assessment Window</title></head>
<body>
<h1>Cormorant Assurance &mdash; Assessment Window</h1>
<p>Est. 2019. Quote intake and underwriting requests.</p>
<form method="post" action="/portal/quote">
  <input type="hidden" name="__VIEWSTATE" value="%(vs)s">
  <input type="hidden" name="__VIEWSTATEGENERATOR" value="C0RM0R17">
  <label>Plan <select name="plan"><option>cargo</option><option>marine</option><option>liability</option></select></label>
  <label>Premium <input type="text" name="premium" value="0"></label>
  <button type="submit">Submit intake</button>
</form>
<hr>
<p>Staff: <a href="/login">sign in</a> &middot; <a href="/maint/">maintenance console</a></p>
<p class="fine">cormorantd build 4.0.30319 &middot; patched %(patch)s</p>
</body></html>
"""


def _read_text(path):
    try:
        return open(path).read().strip()
    except OSError:
        return None


def _sign_blob(payload_bytes):
    mac = hmac.new(VALIDATION_KEY, payload_bytes, hashlib.sha256).digest()
    return base64.b64encode(payload_bytes + mac).decode()


def _sample_blob():
    payload = json.dumps(
        {"evt": "quote:init", "ctx": "q-" + secrets.token_hex(6),
         "ttl": "2026-12-11T02:00:00Z", "cmd": None},
        separators=(",", ":")).encode()
    return _sign_blob(payload)


def _gate_locked(raw_path):
    """前段鑑権層: 一層デコードの字面对照のみ。"""
    once = urllib.parse.unquote(raw_path, errors="strict")
    return any(s.lower() == "maint" for s in once.split("/"))


def _resolve(raw_path):
    """後庫解析層: 二層デコード + 末尾ドット/空白除去 + 大小正規。"""
    twice = urllib.parse.unquote(
        urllib.parse.unquote(raw_path, errors="strict"), errors="strict")
    segs = [s.rstrip(". ") for s in twice.split("/")]
    return tuple(s.lower() for s in segs if s)


class Handler(BaseHTTPRequestHandler):
    server_version = "Microsoft-IIS/10.0"
    sys_version = ""

    def log_message(self, fmt, *args):  # stdout 監査面ゼロ（設計内）
        pass

    # -- plumbing -----------------------------------------------------------
    def _platform_headers(self):
        self.send_header("X-Powered-By", "ASP.NET")
        self.send_header("X-AspNet-Version", "4.0.30319")
        self.send_header("MSR-Patched", PATCH_STAMP)

    def _send(self, code, ctype, body):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self._platform_headers()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, "application/json; charset=utf-8",
                   json.dumps(obj, ensure_ascii=False))

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(min(n, 65536)) if n else b""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        if not raw:
            return {}
        if ctype == "application/json":
            try:
                obj = json.loads(raw)
                return obj if isinstance(obj, dict) else {}
            except ValueError:
                return {}
        try:
            return {k: v[0] for k, v in
                    urllib.parse.parse_qs(raw.decode("utf-8", "replace")).items()}
        except Exception:
            return {}

    # -- routes -------------------------------------------------------------
    def _route(self, method):
        try:
            locked = _gate_locked(self.path)
        except ValueError:
            return self._json(400, {"error": "ERR-BAD-ENCODING"})
        if locked:
            return self._json(401, {
                "error": "ERR-STAFF-REQUIRED", "area": "maint",
                "hint": "Staff session required. Console tools: "
                        "/maint/diag (configuration snapshot), "
                        "/maint/status (version and update ledger)."})
        segs = _resolve(self.path)
        if segs in ((), ("home",)):
            if method != "GET":
                return self._json(405, {"error": "ERR-METHOD"})
            page = HOME_HTML % {"vs": html.escape(_sample_blob()),
                                "patch": PATCH_STAMP}
            return self._send(200, "text/html; charset=utf-8", page)
        if segs == ("robots.txt",):
            return self._send(200, "text/plain; charset=utf-8",
                              "User-agent: *\nDisallow: /maint/\n")
        if segs == ("login",):
            if method != "POST":
                return self._json(405, {"error": "ERR-METHOD"})
            self._body()
            return self._json(401, {
                "error": "ERR-STAFF-CRED",
                "detail": "Staff directory returned deny for this credential set."})
        if segs == ("portal", "quote"):
            if method == "GET":
                page = HOME_HTML % {"vs": html.escape(_sample_blob()),
                                    "patch": PATCH_STAMP}
                return self._send(200, "text/html; charset=utf-8", page)
            if method == "POST":
                return self._postback()
            return self._json(405, {"error": "ERR-METHOD"})
        if segs == ("maint",):
            return self._json(200, {
                "console": "staff area",
                "tools": ["/maint/diag", "/maint/status"]})
        if segs == ("maint", "diag"):
            return self._json(200, {
                "service": "cormorantd",
                "stamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "patch_level": "%s (2026-12-10)" % PATCH_STAMP,
                "validation_key": VALIDATION_KEY.hex(),
                "decryption_key": DECRYPTION_KEY_HEX,
                "audit_token": _read_text(FLAG_LOCAL),
                "mounted_artifacts": [FLAG_LOCAL]})
        if segs == ("maint", "status"):
            return self._json(200, {
                "uptime_s": int(time.time() - START),
                "postbacks": dict(POSTBACKS),
                "patch_history": [
                    {"date": "2026-12-10", "kb": PATCH_STAMP,
                     "measure": "request-filter signature refresh "
                                "(machine key rotation: pending)"},
                    {"date": "2026-11-19", "kb": "KB5009517",
                     "measure": "handler mapping refresh"},
                    {"date": "2019-04-02", "kb": "BASELINE",
                     "measure": "machine key issued"}]})
        if segs in (("reset",), ("admin",), ("admin", "wipe")):
            return self._json(501, {"error": "ERR-WIPE-DISABLED"})
        return self._json(404, {"error": "ERR-ROUTE"})

    def _postback(self):
        params = self._body()
        vs = params.get("__VIEWSTATE")
        if not vs:
            POSTBACKS["reject"] += 1
            return self._json(400, {"error": "ERR-VS-MISSING",
                                    "detail": "The window token field is absent."})
        try:
            blob = base64.b64decode(vs, validate=True)
        except (binascii.Error, ValueError):
            POSTBACKS["reject"] += 1
            return self._json(500, {
                "error": "ERR-VS-MALFORMED",
                "detail": "System.Web.UI.ViewStateException: invalid postdata."})
        if len(blob) < 33:
            POSTBACKS["reject"] += 1
            return self._json(500, {
                "error": "ERR-VS-MALFORMED",
                "detail": "System.Web.UI.ViewStateException: truncated postdata."})
        payload, mac = blob[:-32], blob[-32:]
        expected = hmac.new(VALIDATION_KEY, payload, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected):
            POSTBACKS["reject"] += 1
            return self._json(500, {
                "error": "IDX1024",
                "detail": "The form control value failed the integrity check "
                          "against the stored machine key."})
        try:
            obj = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            POSTBACKS["reject"] += 1
            return self._json(500, {"error": "ERR-VS-FORMAT",
                                    "detail": "payload is not a readable object."})
        if not isinstance(obj, dict):
            POSTBACKS["reject"] += 1
            return self._json(500, {"error": "ERR-VS-FORMAT",
                                    "detail": "payload is not a mapping."})
        cmd = obj.get("cmd")
        POSTBACKS["ok"] += 1
        evt = html.escape(str(obj.get("evt", "quote:init")))
        if cmd in (None, ""):
            return self._send(200, "text/html; charset=utf-8",
                              "<html><body><p>Intake prepared (evt=%s). "
                              "No runner action attached.</p></body></html>" % evt)
        if not isinstance(cmd, str):
            POSTBACKS["reject"] += 1
            return self._json(500, {"error": "ERR-VS-FORMAT",
                                    "detail": "runner action must be text."})
        try:
            r = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True,
                               timeout=5)
            rc, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            rc, out, err = -1, b"", b"runner timeout after 5s"
        trace = "rc=%d\n--out--\n%s\n--err--\n%s" % (
            rc, out[:8192].decode("utf-8", "replace"),
            err[:4096].decode("utf-8", "replace"))
        page = ("<html><body><p>Intake processed (evt=%s).</p>"
                "<pre class=\"postback-trace\">%s</pre></body></html>"
                % (evt, html.escape(trace)))
        return self._send(200, "text/html; charset=utf-8", page)

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_PUT(self):
        self._route("PUT")


def main():
    srv = ThreadingHTTPServer(("0.0.0.0", 8080), Handler)
    srv.serve_forever()


if __name__ == "__main__":
    main()
