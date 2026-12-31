#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""crypto/tls + ACME parity (0.95): mTLS, SNI multi-cert,
cert load/rotate/reload, session resumption/tickets,
cipher/version/group policy, X.509 inspection/generation,
and an ACME client (directory/order/http-01/tls-alpn-01/
finalize) against a LABELLED LOCAL FAKE ACME server.

Loopback only. No public CA, no real domains (example.test),
no real certificates: every cert is generated in a temp dir
by openssl or by Nox itself. The fake ACME server verifies
ES256 JWS signatures and single-use nonces, performs real
http-01 fetches and tls-alpn-01 handshakes, verifies the CSR
and issues from its own fake CA.
"""
import base64
import hashlib
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from tls_fake_acme import FakeAcme  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def skip(name, why):
    skips.append(name)
    print(f"SKIP {name} ({why})")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


APP = r'''
import "std/tls_acme.nx";
import "std/nx/io.nx";

function print_conn(info:String):void {
    let version=tls_info_value(info.clone(),"version");
    let cipher=tls_info_value(info.clone(),"cipher");
    let alpn=tls_info_value(info.clone(),"alpn");
    let sni=tls_info_value(info.clone(),"sni");
    let reused=tls_info_value(info.clone(),"reused");
    let peer=tls_info_value(info.clone(),"peer_subject");
    let sans=tls_info_value(info.clone(),"peer_sans");
    let group=tls_info_value(info.clone(),"group");
    print("version",version.to_string());
    print("cipher",cipher.to_string());
    print("alpn",alpn.to_string());
    print("sni",sni.to_string());
    print("reused",reused.to_string());
    print("peer",peer.to_string());
    print("peer_sans",sans.to_string());
    print("group",group.to_string());
}

let mode=arg(1);
if mode=="unit" {
    // arg2 cert, arg3 key, arg4 other key, arg5 tmpdir,
    // arg6 expired cert
    let info_r=tls_inspect_cert_file(arg(2));
    print("inspect-ok",info_r.is_ok());
    let info=info_r.take();
    print("subject",info.subject.to_string());
    print("sans",info.sans.to_string());
    print("serial-len",info.serial.length());
    print("fingerprint-len",info.fingerprint_sha256.length());
    print("valid-now",info.valid_at(info.not_before+3600));
    print("is-ca",info.is_ca);
    print("key-alg",info.key_alg.to_string());
    let pair=tls_load_key_pair(arg(2),arg(3));
    print("pair-ok",pair.is_ok());
    let mismatch=tls_load_key_pair(arg(2),arg(4));
    print("pair-mismatch-err",mismatch.is_err());
    let expired_r=tls_inspect_cert_file(arg(6));
    let expired=expired_r.take();
    print("expired-valid-2026",expired.valid_at(1767225600));
    print("expired-valid-2020",expired.valid_at(1593561600));
    let bad_version=TlsConfig();
    bad_version.min_version=13;
    bad_version.max_version=12;
    let bad_version_r=bad_version.validate();
    print("bad-version-range",bad_version_r.is_err());
    let bad_suite=TlsConfig();
    bad_suite.cipher_suites.append("TLS_BOGUS_SUITE");
    let bad_suite_r=bad_suite.validate();
    print("bad-suite-name",bad_suite_r.is_err());
    let bogus_openssl=TlsConfig();
    bogus_openssl.cipher_suites.append("ECDHE-RSA-BOGUS128");
    bogus_openssl.cert_file.append(arg(2));
    bogus_openssl.key_file.append(arg(3));
    let bogus_r=bogus_openssl.build_server_context();
    print("bogus-openssl-cipher",bogus_r.is_err());
    let mtls_no_ca=TlsConfig();
    mtls_no_ca.client_auth=2;
    let mtls_no_ca_r=mtls_no_ca.validate();
    print("mtls-requires-ca",mtls_no_ca_r.is_err());
    let cache=TlsSessionCache(2);
    cache.put("a",String.from("s1"));
    cache.put("b",String.from("s2"));
    cache.put("c",String.from("s3"));
    let fetch_a=cache.fetch("a");
    let fetch_c=cache.fetch("c");
    print("cache",cache.length(),fetch_a.length(),
          fetch_c.to_string());
    cache.put("c",String());
    print("cache-evict",cache.length());
    let self_cert=String.from(arg(5));
    self_cert.append("/nix-self.pem");
    let self_key=String.from(arg(5));
    self_key.append("/nix-self-key.pem");
    let made=tls_selfsigned(self_cert.to_string(),
                            self_key.to_string(),"nix.test",
                            "nix.test,127.0.0.1",1);
    print("selfsigned-ok",made.is_ok());
    let made_cert=made.take();
    print("selfsigned-sans",made_cert.info.sans.to_string());
    let csr_key=String.from(arg(5));
    csr_key.append("/nix-csr-key.pem");
    let csr_r=ssl_x509_csr(csr_key.to_string(),"csr.test",
                           "csr.test,www.csr.test");
    print("csr-ok",csr_r.is_ok());
    let csr=csr_r.take();
    print("csr-bytes",csr.length());
    let account_key=String.from(arg(5));
    account_key.append("/nix-account-key.pem");
    let coords_r=ssl_ec_account_key(account_key.to_string());
    print("account-key-ok",coords_r.is_ok());
    let coords=coords_r.take();
    let coord_x=tls_info_value(coords.clone(),"x");
    print("account-x-len",coord_x.length());
    let signature_r=ssl_ec_sign(account_key.to_string(),
                                String.from("signing-input"));
    print("es256-ok",signature_r.is_ok());
    let signature=signature_r.take();
    print("es256-len",signature.length());
    let b64=acme_b64u(String.from("hello?"));
    print("b64u",b64.to_string());
}
if mode=="serve" {
    // arg2 preset, arg3 port, arg4 cert, arg5 key, arg6 count,
    // arg7.. preset extras
    let preset=arg(2);
    let port_r=pyi_parse_i64(arg(3));
    let count_r=pyi_parse_i64(arg(6));
    let config=TlsConfig();
    config.cert_file.append(arg(4));
    config.key_file.append(arg(5));
    let store=TlsCertStore(arg(4),arg(5));
    let use_store=false;
    if preset=="mtls" || preset=="mtls-optional" {
        config.max_version=12;
        config.client_ca_file.append(arg(7));
        if preset=="mtls" {config.client_auth=2;}
        if preset=="mtls-optional" {config.client_auth=1;}
    }
    if preset=="sni" || preset=="sni-strict" {
        use_store=true;
        let added_a=store.add_sni("a.test",arg(7),arg(8));
        let added_wild=store.add_sni("*.wild.test",arg(9),arg(10));
        print("sni-added",added_a.is_ok(),added_wild.is_ok());
        if preset=="sni-strict" {config.sni_strict=true;}
    }
    if preset=="rotate" {use_store=true;}
    if preset=="tls12only" {
        config.max_version=12;
        config.cipher_suites.append(
            "TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256");
    }
    if preset=="tls13only" {config.min_version=13;}
    if preset=="suite256" {
        config.min_version=13;
        config.cipher_suites.append("TLS_AES_256_GCM_SHA384");
    }
    if preset=="groups" {
        config.curve_preferences.append("X25519");
    }
    if preset=="notickets" {
        config.min_version=13;
        config.session_tickets_disabled=true;
    }
    if preset=="rotate-keys" {config.min_version=13;}
    if preset=="alpn" {config.alpn.append("h2,http/1.1");}
    let listener_r=tls_listen_store(
        "127.0.0.1",port_r.unwrap(),move config,move store,
        use_store);
    if listener_r.is_err() {
        print("listen-err",listener_r.unwrap_err());
    }else {
        let listener=listener_r.take();
        print("listening");
        let count=count_r.unwrap();
        for i in range(0,count) {
            let accepted=listener.accept();
            if accepted.is_err() {
                print("accept-err",accepted.unwrap_err());
            }else {
                let conn=accepted.take();
                print("accepted");
                let conn_info=conn.info();
                print_conn(move conn_info);
                let _sent=conn.send_text("hello\n");
                let _timeout_set=conn.settimeout_ms(5000);
                let line_r=conn.recv_line(8192);
                if line_r.is_ok() {
                    let line=line_r.take();
                    if line.length()>0 {
                        let reply=String.from("echo:");
                        reply.append_owned(line.clone());
                        let _echoed=conn.sendall(move reply);
                    }
                }
                conn.close();
                if preset=="rotate-keys" && i==0 {
                    let rotated=listener.rotate_ticket_keys();
                    print("keys-rotated",rotated.is_ok());
                }
            }
        }
        listener.close();
        print("serve-done");
    }
}
if mode=="client" {
    // arg2 host arg3 port arg4 ca arg5 servername
    // arg6 clientcert arg7 clientkey arg8 session-in
    // arg9 session-out arg10 alpn arg11 minv arg12 maxv
    // arg13 cipher_suites arg14 groups
    let config=TlsConfig();
    if arg(4)!="-" {config.root_ca_file.append(arg(4));}
    if arg(5)!="-" {config.server_name.append(arg(5));}
    if arg(6)!="-" {
        config.cert_file.append(arg(6));
        config.key_file.append(arg(7));
    }
    if arg(10)!="-" {config.alpn.append(arg(10));}
    let minv_r=pyi_parse_i64(arg(11));
    let maxv_r=pyi_parse_i64(arg(12));
    config.min_version=minv_r.unwrap();
    config.max_version=maxv_r.unwrap();
    if arg(13)!="-" {config.cipher_suites.append(arg(13));}
    if arg(14)!="-" {config.curve_preferences.append(arg(14));}
    let session=String();
    if arg(8)!="-" {
        let read_r=io_open_read_bytes(arg(8),1048576);
        if read_r.is_ok() {
            let data=read_r.take();
            session.append_owned(move data);
        }
    }
    let port_r=pyi_parse_i64(arg(3));
    let dialed=tls_dial_session(arg(2),port_r.unwrap(),
                                move config,move session);
    if dialed.is_err() {
        print("dial-err",dialed.unwrap_err());
    }else {
        let conn=dialed.take();
        print("dial-ok");
        let conn_info=conn.info();
        print_conn(move conn_info);
        let _timeout_set=conn.settimeout_ms(5000);
        let hello_r=conn.recv_line(8192);
        if hello_r.is_ok() {
            let hello=hello_r.take();
            let hello_text=hello.strip();
            print("hello",hello_text.to_string());
        }
        let _sent=conn.send_text("ping\n");
        let echo_r=conn.recv_line(8192);
        if echo_r.is_ok() {
            let echo=echo_r.take();
            let echo_text=echo.strip();
            print("echo",echo_text.to_string());
        }
        if arg(9)!="-" {
            let exported=conn.session_export();
            print("session-bytes",exported.length());
            let written=io_open_write_bytes(
                arg(9),exported.clone());
            print("session-written",written.is_ok());
        }
        conn.close();
    }
}
if mode=="acme" {
    // arg2 directory arg3 challenge arg4 domains-csv
    // arg5 http-port arg6 tls-port arg7 cert-out arg8 key-out
    // arg9 account-key
    let client=AcmeClient(arg(2),arg(9));
    let http_port_r=pyi_parse_i64(arg(5));
    let tls_port_r=pyi_parse_i64(arg(6));
    client.http01_port=http_port_r.unwrap();
    client.tls_alpn_port=tls_port_r.unwrap();
    client.poll_delay_ms=100;
    client.contact_email.append("admin@example.test");
    let domains_text=String.from(arg(4));
    let domains=domains_text.split_byte(44);
    let obtained=client.obtain(move domains,arg(3),arg(7),arg(8));
    if obtained.is_err() {
        print("acme-err",obtained.unwrap_err());
        print("acme-last-error",client.last_error.to_string());
    }else {
        let result=obtained.take();
        print("acme-ok");
        print("account",result.account_url.to_string());
        print("order",result.order_url.to_string());
        print("domains",result.domains.to_string());
        print("cert-begin",
              result.cert_pem.contains("BEGIN CERTIFICATE"));
        let thumbprint=client.thumbprint_value();
        print("thumbprint-len",thumbprint.length());
    }
}
'''


def openssl(*args, **kwargs):
    return subprocess.run(["openssl", *args], capture_output=True,
                          text=True, timeout=60, **kwargs)


def make_ca(tmp, name, cn):
    cert = tmp / f"{name}.pem"
    key = tmp / f"{name}-key.pem"
    r = openssl("req", "-x509", "-newkey", "rsa:2048",
                "-keyout", str(key), "-out", str(cert),
                "-days", "2", "-nodes", "-subj", f"/CN={cn}",
                "-addext", "basicConstraints=critical,CA:TRUE")
    assert r.returncode == 0, r.stderr
    return cert, key


def make_cert(tmp, name, cn, sans, ca, ca_key, rsa=True):
    cert = tmp / f"{name}.pem"
    key = tmp / f"{name}-key.pem"
    csr = tmp / f"{name}.csr"
    keygen = "rsa:2048" if rsa else "ec"
    args = ["req", "-newkey", keygen, "-keyout", str(key),
            "-out", str(csr), "-nodes", "-subj", f"/CN={cn}"]
    if not rsa:
        args += ["-pkeyopt", "ec_paramgen_curve:P-256"]
    r = openssl(*args)
    assert r.returncode == 0, r.stderr
    ext = tmp / f"{name}.ext"
    ext.write_text(f"subjectAltName={sans}\n")
    r = openssl("x509", "-req", "-in", str(csr), "-CA", str(ca),
                "-CAkey", str(ca_key), "-CAcreateserial",
                "-out", str(cert), "-days", "2",
                "-extfile", str(ext))
    assert r.returncode == 0, r.stderr
    return cert, key


def make_expired(tmp, ca, ca_key):
    cert = tmp / "expired.pem"
    key = tmp / "expired-key.pem"
    csr = tmp / "expired.csr"
    r = openssl("req", "-newkey", "rsa:2048", "-keyout", str(key),
                "-out", str(csr), "-nodes", "-subj", "/CN=localhost")
    assert r.returncode == 0, r.stderr
    config = tmp / "ca.cnf"
    (tmp / "ca-db").mkdir(exist_ok=True)
    (tmp / "ca-db" / "index.txt").write_text("")
    (tmp / "ca-db" / "serial").write_text("1000\n")
    config.write_text(f"""
[ca]
default_ca=CA_default
[CA_default]
database={tmp}/ca-db/index.txt
serial={tmp}/ca-db/serial
new_certs_dir={tmp}/ca-db
certificate={ca}
private_key={ca_key}
default_md=sha256
policy=policy_any
copy_extensions=copy
[policy_any]
commonName=supplied
[req_ext]
subjectAltName=DNS:localhost,IP:127.0.0.1
""")
    r = openssl("ca", "-batch", "-config", str(config),
                "-in", str(csr), "-out", str(cert),
                "-startdate", "20200101000000Z",
                "-enddate", "20210101000000Z",
                "-extensions", "req_ext")
    assert r.returncode == 0, r.stderr
    return cert, key


def build(tmp):
    src = ROOT / ".tls-test.nx"
    src.write_text(APP)
    exe = tmp / "tlsapp"
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    r = subprocess.run(
        [FRONTEND, "build", str(src), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT,
        env=env)
    src.unlink(missing_ok=True)
    check("tls build", r.returncode == 0,
          (r.stdout + r.stderr)[:1500])
    return exe if r.returncode == 0 else None


def start_server(exe, preset, port, cert, key, count, *extra):
    proc = subprocess.Popen(
        [str(exe), "serve", preset, str(port), str(cert),
         str(key), str(count), *[str(e) for e in extra]],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, cwd=ROOT)
    time.sleep(0.7)
    return proc


def finish_server(proc, name, timeout=25):
    try:
        out, _ = proc.communicate(timeout=timeout)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        rc = None
    check(f"{name} server rc", rc == 0, out[-500:])
    check(f"{name} server heap", "0 live blocks" in out,
          out[-300:])
    return out


def run_client(exe, port, ca="-", servername="localhost",
               clientcert="-", clientkey="-", session_in="-",
               session_out="-", alpn="-", minv=12, maxv=0,
               suites="-", groups="-", host="127.0.0.1"):
    r = subprocess.run(
        [str(exe), "client", host, str(port), str(ca),
         servername, str(clientcert), str(clientkey),
         str(session_in), str(session_out), alpn, str(minv),
         str(maxv), suites, groups],
        capture_output=True, text=True, timeout=30, cwd=ROOT)
    return r.stdout


def py_connect(port, ca=None, servername="localhost",
               clientcert=None, clientkey=None, minv=None,
               maxv=None, alpn=None, ciphers=None, session=None,
               verify_hostname=True, ctx=None):
    if ctx is not None:
        pass
    elif ca:
        ctx = ssl.create_default_context(cafile=str(ca))
        if not verify_hostname:
            ctx.check_hostname = False
    else:
        ctx = ssl._create_unverified_context()
    if clientcert:
        ctx.load_cert_chain(str(clientcert), str(clientkey))
    if minv:
        ctx.minimum_version = minv
    if maxv:
        ctx.maximum_version = maxv
    if alpn:
        ctx.set_alpn_protocols(alpn)
    if ciphers:
        ctx.set_ciphers(ciphers)
    raw = socket.create_connection(("127.0.0.1", port), timeout=10)
    return ctx.wrap_socket(raw, server_hostname=servername,
                           session=session)


def read_line(tls):
    data = b""
    while not data.endswith(b"\n"):
        chunk = tls.recv(4096)
        if not chunk:
            break
        data += chunk
    return data


def main():
    if not shutil.which("openssl"):
        skip("tls suite", "openssl unavailable")
        print(f"tls: {checks} checks, {len(failures)} failures, "
              f"{len(skips)} skipped")
        return 0
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        exe = build(tmp)
        if exe is None:
            print(f"tls: {checks} checks, {len(failures)} "
                  "failures")
            return 1
        ca, ca_key = make_ca(tmp, "ca", "Nox Test CA")
        rogue_ca, rogue_key = make_ca(tmp, "rogue", "Rogue CA")
        server_cert, server_key = make_cert(
            tmp, "server", "localhost",
            "DNS:localhost,DNS:example.test,IP:127.0.0.1",
            ca, ca_key)
        a_cert, a_key = make_cert(tmp, "a", "a.test",
                                  "DNS:a.test", ca, ca_key)
        wild_cert, wild_key = make_cert(
            tmp, "wild", "*.wild.test", "DNS:*.wild.test",
            ca, ca_key)
        client_cert, client_key = make_cert(
            tmp, "client", "alice-client", "DNS:alice-client",
            ca, ca_key)
        rogue_client, rogue_client_key = make_cert(
            tmp, "rogue-client", "mallory", "DNS:mallory",
            rogue_ca, rogue_key)
        expired_cert, expired_key = make_expired(tmp, ca, ca_key)

        # ---- unit ----
        r = subprocess.run(
            [str(exe), "unit", str(server_cert), str(server_key),
             str(client_key), str(tmp), str(expired_cert)],
            capture_output=True, text=True, timeout=60, cwd=ROOT)
        out = r.stdout
        for needle in ["inspect-ok true", "sans DNS:localhost",
                       "fingerprint-len 64", "valid-now true",
                       "is-ca false", "pair-ok true",
                       "pair-mismatch-err true",
                       "expired-valid-2026 false",
                       "expired-valid-2020 true",
                       "bad-version-range true",
                       "bad-suite-name true",
                       "bogus-openssl-cipher true",
                       "mtls-requires-ca true",
                       "cache 2 0 s3", "cache-evict 1",
                       "selfsigned-ok true",
                       "selfsigned-sans DNS:nix.test,IP:127.0.0.1",
                       "csr-ok true", "account-x-len 64",
                       "es256-ok true", "es256-len 64",
                       "b64u aGVsbG8_"]:
            check(f"unit {needle}", needle in out, out[:600])
        check("unit heap", "0 live blocks" in r.stderr,
              r.stderr[:200])
        csr_text = openssl(
            "req", "-key", str(tmp / "nix-csr-key.pem"),
            "-new", "-subj", "/CN=check", "-noout")
        check("csr key usable", csr_text.returncode == 0)

        # ---- plain + ALPN + Nox client ----
        port = free_port()
        proc = start_server(exe, "alpn", port, server_cert,
                            server_key, 2)
        out_client = run_client(exe, port, ca=ca, alpn="h2")
        check("Nox client alpn h2", "alpn h2" in out_client
              and "hello hello" in out_client
              and "echo echo:ping" in out_client, out_client)
        check("Nox client peer sans",
              "peer_sans DNS:localhost" in out_client, out_client)
        with py_connect(port, ca=ca, alpn=["http/1.1"]) as tls:
            check("python alpn http1",
                  tls.selected_alpn_protocol() == "http/1.1")
            check("python hello", read_line(tls) == b"hello\n")
        out = finish_server(proc, "alpn")
        check("alpn server saw h2", "alpn h2" in out, out[-400:])

        # Wrong CA rejected by Nox client.
        port = free_port()
        proc = start_server(exe, "plain", port, server_cert,
                            server_key, 1)
        out_client = run_client(exe, port, ca=rogue_ca)
        check("wrong CA rejected", "dial-err" in out_client,
              out_client)
        finish_server(proc, "wrong-ca")

        # Expired cert rejected by Python client.
        port = free_port()
        proc = start_server(exe, "plain", port, expired_cert,
                            expired_key, 1)
        expired_rejected = False
        try:
            with py_connect(port, ca=ca) as tls:
                read_line(tls)
        except ssl.SSLError:
            expired_rejected = True
        check("expired cert rejected", expired_rejected)
        finish_server(proc, "expired")

        # ---- mTLS ----
        port = free_port()
        proc = start_server(exe, "mtls", port, server_cert,
                            server_key, 4, ca)
        with py_connect(port, ca=ca, clientcert=client_cert,
                        clientkey=client_key,
                        maxv=ssl.TLSVersion.TLSv1_2) as tls:
            check("mtls python good cert",
                  read_line(tls) == b"hello\n")
            tls.sendall(b"ping\n")
            check("mtls python echo",
                  read_line(tls) == b"echo:ping\n")
        no_cert_rejected = False
        try:
            with py_connect(port, ca=ca,
                            maxv=ssl.TLSVersion.TLSv1_2) as tls:
                read_line(tls)
                tls.sendall(b"ping\n")
                if read_line(tls) != b"echo:ping\n":
                    no_cert_rejected = True
        except (ssl.SSLError, ConnectionResetError, OSError):
            no_cert_rejected = True
        check("mtls no cert rejected", no_cert_rejected)
        rogue_rejected = False
        try:
            with py_connect(port, ca=ca,
                            clientcert=rogue_client,
                            clientkey=rogue_client_key,
                            maxv=ssl.TLSVersion.TLSv1_2) as tls:
                read_line(tls)
                tls.sendall(b"ping\n")
                if read_line(tls) != b"echo:ping\n":
                    rogue_rejected = True
        except (ssl.SSLError, ConnectionResetError, OSError):
            rogue_rejected = True
        check("mtls rogue cert rejected", rogue_rejected)
        out_client = run_client(exe, port, ca=ca,
                                clientcert=client_cert,
                                clientkey=client_key, maxv=12)
        check("mtls Nox client", "dial-ok" in out_client
              and "echo echo:ping" in out_client, out_client)
        out = finish_server(proc, "mtls")
        check("mtls server peer subject",
              "peer /CN=alice-client" in out, out[-600:])
        check("mtls server accept errors",
              out.count("accept-err") == 2, out[-600:])

        # Optional client cert: anonymous allowed, cert seen.
        port = free_port()
        proc = start_server(exe, "mtls-optional", port,
                            server_cert, server_key, 2, ca)
        with py_connect(port, ca=ca,
                        maxv=ssl.TLSVersion.TLSv1_2) as tls:
            check("mtls optional anonymous",
                  read_line(tls) == b"hello\n")
        with py_connect(port, ca=ca, clientcert=client_cert,
                        clientkey=client_key,
                        maxv=ssl.TLSVersion.TLSv1_2) as tls:
            check("mtls optional with cert",
                  read_line(tls) == b"hello\n")
        out = finish_server(proc, "mtls-optional")
        check("mtls optional peer seen",
              "peer /CN=alice-client" in out, out[-400:])

        # ---- SNI multi-cert ----
        port = free_port()
        proc = start_server(exe, "sni", port, server_cert,
                            server_key, 4, a_cert, a_key,
                            wild_cert, wild_key)

        def sans_of(tls):
            cert = tls.getpeercert()
            return [v for k, v in cert.get("subjectAltName", ())]

        with py_connect(port, ca=ca, servername="a.test") as tls:
            check("sni a.test cert", sans_of(tls) == ["a.test"],
                  str(sans_of(tls)))
            read_line(tls)
        with py_connect(port, ca=ca,
                        servername="b.wild.test") as tls:
            check("sni wildcard cert",
                  sans_of(tls) == ["*.wild.test"],
                  str(sans_of(tls)))
            read_line(tls)
        with py_connect(port, ca=ca, servername="unknown.test",
                        verify_hostname=False) as tls:
            check("sni unknown default cert",
                  "localhost" in sans_of(tls), str(sans_of(tls)))
            read_line(tls)
        with py_connect(port, ca=ca,
                        servername="localhost") as tls:
            check("sni default cert",
                  "localhost" in sans_of(tls), str(sans_of(tls)))
            read_line(tls)
        out = finish_server(proc, "sni")
        check("sni server names",
              "sni a.test" in out and "sni b.wild.test" in out
              and "sni unknown.test" in out, out[-800:])

        port = free_port()
        proc = start_server(exe, "sni-strict", port, server_cert,
                            server_key, 2, a_cert, a_key,
                            wild_cert, wild_key)
        strict_rejected = False
        try:
            with py_connect(port, servername="unknown.test") as tls:
                read_line(tls)
        except (ssl.SSLError, ConnectionResetError, OSError):
            strict_rejected = True
        check("sni strict unknown rejected", strict_rejected)
        with py_connect(port, ca=ca, servername="a.test") as tls:
            check("sni strict known ok",
                  sans_of(tls) == ["a.test"])
            read_line(tls)
        finish_server(proc, "sni-strict")

        # ---- cert rotation / reload ----
        rotate_cert = tmp / "rotate.pem"
        rotate_key = tmp / "rotate-key.pem"
        shutil.copy(server_cert, rotate_cert)
        shutil.copy(server_key, rotate_key)
        port = free_port()
        proc = start_server(exe, "rotate", port, rotate_cert,
                            rotate_key, 3)
        tls1 = py_connect(port, ca=ca)
        serial1 = tls1.getpeercert()["serialNumber"]
        check("rotate first hello", read_line(tls1) == b"hello\n")
        shutil.copy(a_cert, rotate_cert)
        shutil.copy(a_key, rotate_key)
        time.sleep(0.05)
        tls1.sendall(b"ping\n")
        check("rotate established conn unaffected",
              read_line(tls1) == b"echo:ping\n")
        tls1.close()
        with py_connect(port, ca=ca, servername="a.test") as tls:
            serial2 = tls.getpeercert()["serialNumber"]
            check("rotate new cert served", serial2 != serial1
                  and sans_of(tls) == ["a.test"],
                  f"{serial1} {serial2} {sans_of(tls)}")
            read_line(tls)
        with py_connect(port, ca=ca, servername="a.test") as tls:
            check("rotate stable after reload",
                  tls.getpeercert()["serialNumber"] == serial2)
            read_line(tls)
        finish_server(proc, "rotate")

        # ---- cipher / version / group policy ----
        port = free_port()
        proc = start_server(exe, "tls12only", port, server_cert,
                            server_key, 2)
        with py_connect(port, ca=ca,
                        minv=ssl.TLSVersion.TLSv1_2,
                        maxv=ssl.TLSVersion.TLSv1_2,
                        ciphers="ECDHE-RSA-AES128-GCM-SHA256") as tls:
            check("policy tls12 cipher",
                  tls.cipher()[0] == "ECDHE-RSA-AES128-GCM-SHA256"
                  and tls.version() == "TLSv1.2",
                  str(tls.cipher()))
            read_line(tls)
        tls13_rejected = False
        try:
            with py_connect(port, ca=ca,
                            minv=ssl.TLSVersion.TLSv1_3) as tls:
                read_line(tls)
        except (ssl.SSLError, ConnectionResetError, OSError):
            tls13_rejected = True
        check("policy max tls12 rejects tls13", tls13_rejected)
        finish_server(proc, "tls12only")

        port = free_port()
        proc = start_server(exe, "tls13only", port, server_cert,
                            server_key, 2)
        tls12_rejected = False
        try:
            with py_connect(port, ca=ca,
                            maxv=ssl.TLSVersion.TLSv1_2) as tls:
                read_line(tls)
        except (ssl.SSLError, ConnectionResetError, OSError):
            tls12_rejected = True
        check("policy min tls13 rejects tls12", tls12_rejected)
        with py_connect(port, ca=ca,
                        minv=ssl.TLSVersion.TLSv1_3) as tls:
            check("policy tls13 ok", tls.version() == "TLSv1.3")
            read_line(tls)
        finish_server(proc, "tls13only")

        port = free_port()
        proc = start_server(exe, "suite256", port, server_cert,
                            server_key, 2)
        out_client = run_client(
            exe, port, ca=ca, minv=13,
            suites="TLS_AES_128_GCM_SHA256")
        check("policy suite mismatch rejected",
              "dial-err" in out_client, out_client)
        out_client = run_client(
            exe, port, ca=ca, minv=13,
            suites="TLS_AES_256_GCM_SHA384")
        check("policy suite256 negotiated",
              "cipher TLS_AES_256_GCM_SHA384" in out_client,
              out_client)
        finish_server(proc, "suite256")

        port = free_port()
        proc = start_server(exe, "groups", port, server_cert,
                            server_key, 2)
        out_client = run_client(exe, port, ca=ca, groups="P-256")
        check("policy group mismatch rejected",
              "dial-err" in out_client, out_client)
        out_client = run_client(exe, port, ca=ca,
                                groups="X25519")
        check("policy group x25519",
              "group X25519" in out_client, out_client)
        finish_server(proc, "groups")

        # ---- session resumption / tickets ----
        session_file = tmp / "session.bin"
        port = free_port()
        proc = start_server(exe, "plain", port, server_cert,
                            server_key, 2)
        out1 = run_client(exe, port, ca=ca, minv=13,
                          session_out=session_file)
        check("session export", "session-bytes" in out1
              and "session-bytes 0" not in out1, out1)
        out2 = run_client(exe, port, ca=ca, minv=13,
                          session_in=session_file)
        check("session resumed tls13", "reused 1" in out2, out2)
        finish_server(proc, "session")

        # Python client session reuse against Nox server.
        port = free_port()
        proc = start_server(exe, "plain", port, server_cert,
                            server_key, 2)
        py_ctx = ssl.create_default_context(cafile=str(ca))
        py_ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        with py_connect(port, ctx=py_ctx) as tls:
            read_line(tls)
            tls.sendall(b"ping\n")
            read_line(tls)
            py_session = tls.session
        check("python session captured", py_session is not None)
        with py_connect(port, ctx=py_ctx,
                        session=py_session) as tls:
            check("python session reused",
                  tls.session_reused, str(tls.session_reused))
            read_line(tls)
        finish_server(proc, "session-python")

        # Tickets disabled: no TLS 1.3 resumption.
        port = free_port()
        proc = start_server(exe, "notickets", port, server_cert,
                            server_key, 2)
        out1 = run_client(exe, port, ca=ca, minv=13,
                          session_out=session_file)
        out2 = run_client(exe, port, ca=ca, minv=13,
                          session_in=session_file)
        check("tickets disabled no resume",
              "reused 0" in out2, out1 + out2)
        finish_server(proc, "notickets")

        # Ticket key rotation invalidates issued tickets.
        port = free_port()
        proc = start_server(exe, "rotate-keys", port, server_cert,
                            server_key, 2)
        out1 = run_client(exe, port, ca=ca, minv=13,
                          session_out=session_file)
        out2 = run_client(exe, port, ca=ca, minv=13,
                          session_in=session_file)
        check("ticket rotation no resume",
              "reused 0" in out2, out1 + out2)
        out = finish_server(proc, "rotate-keys")
        check("ticket keys rotated", "keys-rotated true" in out,
              out[-400:])

        # ---- ACME against labelled local fake ----
        http01_port = free_port()
        tls_alpn_port = free_port()
        fake = FakeAcme(tmp, ca, ca_key, http01_port,
                        tls_alpn_port)
        directory = fake.start()
        try:
            account_key = tmp / "acme-account-key.pem"
            cert_out = tmp / "acme-cert.pem"
            key_out = tmp / "acme-key.pem"
            r = subprocess.run(
                [str(exe), "acme", directory, "http-01",
                 "example.test,www.example.test",
                 str(http01_port), str(tls_alpn_port),
                 str(cert_out), str(key_out), str(account_key)],
                capture_output=True, text=True, timeout=120,
                cwd=ROOT)
            out = r.stdout
            check("acme http-01 obtain", "acme-ok" in out,
                  out + r.stderr[:300])
            check("acme domains",
                  "domains example.test,www.example.test" in out,
                  out)
            check("acme thumbprint", "thumbprint-len 43" in out,
                  out)
            check("acme badNonce retry",
                  fake.bad_nonce_forced == 1,
                  str(fake.bad_nonce_forced))
            check("acme jws verified", fake.jws_verified >= 8,
                  str(fake.jws_verified))
            http_validations = [v for v in fake.validations
                                if v[1] == "http-01"]
            check("acme http-01 validated twice",
                  len(http_validations) == 2
                  and all(v[2] for v in http_validations),
                  str(fake.validations))
            check("acme cert written", cert_out.is_file()
                  and "BEGIN CERTIFICATE" in cert_out.read_text())
            issued_text = openssl("x509", "-in", str(cert_out),
                                  "-noout", "-text").stdout
            check("acme cert sans",
                  "DNS:example.test" in issued_text
                  and "DNS:www.example.test" in issued_text,
                  issued_text[:500])
            check("acme cert issuer fake ca",
                  "Nox Test CA" in issued_text, issued_text[:300])
            account_line = [line for line in out.splitlines()
                            if line.startswith("account ")]

            # Serve the ACME-issued cert, verified by Python.
            port = free_port()
            proc = start_server(exe, "plain", port, cert_out,
                                key_out, 1)
            with py_connect(port, ca=ca,
                            servername="www.example.test") as tls:
                check("acme issued cert serves",
                      read_line(tls) == b"hello\n")
            finish_server(proc, "acme-issued")

            # tls-alpn-01, same account key (account reuse).
            cert2_out = tmp / "acme-cert2.pem"
            key2_out = tmp / "acme-key2.pem"
            r = subprocess.run(
                [str(exe), "acme", directory, "tls-alpn-01",
                 "alpn.example.test", str(http01_port),
                 str(tls_alpn_port), str(cert2_out),
                 str(key2_out), str(account_key)],
                capture_output=True, text=True, timeout=120,
                cwd=ROOT)
            out2 = r.stdout
            check("acme tls-alpn-01 obtain", "acme-ok" in out2,
                  out2 + r.stderr[:300])
            alpn_validations = [v for v in fake.validations
                                if v[1] == "tls-alpn-01"]
            check("acme tls-alpn validated",
                  len(alpn_validations) == 1
                  and alpn_validations[0][2],
                  str(fake.validations))
            account_line2 = [line for line in out2.splitlines()
                             if line.startswith("account ")]
            check("acme account reused",
                  account_line and account_line == account_line2,
                  f"{account_line} {account_line2}")
            issued2_text = openssl("x509", "-in", str(cert2_out),
                                   "-noout", "-text").stdout
            check("acme alpn cert san",
                  "DNS:alpn.example.test" in issued2_text,
                  issued2_text[:400])

            # Validation failure surfaces as err 3703.
            r = subprocess.run(
                [str(exe), "acme", directory, "http-01",
                 "fail.example.test", str(http01_port),
                 str(tls_alpn_port), str(tmp / "fail-cert.pem"),
                 str(tmp / "fail-key.pem"), str(account_key)],
                capture_output=True, text=True, timeout=120,
                cwd=ROOT)
            check("acme invalid challenge err",
                  "acme-err 3703" in r.stdout, r.stdout)
        finally:
            fake.stop()

    print(f"tls: {checks} checks, {len(failures)} failures, "
          f"{len(skips)} skipped")
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
