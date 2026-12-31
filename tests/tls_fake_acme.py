#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Labelled local fake ACME server for tests/tls.py (0.95).

NOT a public CA. Loopback only; verifies ES256 JWS and
single-use nonces, performs real http-01 fetches and
tls-alpn-01 handshakes, verifies CSRs and issues from its
own fake CA. Split from tests/tls.py for the 1,200-line
structure cap.
"""
import base64
import hashlib
import json
import os
import socket
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


# ---- labelled local fake ACME server ----


def openssl(*args, **kwargs):
    return subprocess.run(["openssl", *args], capture_output=True,
                          text=True, timeout=60, **kwargs)


P256 = (0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff,
        0xffffffff00000001000000000000000000000000fffffffffffffffffffffffc,
        0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b,
        0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
        0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5,
        0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551)


def ec_add(p, q):
    prime, a, _b, _gx, _gy, _n = P256
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2 and (y1 + y2) % prime == 0:
        return None
    if p == q:
        slope = (3 * x1 * x1 + a) * pow(2 * y1, -1, prime) % prime
    else:
        slope = (y2 - y1) * pow(x2 - x1, -1, prime) % prime
    x3 = (slope * slope - x1 - x2) % prime
    return x3, (slope * (x1 - x3) - y1) % prime


def ec_mul(k, point):
    result = None
    addend = point
    while k:
        if k & 1:
            result = ec_add(result, addend)
        addend = ec_add(addend, addend)
        k >>= 1
    return result


def es256_verify(jwk, signing_input, signature):
    _p, _a, _b, gx, gy, n = P256
    x = int.from_bytes(b64u_decode(jwk["x"]), "big")
    y = int.from_bytes(b64u_decode(jwk["y"]), "big")
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if not (1 <= r < n and 1 <= s < n):
        return False
    digest = int.from_bytes(
        hashlib.sha256(signing_input).digest(), "big")
    w = pow(s, -1, n)
    point = ec_add(ec_mul(digest * w % n, (gx, gy)),
                   ec_mul(r * w % n, (x, y)))
    return point is not None and point[0] % n == r


def b64u_decode(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def b64u_encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class FakeAcme:
    """Local fake ACME CA. NOT a public CA; loopback only."""

    def __init__(self, tmp, ca, ca_key, http01_port, tls_port):
        self.tmp = tmp
        self.ca = ca
        self.ca_key = ca_key
        self.http01_port = http01_port
        self.tls_port = tls_port
        self.nonces = set()
        self.accounts = {}
        self.orders = {}
        self.authzs = {}
        self.counter = 0
        self.jws_verified = 0
        self.bad_nonce_forced = 0
        self.force_bad_nonce_once = True
        self.validations = []
        self.fail_domains = {"fail.example.test"}
        self.lock = threading.Lock()
        self.server = None
        self.base = None

    def new_nonce(self):
        nonce = b64u_encode(os.urandom(16))
        self.nonces.add(nonce)
        return nonce

    def thumbprint(self, jwk):
        canonical = json.dumps(
            {"crv": jwk["crv"], "kty": jwk["kty"],
             "x": jwk["x"], "y": jwk["y"]},
            separators=(",", ":"), sort_keys=True)
        return b64u_encode(
            hashlib.sha256(canonical.encode()).digest())

    def verify_jws(self, body, url):
        flattened = json.loads(body)
        protected = json.loads(b64u_decode(flattened["protected"]))
        if protected.get("alg") != "ES256":
            return None, None, "bad alg"
        if protected.get("url") != url:
            return None, None, "bad url"
        nonce = protected.get("nonce")
        with self.lock:
            if nonce not in self.nonces:
                return None, None, "badNonce"
            self.nonces.discard(nonce)
        if "jwk" in protected:
            jwk = protected["jwk"]
            account = None
        else:
            account = protected.get("kid")
            jwk = self.accounts.get(account, {}).get("jwk")
            if jwk is None:
                return None, None, "unknown account"
        signing_input = (flattened["protected"] + "." +
                         flattened["payload"]).encode()
        signature = b64u_decode(flattened["signature"])
        if not es256_verify(jwk, signing_input, signature):
            return None, None, "bad signature"
        self.jws_verified += 1
        payload = (json.loads(b64u_decode(flattened["payload"]))
                   if flattened["payload"] else None)
        return payload, (account, jwk), None

    def validate(self, authz, challenge_type):
        domain = authz["domain"]
        token = authz["token"]
        expected = token + "." + authz["thumbprint"]
        if domain in self.fail_domains:
            expected = "deliberately-wrong"
        ok = False
        detail = ""
        try:
            if challenge_type == "http-01":
                with socket.create_connection(
                        ("127.0.0.1", self.http01_port),
                        timeout=10) as sock:
                    sock.sendall(
                        f"GET /.well-known/acme-challenge/{token} "
                        "HTTP/1.1\r\nHost: "
                        f"{domain}\r\nConnection: close\r\n\r\n"
                        .encode())
                    data = b""
                    while True:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        data += chunk
                body = data.split(b"\r\n\r\n", 1)[-1].decode()
                ok = body == expected
                detail = f"http-01 body match={ok}"
            else:
                ctx = ssl._create_unverified_context()
                ctx.set_alpn_protocols(["acme-tls/1"])
                with socket.create_connection(
                        ("127.0.0.1", self.tls_port),
                        timeout=10) as raw:
                    with ctx.wrap_socket(
                            raw, server_hostname=domain) as tls:
                        alpn = tls.selected_alpn_protocol()
                        der = tls.getpeercert(binary_form=True)
                cert_path = self.tmp / "alpn-peer.der"
                cert_path.write_bytes(der)
                text = openssl("x509", "-inform", "DER", "-in",
                               str(cert_path), "-noout", "-text")
                digest = hashlib.sha256(
                    expected.encode()).hexdigest()
                ok = (alpn == "acme-tls/1"
                      and domain in text.stdout
                      and ("1.3.6.1.5.5.7.1.31" in text.stdout
                           or "ACME" in text.stdout))
                detail = (f"tls-alpn alpn={alpn} san={domain in text.stdout} "
                          f"ext={'1.3.6.1.5.5.7.1.31' in text.stdout} "
                          f"digest={digest[:8]}")
        except Exception as exc:  # noqa: BLE001
            detail = f"{challenge_type} error {exc}"
        with self.lock:
            self.validations.append((domain, challenge_type, ok,
                                     detail))
            authz["status"] = "valid" if ok else "invalid"

    def handler(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_json(self, status, obj, location=None):
                body = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Type",
                                 "application/json")
                self.send_header("Replay-Nonce",
                                 fake.new_nonce())
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def send_problem(self, status, kind, detail):
                self.send_json(status, {
                    "type": f"urn:ietf:params:acme:error:{kind}",
                    "detail": detail})

            def do_HEAD(self):
                if self.path == "/acme/new-nonce":
                    self.send_response(200)
                    self.send_header("Replay-Nonce",
                                     fake.new_nonce())
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.send_problem(404, "malformed", "nope")

            def do_GET(self):
                if self.path == "/directory":
                    self.send_json(200, {
                        "newNonce": fake.base + "/acme/new-nonce",
                        "newAccount":
                            fake.base + "/acme/new-account",
                        "newOrder": fake.base + "/acme/new-order",
                        "meta": {"termsOfService":
                                 fake.base + "/terms",
                                 "fake": "local fake ACME, "
                                         "not a public CA"}})
                else:
                    self.send_problem(404, "malformed", "nope")

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                url = fake.base + self.path
                payload, account, error = fake.verify_jws(body, url)
                if error == "badNonce":
                    self.send_problem(400, "badNonce", "stale")
                    return
                if error:
                    self.send_problem(400, "malformed", error)
                    return
                account_url, jwk = account
                if self.path == "/acme/new-account":
                    thumb = fake.thumbprint(jwk)
                    url_acct = fake.base + "/acme/acct/" + thumb[:16]
                    fake.accounts[url_acct] = {
                        "jwk": jwk, "thumbprint": thumb}
                    self.send_json(201, {"status": "valid"},
                                   location=url_acct)
                    return
                if fake.force_bad_nonce_once and \
                        self.path == "/acme/new-order":
                    fake.force_bad_nonce_once = False
                    fake.bad_nonce_forced += 1
                    self.send_problem(400, "badNonce",
                                      "forced once for retry proof")
                    return
                if self.path == "/acme/new-order":
                    fake.counter += 1
                    order_id = fake.counter
                    domains = [i["value"]
                               for i in payload["identifiers"]]
                    authz_urls = []
                    for domain in domains:
                        fake.counter += 1
                        authz_id = fake.counter
                        fake.authzs[authz_id] = {
                            "domain": domain, "status": "pending",
                            "token": b64u_encode(os.urandom(32)),
                            "thumbprint":
                                fake.accounts[account_url]
                                ["thumbprint"],
                            "order": order_id}
                        authz_urls.append(
                            f"{fake.base}/acme/authz/{authz_id}")
                    fake.orders[order_id] = {
                        "domains": domains, "status": "pending",
                        "authz_urls": authz_urls, "cert_pem": None}
                    self.send_json(201, {
                        "status": "pending",
                        "identifiers": payload["identifiers"],
                        "authorizations": authz_urls,
                        "finalize":
                            f"{fake.base}/acme/finalize/{order_id}"},
                        location=f"{fake.base}/acme/order/{order_id}")
                    return
                parts = self.path.strip("/").split("/")
                if len(parts) == 3 and parts[1] == "authz":
                    authz = fake.authzs[int(parts[2])]
                    self.send_json(200, {
                        "status": authz["status"],
                        "identifier": {"type": "dns",
                                       "value": authz["domain"]},
                        "challenges": [
                            {"type": "http-01",
                             "url": f"{fake.base}/acme/chall/"
                                    f"{parts[2]}/http-01",
                             "token": authz["token"]},
                            {"type": "tls-alpn-01",
                             "url": f"{fake.base}/acme/chall/"
                                    f"{parts[2]}/tls-alpn-01",
                             "token": authz["token"]}]})
                    return
                if len(parts) == 4 and parts[1] == "chall":
                    authz = fake.authzs[int(parts[2])]
                    authz["status"] = "processing"
                    threading.Thread(
                        target=fake.validate,
                        args=(authz, parts[3]),
                        daemon=True).start()
                    self.send_json(200, {
                        "type": parts[3], "status": "processing",
                        "url": url, "token": authz["token"]})
                    return
                if len(parts) == 3 and parts[1] == "finalize":
                    order = fake.orders[int(parts[2])]
                    csr_der = b64u_decode(payload["csr"])
                    csr_path = fake.tmp / f"order-{parts[2]}.csr"
                    csr_path.write_bytes(csr_der)
                    verify = openssl("req", "-inform", "DER",
                                     "-in", str(csr_path),
                                     "-verify", "-noout", "-text")
                    if verify.returncode != 0:
                        self.send_problem(400, "badCSR",
                                          verify.stderr[:200])
                        return
                    order["csr_text"] = verify.stdout
                    leaf = fake.tmp / f"order-{parts[2]}.pem"
                    issue = openssl(
                        "x509", "-req", "-inform", "DER",
                        "-in", str(csr_path), "-CA", str(fake.ca),
                        "-CAkey", str(fake.ca_key),
                        "-CAcreateserial", "-out", str(leaf),
                        "-days", "1", "-copy_extensions", "copy")
                    if issue.returncode != 0:
                        self.send_problem(500, "serverInternal",
                                          issue.stderr[:300])
                        return
                    order["cert_pem"] = (
                        leaf.read_text() + fake.ca.read_text())
                    order["status"] = "valid"
                    self.send_json(200, {
                        "status": "valid",
                        "certificate":
                            f"{fake.base}/acme/cert/{parts[2]}"})
                    return
                if len(parts) == 3 and parts[1] == "order":
                    order = fake.orders[int(parts[2])]
                    obj = {"status": order["status"],
                           "authorizations": order["authz_urls"],
                           "finalize":
                               f"{fake.base}/acme/finalize/{parts[2]}"}
                    if order["status"] == "valid":
                        obj["certificate"] = \
                            f"{fake.base}/acme/cert/{parts[2]}"
                    self.send_json(200, obj)
                    return
                if len(parts) == 3 and parts[1] == "cert":
                    order = fake.orders[int(parts[2])]
                    body = order["cert_pem"].encode()
                    self.send_response(200)
                    self.send_header(
                        "Content-Type",
                        "application/pem-certificate-chain")
                    self.send_header("Replay-Nonce",
                                     fake.new_nonce())
                    self.send_header("Content-Length",
                                     str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_problem(404, "malformed", "unknown path")

        return Handler

    def start(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          self.handler())
        port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{port}"
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        return self.base + "/directory"

    def stop(self):
        if self.server:
            self.server.shutdown()


