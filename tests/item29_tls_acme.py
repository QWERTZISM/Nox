#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 29: S6.17 local TLS differential + ACME scoping.

Scope claim, exactly: Nox TLS interoperates with the real
OpenSSL command-line tools (s_server / s_client) on
loopback with locally generated certificates, and the
ACME client completes http-01 issuance against the
labelled local fake ACME server (tests/tls_fake_acme.py),
which verifies ES256 JWS signatures and single-use
nonces and issues from its own fake CA.

NOT claimed: any public CA, live external ACME endpoint,
real domain, or production certificate. Those remain
external evidence owed by the owner (SEMANTICS S6.17).
tests/tls.py carries the deeper mTLS/SNI/rotation/policy
matrix; this suite is the OpenSSL differential.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import tls as harness  # noqa: E402  (helpers only)
from tls_fake_acme import FakeAcme  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []
areas = {}

APP = r'''
import "std/tls_acme.nx";

function print_conn(info:String):void {
    let version=tls_info_value(info.clone(),"version");
    let cipher=tls_info_value(info.clone(),"cipher");
    let alpn=tls_info_value(info.clone(),"alpn");
    let sans=tls_info_value(info.clone(),"peer_sans");
    print("version",version.to_string());
    print("cipher",cipher.to_string());
    print("alpn",alpn.to_string());
    print("peer_sans",sans.to_string());
}

let mode=arg(1);
if mode=="client" {
    // arg2 port arg3 ca arg4 servername arg5 maxv
    let config=TlsConfig();
    config.root_ca_file.append(arg(3));
    config.server_name.append(arg(4));
    config.alpn.append("http/1.1");
    let maxv_r=pyi_parse_i64(arg(5));
    config.max_version=maxv_r.unwrap();
    let port_r=pyi_parse_i64(arg(2));
    let dialed=tls_dial_session("127.0.0.1",port_r.unwrap(),
                                move config,String());
    if dialed.is_err() {
        print("dial-err",dialed.unwrap_err());
    }else {
        let conn=dialed.take();
        print("dial-ok");
        let conn_info=conn.info();
        print_conn(move conn_info);
        let _t=conn.settimeout_ms(5000);
        let _s=conn.send_text("GET / HTTP/1.0\r\n\r\n");
        let line_r=conn.recv_line(8192);
        if line_r.is_ok() {
            let line=line_r.take();
            let stripped=line.strip();
            print("first-line",stripped.to_string());
        }
        conn.close();
    }
}
if mode=="serve" {
    // arg2 port arg3 cert arg4 key
    let config=TlsConfig();
    config.cert_file.append(arg(3));
    config.key_file.append(arg(4));
    config.alpn.append("http/1.1");
    let store=TlsCertStore(arg(3),arg(4));
    let port_r=pyi_parse_i64(arg(2));
    let listener_r=tls_listen_store("127.0.0.1",
        port_r.unwrap(),move config,move store,false);
    if listener_r.is_err() {
        print("listen-err",listener_r.unwrap_err());
    }else {
        let listener=listener_r.take();
        print("listening");
        let accepted=listener.accept();
        if accepted.is_err() {
            print("accept-err",accepted.unwrap_err());
        }else {
            let conn=accepted.take();
            print("accepted");
            let conn_info=conn.info();
            print_conn(move conn_info);
            let _t=conn.settimeout_ms(5000);
            let _s=conn.send_text("hello\n");
            let line_r=conn.recv_line(8192);
            if line_r.is_ok() {
                let line=line_r.take();
                let reply=String.from("echo:");
                reply.append_owned(line.clone());
                let _e=conn.sendall(move reply);
            }
            conn.close();
        }
        listener.close();
        print("serve-done");
    }
}
if mode=="acme" {
    // arg2 directory arg3 http-port arg4 tls-port
    // arg5 cert-out arg6 key-out arg7 account-key
    let client=AcmeClient(arg(2),arg(7));
    let http_port_r=pyi_parse_i64(arg(3));
    let tls_port_r=pyi_parse_i64(arg(4));
    client.http01_port=http_port_r.unwrap();
    client.tls_alpn_port=tls_port_r.unwrap();
    client.poll_delay_ms=100;
    client.contact_email.append("admin@example.test");
    let domains_text=String.from("example.test");
    let domains=domains_text.split_byte(44);
    let obtained=client.obtain(move domains,"http-01",
                               arg(5),arg(6));
    if obtained.is_err() {
        print("acme-err",obtained.unwrap_err());
        print("acme-last-error",client.last_error.to_string());
    }else {
        let result=obtained.take();
        print("acme-ok");
        print("domains",result.domains.to_string());
        print("cert-begin",
              result.cert_pem.contains("BEGIN CERTIFICATE"));
    }
}
'''


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


def skip(area, name, why):
    skips.append(f"{area}/{name}")
    print(f"SKIP {area}/{name} ({why})")


def build_app(tmp):
    src = ROOT / "item29_tmp.nx"
    src.write_text(APP)
    exe = tmp / "tlsdiff"
    try:
        r = subprocess.run([SELF, "build", str(src), "-O2",
                            "-o", str(exe)],
                           capture_output=True, text=True,
                           timeout=300, cwd=ROOT)
    finally:
        src.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError((r.stdout + r.stderr)[:500])
    return exe


def run_client(exe, port, ca, maxv=13):
    r = subprocess.run([str(exe), "client", str(port), str(ca),
                        "localhost", str(maxv)],
                       capture_output=True, text=True,
                       timeout=60, cwd=ROOT)
    return r.stdout + r.stderr


def openssl_server(port, cert, key, extra=()):
    cmd = ["openssl", "s_server", "-accept", str(port),
           "-cert", str(cert), "-key", str(key),
           "-alpn", "http/1.1", "-www", "-naccept", "1",
           *extra]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    time.sleep(0.7)
    return proc


def finish(proc):
    try:
        out, _ = proc.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
    return out or ""


def differential(tmp, exe):
    ca, ca_key = harness.make_ca(tmp, "ca", "Nox Test CA")
    other_ca, _ = harness.make_ca(tmp, "other", "Other CA")
    cert, key = harness.make_cert(
        tmp, "server", "localhost",
        "DNS:localhost,IP:127.0.0.1", ca, ca_key)
    expired, expired_key = harness.make_expired(
        tmp, ca, ca_key)

    # Nox client vs openssl s_server (TLS 1.3 default).
    port = harness.free_port()
    proc = openssl_server(port, cert, key)
    out = run_client(exe, port, ca)
    srv = finish(proc)
    check("openssl", "client-dial-ok", "dial-ok" in out, out)
    check("openssl", "client-version-13",
          "version TLSv1.3" in out, out)
    check("openssl", "client-cipher-13",
          "cipher TLS_AES" in out
          or "cipher TLS_CHACHA20" in out, out)
    check("openssl", "client-alpn",
          "alpn http/1.1" in out, out)
    check("openssl", "client-peer-sans",
          "localhost" in out.split("peer_sans")[-1], out)
    check("openssl", "client-http-response",
          "first-line HTTP/1.0 200" in out, out)
    check("openssl", "server-selected-alpn",
          "ALPN protocols selected: http/1.1" in srv,
          srv[-600:])

    # TLS 1.2 pinned on the OpenSSL side.
    port = harness.free_port()
    proc = openssl_server(
        port, cert, key,
        ("-tls1_2", "-cipher",
         "ECDHE-RSA-AES128-GCM-SHA256"))
    out = run_client(exe, port, ca, maxv=12)
    finish(proc)
    check("openssl", "client-version-12",
          "version TLSv1.2" in out, out)
    check("openssl", "client-cipher-12",
          "AES128-GCM" in out or "AES-128-GCM" in out
          or "ECDHE-RSA-AES128" in out, out)

    # Wrong CA and expired cert are rejected by Nox.
    port = harness.free_port()
    proc = openssl_server(port, cert, key)
    out = run_client(exe, port, other_ca)
    finish(proc)
    check("openssl", "client-wrong-ca-rejected",
          "dial-err" in out, out)
    port = harness.free_port()
    proc = openssl_server(port, expired, expired_key)
    out = run_client(exe, port, ca)
    finish(proc)
    check("openssl", "client-expired-rejected",
          "dial-err" in out, out)

    # openssl s_client vs Nox server.
    port = harness.free_port()
    proc = subprocess.Popen(
        [str(exe), "serve", str(port), str(cert), str(key)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, cwd=ROOT)
    time.sleep(0.7)
    r = subprocess.run(
        ["openssl", "s_client", "-connect",
         f"127.0.0.1:{port}", "-CAfile", str(ca),
         "-servername", "localhost", "-alpn", "http/1.1",
         "-verify_return_error", "-ign_eof"],
        input="ping\n", capture_output=True, text=True,
        timeout=30)
    srv = finish(proc)
    out = r.stdout + r.stderr
    check("openssl", "sclient-verify-ok",
          "Verify return code: 0" in out, out[-800:])
    check("openssl", "sclient-version-13",
          "TLSv1.3" in out, out[-800:])
    check("openssl", "sclient-alpn",
          "ALPN protocol: http/1.1" in out, out[-800:])
    check("openssl", "sclient-echo",
          "hello" in out and "echo:ping" in out, out[-800:])
    check("openssl", "nox-server-accepted",
          "accepted" in srv and "serve-done" in srv, srv)
    check("openssl", "nox-server-version",
          "version TLSv1.3" in srv, srv)
    return ca, ca_key


def acme(tmp, exe, ca, ca_key):
    http01_port = harness.free_port()
    tls_port = harness.free_port()
    fake = FakeAcme(tmp, ca, ca_key, http01_port, tls_port)
    directory = fake.start()
    try:
        cert_out = tmp / "acme-cert.pem"
        key_out = tmp / "acme-key.pem"
        account_key = tmp / "acme-account-key.pem"
        r = subprocess.run(
            [str(exe), "acme", directory, str(http01_port),
             str(tls_port), str(cert_out), str(key_out),
             str(account_key)],
            capture_output=True, text=True, timeout=120,
            cwd=ROOT)
        out = r.stdout + r.stderr
        check("acme", "fake-http01-obtain",
              "acme-ok" in out, out[:600])
        check("acme", "fake-domains",
              "domains example.test" in out, out[:600])
        check("acme", "fake-jws-verified",
              fake.jws_verified >= 5, str(fake.jws_verified))
        check("acme", "fake-badnonce-retry",
              fake.bad_nonce_forced == 1,
              str(fake.bad_nonce_forced))
        validations = [v for v in fake.validations
                       if v[1] == "http-01"]
        check("acme", "fake-http01-validated",
              len(validations) == 1 and validations[0][2],
              str(fake.validations))
        check("acme", "fake-cert-written",
              cert_out.is_file()
              and "BEGIN CERTIFICATE" in cert_out.read_text())
        issued = harness.openssl(
            "x509", "-in", str(cert_out), "-noout",
            "-text").stdout
        check("acme", "fake-cert-san-and-issuer",
              "DNS:example.test" in issued
              and "Nox Test CA" in issued, issued[:400])
    finally:
        fake.stop()


def main():
    if shutil.which("openssl") is None:
        skip("openssl", "all", "openssl binary absent")
        print("item29_tls_acme: 0 checks, 1 skipped")
        return 0
    ver = subprocess.run(["openssl", "version"],
                         capture_output=True, text=True)
    print(ver.stdout.strip())
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        exe = build_app(tmp)
        ca, ca_key = differential(tmp, exe)
        acme(tmp, exe, ca, ca_key)
    print()
    for area in sorted(areas):
        p, f = areas[area]
        print(f"{area}: pass={p} fail={f}")
    print(f"item29_tls_acme: {checks - len(failures)}/{checks} "
          f"checks, {len(failures)} failures, "
          f"{len(skips)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
