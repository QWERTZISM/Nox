#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Python-named stdlib tier 2 (std/nx/*.nx, 0.67).

Golden outputs cross-checked against CPython (hmac, uuid, zlib
crc/adler, configparser, fnmatch, zipfile/tarfile/gzip/sqlite3
file interop both directions) plus live loopback only: TCP/UDP
echo, HTTP server+client roundtrip with keep-alive and chunked
bodies, HTTPS with a local self-signed certificate (verify with
CA file, default-verify failure, unverified opt-out, Nox TLS
server), SMTP with STARTTLS+AUTH against a harness server, FTP
passive transfers against a harness server, subprocess capture/
timeout, and malformed-HTTP fuzz responses that must error, not
hang or crash. Programs run with --audit-heap, zero live blocks.
No external network is used.
"""
import gzip as pygzip
import hashlib
import hmac as pyhmac
import http.client
import http.server
import os
import shutil
import socket
import socketserver
import sqlite3 as pysqlite
import ssl as pyssl
import subprocess
import tarfile as pytar
import tempfile
import threading
import time
import uuid as pyuuid
import zipfile as pyzip
import zlib as pyzlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def skip(name, why):
    skips.append(f"{name} ({why})")
    print(f"SKIP {name} ({why})")


def build(tmp, name, src):
    p = tmp / f"{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "--audit-heap", "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=180, cwd=ROOT)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:500])
    return exe if r.returncode == 0 else None


def run_exe(exe, args=(), timeout=30):
    q = subprocess.run([str(exe), *args], capture_output=True,
                       text=True, timeout=timeout)
    check(f"{Path(exe).name} heap-audit {args[:1]}",
          q.returncode == 0 and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:300]!r} out={q.stdout[:200]!r}")
    return q


def expect_lines(tmp, name, src, expected, args=()):
    exe = build(tmp, name, src)
    if exe is None:
        return None
    q = run_exe(exe, args)
    got = q.stdout.splitlines()
    check(f"{name} line-count", len(got) == len(expected),
          f"got {got!r} want {expected!r}")
    for i, (g, w) in enumerate(zip(got, expected)):
        check(f"{name}[{i}]", g == w, f"got {g!r} want {w!r}")
    return exe


from stdlib_nx2_sources import *  # noqa: F401,F403


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class HttpHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _reply(self, body=b"hello-http", status=200, extra=()):
        self.send_response(status)
        for k, v in extra:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/redir":
            self.send_response(302)
            self.send_header("Location", "/hello")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/chunked":
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"5\r\nhello\r\n6\r\n-world\r\n0\r\n\r\n")
        else:
            self._reply(extra=[("X-Test", "py-server")])

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        self._reply(b"echo:" + body)

    def log_message(self, *args):
        pass


def start_http_server(tls_context=None):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), HttpHandler)
    if tls_context is not None:
        server.socket = tls_context.wrap_socket(server.socket,
                                                 server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


class TcpEcho(socketserver.BaseRequestHandler):
    def handle(self):
        data = self.request.recv(1024)
        self.request.sendall(b"echo:" + data)


class UdpEcho(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        # Connected reply from the server socket itself: sendto
        # is EPERM in some sandboxes, and the client socket may
        # be connected (peer-filtered) by its sendto fallback.
        sock.connect(self.client_address)
        sock.send(b"echo:" + data)


def make_cert(tmp):
    cert = tmp / "cert.pem"
    key = tmp / "key.pem"
    openssl = shutil.which("openssl")
    if not openssl:
        return None, None
    r = subprocess.run(
        [openssl, "req", "-x509", "-newkey", "rsa:2048",
         "-keyout", str(key), "-out", str(cert), "-days", "1",
         "-nodes", "-subj", "/CN=localhost",
         "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
        capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return None, None
    return cert, key


def smtp_server(port, cert, key, received):
    """Minimal SMTP harness: EHLO, STARTTLS, AUTH, DATA."""
    ctx = pyssl.SSLContext(pyssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(cert), str(key))
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", port))
    listener.listen(1)
    listener.settimeout(20)
    conn, _ = listener.accept()
    conn.settimeout(20)
    f = conn.makefile("rb")

    def send(line):
        conn.sendall(line.encode() + b"\r\n")

    send("220 localhost ESMTP ready")
    tls = False
    while True:
        line = f.readline()
        if not line:
            break
        text = line.decode(errors="replace").strip()
        upper = text.upper()
        if upper.startswith("EHLO") or upper.startswith("HELO"):
            if tls:
                send("250-localhost")
                send("250 AUTH PLAIN LOGIN")
            else:
                send("250-localhost")
                send("250-STARTTLS")
                send("250 AUTH PLAIN LOGIN")
        elif upper == "STARTTLS":
            send("220 2.0.0 Ready to start TLS")
            conn = ctx.wrap_socket(conn, server_side=True)
            f = conn.makefile("rb")
            tls = True
        elif upper.startswith("AUTH PLAIN"):
            send("235 2.7.0 Authentication successful")
        elif upper.startswith("AUTH LOGIN"):
            send("334 VXNlcm5hbWU6")
            f.readline()
            send("334 UGFzc3dvcmQ6")
            f.readline()
            send("235 2.7.0 Authentication successful")
        elif upper.startswith("MAIL FROM"):
            send("250 2.1.0 Ok")
        elif upper.startswith("RCPT TO"):
            send("250 2.1.5 Ok")
        elif upper == "DATA":
            send("354 End data with <CR><LF>.<CR><LF>")
            body = []
            while True:
                chunk = f.readline()
                if chunk in (b".\r\n", b".\n", b""):
                    break
                body.append(chunk)
            received.append(b"".join(body))
            send("250 2.0.0 Ok: queued")
        elif upper == "QUIT":
            send("221 2.0.0 Bye")
            break
        elif upper in ("NOOP", "RSET"):
            send("250 2.0.0 Ok")
        else:
            send("502 5.5.2 Command not recognized")
    conn.close()
    listener.close()


def ftp_server(port, files):
    """Minimal FTP harness with PASV data connections."""
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", port))
    listener.listen(1)
    listener.settimeout(20)
    conn, _ = listener.accept()
    conn.settimeout(20)
    f = conn.makefile("rb")
    data_listener = None

    def send(line):
        conn.sendall(line.encode() + b"\r\n")

    send("220 FTP ready")
    while True:
        line = f.readline()
        if not line:
            break
        text = line.decode(errors="replace").strip()
        parts = text.split(" ", 1)
        cmd = parts[0].upper()
        arg = parts[1] if len(parts) > 1 else ""
        if cmd == "USER":
            send("331 Password required")
        elif cmd == "PASS":
            send("230 Login successful")
        elif cmd == "PWD":
            send('257 "/" is current directory')
        elif cmd == "CWD":
            send("250 Directory changed")
        elif cmd == "TYPE":
            send("200 Type set")
        elif cmd == "PASV":
            if data_listener:
                data_listener.close()
            data_listener = socket.socket()
            data_listener.setsockopt(socket.SOL_SOCKET,
                                     socket.SO_REUSEADDR, 1)
            data_listener.bind(("127.0.0.1", 0))
            data_listener.listen(1)
            data_listener.settimeout(20)
            dport = data_listener.getsockname()[1]
            send(f"227 Entering Passive Mode "
                 f"(127,0,0,1,{dport // 256},{dport % 256})")
        elif cmd in ("NLST", "RETR", "STOR"):
            send("150 Opening data connection")
            data_conn, _ = data_listener.accept()
            data_conn.settimeout(20)
            if cmd == "NLST":
                listing = "\r\n".join(sorted(files)) + "\r\n"
                data_conn.sendall(listing.encode())
            elif cmd == "RETR":
                data_conn.sendall(files.get(arg, b""))
            else:
                chunks = []
                while True:
                    chunk = data_conn.recv(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                files[arg] = b"".join(chunks)
            data_conn.close()
            data_listener.close()
            data_listener = None
            send("226 Transfer complete")
        elif cmd == "SIZE":
            send(f"213 {len(files.get(arg, b''))}")
        elif cmd == "DELE":
            files.pop(arg, None)
            send("250 Deleted")
        elif cmd == "QUIT":
            send("221 Goodbye")
            break
        else:
            send("502 Command not implemented")
    conn.close()
    listener.close()


def main():
    # Cross-check golden values against CPython live.
    check("cpython hmac", pyhmac.new(
        b"key", b"The quick brown fox jumps over the lazy dog",
        hashlib.sha256).hexdigest() ==
        "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8")
    check("cpython uuid5", str(pyuuid.uuid5(
        pyuuid.NAMESPACE_DNS, "python.org")) ==
        "886313e1-3b8a-5372-9b90-0c9aee199e5d")
    check("cpython crc32", pyzlib.crc32(b"hello") == 907060870)
    check("cpython adler32", pyzlib.adler32(b"hello") == 103547413)

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        pure_expected = [
            "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8",
            pyhmac.new(b"key", b"msg", hashlib.sha512).hexdigest(),
            "true", "false",
            "886313e1-3b8a-5372-9b90-0c9aee199e5d", "5",
            str(pyuuid.uuid3(pyuuid.NAMESPACE_DNS, "python.org")),
            "886313e13b8a53729b900c9aee199e5d",
            str(pyuuid.UUID("886313e1-3b8a-5372-9b90-0c9aee199e5d").int),
            "true", "4", "32", "true", "0",
            str(pyzlib.crc32(b"hello")), str(pyzlib.adler32(b"hello")),
            "hello hello hello", "true", "31", "139", "gzip-data",
            "true", "2", "alpha alpha alpha", "true", "true",
            "3", "y-content",
            "true", "false", "true", "true", "true",
            "0", "/srv/demo", "8080", "true", "true",
            "7", "true", "true", "2", "in.txt", "true", "1007",
            "WARNING app careful", "false",
            "0", "0", "1006", "10", "1", "1005",
            "10", "11", "30", "false", "true",
            "true", "0", "true",
        ]
        expect_lines(tmp, "pure", PURE, pure_expected)

        client = build(tmp, "client", CLIENT)
        server_exe = build(tmp, "server", SERVER)

        # TCP/UDP echo: python servers, Nox client.
        tcp = socketserver.ThreadingTCPServer(("127.0.0.1", 0), TcpEcho)
        threading.Thread(target=tcp.serve_forever, daemon=True).start()
        q = run_exe(client, ["tcp", "127.0.0.1",
                             str(tcp.server_address[1])])
        check("tcp echo", q.stdout.splitlines()[:2] ==
              ["echo:ping", "", "127.0.0.1"][:len(q.stdout.splitlines())]
              or "echo:ping" in q.stdout, repr(q.stdout))
        tcp.shutdown()
        udp = socketserver.ThreadingUDPServer(("127.0.0.1", 0), UdpEcho)
        threading.Thread(target=udp.serve_forever, daemon=True).start()
        q = run_exe(client, ["udp", "127.0.0.1",
                             str(udp.server_address[1])])
        check("udp echo", q.stdout.splitlines() ==
              ["8", "echo:udp-ping", "true"], repr(q.stdout))
        udp.shutdown()

        # HTTP: python server, Nox client (redirect, chunked, POST).
        http_srv, http_port = start_http_server()
        q = run_exe(client, ["http",
                             f"http://127.0.0.1:{http_port}/redir"])
        check("http redirect", q.stdout.splitlines() ==
              ["200", "hello-http", "py-server"], repr(q.stdout))
        q = run_exe(client, ["http",
                             f"http://127.0.0.1:{http_port}/chunked"])
        check("http chunked", q.stdout.splitlines()[:2] ==
              ["200", "hello-world"], repr(q.stdout))
        q = run_exe(client, ["http-post",
                             f"http://127.0.0.1:{http_port}/echo"])
        check("http post", q.stdout.splitlines() ==
              ["200", 'echo:{"k": 1}'], repr(q.stdout))
        http_srv.shutdown()

        # HTTP: Nox server, python client (keep-alive, chunked,
        # malformed request -> 400).
        proc = subprocess.Popen([str(server_exe), "http"],
                                stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        try:
            port = int(proc.stdout.readline().strip())
            conn = http.client.HTTPConnection("127.0.0.1", port,
                                              timeout=10)
            conn.request("GET", "/hello")
            resp = conn.getresponse()
            check("Nox http hello", resp.status == 200 and
                  resp.read() == b"hello-from-nix" and
                  resp.getheader("X-Test") == "nix-server",
                  f"{resp.status}")
            conn.request("POST", "/echo", body=b"echo-body")
            resp = conn.getresponse()
            check("Nox http keepalive echo", resp.status == 200 and
                  resp.read() == b"echo-body", f"{resp.status}")
            conn.request("GET", "/chunked")
            resp = conn.getresponse()
            check("Nox http chunked", resp.status == 200 and
                  resp.read() == b"chunk-one-chunk-two",
                  f"{resp.status}")
            conn.close()
            with socket.create_connection(("127.0.0.1", port),
                                          timeout=10) as raw:
                raw.sendall(b"GARBAGE\r\n\r\n")
                reply = raw.recv(4096)
            check("Nox http malformed -> 400",
                  reply.startswith(b"HTTP/1.1 400"), repr(reply[:60]))
            out, err = proc.communicate(timeout=20)
            check("Nox http server handled", out.strip() == "4",
                  repr(out))
            check("Nox http server heap-audit",
                  "0 live blocks, 0 live bytes" in err, err[:200])
        finally:
            if proc.poll() is None:
                proc.kill()

        # Nox TCP/UDP echo servers, python clients.
        for mode, proto in (("tcp-echo", "tcp"), ("udp-echo", "udp")):
            proc = subprocess.Popen([str(server_exe), mode],
                                    stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True)
            try:
                port = int(proc.stdout.readline().strip())
                if proto == "tcp":
                    with socket.create_connection(("127.0.0.1", port),
                                                  timeout=10) as s:
                        s.sendall(b"hello\n")
                        data = s.recv(1024)
                    check("Nox tcp echo", data == b"echo:hello\n",
                          repr(data))
                else:
                    with socket.socket(socket.AF_INET,
                                       socket.SOCK_DGRAM) as s:
                        s.settimeout(10)
                        # Connected UDP: sendto is EPERM in some
                        # sandboxes; connect+send is equivalent.
                        s.connect(("127.0.0.1", port))
                        s.send(b"hello")
                        data = s.recv(1024)
                    check("Nox udp echo", data == b"echo:hello",
                          repr(data))
                out, err = proc.communicate(timeout=20)
                check(f"Nox {mode} done", out.strip() == "done",
                      repr(out))
            finally:
                if proc.poll() is None:
                    proc.kill()

        cert, key = make_cert(tmp)
        if cert is None:
            skip("https/smtp-tls", "openssl unavailable")
        else:
            tls_ctx = pyssl.SSLContext(pyssl.PROTOCOL_TLS_SERVER)
            tls_ctx.load_cert_chain(str(cert), str(key))
            https_srv, https_port = start_http_server(tls_ctx)
            url = f"https://localhost:{https_port}/hello"
            q = run_exe(client, ["https-ca", url, str(cert)])
            check("https verify with CA file",
                  q.stdout.splitlines() == ["0", "200", "hello-http"],
                  repr(q.stdout))
            q = run_exe(client, ["https-default", url])
            check("https default verify rejects self-signed",
                  q.stdout.strip() == "1001", repr(q.stdout))
            q = run_exe(client, ["https-unverified", url])
            check("https unverified opt-out",
                  q.stdout.splitlines() == ["200", "hello-http"],
                  repr(q.stdout))
            https_srv.shutdown()

            # Nox TLS server, python client.
            proc = subprocess.Popen(
                [str(server_exe), "tls-echo", str(cert), str(key)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True)
            try:
                port = int(proc.stdout.readline().strip())
                ctx = pyssl.create_default_context(cafile=str(cert))
                conn = http.client.HTTPSConnection(
                    "localhost", port, timeout=10, context=ctx)
                conn.request("GET", "/")
                resp = conn.getresponse()
                check("Nox https server", resp.status == 200 and
                      resp.read() == b"tls-hello", f"{resp.status}")
                conn.close()
                out, err = proc.communicate(timeout=20)
                check("Nox tls server done", out.strip() == "done",
                      repr(out))
            finally:
                if proc.poll() is None:
                    proc.kill()

            # SMTP with STARTTLS + AUTH + sendmail.
            received = []
            smtp_port = free_port()
            thread = threading.Thread(
                target=smtp_server,
                args=(smtp_port, cert, key, received), daemon=True)
            thread.start()
            time.sleep(0.2)
            q = run_exe(client, ["smtp", "localhost", str(smtp_port),
                                 str(cert)])
            check("smtp starttls+auth+sendmail",
                  q.stdout.splitlines() ==
                  ["220", "250", "true", "true", "250", "235",
                   "250", "221"], repr(q.stdout))
            thread.join(timeout=10)
            check("smtp message received",
                  received and b"Subject: hi" in received[0] and
                  b"..hidden" in received[0],
                  repr(received[:1]))

        # FTP passive transfers.
        files = {"hello.txt": b"ftp-hello"}
        ftp_port = free_port()
        thread = threading.Thread(target=ftp_server,
                                  args=(ftp_port, files), daemon=True)
        thread.start()
        time.sleep(0.2)
        q = run_exe(client, ["ftp", "127.0.0.1", str(ftp_port)])
        check("ftp session", q.stdout.splitlines() ==
              ["220", "230", "/", "1", "ftp-hello", "true", "13",
               "true", "221"], repr(q.stdout))
        thread.join(timeout=10)

        # Malformed HTTP responses: error, never hang/crash.
        fuzz_cases = [
            b"GARBAGE\r\n\r\n",
            b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
            b"zz\r\nhello\r\n0\r\n\r\n",
            b"HTTP/1.1 200 OK\r\nContent-Length: 999999999\r\n\r\nshort",
            b"HTTP/1.1 200 OK\r\nBadHeaderLine\r\n\r\n",
            b"HTTP/1.1 notanumber OK\r\n\r\n",
            b"HTTP/1.1 200 OK\r\nContent-Length: abc\r\n\r\n",
        ]
        for index, payload in enumerate(fuzz_cases):
            listener = socket.socket()
            listener.setsockopt(socket.SOL_SOCKET,
                                socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.settimeout(15)
            port = listener.getsockname()[1]

            def serve(payload=payload, listener=listener):
                try:
                    conn, _ = listener.accept()
                    conn.settimeout(10)
                    conn.recv(65536)
                    conn.sendall(payload)
                    conn.close()
                except OSError:
                    pass
                listener.close()

            threading.Thread(target=serve, daemon=True).start()
            q = run_exe(client, ["http", f"http://127.0.0.1:{port}/"],
                        timeout=20)
            first = q.stdout.strip().splitlines()[0] \
                if q.stdout.strip() else ""
            check(f"http fuzz[{index}] errors",
                  first.isdigit() and (int(first) >= 1000 or int(first) == 27),
                  repr(q.stdout))

        # System: subprocess, sqlite, archives, shutil, glob.
        sys_root = tmp / "sysroot"
        sys_root.mkdir()
        with pyzip.ZipFile(sys_root / "py.zip", "w",
                           pyzip.ZIP_DEFLATED) as zf:
            zf.writestr("from-python.txt", "zip from python")
        with pytar.open(sys_root / "py.tar.gz", "w:gz") as tf:
            info = pytar.TarInfo("from-python.txt")
            data = b"tar from python"
            info.size = len(data)
            info.mtime = 1700000000
            import io as pyio
            tf.addfile(info, pyio.BytesIO(data))
        with pygzip.open(sys_root / "py.gz", "wb") as gf:
            gf.write(b"gzip from python")
        sys_expected = [
            "0", "hello subprocess", "", "stdin-data", "env-ok",
            "110", "2", "10001",
            "1", "true", "1", "true", "true", "1",
            "o'reilly; DROP TABLE items;--", "9.5", "blob-bytes",
            "true", "zip from python", "true", "tar from python",
            "true", "gzip from python",
            "true", "2", "true", "true", "0", "true", "true",
            "9", "temp-data", "false",
            '{"tier": 2, "ok": true}',
        ]
        expect_lines(tmp, "sys", SYS, sys_expected, [str(sys_root)])
        # Interop: python reads what Nox wrote.
        with pyzip.ZipFile(sys_root / "nix.zip") as zf:
            check("python reads Nox zip",
                  zf.read("from-nix.txt") == b"zip from Nox zip from Nox"
                  and zf.testzip() is None)
        with pytar.open(sys_root / "nix.tar.gz") as tf:
            member = tf.extractfile("from-nix.txt")
            check("python reads Nox tar.gz",
                  member is not None and
                  member.read() == b"tar from Nox")
        with pygzip.open(sys_root / "nix.gz", "rb") as gf:
            check("python reads Nox gzip",
                  gf.read() == b"gzip from Nox")
        db = pysqlite.connect(sys_root / "nix.db")
        rows = db.execute("SELECT name, price FROM items").fetchall()
        check("python reads Nox sqlite",
              rows == [("o'reilly; DROP TABLE items;--", 9.5)],
              repr(rows))
        db.close()
        with pyzip.ZipFile(sys_root / "archive.zip") as zf:
            check("shutil make_archive contents",
                  sorted(zf.namelist()) == ["a.txt", "sub/b.txt"],
                  repr(zf.namelist()))

        # Seed rejects tier 2 modules (frontend-only).
        src = tmp / "seedcheck.nx"
        src.write_text('import "std/nx/socket.nx";\nprint(1);\n')
        r = subprocess.run([SEED, "build", str(src), "-O2", "-o",
                            str(tmp / "seedcheck")],
                           capture_output=True, text=True, timeout=120,
                           cwd=ROOT)
        check("seed rejects std/nx tier2", r.returncode != 0,
              f"rc={r.returncode}")

    if failures:
        print(f"{checks - len(failures)}/{checks} stdlib-nx2 checks "
              f"passed, {len(skips)} skipped")
        for failure in failures[:40]:
            print("FAIL", failure)
        raise SystemExit(1)
    print(checks, "stdlib-nx2 checks passed",
          f"({len(skips)} skipped)" if skips else "")


if __name__ == "__main__":
    main()
