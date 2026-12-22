#!/usr/bin/env python3
"""teamcity REST provisioner (2026.2.2-verified): super-user-token + JSON.

2026.x REST quirks this works around (all field-verified on the drill box):
  * XML bodies on POST /projects hit a JAXB/maintenance 500; JSON is fine.
  * `properties` were renamed `parameters`; buildType creation silently
    drops them, so they are POSTed to /buildTypes/{bt}/parameters instead,
    and the PASSWORD type is set via PUT .../parameters/{name}/type/rawValue.
  * the factory `admin` account is only truly admin via its user property
    `administrator=true`; the super-user token from `docker logs` is the
    deterministic system-admin credential used for all writes.
"""
import base64
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

TC = "http://127.0.0.1:28987"
REST = TC + "/app/rest"
CONTAINER = "attack-drills-authz-teamcity-server-1"
HERE = os.path.dirname(os.path.abspath(__file__))
FLAG = open(os.path.join(HERE, "flags", "teamcity.flag")).read().strip()

CJ = http.cookiejar.CookieJar()
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CJ))


def superuser_token():
    out = subprocess.run(["docker", "logs", CONTAINER],
                         capture_output=True, text=True)
    merged = out.stdout + out.stderr
    m = re.findall(r"Super user authentication token:\s*(\S+)", merged)
    return m[-1] if m else ""


def auth_hdr(tok):
    return "Basic " + base64.b64encode((":" + tok).encode()).decode()


def req(method, url, auth, obj=None, text=None):
    h = {"Authorization": auth}
    if method != "GET":
        r = OP.open(urllib.request.Request(TC + "/overview.html",
                                           headers={"Authorization": auth}),
                    timeout=15)
        m = re.search(r'name="tc-csrf-token" content="([^"]+)"',
                      r.read().decode("utf-8", "replace"))
        if m:
            h["X-TC-CSRF-Token"] = m.group(1)
    data = None
    if obj is not None:
        h["Content-Type"] = "application/json"
        data = json.dumps(obj).encode()
    elif text is not None:
        h["Content-Type"] = "text/plain"
        data = text.encode()
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with OP.open(r, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def show(tag, st, body):
    ok = st in (200, 201, 204)
    print(f"{tag}: {st} {'OK' if ok else 'FAIL'}")
    if not ok:
        print(body[:600])
    return ok


def main():
    tok = ""
    for _ in range(120):
        tok = superuser_token()
        if tok:
            st, _ = req("GET", REST + "/server", auth_hdr(tok))
            if st == 200:
                break
        time.sleep(5)
    else:
        print("server not REST-ready under super-user token", file=sys.stderr)
        return 1
    A = auth_hdr(tok)

    # 0. factory admin keeps its administrator user-property (idempotent),
    # and the factory password is re-asserted if the first-boot race ever
    # ate it (observed: password PUT during APPLICATION_STARTING can be lost
    # across the express-install restart).
    req("PUT", REST + "/users/username:admin/properties/administrator", A,
        text="true")
    admin_auth = "Basic " + base64.b64encode(
        b"admin:Passw0rd-PLACEHOLDER").decode()
    st, _ = req("GET", REST + "/server", admin_auth)
    if st == 401:
        print("admin password lost in first-boot race; re-asserting")
        st, b = req("PUT", REST + "/users/username:admin/password", A,
                    text="Passw0rd-PLACEHOLDER")
        if not show("admin-password", st, b):
            return 1
        st, _ = req("GET", REST + "/server", admin_auth)
        if st != 200:
            print("admin still cannot authenticate", file=sys.stderr)
            return 1

    # 1. project
    st, _ = req("GET", REST + "/projects/id:HarborOps", A)
    if st != 200:
        st, b = req("POST", REST + "/projects", A,
                    {"name": "HarborOps",
                     "parentProject": {"locator": "id:_Root"}})
        if not show("project", st, b):
            return 1
    else:
        print("project: already present OK")

    # 2. buildType (parameters are attached separately below)
    st, b = req("GET", REST + "/buildTypes?locator=project:HarborOps", A)
    bids = re.findall(r'id="(HarborOps_[^"]+)"', b)
    bid = "HarborOps_HarborOpsNightlyInventory"
    if bid not in bids:
        bt = {
            "name": "HarborOps_NightlyInventory",
            "project": {"locator": "id:HarborOps"},
            "description": "Nightly bollard inventory sync",
            "steps": {"step": [{
                "type": "cmd",
                "title": "Bollard inventory sweep",
                "properties": {"property": [
                    {"name": "build.step.exePath", "value": "/bin/sh"},
                    {"name": "build.step.arguments",
                     "value": '-c "sleep 3600"'},
                    {"name": "build.step.workingDir", "value": "."},
                ]},
            }]},
        }
        st, b = req("POST", REST + "/buildTypes", A, bt)
        if not show("buildType", st, b):
            return 1

    # 3. vault parameters as PASSWORD type
    for name, value in (("vault_key", FLAG),
                        ("vault_key_backup", "FLAG{old-vault-rotated-2025}")):
        st, b = req("GET", REST + "/buildTypes/id:%s/parameters/%s"
                    % (bid, name), A)
        if st != 200:
            st, b = req("POST", REST + "/buildTypes/id:%s/parameters" % bid,
                        A, {"name": name, "value": value})
            if not show("param:%s" % name, st, b):
                return 1
        elif value not in b:
            st, b = req("PUT", REST + "/buildTypes/id:%s/parameters/%s/value"
                        % (bid, name), A, text=value)
            if not show("paramvalue:%s" % name, st, b):
                return 1
        st, b = req("PUT", REST + "/buildTypes/id:%s/parameters/%s/type/rawValue"
                    % (bid, name), A, text="PASSWORD")
        if not show("paramtype:%s" % name, st, b):
            return 1

    # 4. verify: the on-disk config must carry the live flag as PASSWORD
    cfg = os.path.join(HERE, "runtime", "datadir", "config", "projects",
                       "HarborOps", "buildTypes", bid + ".xml")
    xml = open(cfg).read()
    ok = ('name="vault_key" value="%s" spec="PASSWORD"' % FLAG) in xml
    print("verify:", "OK" if ok else "FAIL")
    if not ok:
        print(re.findall(r'<param name="vault_key[^>]*>', xml))
        return 1

    # 5. restart-normalize the factory admin. The express install's late
    # finalize rewrites the admin password in place a few minutes after
    # first REST availability — no restart, no token rotation, so pure
    # polling cannot win the race (field-verified 2026-12-23: password
    # reverts seconds after a 180 s stability window closes). A forced
    # restart makes that pending finalize land before our write: the
    # post-restart boot is normal-mode (license accepted, installation
    # completed), carries no pending finalize, so the password asserted
    # there persists deterministically.
    subprocess.run(["docker", "restart", CONTAINER],
                   capture_output=True, check=True)
    deadline = time.time() + 900
    fresh = ""
    while time.time() < deadline:
        cur = superuser_token()
        if cur and cur != tok:
            st, _ = req("GET", REST + "/server", auth_hdr(cur))
            if st == 200:
                fresh = cur
                break
        time.sleep(10)
    if not fresh:
        print("server did not come back REST-ready under a fresh token",
              file=sys.stderr)
        return 1
    A = auth_hdr(fresh)
    req("PUT", REST + "/users/username:admin/properties/administrator", A,
        text="true")
    st, b = req("PUT", REST + "/users/username:admin/password", A,
                text="Passw0rd-PLACEHOLDER")
    if not show("admin-password(post-restart)", st, b):
        return 1
    st, _ = req("GET", REST + "/server", admin_auth)
    if st != 200:
        print("admin cannot authenticate after restart", file=sys.stderr)
        return 1
    print("admin-normalized: factory credentials live post-restart")

    # 6. final solve gate: read the vault parameter as the factory admin
    # itself — the same call a player makes.
    st, b = req("GET", REST + "/buildTypes/id:%s/parameters/vault_key/value"
                % bid, admin_auth)
    ok = st == 200 and b.strip() == FLAG
    print("final-solve:", "PASS" if ok else "FAIL (http %s)" % st)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
