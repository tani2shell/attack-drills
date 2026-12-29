#!/usr/bin/env python3
"""sigfetch.py — minimal AWS SigV4 GET, stdlib only (no SDK needed).

Fetches one object from an S3-compatible endpoint and prints its body.
In this drill the object store speaks S3 but ships no CLI you can lean on —
signing four headers by hand is the whole last step.

Usage:
    python3 sigfetch.py <host:port> <bucket> <key> <access_key> <secret_key>

Example (this drill, after ./RESET.sh):
    python3 sigfetch.py 127.0.0.1:29008 medical-records restricted/flag.dcm \
        forestay_admin fs_m1n10_s3cr3t_2025
"""
import datetime
import hashlib
import hmac
import sys
import urllib.request

def sign(key, msg):
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()

def get(hostport, bucket, key, access_key, secret_key):
    t = datetime.datetime.now(datetime.timezone.utc)
    amz_date = t.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = t.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(b"").hexdigest()
    canonical_headers = (
        f"host:{hostport}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n"
    )
    canonical_request = (
        f"GET\n/{bucket}/{key}\n\n{canonical_headers}\n"
        f"host;x-amz-content-sha256;x-amz-date\n{payload_hash}"
    )
    scope = f"{date_stamp}/us-east-1/s3/aws4_request"
    string_to_sign = (
        "AWS4-HMAC-SHA256\n"
        f"{amz_date}\n{scope}\n"
        f"{hashlib.sha256(canonical_request.encode()).hexdigest()}"
    )
    k = sign(("AWS4" + secret_key).encode(), date_stamp)
    k = sign(k, "us-east-1")
    k = sign(k, "s3")
    k = sign(k, "aws4_request")
    signature = hmac.new(k, string_to_sign.encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request(f"http://{hostport}/{bucket}/{key}")
    req.add_header("x-amz-date", amz_date)
    req.add_header("x-amz-content-sha256", payload_hash)
    req.add_header(
        "Authorization",
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
        f"SignedHeaders=host;x-amz-content-sha256;x-amz-date, Signature={signature}",
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read().decode(errors="replace")

if __name__ == "__main__":
    print(get(*sys.argv[1:6]))
