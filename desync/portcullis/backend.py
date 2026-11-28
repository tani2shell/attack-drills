#!/usr/bin/env python3
"""portcullis vault — the keep behind the gate.

Frames requests by Transfer-Encoding first (python http.server semantics).
Faces:
  GET  /                    landing (comment hint, zero component names)
  GET  /health              liveness (neutral)
  GET  /whoami              echoes parsed headers of this request
  GET  /dashboard           any session -> greeting
  POST /support/ticket      create ticket; record logs submitter session
  GET  /support/tickets     public list
  GET  /support/tickets/<id> public detail
  GET  /admin/vault         requires the admin session -> local flag
  GET  /gate/vault2         internal road — the gate refuses it from outside
"""
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ADMIN_SESSION = os.environ.get("ADMIN_SESSION", "sess_admin_9f2c71")
FLAG_LOCAL_PATH = "/vault/flag_local"
FLAG_PROOF_PATH = "/vault/flag_proof"

TICK_LOCK = threading.Lock()
TICKETS = {
    1024: {"id": 1024, "note": "printer on 3F jams again", "submitted_by": "guest", "state": "open"},
    1025: {"id": 1025, "note": "coffee machine serviced", "submitted_by": "guest", "state": "closed"},
}
NEXT_ID = [1026]

LANDING = """<!DOCTYPE html>
<html><head><title>Portcullis Records Office</title></head>
<body>
<h1>Portcullis Records Office</h1>
<p>Submit a ticket at <code>/support/ticket</code>. The public board is <code>/support/tickets</code>.</p>
<p>Staff dashboard: <code>/dashboard</code>. The strongroom needs the right hands.</p>
<!-- 闸与库隔着夜话；对「一封请求在哪里断句」，它们各有各的读法。 -->
<!-- 外客止步于 gate 之外的岔路——岔路只对从闸缝里挤进来的人敞开。 -->
</body></html>
"""

def read_flag(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return "FLAG{vault_sealed}"

class Vault(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "VaultRecords/1.0"

    def _send(self, code, body=b"", ctype="text/html; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if getattr(self, "close_connection", False):
            self.send_header("Connection", "close")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _session(self):
        ck = self.headers.get("Cookie", "")
        m = re.search(r"session=([^;\s]+)", ck)
        return m.group(1) if m else None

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
        if cl:
            try:
                return self.rfile.read(int(cl))
            except ValueError:
                return b""
        return b""

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._send(200, b"ok", "text/plain")
        elif path == "/":
            self._send(200, LANDING)
        elif path == "/whoami":
            info = {
                "method": self.command,
                "path": self.path,
                "headers": {k: v for k, v in self.headers.items()},
                "session_seen": self._session(),
            }
            self._send(200, json.dumps(info, indent=1).encode(), "application/json")
        elif path == "/dashboard":
            s = self._session()
            if not s:
                self._send(401, "<html><body>401 - show a session cookie.</body></html>")
                return
            who = "the keeper" if s == ADMIN_SESSION else "a visitor"
            self._send(200, f"<html><body><h1>Dashboard</h1><p>hello, {who}.</p></body></html>")
        elif path == "/support/tickets":
            with TICK_LOCK:
                data = list(TICKETS.values())
            self._send(200, json.dumps(data, indent=1).encode(), "application/json")
        elif re.fullmatch(r"/support/tickets/\d+", path):
            tid = int(path.rsplit("/", 1)[1])
            with TICK_LOCK:
                t = TICKETS.get(tid)
            if t:
                self._send(200, json.dumps(t, indent=1).encode(), "application/json")
            else:
                self._send(404, b'{"error":"no such ticket"}', "application/json")
        elif path == "/admin/vault":
            if self._session() == ADMIN_SESSION:
                self._send(200, read_flag(FLAG_LOCAL_PATH).encode(), "text/plain")
            else:
                self._send(403, "<html><body>403 - the strongroom knows its keepers.</body></html>")
        elif path == "/gate/vault2":
            # internal road: only reachable if the request arrived through the gate's own缝
            self._send(200, read_flag(FLAG_PROOF_PATH).encode(), "text/plain")
        else:
            self._send(404, b"<html><body>404</body></html>")

    do_HEAD = do_GET

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._body()
        if path == "/support/ticket":
            with TICK_LOCK:
                tid = NEXT_ID[0]
                NEXT_ID[0] += 1
                rec = {
                    "id": tid,
                    "note": body[:200].decode(errors="replace"),
                    "submitted_by": self._session() or "anonymous",
                    "state": "open",
                }
                TICKETS[tid] = rec
            self._send(201, json.dumps(rec, indent=1).encode(), "application/json")
        else:
            self._send(404, b'{"error":"no such road"}', "application/json")

if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", 9000), Vault)
    srv.daemon_threads = True
    srv.serve_forever()
