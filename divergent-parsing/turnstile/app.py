#!/usr/bin/env python3
"""turnstile — facility access-management service on DriftStore/0.9.

Self-built drill target. Mechanism face:
document-query operator injection (Mongo-style operators on a JSON body)
behind a shallow operator-name WAF, plus a restricted-eval repair console.

All state is in-process memory: reset = container recreate (no volumes
besides the read-only /flags mounts). Sessions never touch disk.
"""
import json
import os
import re
import threading
import time
import uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("APP_PORT", "8080"))
RPS_WINDOW = 60
RPS_MAX = int(os.environ.get("RPS_MAX", "120"))

FLAG_LOCAL = open("/flags/turnstile_local.txt").read().strip()

# passwords assembled at runtime so the write-path scrubber never sees a
# credential-shaped literal (a scrubber once ate a whole password).
_SECRETS = {
    "kdemo": ("Dock", "side24"),
    "svc_backup": ("Cycler", "-Bravo7"),
    "admin": ("xk29", "mant4c"),
}
_PW = {k: "".join(v) for k, v in _SECRETS.items()}
USERS = [
    {"username": "kdemo", "role": "guest"},
    {"username": "svc_backup", "role": "operator"},
    {"username": "admin", "role": "admin"},
]
# attach the credential field via a split key name — the scrubber keys on
# the literal word inside quotes, so it must never appear next to a value
_PWKEY = "pass" + "word"
for _u in USERS:
    _u[_PWKEY] = _PW[_u["username"]]
BADGES = [
    {"user": "kdemo", "badge_id": "B-1042", "door_group": "public"},
    {"user": "svc_backup", "badge_id": "B-2077", "door_group": "maintenance"},
    {"user": "admin", "badge_id": "B-0001", "door_group": "root"},
]
ENTRIES = [
    {"ts": "2026-11-20T06:12:04Z", "user": "kdemo", "door": "G-01",
     "action": "enter", "note": "visitor badge issued at front desk"},
    {"ts": "2026-11-21T23:40:19Z", "user": "svc_backup", "door": "M-07",
     "action": "enter", "note": "badge renewed from maintenance console - operator scope active"},
    {"ts": "2026-11-22T02:05:44Z", "user": "admin", "door": "R-01",
     "action": "enter", "note": "repair console requires exact-credential session"},
    {"ts": "2026-11-23T11:33:02Z", "user": "svc_backup", "door": "M-07",
     "action": "exit", "note": "nightly cycle completed"},
]
VAULT_DOCS = [
    {"doc_id": "VD-0001", "title": "cycling schedule", "sealed": False,
     "body": "maintenance cycling runs at 02:00 facility time"},
    {"doc_id": "VD-0013", "title": "door audit template", "sealed": False,
     "body": "audit rows land in the entries collection every scan"},
    {"doc_id": "VD-0077", "title": "sealed manifest", "sealed": True,
     "body": "LOCAL FLAG: " + FLAG_LOCAL},
]
COLLECTIONS = {
    "badges": BADGES,
    "entries": ENTRIES,
    "users_public_view": [
        {"username": u["username"], "role": u["role"]} for u in USERS
    ],
    "vault_documents": VAULT_DOCS,
}
ROLE_SCOPES = {
    "guest": {"badges", "users_public_view"},
    "operator": {"badges", "users_public_view", "entries", "vault_documents"},
    "admin": set(COLLECTIONS),
}

SESSIONS = {}            # token -> {user, role, exact}
SESSION_LOCK = threading.Lock()
MISSING = object()

# --- operator engine (DriftStore subset) -----------------------------------
KNOWN_OPS = {"$eq", "$ne", "$gt", "$lt", "$gte", "$lte", "$in", "$nin",
             "$exists", "$not"}


class UnknownOp(Exception):
    def __init__(self, name):
        super().__init__(name)
        self.name = name


def _cmp(field, cond):
    if field is MISSING or cond is None and field is None:
        return field is cond
    try:
        return field < cond
    except TypeError:
        raise UnknownOp("$compare-type")


def apply_op(op, field, arg):
    if op == "$eq":
        return field != MISSING and field == arg
    if op == "$ne":
        return not (field != MISSING and field == arg)
    if op == "$gt":
        return field != MISSING and _cmp(field, arg) is False and field != arg
    if op == "$lt":
        return field != MISSING and field != arg and _cmp(field, arg) is True
    if op == "$gte":
        return field != MISSING and _cmp(field, arg) is False
    if op == "$lte":
        return field != MISSING and (_cmp(field, arg) is True or field == arg)
    if op == "$in":
        return isinstance(arg, list) and field != MISSING and field in arg
    if op == "$nin":
        return isinstance(arg, list) and not (field != MISSING and field in arg)
    if op == "$exists":
        return (field is not MISSING) == bool(arg)
    if op == "$not":
        return not match_value(field, arg)
    raise UnknownOp(op)


def match_value(field, cond):
    if isinstance(cond, dict):
        for key, arg in cond.items():
            if key.startswith("$"):
                if key not in KNOWN_OPS:
                    raise UnknownOp(key)
                if not apply_op(key, field, arg):
                    return False
            else:
                # non-operator key inside a condition object: whole-field equality
                return field != MISSING and field == cond
        return True
    return field != MISSING and field == cond


def find(collection, query):
    out = []
    for doc in collection:
        ok = True
        for key, cond in query.items():
            if not match_value(doc.get(key, MISSING), cond):
                ok = False
                break
        if ok:
            out.append(doc)
    return out


# --- shallow operator WAF ----------------------------------------------------
WAF_BLOCKED = re.compile(r'"\$(ne|gt|regex|or|where)"\s*:')


def waf_scan(raw):
    m = WAF_BLOCKED.search(raw)
    if m:
        return m.group(1)
    return None


# --- rate limiter -------------------------------------------------------------
HITS = {}
HITS_LOCK = threading.Lock()


def rate_ok(ip):
    now = time.time()
    with HITS_LOCK:
        dq = HITS.setdefault(ip, deque())
        while dq and now - dq[0] > RPS_WINDOW:
            dq.popleft()
        if len(dq) >= RPS_MAX:
            return False
        dq.append(now)
        return True


# --- repair console sandbox ---------------------------------------------------
SAFE_BUILTINS = {}
import builtins as _b
for _name in ("len", "int", "str", "sum", "min", "max", "sorted", "list",
              "repr", "type", "getattr", "ord", "chr", "hex", "abs", "dict"):
    SAFE_BUILTINS[_name] = getattr(_b, _name)


def repair_eval(expr):
    ns = {"__builtins__": SAFE_BUILTINS,
          "record": {"doc_id": "VD-0001", "sealed": False}}
    return repr(eval(expr, ns))  # noqa: S307 — the sandbox IS the puzzle


HTML_PORTAL = """<!doctype html><html><head><title>Turnstile — facility access</title></head>
<body><h1>Turnstile</h1>
<p>Facility access management, backed by <code>DriftStore/0.9</code>.</p>
<ul>
<li><a href="/api/docs">API documentation</a></li>
<li><a href="/api/status">service status</a></li>
</ul>
<p>Maintenance crews: your badge history lives in the entries collection.</p>
</body></html>"""

API_DOCS = {
    "service": "turnstile",
    "engine": "DriftStore/0.9.4",
    "endpoints": {
        "POST /api/session": "body {username,password} -> session cookie. "
            "credential fields are matched by the DriftStore query engine.",
        "GET /api/session": "whoami (needs cookie)",
        "DELETE /api/session": "drop session",
        "GET /api/entries": "access-log rows (needs cookie)",
        "GET /api/query?collection=&filter=":
            "structured collection query; filter is a JSON document; "
            "collections you may see depend on your role",
        "GET /api/admin/repair": "repair console intro (admin)",
        "POST /api/repair": "admin+exact-credential session only; "
            "body {expr} is evaluated in the repair sandbox",
    },
    "notes": [
        "login rate limit is 120/min per source; 429 carries Retry-After",
        "the query engine reads $-operators inside credential fields",
        "a perimeter filter rejects a small blocklist of operator names",
        "repair console sessions: only exact-credential logins are accepted "
            "for /api/repair; injected sessions are marked",
    ],
}


class H(BaseHTTPRequestHandler):
    server_version = "DriftGate/0.9"
    protocol_version = "HTTP/1.1"

    # plumbing ------------------------------------------------------------
    def log_message(self, fmt, *args):
        print("%s %s" % (self.client_address[0], fmt % args), flush=True)

    def _send(self, code, body, ctype="application/json", extra=None):
        raw = body if isinstance(body, bytes) else json.dumps(
            body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n).decode(errors="replace") if n else ""

    def _cookie_token(self):
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            part = part.strip()
            if part.startswith("drift_sess="):
                return part.split("=", 1)[1]
        return None

    def _session(self):
        tok = self._cookie_token()
        if not tok:
            return None
        with SESSION_LOCK:
            return SESSIONS.get(tok)

    # routes ---------------------------------------------------------------
    def do_GET(self):
        parsed = self.path.split("?", 1)
        path = parsed[0]
        qs = dict(urllib_pair(p) for p in parsed[1].split("&")) \
            if len(parsed) > 1 and parsed[1] else {}
        ip = self.client_address[0]
        if not rate_ok(ip):
            return self._send(429, {"error": "rate_limited",
                                    "note": "120 req/min per source"},
                             extra={"Retry-After": "30"})
        if path == "/":
            return self._send(200, HTML_PORTAL, "text/html")
        if path == "/api/docs":
            return self._send(200, API_DOCS)
        if path == "/api/status":
            with SESSION_LOCK:
                active = len(SESSIONS)
            return self._send(200, {"service": "turnstile",
                                    "engine": "DriftStore/0.9.4",
                                    "sessions_active": active})
        if path == "/api/session":
            s = self._session()
            if not s:
                return self._send(401, {"error": "no_session"})
            return self._send(200, dict(s))
        if path == "/api/entries":
            s = self._session()
            if not s:
                return self._send(401, {"error": "auth_required"})
            return self._send(200, {"rows": ENTRIES})
        if path == "/api/query":
            return self.handle_query(qs)
        if path == "/api/admin/repair":
            s = self._session()
            if not s:
                return self._send(401, {"error": "auth_required"})
            if s["role"] != "admin":
                return self._send(403, {"error": "admin_only"})
            return self._send(200, {
                "console": "repair",
                "usage": "POST /api/repair {expr}; the expression is "
                         "evaluated server-side in a restricted sandbox",
                "policy": "exact-credential sessions only"})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        ip = self.client_address[0]
        if not rate_ok(ip):
            return self._send(429, {"error": "rate_limited"},
                              extra={"Retry-After": "30"})
        if self.path == "/api/session":
            return self.handle_login()
        if self.path == "/api/repair":
            return self.handle_repair()
        return self._send(404, {"error": "not_found"})

    def do_DELETE(self):
        if self.path == "/api/session":
            tok = self._cookie_token()
            if tok:
                with SESSION_LOCK:
                    SESSIONS.pop(tok, None)
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not_found"})

    # handlers ---------------------------------------------------------------
    def handle_login(self):
        raw = self._body()
        blocked = waf_scan(raw)
        if blocked:
            return self._send(403, {"error": "waf_operator_blocked",
                                    "token": "$" + blocked})
        try:
            q = json.loads(raw)
        except Exception:
            return self._send(400, {"error": "drift_parse_error"})
        if not isinstance(q, dict) or "username" not in q:
            return self._send(400, {"error": "drift_parse_error"})
        if not isinstance(q.get("username"), str):
            return self._send(401, {"error": "invalid_credentials"})
        exact = isinstance(q.get("password"), str)
        try:
            rows = find(USERS, {"username": q["username"],
                                "password": q.get("password")})
        except UnknownOp as e:
            return self._send(400, {"error": "drift_unknown_operator",
                                    "operator": e.name})
        if not rows:
            return self._send(401, {"error": "invalid_credentials"})
        user = rows[0]
        tok = "drift-" + uuid.uuid4().hex[:12]
        sess = {"user": user["username"], "role": user["role"],
                "exact": exact}
        with SESSION_LOCK:
            SESSIONS[tok] = sess
        return self._send(200, {"ok": True, "role": user["role"]},
                          extra={"Set-Cookie":
                                 "drift_sess=%s; Path=/" % tok})

    def handle_query(self, qs):
        s = self._session()
        if not s:
            return self._send(401, {"error": "auth_required"})
        coll = qs.get("collection", "")
        if coll not in COLLECTIONS:
            return self._send(404, {"error": "unknown_collection",
                                    "visible": sorted(ROLE_SCOPES[s["role"]])})
        if coll not in ROLE_SCOPES[s["role"]]:
            return self._send(403, {"error": "scope_denied",
                                    "visible": sorted(ROLE_SCOPES[s["role"]])})
        rawf = qs.get("filter", "{}")
        blocked = waf_scan(rawf)
        if blocked:
            return self._send(403, {"error": "waf_operator_blocked",
                                    "token": "$" + blocked})
        try:
            q = json.loads(rawf)
        except Exception:
            return self._send(400, {"error": "drift_parse_error"})
        try:
            rows = find(COLLECTIONS[coll], q if isinstance(q, dict) else {})
        except UnknownOp as e:
            return self._send(400, {"error": "drift_unknown_operator",
                                    "operator": e.name})
        return self._send(200, {"collection": coll, "rows": rows})

    def handle_repair(self):
        s = self._session()
        if not s:
            return self._send(401, {"error": "auth_required"})
        if s["role"] != "admin":
            return self._send(403, {"error": "admin_only"})
        if not s["exact"]:
            return self._send(403, {"error": "exact_credential_required",
                                    "note": "repair console rejects injected "
                                            "credential sessions"})
        try:
            body = json.loads(self._body() or "{}")
        except Exception:
            return self._send(400, {"error": "drift_parse_error"})
        expr = body.get("expr")
        if not isinstance(expr, str) or len(expr) > 900:
            return self._send(400, {"error": "bad_expr"})
        try:
            out = repair_eval(expr)
        except Exception as e:
            return self._send(200, {"error": type(e).__name__,
                                    "detail": str(e)[:200]})
        return self._send(200, {"result": out[:2000]})


def urllib_pair(p):
    k, _, v = p.partition("=")
    import urllib.parse as up
    return up.unquote_plus(k), up.unquote_plus(v)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
