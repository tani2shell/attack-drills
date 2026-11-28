#!/usr/bin/env python3
"""mirrorvault mirror — the reflective front (raw socket, caching gate).

The mirror frames requests by Content-Length (like its sibling portcullis),
but its own habit is the lesson: it remembers answers. It keys its memory
on method+path only — who is asking (Cookie) and what was reflected
(X-Notice) count for nothing to a mirror.

External routing policy: nothing under /mirror/ is admitted from outside.
Faces served from memory when known; everything else goes to the keep.
Never-memorized roads: /drop /drops /relay /relays /admin/ (always fresh).
"""
import os
import socket
import socketserver
import sys
import threading
import time

BACKEND_HOST = os.environ.get("BACKEND_HOST", "origin")
BACKEND_PORT = int(os.environ.get("BACKEND_PORT", "9300"))
POOL_LOCK = threading.Lock()
POOL = []
POOL_MAX = int(os.environ.get("POOL_MAX", "8"))
CACHE_LOCK = threading.Lock()
CACHE = {}          # key -> (head, body, expires_ts)
CACHE_TTL = int(os.environ.get("CACHE_TTL", "120"))
NO_STORE_PREFIXES = (b"/drop", b"/relay", b"/admin/", b"/mirror/")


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
            CACHE_LOCK  # noqa: trivial touch, keep style
            POOL.append(s)
            return True
    return False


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


def read_headers(buf):
    i = buf.find(b"\r\n\r\n")
    if i < 0:
        return None
    return buf[:i + 4], buf[i + 4:]


def read_body(sock, head, rest):
    """Mirror framing: Content-Length priority; chunked only if no CL."""
    cl = header_value(head, b"content-length")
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
    te = header_value(head, b"transfer-encoding")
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
    cl = header_value(head, b"content-length")
    need = int(cl) if cl is not None else 0
    while len(rest) < need:
        chunk = sock.recv(65536)
        if not chunk:
            break
        rest += chunk
    return head + rest


def cache_key(head):
    parts = head.split(b"\r\n")[0].split(b" ")
    if len(parts) < 2:
        return None
    return parts[0] + b" " + parts[1]


def cacheable(head, resp_head):
    method = head.split(b" ", 1)[0]
    if method != b"GET":
        return False
    path = head.split(b" ")[1]
    if any(path.startswith(p) for p in NO_STORE_PREFIXES):
        return False
    if b"no-store" in resp_head.lower():
        return False
    status = head_status(resp_head)
    return status == 200


def head_status(resp_head):
    try:
        return int(resp_head.split(b" ")[1])
    except Exception:
        return 0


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
            # external routing policy: /mirror/* never admitted from outside
            if path.startswith(b"/mirror/"):
                body = b"<html><body><h1>404 Not Found</h1><p>the mirror shows no such road.</p></body></html>"
                resp = (b"HTTP/1.1 404 Not Found\r\nContent-Type: text/html\r\n"
                        b"Content-Length: " + str(len(body)).encode()
                        + b"\r\nConnection: keep-alive\r\n\r\n") + body
                self.sock.sendall(resp)
                _, buf = read_body(self.sock, head, rest)
                buf = b""
                continue
            body, leftover = read_body(self.sock, head, rest)

            key = cache_key(head)
            has_cookie = header_value(head, b"cookie") is not None
            now = time.time()
            if key and not has_cookie and head.split(b" ", 1)[0] == b"GET":
                with CACHE_LOCK:
                    ent = CACHE.get(key)
                    if ent and ent[2] > now:
                        self.sock.sendall(ent[0] + ent[1])
                        continue

            backend = get_conn()
            try:
                backend.sendall(head + body)
                resp = read_one_response(backend)
                if resp is None:
                    raise ConnectionError("origin closed")
                self.sock.sendall(resp)
                if key and not has_cookie and head.split(b" ", 1)[0] == b"GET":
                    r_head, _, r_body = resp.partition(b"\r\n\r\n")
                    if cacheable(head, r_head):
                        with CACHE_LOCK:
                            CACHE[key] = (r_head + b"\r\n\r\n", r_body, now + CACHE_TTL)
                resp_head = resp.split(b"\r\n\r\n", 1)[0].lower()
                if b"connection: close" in resp_head:
                    backend.close()
                elif not put_conn(backend):
                    backend.close()
            except Exception as e:
                print("mirror-tx-error:", repr(e), file=sys.stderr)
                try:
                    backend.close()
                except Exception:
                    pass
                try:
                    self.sock.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                except Exception:
                    pass
                return
            buf = leftover


class Mirror(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    srv = Mirror(("0.0.0.0", 8080), Client)
    print("mirror up", file=sys.stderr)
    srv.serve_forever()
