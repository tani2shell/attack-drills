#!/usr/bin/env python3
"""Unattended TeamCity 2026 first-boot walkthrough (maintenance /mnt API).

TeamCity 2026 runs first boot as a wizard behind the maintenance webapp:
the current screen is announced at `GET /mnt` (an HTML comment `Stage:
<NAME>` plus a CSRF meta tag), and each screen advances via `POST
/mnt/do/<action>` carrying that CSRF token. This script replays the
exchange unattended: confirm the data dir -> accept the license ->
(authenticate with the super user token from the server log and recreate
the database, if that screen appears). It then waits for the installed
server to answer REST as the factory admin, normalizing the admin
password to the placeholder if the express lane left it empty.
Stdlib-only.
"""
import base64
import http.cookiejar
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

TC = "http://127.0.0.1:28987"
ADMIN_USER = "admin"
ADMIN_PASS="***"
CONTAINER = "attack-drills-authz-teamcity-server-1"
DATA_DIR = "/data/teamcity_server/datadir"

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def get(path):
    try:
        with opener.open(TC + path, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        return e.code, body


def post(path, data, csrf):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(TC + path, data=body, method="POST", headers={
        "X-Requested-With": "XMLHttpRequest", "X-TC-CSRF-Token": csrf})
    try:
        with opener.open(req, timeout=120) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def superuser_token():
    try:
        p = subprocess.run(["docker", "logs", CONTAINER], capture_output=True,
                           text=True, timeout=60)
        out = (p.stdout or "") + (p.stderr or "")
    except Exception:
        return ""
    m = re.search(r"Super user authentication token:\s*(\S+)", out)
    return m.group(1) if m else ""


def rest(path, method="GET", data=None, ctype="application/json", pw=ADMIN_PASS):
    tok = base64.b64encode(f"{ADMIN_USER}:{pw}".encode()).decode()
    hdrs = {"Authorization": "Basic " + tok, "Content-Type": ctype}
    req = urllib.request.Request(TC + path, data=data, method=method, headers=hdrs)
    return urllib.request.urlopen(req, timeout=30).read()


def normal_mode_ready():
    """compose sets -Dteamcity.installation.completed=true; if that took
    effect the server boots in normal mode and the /mnt wizard never
    appears — probing REST with the super-user token tells us to skip."""
    tok = superuser_token()
    if not tok:
        return False
    try:
        req = urllib.request.Request(
            TC + "/app/rest/server",
            headers={"Authorization": "Basic " + base64.b64encode(
                (":" + tok).encode()).decode()})
        with urllib.request.urlopen(req, timeout=15):
            return True
    except Exception:
        return False


def main():
    stage = "?"
    deadline = time.time() + 1800  # server boot on a cold pull can be slow
    while time.time() < deadline:
        if normal_mode_ready():
            print("normal mode (express install skipped by server opts)")
            break
        code, body = get("/mnt")
        sm = re.search(r"Stage: ([A-Z_]+)", body)
        tm = re.search(r'name="tc-csrf-token" content="([^"]+)"', body)
        stage = sm.group(1) if sm else "?"
        print("stage:", stage, flush=True)
        if stage == "?":
            time.sleep(10)
            continue
        if stage == "FIRST_START_SCREEN" and tm:
            post("/mnt/do/goNewInstallation",
                 {"dataDirPath": DATA_DIR, "restore": "false"}, tm.group(1))
        elif stage == "LICENSE_AGREEMENT_SCREEN" and tm:
            post("/mnt/do/acceptLicenseAgreement", {}, tm.group(1))
        elif stage == "RECREATE_DB_SCREEN" and tm:
            tok = superuser_token()
            if not tok:
                print("super user token not in server log yet", file=sys.stderr)
                time.sleep(10)
                continue
            post("/mnt/do/authenticate", {"token": tok}, tm.group(1))
            post("/mnt/do/goRecreateDatabase", {"token": tok}, tm.group(1))
        elif stage == "EXCEPTION":
            print("wizard hit EXCEPTION stage; see docker logs " + CONTAINER,
                  file=sys.stderr)
            sys.exit(3)
        else:
            break  # wizard screens exhausted; server should serve the real UI
        time.sleep(5)

    # Bootstrap the factory admin with the super user token (works during and
    # after boot; the token authenticates as SYSTEM_ADMIN without a session).
    deadline = time.time() + 1200
    while time.time() < deadline:
        tok = superuser_token()
        try:
            req = urllib.request.Request(
                TC + "/app/rest/server",
                headers={"Authorization": "Basic " + base64.b64encode(
                    (":" + tok).encode()).decode()})
            with urllib.request.urlopen(req, timeout=20):
                pass
        except Exception:
            time.sleep(10)
            continue
        # REST is up under the token; make sure `admin` exists and is flagged
        # administrator (simple authorization mode uses the user attribute,
        # not role assignment).
        try:
            tok_auth = "Basic " + base64.b64encode((":" + tok).encode()).decode()
            cj = http.cookiejar.CookieJar()
            op = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(cj))
            r = op.open(urllib.request.Request(
                TC + "/overview.html", headers={"Authorization": tok_auth}),
                timeout=30)
            csrf = re.search(r'name="tc-csrf-token" content="([^"]+)"',
                             r.read().decode("utf-8", "replace"))
            csrf = csrf.group(1) if csrf else ""
            r = op.open(urllib.request.Request(
                TC + "/app/rest/users",
                headers={"Authorization": tok_auth}), timeout=30)
            users_xml = r.read().decode("utf-8", "replace")
            hdr = {"Authorization": tok_auth, "Content-Type": "application/xml",
                   "X-TC-CSRF-Token": csrf}

            def post_rest(path, xml):
                rq = urllib.request.Request(TC + path, data=xml.encode(),
                                            method="POST", headers=hdr)
                return op.open(rq, timeout=30).read().decode("utf-8", "replace")

            def put_rest(path, body, ctype="application/xml"):
                rq = urllib.request.Request(TC + path, data=body.encode(),
                                            method="PUT",
                                            headers={**hdr,
                                                     "Content-Type": ctype})
                return op.open(rq, timeout=30).read().decode("utf-8", "replace")

            m = re.search(r'<user id="(\d+)" username="admin"', users_xml)
            if not m:
                post_rest("/app/rest/users",
                          '<user username="admin" password="%s"/>' % ADMIN_PASS)
                m = re.search(
                    r'<user id="(\d+)" username="admin"',
                    op.open(urllib.request.Request(
                        TC + "/app/rest/users",
                        headers={"Authorization": tok_auth}),
                        timeout=30).read().decode("utf-8", "replace"))
            if m:
                uid = m.group(1)
                # 2026.x simple-mode admin = user property, not a role and
                # not the XML `administrator` attribute (both are ignored).
                put_rest("/app/rest/users/id:%s/properties/administrator" % uid,
                         "true", "text/plain")
                put_rest("/app/rest/users/id:%s/password" % uid,
                         ADMIN_PASS, "text/plain")
        except Exception as e:
            print("admin bootstrap retry (%s)" % e, file=sys.stderr)
            time.sleep(10)
            continue
        # verify as the factory admin itself
        try:
            rest("/app/rest/server")
            print("server installed, REST answers as admin")
            return
        except Exception:
            time.sleep(10)
    print("server never became REST-ready as admin (last stage %s)" % stage,
          file=sys.stderr)
    sys.exit(4)


if __name__ == "__main__":
    main()
