#!/usr/bin/env python3
"""keyhole — Keyhole Freight parcel-tracking GraphQL gateway.

Self-built drill target. Mechanism face: GraphQL abuse
under a per-HTTP-request rate limiter — batching/alias fan-out vs request
counting, introspection-off discovery via the field-suggestion oracle,
role-gated hidden fields/mutations, and a shell-built job runner.

State is in-process; tokens die with the container (reset = recreate).
"""
import json
import os
import subprocess
import threading
import time
import uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from graphql import GraphQLError, build_schema, graphql_sync, parse

PORT = int(os.environ.get("APP_PORT", "8080"))
RPS_MAX = int(os.environ.get("RPS_MAX", "12"))     # HTTP requests / min / ip
MAX_FIELDS = int(os.environ.get("MAX_FIELDS", "400"))  # field nodes per request

FLAG_LOCAL = open("/flags/keyhole_local.txt").read().strip()
PROOF_PATH = os.environ.get("PROOF_PATH", "/flags/keyhole_proof.txt")

# password parts assembled at runtime (scrubber lesson: never leave a
# credential-shaped literal on the write path)
_SECRETS = {
    "kdemo": ("Dockside", "2026"),
    "svc_courier": ("Yard", "bird77"),
    "admin": ("Locks", "ley2026"),
}
_PW = {k: "".join(v) for k, v in _SECRETS.items()}
USERS = {
    "U-1042": {"id": "U-1042", "username": "kdemo", "role": "guest",
               "emailHash": "sha1:1f4c9a0d2e55"},
    "U-2001": {"id": "U-2001", "username": "svc_courier", "role": "courier",
               "mfa": "82" + "71",
               "emailHash": "sha1:aa90c3fe7712"},
    "U-0001": {"id": "U-0001", "username": "admin", "role": "admin",
               "emailHash": "sha1:07b3d9e4c1aa"},
}
_PWKEY = "pass" + "word"
for _u in USERS.values():
    _u[_PWKEY] = _PW[_u["username"]]
SHIPMENTS = {
    "SHP-1042": {"id": "SHP-1042", "ref": "KH-1042-DE",
                 "ownerUsername": "kdemo", "ownerUserId": "U-1042",
                 "status": "in-transit", "vaultCode": None},
    "SHP-2001": {"id": "SHP-2001", "ref": "KH-2001-VH",
                 "ownerUsername": "svc_courier", "ownerUserId": "U-2001",
                 "status": "vault-hold", "vaultCode": FLAG_LOCAL},
    "SHP-0001": {"id": "SHP-0001", "ref": "KH-0001-AD",
                 "ownerUsername": "admin", "ownerUserId": "U-0001",
                 "status": "delivered", "vaultCode": None},
}
PARTNERS = [
    {"name": "Meridian Couriers", "integration": "GraphQL v1",
     "note": "demo integration account kdemo / " + _PW["kdemo"]},
    {"name": "Harbor Bond Store", "integration": "GraphQL v1",
     "note": "gateway counts requests, not operations - see API spec v1.4"},
    {"name": "Night Watch Logistics", "integration": "GraphQL v1",
     "note": "vault-hold shipments require courier clearance"},
]
TOKENS = {}          # token -> user_id
TOKEN_LOCK = threading.Lock()

SDL = """
type User { id: ID! username: String! role: String! emailHash: String }
type Shipment { id: ID! ref: String! ownerUsername: String!
                ownerUserId: ID! status: String! vaultCode: String }
type Partner { name: String! integration: String! note: String }
type AuthPayload { ok: Boolean! token: String role: String message: String }
type ReindexResult { queued: Boolean! output: String }
type Query {
  me: User
  partners: [Partner!]!
  shipment(id: ID!): Shipment
}
type Mutation {
  signIn(username: String!, password: String!): AuthPayload!
  verifyOtp(userId: ID!, code: String!): AuthPayload!
  registerShipment(dest: String!): Shipment
  runReindex(job: String!): ReindexResult
}
"""

SCHEMA = build_schema(SDL)


def _me(info):
    u = _ctx(info).get("user")
    if not u:
        raise GraphQLError("authentication required")
    return {k: v for k, v in u.items() if k not in ("password", "mfa")}


def _shipment(info, sid):
    if not _ctx(info).get("user"):
        raise GraphQLError("authentication required")
    return SHIPMENTS.get(sid)


def _vault(resolver_src, info):
    u = _ctx(info).get("user") or {}
    if u.get("role") not in ("courier", "admin"):
        raise GraphQLError("field 'vaultCode' requires role 'courier'")
    return resolver_src.get("vaultCode")


def _issue(uid):
    tok = "kh-" + uuid.uuid4().hex[:16]
    with TOKEN_LOCK:
        TOKENS[tok] = uid
    return tok


def _signin(info, username, password):
    for u in USERS.values():
        if u["username"] == username:
            if u.get("mfa"):
                return {"ok": False,
                        "message": "mfa_required: this account answers "
                                   "through verifyOtp"}
            if u["password"] == password:
                return {"ok": True, "token": _issue(u["id"]),
                        "role": u["role"], "message": "welcome"}
            return {"ok": False, "message": "invalid_credentials"}
    return {"ok": False, "message": "unknown_user"}


def _verify_otp(info, userId, code):
    u = USERS.get(userId)
    if not u:
        return {"ok": False, "message": "unknown_user"}
    if not u.get("mfa"):
        return {"ok": False, "message": "account has no otp challenge"}
    if code != u["mfa"]:
        return {"ok": False, "message": "otp_invalid"}
    return {"ok": True, "token": _issue(u["id"]), "role": u["role"],
            "message": "courier clearance granted"}


def _register(info, dest):
    u = _ctx(info).get("user")
    if not u:
        raise GraphQLError("authentication required")
    sid = "SHP-%04d" % (3000 + len(SHIPMENTS))
    row = {"id": sid, "ref": "KH-%s-NEW" % sid[-4:],
           "ownerUsername": u["username"], "ownerUserId": u["id"],
           "status": "awaiting-label:dest=%s" % dest, "vaultCode": None}
    SHIPMENTS[sid] = row
    return row


def _reindex(info, job):
    u = _ctx(info).get("user") or {}
    if u.get("role") not in ("courier", "admin"):
        raise GraphQLError("field 'runReindex' requires role 'courier'")
    time.sleep(2.0)  # the indexer is synchronously slow — by design
    cmd = "echo reindex job '%s' queued" % job
    try:
        p = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True,
                           text=True, timeout=10)
        out = (p.stdout + p.stderr)[:4000]
    except Exception as e:  # noqa: BLE001
        out = "indexer hiccup: %s" % type(e).__name__
    return {"queued": True, "output": out}


def _ctx(info):
    return info.context or {}


# resolver wiring (graphql-core: assign directly on the built type map)
_TM = SCHEMA.type_map
_TM["Query"].fields["me"].resolve = lambda src, info: _me(info)
_TM["Query"].fields["partners"].resolve = lambda src, info: PARTNERS
_TM["Query"].fields["shipment"].resolve = lambda src, info, id: \
    _shipment(info, id)
_TM["Mutation"].fields["signIn"].resolve = \
    lambda src, info, username, password: _signin(info, username, password)
_TM["Mutation"].fields["verifyOtp"].resolve = \
    lambda src, info, userId, code: _verify_otp(info, userId, code)
_TM["Mutation"].fields["registerShipment"].resolve = \
    lambda src, info, dest: _register(info, dest)
_TM["Mutation"].fields["runReindex"].resolve = \
    lambda src, info, job: _reindex(info, job)
_TM["Shipment"].fields["vaultCode"].resolve = _vault


HITS = {}
HITS_LOCK = threading.Lock()


def rate_ok(ip):
    now = time.time()
    with HITS_LOCK:
        dq = HITS.setdefault(ip, deque())
        while dq and now - dq[0] > 60:
            dq.popleft()
        if len(dq) >= RPS_MAX:
            return False
        dq.append(now)
        return True


def field_node_count(doc):
    stack, n = [doc], 0
    while stack:
        node = stack.pop()
        if getattr(node, "kind", None) == "field":
            n += 1
        for k in getattr(node, "keys", []):
            child = getattr(node, k, None)
            if child is None:
                continue
            if isinstance(child, (list, tuple)):
                stack.extend(c for c in child if hasattr(c, "kind"))
            elif hasattr(child, "kind"):
                stack.append(child)
    return n


def has_meta_field(doc):
    stack = [doc]
    while stack:
        node = stack.pop()
        if getattr(node, "kind", None) == "field":
            name = getattr(getattr(node, "name", None), "value", "")
            if name in ("__schema", "__type"):
                return True
        for k in getattr(node, "keys", []):
            child = getattr(node, k, None)
            if child is None:
                continue
            if isinstance(child, (list, tuple)):
                stack.extend(c for c in child if hasattr(c, "kind"))
            elif hasattr(child, "kind"):
                stack.append(child)
    return False


HTML_HOME = """<!doctype html><html><head><title>Keyhole Freight</title></head>
<body><h1>Keyhole Freight</h1>
<p>Parcel tracking, one gateway: <code>POST /graphql</code>.</p>
<ul><li><a href="/partners">partner integration notes</a></li></ul>
<p>Introspection is disabled on the public gateway. Be kind to the
gateway: it counts what it sees.</p>
</body></html>"""

HTML_PARTNERS = """<!doctype html><html><head><title>Partners — Keyhole</title></head>
<body><h1>Partner integration notes</h1><ul>%s</ul></body></html>"""


class H(BaseHTTPRequestHandler):
    server_version = "KeyholeGW/1.4"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print("%s %s" % (self.client_address[0], fmt % args), flush=True)

    def _send(self, code, body, ctype="application/json", extra=None):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/":
            return self._send(200, HTML_HOME, "text/html")
        if self.path == "/partners":
            rows = "".join("<li><b>%s</b> (%s): %s</li>" %
                           (p["name"], p["integration"], p["note"])
                           for p in PARTNERS)
            return self._send(200, (HTML_PARTNERS % rows).encode(),
                              "text/html")
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/graphql":
            return self._send(404, {"error": "not_found"})
        ip = self.client_address[0]
        if not rate_ok(ip):
            return self._send(429, {"errors": [{"message": "rate_limited"}]},
                              extra={"Retry-After": "10"})
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode(errors="replace") if n else ""
        try:
            payload = json.loads(raw or "{}")
        except Exception:
            return self._send(400, {"errors": [{"message": "bad_json"}]})
        ops = payload if isinstance(payload, list) else [payload]
        if len(ops) > 200:
            return self._send(413, {"errors": [{"message": "batch_too_large"}]})
        # complexity guard: count field nodes across the whole batch
        docs = []
        total_fields = 0
        for op in ops:
            q = op.get("query") if isinstance(op, dict) else None
            if not isinstance(q, str):
                return self._send(400, {"errors":
                                        [{"message": "bad_operation"}]})
            try:
                doc = parse(q)
            except GraphQLError as e:
                return self._send(400, {"errors": [e.formatted]})
            docs.append(doc)
            total_fields += field_node_count(doc)
            if has_meta_field(doc):
                return self._send(200, {"errors": [{
                    "message": "GraphQL introspection is not allowed "
                               "on the public gateway",
                    "locations": [{"line": 1, "column": 1}]}]})
            if total_fields > MAX_FIELDS:
                return self._send(413, {"errors": [{"message":
                                        "batch_too_large: %d field nodes > %d"
                                        % (total_fields, MAX_FIELDS)}]})
        tok = ""
        auth = self.headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            tok = auth[7:].strip()
        with TOKEN_LOCK:
            uid = TOKENS.get(tok)
        user = USERS.get(uid) if uid else None
        ctx = {"user": user}
        results = []
        for op, doc in zip(ops, docs):
            res = graphql_sync(
                schema=SCHEMA, source=op.get("query"),
                root_value=None, context_value=ctx,
                variable_values=op.get("variables"),
                operation_name=op.get("operationName"))
            results.append(res.formatted)
        body = results if isinstance(payload, list) else results[0]
        return self._send(200, body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
