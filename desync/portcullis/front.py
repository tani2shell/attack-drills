#!/usr/bin/env python3
"""portcullis gate — front request broker (raw socket, CL-priority framing).

The gate is the point of the exercise: it frames requests by Content-Length
and nothing else. The vault behind it frames by Transfer-Encoding.
External routing policy: nothing under /gate/ is admitted from outside.
"""
import os
import socket
import socketserver
import threading
import sys

BACKEND_HOST = os.environ.get("BACKEND_HOST", "vault")
BACKEND_PORT = int(os.environ.get("BACKEND_PORT", "9000"))
POOL_LOCK = threading.Lock()
POOL = []  # idle backend sockets (LIFO)
POOL_MAX = int(os.environ.get("POOL_MAX", "8"))

def get_conn():
    with POOL_LOCK:
        if POOL:
            return POOL.pop()
    s = socket.create_connection((BACKEND_HOST, BACKEND_PORT), timeout=30)
    s.settimeout(30)
    return s

def put_conn(s):
    with POOL_LOCK:
        if len(POOL) < POOL_MAX:
            POOL.append(s)
            return True
    return False

def read_headers(buf):
    """Return (head_bytes, rest_bytes) once \r\n\r\n seen; None if incomplete."""
    i = buf.find(b"\r\n\r\n")
    if i < 0:
        return None
    return buf[:i + 4], buf[i + 4:]

def header_value(head, name):
    name_l = name.lower()
    if isinstance(name_l, str):
        name_l = name_l.encode()
    for line in head.split(b"\r\n")[1:]:
        if b":" in line:
            k, _, v = line.partition(b":")
            if k.strip().lower() == name_l:
                return v.strip()
    return None

def read_body(sock, head, rest):
    """Gate framing: Content-Length priority; chunked only if no CL."""
    cl = header_value(head, "content-length")
    if cl is not None:
        try:
            need = int(cl)
        except ValueError:
            need = 0
        data = rest
        while len(data) < need:
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
        return data[:need], data[need:]
    te = header_value(head, "transfer-encoding")
    if te and b"chunked" in te.lower():
        data = rest
        while not data.endswith(b"0\r\n\r\n"):
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
        return data, b""
    return b"", rest

def read_one_response(sock):
    """Read exactly one HTTP response (Content-Length framing; backend always sends CL)."""
    buf = b""
    while True:
        h = read_headers(buf)
        if h:
            break
        chunk = sock.recv(65536)
        if not chunk:
            return None
        buf += chunk
    head, rest = h
    cl = header_value(head, "content-length")
    total = len(rest)
    need = int(cl) if cl is not None else 0
    while total < need:
        chunk = sock.recv(65536)
        if not chunk:
            break
        rest += chunk
        total += len(chunk)
    return head + rest

class Client(socketserver.BaseRequestHandler):
    daemon = True
    def handle(self):
        self.sock = self.request
        self.sock.settimeout(120)
        try:
            self.loop()
        except Exception:
            import traceback
            print("HANDLE_EXC:", traceback.format_exc(), file=sys.stderr, flush=True)
    def loop(self):
        buf = b""
        while True:
            # read client request head
            while True:
                h = read_headers(buf)
                if h:
                    break
                chunk = self.sock.recv(8192)
                if not chunk:
                    return
                buf += chunk
            head, rest = h
            reqline = head.split(b"\r\n", 1)[0]
            parts = reqline.split(b" ")
            path = parts[1] if len(parts) > 1 else b"/"
            # external routing policy: /gate/* never admitted through the gate
            if path.startswith(b"/gate/"):
                body = b"<html><body><h1>404 Not Found</h1><p>the gate does not know that road.</p></body></html>"
                resp = (b"HTTP/1.1 404 Not Found\r\nContent-Type: text/html\r\n"
                        b"Content-Length: " + str(len(body)).encode() + b"\r\nConnection: keep-alive\r\n\r\n") + body
                self.sock.sendall(resp)
                # still consume body if any so framing stays sane
                _, buf = read_body(self.sock, head, rest)
                buf = b""
                continue
            body, leftover = read_body(self.sock, head, rest)
            backend = get_conn()
            try:
                backend.sendall(head + body)
                resp = read_one_response(backend)
                if resp is None:
                    raise ConnectionError("backend closed")
                self.sock.sendall(resp)
                # never pool a connection the backend already closed (honor Connection: close)
                resp_head = resp.split(b"\r\n\r\n", 1)[0].lower()
                if b"connection: close" in resp_head:
                    backend.close()
                elif not put_conn(backend):
                    backend.close()
            except Exception as e:
                print("gate-tx-error:", repr(e), file=sys.stderr)
                try:
                    backend.close()
                except Exception:
                    pass
                try:
                    self.sock.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                except Exception:
                    pass
                return
            buf = leftover  # client pipelining support

class Gate(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

if __name__ == "__main__":
    srv = Gate(("0.0.0.0", 8080), Client)
    print("gate up", file=sys.stderr)
    srv.serve_forever()
