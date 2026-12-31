#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""net/http depth (0.91): HTTP/2 TLS ALPN + HTTP/1.1 fallback,
server timeouts, graceful-shutdown draining, middleware chain
composition, pprof-equivalent endpoints, HTTP/3 assessment
labelled not claimed.

Loopback only. curl h2 interop when curl+nghttp2 exists, else
explicit SKIP (the Nox client/server ALPN proof still runs).
"""
import http.client
import os
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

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


def wait_port(port, proc, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), 0.5):
                return True
        except OSError:
            time.sleep(0.05)
    return False


APP = r'''
import "std:web/http_depth";
class App extends WebApp {
    public constructor() {super();}
    public override function handle_middleware_before(
            ctx:WebContext,id:long long):WebContext {
        let trace=ctx.response_headers.get_or("X-Trace","");
        if trace.length()>0 {trace.append(",");}
        trace.append("b");
        trace.append_owned(pyi_i64_text(id));
        ctx.response_headers.set("X-Trace",trace.to_string());
        if id==1 {ctx.set_item("user","alice");}
        if id==3 && ctx.path.equals_text("/blocked") {
            ctx.text(403,"blocked");
        }
        return move ctx;
    }
    public override function handle_middleware_after(
            ctx:WebContext,id:long long):WebContext {
        let trace=ctx.response_headers.get_or("X-Trace","");
        trace.append(",a");
        trace.append_owned(pyi_i64_text(id));
        ctx.response_headers.set("X-Trace",trace.to_string());
        return move ctx;
    }
    public override function handle_route(ctx:WebContext):WebContext {
        let trace=ctx.response_headers.get_or("X-Trace","");
        trace.append(",h");
        ctx.response_headers.set("X-Trace",trace.to_string());
        if ctx.route_id==1 {
            let user=ctx.get_item("user");
            let body=ctx.protocol.clone();
            body.append(":");
            if user.is_some() {
                let name=user.take();
                body.append_owned(move name);
            }else {
                body.append("none");
            }
            ctx.respond(200,"text/plain",move body);
            return move ctx;
        }
        if ctx.route_id==2 {
            ctx.respond(200,"text/plain",ctx.body.clone());
            return move ctx;
        }
        if ctx.route_id==3 {
            let size=1048576;
            let wanted=ctx.query_or("bytes","1048576");
            let parsed=pyi_parse_i64(wanted.to_string());
            if parsed.is_ok() {size=parsed.unwrap();}
            let body=String();
            let chunk=String();
            for i in range(0,1024) {chunk.append("x");}
            let made:long long=0;
            while made<size {
                body.append_owned(chunk.clone());
                made=made+1024;
            }
            ctx.respond(200,"text/plain",move body);
            return move ctx;
        }
        if ctx.route_id==4 {
            let total:long long=0;
            for i in range(0,60000000) {
                total=total+i%7;
            }
            let total_text=pyi_i64_text(total);
            ctx.text(200,total_text.to_string());
            return move ctx;
        }
        ctx.json_error(404,"not found");
        return move ctx;
    }
}
function make_app(pprof:bool):App {
    let app=App();
    app.get("/health",1);
    app.post("/echo",2);
    app.get("/big",3);
    app.get("/burn",4);
    app.get("/blocked",1);
    app.use(1);
    app.use(2);
    app.use(3);
    app.pprof_enabled=pprof;
    return move app;
}
let mode=arg(1);
if mode=="client" {
    let parsed=pyi_parse_i64(arg(3));
    let client_r=https_connect(arg(2),parsed.unwrap(),5000,
                               arg(4),arg(5));
    if client_r.is_err() {
        print("client-err");
        print(client_r.unwrap_err());
    }else {
        let client=client_r.take();
        print(client.alpn.to_string());
        let response_r=client.get(arg(6));
        if response_r.is_err() {
            print("request-err");
            print(response_r.unwrap_err());
        }else {
            let response=response_r.take();
            print(response.protocol.to_string());
            print(response.status);
            print(response.body.to_string());
        }
        client.close();
    }
}
if mode=="h2tls" {
    let parsed=pyi_parse_i64(arg(3));
    let conn_r=h2_connect_tls(arg(2),parsed.unwrap(),5000,arg(4));
    if conn_r.is_err() {
        print("h2tls-err");
        print(conn_r.unwrap_err());
    }else {
        let conn=conn_r.take();
        print(conn.negotiated_alpn.to_string());
        print(conn.is_tls());
        conn.close();
    }
}
if mode=="alpn-unit" {
    let ctx_r=ssl_client_context(ssl_CERT_NONE());
    let ctx=ctx_r.take();
    let a1=ctx.set_alpn_protocols("h2,http/1.1");
    print(a1.is_ok());
    let a2=ctx.set_alpn_protocols("");
    print(a2.is_err());
    let a3=ctx.set_alpn_protocols("h2,,http/1.1");
    print(a3.is_err());
    let a4=ctx.set_alpn_protocols("h2,");
    print(a4.is_err());
    let a5=ctx.set_alpn_protocols("bad proto");
    print(a5.is_err());
}
if mode=="reactor" || mode=="tls" {
    let preset=arg(2);
    let parsed=pyi_parse_i64(arg(3));
    let config=WebServerConfig();
    config.port=parsed.unwrap();
    if preset=="timeouts" {
        config.read_header_timeout_ms=400;
        config.read_timeout_ms=900;
        config.write_timeout_ms=400;
        config.idle_timeout_ms=400;
        config.shutdown_timeout_ms=3000;
    }
    if preset=="drain" {
        config.shutdown_timeout_ms=8000;
    }
    if preset=="drain-deadline" {
        config.shutdown_timeout_ms=600;
    }
    if preset=="workers2" {
        config.workers=2;
        config.reuseport=true;
    }
    let app=make_app(preset!="nopprof");
    if mode=="tls" {
        let max_parsed=pyi_parse_i64(arg(6));
        let server=HttpsServer<App>(move app,move config,
                                    arg(4),arg(5));
        let served=server.serve(max_parsed.unwrap());
        print(served);
        print(server.h2_connections);
        print(server.http1_connections);
    }else {
        if web_is_worker() {
            print(web_serve_worker<App>(move app,move config));
        }else {
            print(web_serve_supervised<App>(move app,move config));
        }
    }
}
'''


def build(tmp):
    src = ROOT / ".http-depth.nx"
    src.write_text(APP)
    exe = tmp / "depth"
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
    check("depth build", r.returncode == 0,
          (r.stdout + r.stderr)[:1200])
    return exe if r.returncode == 0 else None


def start(exe, args):
    return subprocess.Popen(
        [str(exe), *args], stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, cwd=ROOT)


def stop(proc, sig=signal.SIGTERM, timeout=15):
    if proc.poll() is None:
        proc.send_signal(sig)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        return None, out
    return proc.returncode, out


def http_get(port, path, conn=None):
    own = conn is None
    conn = conn or http.client.HTTPConnection(
        "127.0.0.1", port, timeout=10)
    conn.request("GET", path)
    resp = conn.getresponse()
    body = resp.read()
    result = resp.status, dict(resp.getheaders()), body
    if own:
        conn.close()
    return result


def reactor_checks(exe):
    port = free_port()
    proc = start(exe, ["reactor", "plain", str(port)])
    try:
        check("reactor up", wait_port(port, proc))
        status, headers, body = http_get(port, "/health")
        check("middleware order", status == 200 and
              headers.get("X-Trace") == "b1,b2,b3,h,a3,a2,a1",
              f"{status} {headers.get('X-Trace')}")
        check("middleware item+protocol",
              body == b"HTTP/1.1:alice", repr(body))
        status, headers, body = http_get(port, "/blocked")
        check("middleware short-circuit", status == 403 and
              headers.get("X-Trace") == "b1,b2,b3,a3,a2,a1"
              and body == b"blocked",
              f"{status} {headers.get('X-Trace')} {body!r}")
        # pprof endpoints
        status, _, body = http_get(port, "/debug/pprof/")
        check("pprof index", status == 200 and
              b"goroutine" in body and b"heap" in body)
        status, _, body = http_get(port, "/debug/pprof/goroutine")
        check("pprof goroutine", status == 200 and
              b"fibers:" in body and b"tid state comm" in body,
              body[:200])
        status, _, body = http_get(port, "/debug/pprof/heap")
        check("pprof heap", status == 200 and
              b"rss_bytes=" in body and
              b"heap_inuse_bytes=" in body and
              b"web_dispatched=" in body, body[:200])
        status, _, body = http_get(port, "/debug/pprof/cmdline")
        check("pprof cmdline", status == 200 and
              b"reactor" in body, body[:100])
        status, _, body = http_get(port, "/debug/pprof/nope")
        check("pprof unknown 404", status == 404)
        status, _, body = http_get(
            port, "/debug/pprof/profile/start")
        check("pprof profile start", status == 200, body[:100])
        status, _, body = http_get(port, "/burn")
        check("burn route", status == 200)
        status, _, body = http_get(
            port, "/debug/pprof/profile/stop")
        check("pprof profile samples", status == 200 and
              b"cpu profile:" in body and
              b"cpu profile: 0 samples" not in body, body[:300])
        status, _, body = http_get(
            port, "/debug/pprof/profile?seconds=1")
        check("pprof profile seconds", status == 200 and
              b"cpu profile:" in body, body[:200])
    finally:
        rc, out = stop(proc)
    check("reactor graceful rc", rc == 0, out[-300:])
    check("reactor heap audit", "0 live blocks" in out,
          out[-300:])

    # pprof disabled by default shape: nopprof preset.
    port = free_port()
    proc = start(exe, ["reactor", "nopprof", str(port)])
    try:
        check("nopprof up", wait_port(port, proc))
        status, _, _ = http_get(port, "/debug/pprof/heap")
        check("pprof disabled 404", status == 404, str(status))
    finally:
        rc, out = stop(proc)
    check("nopprof rc", rc == 0, out[-200:])


def timeout_checks(exe):
    port = free_port()
    proc = start(exe, ["reactor", "timeouts", str(port)])
    try:
        check("timeouts up", wait_port(port, proc))
        # Header timeout: partial headers -> 408/close.
        started = time.time()
        with socket.create_connection(("127.0.0.1", port),
                                      timeout=5) as s:
            s.sendall(b"GET /health HTTP/1.1\r\nHost: x\r\n")
            s.settimeout(5)
            data = b""
            try:
                while True:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            except (ConnectionResetError, socket.timeout):
                pass
        elapsed = time.time() - started
        check("header timeout 408", b"408" in data and
              0.3 <= elapsed < 4, f"{elapsed:.2f} {data[:80]!r}")
        # Read timeout: complete headers, partial body.
        started = time.time()
        with socket.create_connection(("127.0.0.1", port),
                                      timeout=5) as s:
            s.sendall(b"POST /echo HTTP/1.1\r\nHost: x\r\n"
                      b"Content-Length: 100\r\n\r\n0123456789")
            s.settimeout(5)
            data = b""
            try:
                while True:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            except (ConnectionResetError, socket.timeout):
                pass
        elapsed = time.time() - started
        check("read timeout 408", b"408" in data and
              0.7 <= elapsed < 4, f"{elapsed:.2f} {data[:80]!r}")
        # Idle timeout: keep-alive then silence -> closed.
        conn = http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=5)
        status, _, _ = http_get(port, "/health", conn)
        check("idle first ok", status == 200)
        time.sleep(0.9)
        idle_closed = False
        try:
            conn.request("GET", "/health")
            resp = conn.getresponse()
            resp.read()
            idle_closed = resp.status != 200
        except (http.client.HTTPException, OSError):
            idle_closed = True
        conn.close()
        check("idle timeout closes", idle_closed)
        # Write timeout: huge response, client does not read.
        size = 16 * 1024 * 1024
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        s.settimeout(10)
        s.connect(("127.0.0.1", port))
        s.sendall(f"GET /big?bytes={size} HTTP/1.1\r\n"
                  "Host: x\r\nConnection: close\r\n\r\n".encode())
        time.sleep(1.2)  # write deadline is 400 ms
        received = 0
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                received += len(chunk)
        except (ConnectionResetError, socket.timeout):
            pass
        s.close()
        check("write timeout truncates", 0 < received < size,
              f"received {received} of {size}")
    finally:
        rc, out = stop(proc)
    check("timeouts rc", rc == 0, out[-300:])


def shutdown_checks(exe):
    # Draining: pending write completes after SIGTERM, new
    # connections refused, process exits 0.
    port = free_port()
    proc = start(exe, ["reactor", "drain", str(port)])
    check("drain up", wait_port(port, proc))
    size = 4 * 1024 * 1024
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    s.settimeout(15)
    s.connect(("127.0.0.1", port))
    s.sendall(f"GET /big?bytes={size} HTTP/1.1\r\n"
              "Host: x\r\nConnection: close\r\n\r\n".encode())
    first = s.recv(65536)
    check("drain first bytes", len(first) > 0)
    proc.send_signal(signal.SIGTERM)
    time.sleep(0.5)
    refused = False
    try:
        probe = socket.create_connection(("127.0.0.1", port), 2)
        probe.close()
    except OSError:
        refused = True
    check("drain refuses new", refused)
    check("drain still running", proc.poll() is None)
    received = len(first)
    try:
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            received += len(chunk)
    except (ConnectionResetError, socket.timeout):
        pass
    s.close()
    rc, out = stop(proc)
    check("drain body complete", received >= size,
          f"{received} < {size}")
    check("drain rc", rc == 0, out[-200:])

    # Shutdown deadline: client never reads, server still exits.
    port = free_port()
    proc = start(exe, ["reactor", "drain-deadline", str(port)])
    check("deadline up", wait_port(port, proc))
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    s.settimeout(10)
    s.connect(("127.0.0.1", port))
    s.sendall(f"GET /big?bytes={size} HTTP/1.1\r\n"
              "Host: x\r\nConnection: close\r\n\r\n".encode())
    time.sleep(0.3)
    started = time.time()
    rc, out = stop(proc, timeout=10)
    elapsed = time.time() - started
    s.close()
    check("shutdown deadline exits", rc == 0 and elapsed < 5,
          f"rc={rc} elapsed={elapsed:.2f} {out[-200:]}")

    # Supervised workers drain and exit.
    port = free_port()
    proc = start(exe, ["reactor", "workers2", str(port)])
    try:
        check("workers2 up", wait_port(port, proc))
        time.sleep(0.5)
        status, _, body = http_get(port, "/health")
        check("workers2 health", status == 200, repr(body))
    finally:
        rc, out = stop(proc)
    check("workers2 shutdown rc", rc == 0, out[-300:])


def make_cert(tmp, name="cert"):
    cert = tmp / f"{name}.pem"
    key = tmp / f"{name}-key.pem"
    openssl = shutil.which("openssl")
    if not openssl:
        return None, None
    r = subprocess.run(
        [openssl, "req", "-x509", "-newkey", "rsa:2048",
         "-keyout", str(key), "-out", str(cert), "-days", "1",
         "-nodes", "-subj", "/CN=localhost", "-addext",
         "subjectAltName=DNS:localhost,IP:127.0.0.1"],
        capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return None, None
    return cert, key


def tls_checks(exe, tmp):
    cert, key = make_cert(tmp)
    if cert is None:
        skip("tls alpn", "openssl unavailable")
        return
    other_cert, _ = make_cert(tmp, "other")
    port = free_port()
    # Exact connection accounting: every client below is one
    # TLS connection; the server exits after this many.
    curl = shutil.which("curl")
    curl_h2 = False
    if curl:
        version = subprocess.run([curl, "--version"],
                                 capture_output=True,
                                 text=True).stdout
        curl_h2 = "nghttp2" in version
    planned = 0
    # Nox client h2, Nox client http1, Nox h2tls, python
    # no-ALPN, python http1 ALPN, wrong-CA (fails handshake,
    # still counts), curl h2 + curl http1 when available.
    planned = 6 + (2 if curl_h2 else 0)
    proc = start(exe, ["tls", "plain", str(port), str(cert),
                       str(key), str(planned)])
    time.sleep(1.0)
    check("tls up", proc.poll() is None)
    url = f"https://localhost:{port}/health"

    def run_client(args):
        return subprocess.run([str(exe), *args],
                              capture_output=True, text=True,
                              timeout=30, cwd=ROOT)

    r = run_client(["client", "localhost", str(port),
                    str(cert), "", "/health"])
    lines = r.stdout.splitlines()
    check("Nox client alpn h2", lines[:4] ==
          ["h2", "h2", "200", "h2:alice"], r.stdout[:300])
    r = run_client(["client", "localhost", str(port),
                    str(cert), "http/1.1", "/health"])
    lines = r.stdout.splitlines()
    check("Nox client alpn http1 fallback", lines[:4] ==
          ["http/1.1", "HTTP/1.1", "200", "HTTP/1.1:alice"],
          r.stdout[:300])
    r = run_client(["h2tls", "localhost", str(port), str(cert)])
    check("h2_connect_tls", r.stdout.splitlines()[:2] ==
          ["h2", "true"], r.stdout[:200])
    # Python client, no ALPN offered -> HTTP/1.1.
    ctx = ssl.create_default_context(cafile=str(cert))
    with socket.create_connection(("localhost", port),
                                  timeout=10) as raw:
        with ctx.wrap_socket(raw,
                             server_hostname="localhost") as tls:
            check("python no-alpn selected none",
                  tls.selected_alpn_protocol() is None,
                  str(tls.selected_alpn_protocol()))
            tls.sendall(b"GET /health HTTP/1.1\r\n"
                        b"Host: localhost\r\n"
                        b"Connection: close\r\n\r\n")
            data = b""
            while True:
                chunk = tls.recv(65536)
                if not chunk:
                    break
                data += chunk
    check("python no-alpn http1 body",
          b"HTTP/1.1:alice" in data, data[:200])
    # Python client offering only http/1.1.
    ctx = ssl.create_default_context(cafile=str(cert))
    ctx.set_alpn_protocols(["http/1.1"])
    with socket.create_connection(("localhost", port),
                                  timeout=10) as raw:
        with ctx.wrap_socket(raw,
                             server_hostname="localhost") as tls:
            check("python alpn http1 selected",
                  tls.selected_alpn_protocol() == "http/1.1",
                  str(tls.selected_alpn_protocol()))
            tls.sendall(b"GET /health HTTP/1.1\r\n"
                        b"Host: localhost\r\n"
                        b"Connection: close\r\n\r\n")
            data = tls.recv(65536)
    check("python alpn http1 body",
          b"HTTP/1.1:alice" in data, data[:200])
    # Wrong CA must fail verification (handshake counts as a
    # connection on the server side).
    if other_cert is not None:
        r = run_client(["client", "localhost", str(port),
                        str(other_cert), "", "/health"])
        check("Nox client wrong CA rejected",
              "client-err" in r.stdout, r.stdout[:200])
    else:
        # Keep the planned count exact without a second cert.
        r = run_client(["client", "localhost", str(port),
                        str(cert), "", "/health"])
        check("Nox client repeat", "h2" in r.stdout)
    if curl_h2:
        r = subprocess.run(
            [curl, "-sk", "--http2", "-i", url],
            capture_output=True, text=True, timeout=30)
        check("curl h2 tls", r.stdout.startswith("HTTP/2 200")
              and "h2:alice" in r.stdout
              and "x-trace: b1,b2,b3,h,a3,a2,a1"
              in r.stdout.lower(), r.stdout[:400])
        r = subprocess.run(
            [curl, "-sk", "--http1.1", "-i", url],
            capture_output=True, text=True, timeout=30)
        check("curl http1 tls fallback",
              r.stdout.startswith("HTTP/1.1 200")
              and "HTTP/1.1:alice" in r.stdout,
              r.stdout[:400])
    else:
        skip("curl h2 tls interop", "curl with nghttp2 absent")
    try:
        out, _ = proc.communicate(timeout=20)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        rc = None
    lines = [line for line in out.splitlines()
             if line.strip().isdigit()]
    check("tls server counts", rc == 0 and
          lines[-3:] == [str(planned),
                          "3" if curl_h2 else "2",
                          "4" if curl_h2 else "3"],
          f"rc={rc} lines={lines} out={out[-300:]}")
    check("tls heap audit", "0 live blocks" in out, out[-300:])


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        exe = build(tmp)
        if exe is None:
            print(f"http_depth: {checks} checks, "
                  f"{len(failures)} failures")
            return 1
        r = subprocess.run([str(exe), "alpn-unit"],
                           capture_output=True, text=True,
                           timeout=30, cwd=ROOT)
        check("alpn list validation",
              r.stdout.splitlines() ==
              ["true", "true", "true", "true", "true"],
              r.stdout[:200])
        reactor_checks(exe)
        timeout_checks(exe)
        shutdown_checks(exe)
        tls_checks(exe, tmp)
    http3 = ROOT / "HTTP3.md"
    check("http3 assessment exists", http3.is_file())
    if http3.is_file():
        text = http3.read_text()
        check("http3 not claimed",
              "not claimed" in text.lower() and
              "QUIC" in text, text[:200])
    print(f"http_depth: {checks} checks, {len(failures)} "
          f"failures, {len(skips)} skipped")
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
