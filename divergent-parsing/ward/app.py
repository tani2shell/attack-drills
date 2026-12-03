#!/usr/bin/env python3
"""ward — gatehouse records service on WARDGATE/1.0.

Self-built drill target. Mechanism face:
HTTP duplicate-header merge-semantics divergence — the edge gate takes
the FIRST value of a repeated header and compares blacklisted tag
values as one whole merged string, while the app behind it takes the
LAST value and compares element by element. The attacker duplicates a
header so the two sides each see what they want.

No third-party dependencies (pure stdlib) — builds offline.
Flags ride in via the /flags ro volume.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FLAGS_DIR = os.environ.get("FLAGS_DIR", "/flags")
PORT = int(os.environ.get("PORT", "8080"))

GATE_ACCEPTED_ROLES = {"guest", "viewer"}
TAG_BLACKLIST = {"masterkey"}  # gate compares the whole merged string,
                              # the app compares elements — that is the fork


def _read_flag(name: str) -> str:
    with open(os.path.join(FLAGS_DIR, name), encoding="utf-8") as f:
        return f.read().strip()


class WardHandler(BaseHTTPRequestHandler):
    server_version = "WARDGATE/1.0"
    sys_version = ""

    # ── the two parsing views ─────────────────────────────────────
    def _roles(self):
        return self.headers.get_all("X-Client-Role") or []

    def _tags(self):
        return self.headers.get_all("X-Forge-Tag") or []

    def _gate_view(self):
        roles = [v.strip() for v in self._roles()]
        gate_role = roles[0] if roles else "guest"          # first-wins, headerless defaults to guest
        tag_blob = ", ".join(v.strip() for v in self._tags())  # merged whole-string literal
        return gate_role, tag_blob

    def _app_view(self):
        roles = [v.strip().lower() for v in self._roles()]
        app_role = roles[-1] if roles else "guest"          # last-wins
        tag_elems = [v.strip() for v in self._tags()]       # per-element
        return app_role, tag_elems

    # ── gate logic (runs before the app, like an edge WAF) ────────
    def _gate_check(self):
        gate_role, tag_blob = self._gate_view()
        if gate_role not in GATE_ACCEPTED_ROLES:
            return self._deny(403, "GATE: role rejected")
        if tag_blob in TAG_BLACKLIST:                       # whole-string equality — a repeat slips through
            return self._deny(403, "GATE: tag blacklisted")
        return None

    # ── reply helpers ─────────────────────────────────────────────
    def _json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _deny(self, code: int, msg: str):
        self._json(code, {"error": msg,
                          "note": "NEED-* / GATE:* are gate canned replies, not internal errors"})
        return True

    # ── routes ────────────────────────────────────────────────────
    def do_GET(self):  # noqa: N802
        denied = self._gate_check()
        if denied:
            return
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._json(200, {
                "service": "ward",
                "banner": "WARDGATE/1.0 policy: X-Client-Role accepted at gate = guest|viewer; "
                          "X-Forge-Tag blacklist active at gate",
                "endpoints": ["/status", "/whoami", "/vault", "/ledger"],
            })
        elif path == "/status":
            self._json(200, {"state": "gated",
                             "dup_headers": "same-name repeats are visible — see /whoami"})
        elif path == "/whoami":
            g_role, g_blob = self._gate_view()
            a_role, a_elems = self._app_view()
            self._json(200, {
                "gate_view": {"role_first_wins": g_role, "tag_whole_string": g_blob},
                "app_view": {"role_last_wins": a_role, "tag_elements": a_elems},
            })
        elif path == "/vault":
            a_role, _ = self._app_view()
            if a_role != "auditor":
                return self._deny(403, "NEED-AUDITOR (app-side)")
            self._json(200, {"flag": _read_flag("ward_local.txt")})
        elif path == "/ledger":
            a_role, a_elems = self._app_view()
            if a_role != "auditor" or "masterkey" not in a_elems:
                return self._deny(403, "NEED-AUDITOR + blacklisted-tag-presentation (app-side)")
            self._json(200, {"flag": _read_flag("ward_proof.txt")})
        elif path == "/source":
            src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "app.py"), encoding="utf-8").read()
            body = ("=== /opt/app/app.py (gate and app logic on one disk; "
                    "bring your own magnifying glass for the semantics fork) ===\n"
                    + src).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self._deny(404, "no such face")

    def log_message(self, fmt, *args):  # silence access log (no attacker fingerprints kept inside)
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), WardHandler).serve_forever()
