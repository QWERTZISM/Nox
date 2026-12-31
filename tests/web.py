#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Web framework (std/web, 0.68 backend tranche).

Unit checks (router/context/session/multipart/channel/task),
live loopback server (keep-alive, chunked, gzip, static/ETag,
auth, rate limit, limits, slowloris, WebSocket, SSE, trap
isolation under supervisor), Redis RESP against a fake server,
PostgreSQL against a temp cluster (trust + SCRAM) when the
server binaries exist, else explicit SKIP.
"""
import base64
import gzip
import hashlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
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


def build(tmp, name, src, extra=()):
    p = ROOT / f".web-{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "--audit-heap", "-O2",
         *extra, "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT)
    p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


UNIT = r'''
import "std:web/web";
static let seen:long long=0;
function work(index:long long):void {
    unsafe {let p=&seen; atomic_store(p,index,release);}
}
class App extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        let id=ctx.param_or("id","none");
        ctx.text(200,id.to_string());
        return move ctx;
    }
}
let app=App();
app.get("/users/:id",1);
app.get("/files/*path",2);
app.post("/users",3);
let ctx=WebContext(String.from("GET"),
                   String.from("/users/42"),
                   String.from("q=hello+world&n=2"),
                   PyHeaders(),String(),String.from("127.0.0.1"));
let ctx2=app.match(move ctx);
print(ctx2.status);
print(ctx2.route_id);
let id2=ctx2.param_or("id","x");
print(id2.to_string());
let q2=ctx2.query_or("q","x");
print(q2.to_string());
let ctx3=WebContext(String.from("DELETE"),
                    String.from("/users/42"),String(),
                    PyHeaders(),String(),String());
let ctx4=app.match(move ctx3);
print(ctx4.status);
let ctx5=WebContext(String.from("GET"),
                    String.from("/files/a/b.txt"),String(),
                    PyHeaders(),String(),String());
let ctx6=app.match(move ctx5);
let path6=ctx6.param_or("path","x");
print(path6.to_string());
let escaped=web_html_escape("<a>&\"");
print(escaped.to_string());
let session=web_session_encode("secret","user=7");
let decoded=web_session_decode("secret",session.to_string());
let payload=decoded.take();
print(payload.to_string());
let bad=web_session_decode("wrong",session.to_string());
print(bad.is_none());
// multipart
let headers=PyHeaders();
headers.add("Content-Type",
            "multipart/form-data; boundary=XYZ");
let body=String.from("--XYZ\r\nContent-Disposition: form-data; name=\"title\"\r\n\r\nhello\r\n--XYZ\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.txt\"\r\nContent-Type: text/plain\r\n\r\nDATA\r\n--XYZ--\r\n");
let mctx=WebContext(String.from("POST"),String.from("/up"),
                    String(),move headers,move body,String());
let parts=mctx.multipart_parts();
print(parts.length());
let first=parts.remove(0);
print(first.name.to_string());
print(first.data.to_string());
let second=parts.remove(0);
print(second.filename.to_string());
print(second.data.to_string());
// channel + select + context + task
let spawned=web_spawn(PyThreadTarget(work),42);
let task=spawned.take();
let _joined=task.join(5000);
unsafe {let p=&seen; print(atomic_load(p,acquire));}
let ch=WebChannel<long long>(2);
let _sent=ch.send(7);
let got=ch.recv();
print(got.unwrap());
let a=WebChannel<long long>(1);
let b=WebChannel<long long>(1);
let _sent_b=b.send(9);
print(web_select2(move a,move b,1000));
let token=web_context_with_timeout(30);
print(token.is_cancelled());
let _slept=time_sleep(0.05);
print(token.is_cancelled());
// redis encode
let args=Vector<string>();
args.push("SET");
args.push("k");
args.push("v");
let wire=redis_encode(move args);
print(wire.length());
// pg helpers
let field=pg_scram_field(String.from("r=abc,s=xyz,i=4096"),"i=");
print(field.to_string());
print(pg_affected(String.from("UPDATE 3")));
'''

SERVER = r'''
import "std:web/web";
class App extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        if ctx.route_id==1 {
            let value=json_object();
            value.put(String.from("status"),
                      json_string(String.from("ok")));
            ctx.json(200,move value);
            return move ctx;
        }
        if ctx.route_id==2 {
            let big=String();
            for i in range(0,200) {big.append("0123456789");}
            ctx.text(200,big.to_string());
            return move ctx;
        }
        if ctx.route_id==3 {
            ctx.upgrade_websocket();
            return move ctx;
        }
        if ctx.route_id==4 {
            ctx.upgrade_sse();
            return move ctx;
        }
        if ctx.route_id==5 {
            let zero:long long=0;
            let boom=1/zero;
            ctx.text(200,"unreachable");
            return move ctx;
        }
        if ctx.route_id==6 {
            let parts=ctx.multipart_parts();
            let count=pyi_i64_text(parts.length());
            ctx.text(200,count.to_string());
            return move ctx;
        }
        if ctx.route_id==7 {
            ctx.set_session("s3cret","user=7",3600);
            ctx.text(200,"set");
            return move ctx;
        }
        if ctx.route_id==8 {
            let session=ctx.session("s3cret");
            if session.is_none() {
                ctx.text(401,"none");
                return move ctx;
            }
            let payload=session.take();
            ctx.text(200,payload.to_string());
            return move ctx;
        }
        ctx.json_error(404,"not found");
        return move ctx;
    }
    public override function handle_ws_message(ctx:WebContext,
                                               message:String):String {
        let reply=String.from("echo:");
        reply.append_owned(move message);
        return move reply;
    }
    public override function handle_sse(ctx:WebContext):WebContext {
        ctx.sse_send("tick","1");
        return move ctx;
    }
}
let app=App();
app.get("/health",1);
app.get("/big",2);
app.get("/ws",3);
app.get("/events",4);
app.get("/boom",5);
app.post("/upload",6);
app.get("/login",7);
app.get("/me",8);
app.cors_origin.clear();
app.cors_origin.append("*");
let config=WebServerConfig();
let parsed=pyi_parse_i64(arg(1));
config.port=parsed.unwrap();
let parsed2=pyi_parse_i64(arg(2));
config.workers=parsed2.unwrap();
config.reuseport=config.workers>1;
config.read_timeout_ms=800;
config.max_body_bytes=1048576;
if argc()>3 {
    app.static_root.clear();
    app.static_root.append(arg(3));
}
if argc()>4 && arg(4)=="auth" {
    app.auth_token.clear();
    app.auth_token.append("tok123");
}
if argc()>4 && arg(4)=="rate" {
    app.rate_limit_per_minute=3;
}
let code:long long=0;
if web_is_worker() {
    code=web_serve_worker<App>(move app,move config);
}else {
    code=web_serve_supervised<App>(move app,move config);
}
set_exit_code((int)code);
'''

DATA = r'''
import "std:web/data";
let mode=arg(1);
if mode=="redis" {
    let parsed=pyi_parse_i64(arg(2));
    let client_r=redis_connect("127.0.0.1",parsed.unwrap(),5000);
    let client=client_r.take();
    let pong_r=client.ping();
    let pong=pong_r.take();
    print(pong.text.to_string());
    let set_r=client.set("k","v");
    let set=set_r.take();
    print(set.text.to_string());
    let got_r=client.get("k");
    let got=got_r.take();
    print(got.text.to_string());
    let inc_r=client.incr("n");
    let inc=inc_r.take();
    print(inc.integer);
    let hset_r=client.hset("h","f","1");
    let hset=hset_r.take();
    print(hset.integer);
    let hget_r=client.hget("h","f");
    let hget=hget_r.take();
    print(hget.text.to_string());
    let commands=Vector<string>();
    let a1=Vector<string>(); a1.push("SET"); a1.push("p"); a1.push("1");
    let wire1=redis_encode(move a1);
    commands.push(wire1.to_string());
    let a2=Vector<string>(); a2.push("GET"); a2.push("p");
    let wire2=redis_encode(move a2);
    commands.push(wire2.to_string());
    let replies_r=client.pipeline(move commands);
    let replies=replies_r.take();
    print(replies.length());
    print(replies.at(1));
    client.close();
}
if mode=="pg" {
    let parsed=pyi_parse_i64(arg(2));
    let client_r=pg_connect("127.0.0.1",parsed.unwrap(),
                            arg(3),"postgres",arg(4),5000);
    if client_r.is_err() {
        print("connect-err");
        print(client_r.unwrap_err());
    }else {
        let client=client_r.take();
        let made=client.execute(
            "CREATE TABLE IF NOT EXISTS t(id int, name text)");
        print(made.unwrap());
        let params=Vector<string>();
        params.push("7");
        params.push("o'clock");
        let nulls=Vector<long long>();
        nulls.push(0); nulls.push(0);
        let inserted=client.query_params(
            "INSERT INTO t VALUES($1,$2)",move params,move nulls);
        print(inserted.is_ok());
        let qparams=Vector<string>();
        qparams.push("7");
        let qnulls=Vector<long long>();
        qnulls.push(0);
        let rows_r=client.query_params(
            "SELECT id,name,NULL FROM t WHERE id=$1",
            move qparams,move qnulls);
        let rows=rows_r.take();
        print(rows.row_count());
        let cell=rows.cell(0,1);
        let cell_text=cell.take();
        print(cell_text.to_string());
        let null_cell=rows.cell(0,2);
        print(null_cell.is_none());
        let versions=Vector<string>();
        versions.push("001");
        let statements=Vector<string>();
        statements.push("CREATE TABLE IF NOT EXISTS m(x int)");
        let applied=pg_migrate(move client,move versions,
                               move statements);
        print(applied.unwrap());
    }
}
'''


def wait_port(port, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), 0.5):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def http_req(port, method, path, body=None, headers=None, conn=None):
    own = conn is None
    conn = conn or http.client.HTTPConnection("127.0.0.1", port,
                                              timeout=10)
    conn.request(method, path, body=body, headers=headers or {})
    resp = conn.getresponse()
    data = resp.read()
    result = (resp.status, dict(resp.getheaders()), data)
    if own:
        conn.close()
    return result


def fake_redis(port, ready):
    store = {}
    hashes = {}
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(5)
    ready.set()
    srv.settimeout(30)
    try:
        conn, _ = srv.accept()
    except OSError:
        return
    buf = b""

    def read_args():
        nonlocal buf
        while b"\r\n" not in buf:
            chunk = conn.recv(4096)
            if not chunk:
                return None
            buf += chunk
        line, buf = buf.split(b"\r\n", 1)
        count = int(line[1:])
        args = []
        for _ in range(count):
            while b"\r\n" not in buf:
                buf += conn.recv(4096)
            line, buf = buf.split(b"\r\n", 1)
            length = int(line[1:])
            while len(buf) < length + 2:
                buf += conn.recv(4096)
            args.append(buf[:length].decode())
            buf = buf[length + 2:]
        return args

    while True:
        args = read_args()
        if args is None:
            break
        cmd = args[0].upper()
        if cmd == "PING":
            conn.sendall(b"+PONG\r\n")
        elif cmd == "SET":
            store[args[1]] = args[2]
            conn.sendall(b"+OK\r\n")
        elif cmd == "GET":
            value = store.get(args[1])
            if value is None:
                conn.sendall(b"$-1\r\n")
            else:
                conn.sendall(f"${len(value)}\r\n{value}\r\n".encode())
        elif cmd == "INCR":
            value = int(store.get(args[1], "0")) + 1
            store[args[1]] = str(value)
            conn.sendall(f":{value}\r\n".encode())
        elif cmd == "HSET":
            hashes.setdefault(args[1], {})[args[2]] = args[3]
            conn.sendall(b":1\r\n")
        elif cmd == "HGET":
            value = hashes.get(args[1], {}).get(args[2])
            conn.sendall(f"${len(value)}\r\n{value}\r\n".encode())
        else:
            conn.sendall(b"-ERR unknown\r\n")
    conn.close()
    srv.close()


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        exe = build(tmp, "web_unit", UNIT, ("--strict-threads",))
        if exe:
            r = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=60)
            check("unit rc", r.returncode == 0, r.stderr[:400])
            check("unit heap", "0 live blocks" in r.stderr,
                  r.stderr[:200])
            expected = ["0", "1", "42", "hello world", "405",
                        "a/b.txt", '&lt;a&gt;&amp;&quot;', "user=7",
                        "true", "2", "title", "hello", "a.txt",
                        "DATA", "42", "7", "4294967305", "false",
                        "true", "27", "4096", "3"]
            got = r.stdout.splitlines()
            check("unit lines", got == expected,
                  f"got {got!r}")
        server = build(tmp, "web_server", SERVER,
                       ("--strict-threads",))
        data_exe = build(tmp, "web_data", DATA)
        if server:
            static = tmp / "static"
            static.mkdir()
            (static / "hello.txt").write_text("static-hello")
            port = free_port()
            proc = subprocess.Popen(
                [str(server), str(port), "2", str(static)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True)
            try:
                check("server up", wait_port(port))
                status, headers, body = http_req(port, "GET",
                                                 "/health")
                check("health", status == 200
                      and json.loads(body) == {"status": "ok"},
                      f"{status} {body}")
                check("cors", headers.get(
                    "Access-Control-Allow-Origin") == "*")
                status, _, _ = http_req(port, "OPTIONS", "/health")
                check("preflight", status == 204, str(status))
                status, _, _ = http_req(port, "GET", "/nope")
                check("404", status == 404, str(status))
                status, _, _ = http_req(port, "DELETE", "/health")
                check("405", status == 405, str(status))
                # keep-alive two requests one connection
                conn = http.client.HTTPConnection("127.0.0.1", port,
                                                  timeout=10)
                s1, _, b1 = http_req(port, "GET", "/health",
                                     conn=conn)
                s2, _, b2 = http_req(port, "GET", "/health",
                                     conn=conn)
                conn.close()
                check("keepalive", s1 == s2 == 200 and b1 == b2)
                # gzip
                status, headers, body = http_req(
                    port, "GET", "/big",
                    headers={"Accept-Encoding": "gzip"})
                check("gzip", headers.get("Content-Encoding")
                      == "gzip"
                      and len(gzip.decompress(body)) == 2000,
                      str(headers))
                # static + etag
                status, headers, body = http_req(
                    port, "GET", "/static/hello.txt")
                check("static", status == 200
                      and body == b"static-hello", f"{status}")
                etag = headers.get("ETag", "")
                status, _, _ = http_req(
                    port, "GET", "/static/hello.txt",
                    headers={"If-None-Match": etag})
                check("etag 304", status == 304, str(status))
                status, _, _ = http_req(
                    port, "GET", "/static/../hello.txt")
                check("static traversal", status in (403, 404),
                      str(status))
                # multipart
                boundary = "XYZ"
                payload = (f"--{boundary}\r\nContent-Disposition:"
                           f' form-data; name="f";'
                           f' filename="a.txt"\r\n\r\nDATA\r\n'
                           f"--{boundary}--\r\n")
                status, _, body = http_req(
                    port, "POST", "/upload", body=payload,
                    headers={"Content-Type":
                             f"multipart/form-data;"
                             f" boundary={boundary}"})
                check("multipart", status == 200 and body == b"1",
                      f"{status} {body}")
                # session cookie
                status, headers, _ = http_req(port, "GET", "/login")
                cookie = headers.get("Set-Cookie", "").split(";")[0]
                status, _, body = http_req(
                    port, "GET", "/me",
                    headers={"Cookie": cookie})
                check("session", status == 200
                      and body == b"user=7", f"{status} {body}")
                status, _, _ = http_req(
                    port, "GET", "/me",
                    headers={"Cookie": "nix_session=bad.bad"})
                check("session forged", status == 401, str(status))
                # SSE
                status, headers, body = http_req(port, "GET",
                                                 "/events")
                check("sse", b"event: tick" in body, str(body))
                # WebSocket echo
                ws = socket.create_connection(("127.0.0.1", port),
                                              timeout=10)
                key = base64.b64encode(os.urandom(16)).decode()
                ws.sendall(
                    (f"GET /ws HTTP/1.1\r\nHost: x\r\n"
                     f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
                     f"Sec-WebSocket-Key: {key}\r\n"
                     f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
                head = ws.recv(4096)
                check("ws upgrade", b"101" in head, str(head[:80]))
                msg = b"hello"
                mask = os.urandom(4)
                frame = bytes([0x81, 0x80 | len(msg)]) + mask + \
                    bytes(b ^ mask[i % 4]
                          for i, b in enumerate(msg))
                ws.sendall(frame)
                reply = ws.recv(4096)
                check("ws echo", reply[2:] == b"echo:hello",
                      str(reply))
                ws.close()
                # chunked request
                raw = socket.create_connection(("127.0.0.1", port),
                                               timeout=10)
                raw.sendall(b"POST /upload HTTP/1.1\r\nHost: x\r\n"
                            b"Transfer-Encoding: chunked\r\n"
                            b"Content-Type: multipart/form-data;"
                            b" boundary=XYZ\r\n\r\n")
                chunk = (b"--XYZ\r\nContent-Disposition: form-data;"
                         b' name="f"\r\n\r\nx\r\n--XYZ--\r\n')
                raw.sendall(f"{len(chunk):x}\r\n".encode() + chunk
                            + b"\r\n0\r\n\r\n")
                response = raw.recv(4096)
                check("chunked", b"200" in response,
                      str(response[:80]))
                raw.close()
                # limits: oversized header
                raw = socket.create_connection(("127.0.0.1", port),
                                               timeout=10)
                raw.sendall(b"GET /health HTTP/1.1\r\nX-Big: "
                            + b"a" * 70000 + b"\r\n\r\n")
                response = raw.recv(4096)
                check("header limit", b"431" in response,
                      str(response[:80]))
                raw.close()
                # slowloris: partial head, read timeout 800ms
                raw = socket.create_connection(("127.0.0.1", port),
                                               timeout=10)
                raw.sendall(b"GET /health HTTP/1.1\r\nHost: x")
                started = time.time()
                try:
                    data = raw.recv(4096)
                except OSError:
                    data = b""
                elapsed = time.time() - started
                check("slowloris reaped", elapsed < 5,
                      f"{elapsed:.1f}s {data[:40]}")
                raw.close()
                # panic isolation: worker panics (exit 101),
                # supervisor restarts it and names the panic
                try:
                    http_req(port, "GET", "/boom")
                except Exception:
                    pass
                time.sleep(0.7)
                status, _, body = http_req(port, "GET", "/health")
                check("panic isolation", status == 200,
                      f"{status} {body}")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
            check("graceful shutdown", proc.returncode == 0,
                  str(proc.returncode))
            try:
                server_log = proc.communicate(timeout=10)[0] or ""
            except Exception:
                server_log = ""
            check("supervisor panic restart message",
                  "panic: division by zero" in server_log and
                  "web worker panicked (exit 101" in server_log,
                  server_log[-500:])
            # auth + rate limit variants
            for mode, want in (("auth", 401), ("rate", 429)):
                port = free_port()
                proc = subprocess.Popen(
                    [str(server), str(port), "1", str(static), mode],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL)
                try:
                    wait_port(port)
                    if mode == "auth":
                        status, _, _ = http_req(port, "GET", "/big")
                        check("auth rejects", status == want,
                              str(status))
                        status, _, _ = http_req(
                            port, "GET", "/big",
                            headers={"Authorization": "Bearer tok123"})
                        check("auth accepts", status == 200,
                              str(status))
                        status, _, _ = http_req(port, "GET",
                                                "/health")
                        check("auth health open", status == 200,
                              str(status))
                    else:
                        codes = [http_req(port, "GET", "/health")[0]
                                 for _ in range(5)]
                        check("rate limit", 429 in codes,
                              str(codes))
                finally:
                    proc.terminate()
                    proc.wait(timeout=10)
        if data_exe:
            port = free_port()
            ready = threading.Event()
            thread = threading.Thread(target=fake_redis,
                                      args=(port, ready),
                                      daemon=True)
            thread.start()
            ready.wait(5)
            r = subprocess.run([str(data_exe), "redis", str(port)],
                               capture_output=True, text=True,
                               timeout=60)
            check("redis rc", r.returncode == 0, r.stderr[:300])
            check("redis lines",
                  r.stdout.splitlines() ==
                  ["PONG", "OK", "v", "1", "1", "1", "2", "1"],
                  r.stdout)
            # PostgreSQL live cluster
            initdb = shutil.which("initdb") or \
                "/usr/lib/postgresql/16/bin/initdb"
            pg_ctl = "/usr/lib/postgresql/16/bin/pg_ctl"
            if Path(initdb).exists() and Path(pg_ctl).exists():
                pgdir = tmp / "pgdata"
                pwfile = tmp / "pgpw"
                pwfile.write_text("secretpw\n")
                for path in (tmp, pwfile):
                    os.chmod(path, 0o777)
                env = dict(os.environ, LC_ALL="C")

                def pg_run(args, **kw):
                    if os.geteuid() == 0:
                        import shlex
                        cmd = " ".join(shlex.quote(a) for a in args)
                        return subprocess.run(
                            ["su", "nobody", "-s", "/bin/sh", "-c",
                             cmd], capture_output=True, text=True,
                            timeout=120, env=env, **kw)
                    return subprocess.run(
                        args, capture_output=True, text=True,
                        timeout=120, env=env, **kw)

                r = pg_run([initdb, "-D", str(pgdir), "-U", "Nox",
                            "--auth=scram-sha-256",
                            f"--pwfile={pwfile}"])
                if r.returncode != 0:
                    skip("postgres live",
                         "initdb failed: " + r.stderr[:120])
                else:
                    pgport = free_port()
                    pg_run([pg_ctl, "-D", str(pgdir), "-o",
                            f"-p {pgport} -k {tmp} -h 127.0.0.1",
                            "-l", str(tmp / "pg.log"), "start"])
                    try:
                        wait_port(pgport)
                        r = subprocess.run(
                            [str(data_exe), "pg", str(pgport),
                             "Nox", "secretpw"],
                            capture_output=True, text=True,
                            timeout=60)
                        check("pg scram lines",
                              r.stdout.splitlines() ==
                              ["0", "true", "1", "o'clock",
                               "true", "1"],
                              r.stdout + r.stderr[:300])
                    finally:
                        pg_run([pg_ctl, "-D", str(pgdir), "stop"])
            else:
                skip("postgres live", "server binaries absent")
    print(f"web: {checks} checks, {len(failures)} failures, "
          f"{len(skips)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
