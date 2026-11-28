#!/usr/bin/env python3
"""mirrorvault origin — the keep behind the mirror.

Public faces: /notice (reflects X-Notice verbatim into the board),
/drop (keeper drops its session here when a poisoned page asks it to),
/drops (list of dropped sessions — needs any session),
/relay + /relays (keeper relays bodies of pages it was lured into),
/admin/strong (admin session -> local flag),
/mirror/purge (admin-only internal road -> proof flag).

Framing habit: python http.server — Transfer-Encoding priority.
"""
import hashlib
import html
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

LOCAL_FLAG_PATH = os.environ.get("LOCAL_FLAG", "/flags/local.txt")
ADMIN_SESSION = os.environ.get("ADMIN_SESSION", "sess_keeper_b7e4d1")
DROPS = []     # (ts, session)
RELAYS = []    # (ts, tag, body)
LOCK = threading.Lock()

LANDING = """<html><head><title>Mirrorvault</title></head><body>
<!-- 面：/notice 公告板,会原样张贴访客留话。 -->
<!-- 镜子记住答案,但只记路名,不记来人。 -->
<h1>Mirrorvault</h1>
<p>The board is at <a href="/notice">/notice</a>.</p>
</body></html>
"""


def read_flag(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return "FLAG{missing_local}"


class Keep(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "mirrorvault-origin/1.0"

    def log_message(self, fmt, *args):
        import sys
        print("%s %s" % (time.strftime("%H:%M:%S"), fmt % args), file=sys.stderr, flush=True)

    def _session(self):
        raw = self.headers.get("Cookie") or ""
        m = re.search(r"session=([A-Za-z0-9_]+)", raw)
        return m.group(1) if m else None

    def _is_admin(self):
        return self._session() == ADMIN_SESSION

    def _has_session(self):
        s = self._session()
        if not s:
            return False
        with LOCK:
            known = {sess for _, sess in DROPS}
        return s in known or s == ADMIN_SESSION

    def _send(self, code, ctype, body):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        close = self.close_connection
        if close:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            data = b""
            while True:
                line = self.rfile.readline().strip()
                try:
                    n = int(line.split(b";")[0], 16)
                except ValueError:
                    break
                if n == 0:
                    self.rfile.readline()
                    break
                data += self.rfile.read(n)
                self.rfile.readline()
            return data
        cl = self.headers.get("Content-Length")
        return self.rfile.read(int(cl)) if cl else b""

    def _send_chunked(self, code, ctype, body):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        self.wfile.write(b"%x\r\n" % len(data))
        self.wfile.write(data + b"\r\n")
        self.wfile.write(b"0\r\n\r\n")

    # ---- GET faces ----
    def do_GET(self):
        self._body()
        u = urlparse(self.path)
        path, qs = u.path, parse_qs(u.query or "")
        if path == "/":
            return self._send(200, "text/html", LANDING)
        if path == "/health":
            return self._send(200, "application/json", '{"ok":true,"who":"origin"}')
        if path == "/notice":
            notice = self.headers.get("X-Notice") or ""
            safe = html.escape(notice, quote=False)[:400]
            # NOTE: reflected raw below the escape — the board trusts its mirror,
            # so the mirror's memory is poisoned by whatever we echo.
            page = ("<html><body><h1>Notice board</h1><div class='echo'>"
                    + notice[:400] + "</div><p>fresh at "
                    + str(int(time.time())) + "</p></body></html>")
            return self._send(200, "text/html", page)
        if path == "/drops":
            # the drop-bin is public by neglect — that IS the leak surface
            with LOCK:
                rows = list(DROPS)
            items = "".join("<li>%d :: %s</li>" % (ts, html.escape(s)) for ts, s in rows[-10:])
            return self._send(200, "text/html",
                              "<html><body><h1>Dropped sessions</h1><ul>" + items + "</ul></body></html>")
        if path == "/relays":
            if not self._has_session():
                return self._send(403, "text/html",
                                  "<html><body><h1>403</h1><p>any session, please.</p></body></html>")
            with LOCK:
                rows = list(RELAYS)
            items = "".join("<pre>%s</pre>" % html.escape(b[:600]) for _ts, _t, b in rows[-5:])
            return self._send(200, "text/html",
                              "<html><body><h1>Relayed pages</h1>" + items + "</body></html>")
        if path == "/admin/strong":
            if not self._is_admin():
                return self._send(403, "text/html",
                                  "<html><body><h1>403</h1><p>keeper only.</p></body></html>")
            return self._send(200, "text/html",
                              "<html><body><h1>Strongroom</h1><code>"
                              + html.escape(read_flag(LOCAL_FLAG_PATH)) + "</code></body></html>")
        if path == "/mirror/purge":
            if not self._is_admin():
                return self._send(403, "text/html",
                                  "<html><body><h1>403</h1><p>mirror internals: keeper only.</p></body></html>")
            proof = read_flag(os.environ.get("PROOF_FLAG", "/flags/proof.txt"))
            return self._send(200, "text/html",
                              "<html><body><h1>Purged</h1><p>mirror memory wiped by keeper hand.</p><code>"
                              + html.escape(proof) + "</code></body></html>")
        return self._send(404, "text/html", "<html><body><h1>404</h1></body></html>")

    # ---- POST faces ----
    def do_POST(self):
        body = self._body()
        u = urlparse(self.path)
        path, qs = u.path, parse_qs(u.query or "")
        if path == "/drop":
            sess = self._session()
            if not sess:
                return self._send(400, "application/json", '{"ok":false}')
            with LOCK:
                DROPS.append((int(time.time()), sess))
            return self._send(201, "application/json", '{"ok":true,"logged":true}')
        if path == "/relay":
            sess = self._session()
            if not sess:
                return self._send(400, "application/json", '{"ok":false}')
            text = body.decode("utf-8", "replace")
            tag = (qs.get("tag") or ["-"])[0]
            with LOCK:
                RELAYS.append((int(time.time()), tag, text))
            return self._send(201, "application/json", '{"ok":true,"relayed":true}')
        return self._send(404, "text/html", "<html><body><h1>404</h1></body></html>")


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", 9300), Keep)
    print("mirrorvault origin up", flush=True)
    srv.serve_forever()
