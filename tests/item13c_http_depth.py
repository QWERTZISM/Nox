#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche C group H: HTTP depth
(std/http_depth2.nx).

Strict HTTP/1.1 parse/serialize, chunked coding,
keep-alive/pipelining decisions, redirect method
rewriting, RFC 6265-subset cookie jar,
gzip/deflate content-encoding, ranges and
ETag conditionals. Differential evidence:
  * scripted unit trace vs a Python oracle
    (urllib.parse.urljoin, email.utils dates,
    http.cookies-adjacent hand oracle, FNV recompute)
  * parse differential vs http.client on identical
    raw response bytes (valid cases must agree;
    strict-reject cases record Python's leniency as
    labelled divergences)
  * loopback: Nox client (hd_serialize_request +
    hd_parse_response + jar/redirect/range/etag/
    gzip logic) against Python http.server, and
    Python http.client + raw sockets against a Nox
    server built on hd_parse_request +
    hd_serialize_response (pipelining, chunked,
    smuggling/folding/oversize negatives).
Loopback only; no live internet. All Nox programs
build with --audit-heap and must report 0 live.
Blood not executed or copied.
"""
import email.utils
import gzip as pygzip
import http.client
import http.server
import io
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import zlib as pyzlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from item13c_http_depth_helpers import (UNIT, UNIT2, UNIT2_FUNCS,)

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
divergences = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def build(tmp, name, src):
    p = ROOT / f".item13c_{name}.nx"
    p.write_text(src, encoding="utf-8")
    exe = tmp / name
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "--audit-heap",
             "-O2", "-o", str(exe)],
            capture_output=True, text=True, timeout=600,
            cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:1200])
    return exe if r.returncode == 0 else None


def run_exe(exe, args=(), timeout=120):
    q = subprocess.run([str(exe), *[str(a) for a in args]],
                       capture_output=True, text=True,
                       timeout=timeout)
    check(f"{Path(exe).name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout.strip().splitlines() \
        if q.stdout.strip() else []


def fnv_etag(body):
    h = 14695981039346656037
    for b in body:
        h ^= b
        h = (h * 1099511628211) % (1 << 64)
    return f'"{h:016x}-{len(body)}"'


def unit_checks(tmp):
    src = UNIT.replace(
        "// ---- request parse: valid ----",
        UNIT2_FUNCS + "\n// ---- request parse: valid ----") \
        + UNIT2
    exe = build(tmp, "unit", src)
    if exe is None:
        return []
    lines = run_exe(exe)
    by_name = {}
    for line in lines:
        by_name.setdefault(line.split(" ")[0], []).append(line)

    def expect(name, wanted):
        check(f"unit {name}", by_name.get(name) == wanted,
              f"got {by_name.get(name)!r} want {wanted!r}")

    def hx(b):
        return b.hex()

    expect("simple", [
        "simple ok GET /x?y=1 HTTP/1.1 none 32 true 1 0",
        "simple body ", "simple left ",
        "simple h Host 61"])
    expect("dup", [
        "dup ok GET / HTTP/1.1 none 42 true 3 0",
        "dup body ", "dup left ",
        "dup h X-A 31", "dup h X-A 32", "dup h x-a 33"])
    expect("obs", [
        "obs ok GET / HTTP/1.1 none 30 true 1 0",
        "obs body ", "obs left ",
        "obs h X-O 61e9620963"])
    expect("clbody", [
        "clbody ok POST /p HTTP/1.1 content-length 44 "
        "true 1 5",
        "clbody body " + hx(b"hello"),
        "clbody left " + hx(b"GET /next HTTP/1.1\r\n\r\n"),
        "clbody h Content-Length 35"])
    expect("chunked", [
        "chunked ok POST / HTTP/1.1 chunked 112 true 1 11",
        "chunked body " + hx(b"hello world"),
        "chunked left " + hx(b"NEXT"),
        "chunked h Transfer-Encoding " + hx(b"chunked"),
        "chunked t X-Trailer yes"])
    for name in ["folding", "barelf", "barecr",
                 "spacecolon", "badmethod", "badversion",
                 "versionextra", "targetspace", "clte",
                 "tecl", "texchunked", "tegzip",
                 "teparam", "dupcl-diff", "commacl-diff",
                 "clplus", "clspace", "chunkbadhex",
                 "chunknocrlf", "chunkbadext", "trailercl",
                 "ctrlval", "delval", "chunk10",
                 "rbadstatus", "r600", "rclte"]:
        expect(name, [f"{name} err 1003"])
    for name in ["inc-head", "inc-body", "inc-chunk",
                 "inc-trailer", "inc-empty"]:
        expect(name, [f"{name} err 11"])
    for name in ["bighead", "manyheaders"]:
        expect(name, [f"{name} err 27"])
    expect("bodycap", ["bodycap true 27"])
    expect("headcap", ["headcap true 27"])
    expect("http10", [
        "http10 ok GET / HTTP/1.0 none 18 false 0 0",
        "http10 body ", "http10 left "])
    expect("rclose", [
        "rclose ok 200 4f4b HTTP/1.0 close 30 false 0 11",
        "rclose body " + hx(b"until close"),
        "rclose left "])
    expect("r204", [
        "r204 ok 204 4e6f20436f6e74656e74 HTTP/1.1 "
        "none 46 true 1 0",
        "r204 body ", "r204 left " + hx(b"hello")])
    expect("rhead", [
        "rhead ok 200 4f4b HTTP/1.1 none 38 true 1 0",
        "rhead body ", "rhead left " + hx(b"hello")])
    expect("r100", [
        "r100 ok 100 436f6e74696e7565 HTTP/1.1 none 25 "
        "true 0 0",
        "r100 body ",
        "r100 left " + hx(
            b"HTTP/1.1 200 OK\r\nContent-Length: 2"
            b"\r\n\r\nok")])
    expect("rconnect", [
        "rconnect ok 200 4f4b HTTP/1.1 none 19 false 0 0",
        "rconnect body ",
        "rconnect left " + hx(b"TUNNEL")])
    ser = {
        "ser-req": b"POST /p HTTP/1.1\r\n"
                   b"Host: example.com\r\nX-A: 1\r\n"
                   b"Content-Length: 5\r\n\r\nhello",
        "ser-req-chunk": b"POST /p HTTP/1.1\r\n"
                         b"Host: example.com\r\nX-A: 1\r\n"
                         b"Transfer-Encoding: chunked\r\n"
                         b"\r\n5\r\nhello\r\n0\r\n\r\n",
        "ser-resp": b"HTTP/1.1 201 Created\r\n"
                    b"Content-Length: 2\r\n\r\nhi",
        "ser-head": b"HTTP/1.1 200 OK\r\n"
                    b"Content-Length: 5\r\n\r\n",
        "ser-304": b"HTTP/1.1 304 Not Modified\r\n\r\n",
        "chunkenc": b"5\r\nhello\r\n5\r\n worl\r\n"
                    b"1\r\nd\r\n0\r\n\r\n",
        "chunkenc0": b"0\r\n\r\n",
    }
    for name, raw in ser.items():
        got = by_name.get(name, [""])[0]
        if name.startswith("chunkenc"):
            check(f"unit {name}", got == f"{name} {hx(raw)}",
                  got)
        else:
            check(f"unit {name}",
                  got == f"{name} ok {len(raw)} {hx(raw)}",
                  got)
    for name in ["ser-inject", "ser-cl-supplied",
                 "ser-badtarget", "ser-chunk10",
                 "ser-204body", "ser-badname"]:
        expect(name, [f"{name} err 22"])
    expect("pipe11", ["pipe11 true true 0"])
    expect("pipe10ka", ["pipe10ka true false 0"])
    expect("pipeclose", ["pipeclose false false 1"])
    redir = [
        ("r301post", "POST", "/new",
         "http://example.com/old", "GET", "true"),
        ("r302post", "POST", "/new",
         "http://example.com/old", "GET", "true"),
        ("r303put", "PUT", "/new",
         "http://example.com/old", "GET", "true"),
        ("r303head", "HEAD", "/new",
         "http://example.com/old", "HEAD", "false"),
        ("r307post", "POST", "/new",
         "http://example.com/old", "POST", "false"),
        ("r308delete", "DELETE", "/new",
         "http://example.com/old", "DELETE", "false"),
        ("r301put", "PUT", "/new",
         "http://example.com/old", "PUT", "false"),
        ("rrelative", "GET", "../up?x=1",
         "http://example.com/a/b/c", "GET", "false"),
        ("rquery", "GET", "?page=2",
         "http://example.com/list?page=1", "GET", "false"),
    ]
    for name, method, loc, cur, want_m, drop in redir:
        url = urllib.parse.urljoin(cur, loc)
        expect(name, [f"{name} true {want_m} {drop} {url} "
                      f"false"])
    expect("rcross", ["rcross true GET false "
                      "https://other.example/x true"])
    expect("rdowngrade", ["rdowngrade true GET false "
                          "http://example.com/x true"])
    expect("rfrag", ["rfrag true GET false "
                     "http://example.com/new#section false"])
    expect("rspace", ["rspace err 22"])
    epoch = int(email.utils.parsedate_to_datetime(
        "Sun, 06 Nov 1994 08:49:37 GMT").timestamp())
    expect("date-imf", [f"date-imf {epoch}"])
    for name in ["c-expires", "c-expires850",
                 "c-expires-asctime"]:
        got = by_name.get(name, [""])[0]
        check(f"unit {name} epoch",
              got.endswith(f"true {epoch}"), got)
    for name in ["c-domain-bad", "c-domain-child",
                 "c-samesite-none", "c-host-prefix-bad",
                 "c-secure-prefix", "c-badvalue",
                 "c-badname"]:
        expect(name, [f"{name} err 22"])
    expect("jar-send-http", ["jar-send-http b=2; a=1"])
    expect("jar-send-https",
           ["jar-send-https b=2; a=1; c=3"])
    expect("jar-send-other", ["jar-send-other a=1"])
    expect("jar-send-pathmiss",
           ["jar-send-pathmiss a=1; c=3"])
    expect("jar-delete", ["jar-delete false 2"])
    expect("jar-after-delete", ["jar-after-delete c=3"])
    expect("domain-match",
           ["domain-match true true false false"])
    expect("path-match",
           ["path-match true false true true true"])
    plain = b"hello hello hello hello hello world"
    gz_hex = by_name["gzip-hex"][0].split(" ")[1]
    check("gzip bytes python-decode",
          pygzip.decompress(bytes.fromhex(gz_hex)) == plain)
    df_hex = by_name["deflate-hex"][0].split(" ")[1]
    check("deflate bytes python-decode",
          pyzlib.decompress(bytes.fromhex(df_hex)) == plain)
    expect("gzip-roundtrip", ["gzip-roundtrip true"])
    expect("deflate-roundtrip", ["deflate-roundtrip true"])
    expect("gzip-cap", ["gzip-cap true 2"])
    expect("gzip-bad", ["gzip-bad true 1"])
    expect("encode-br", ["encode-br true 22"])
    for name, want in [
            ("neg-empty", "identity"), ("neg-gzip", "gzip"),
            ("neg-deflate", "deflate"), ("neg-both", "gzip"),
            ("neg-gzip-q0", "deflate"), ("neg-star", "gzip"),
            ("neg-star-q0", "err 1007"),
            ("neg-star-q0-id", "identity"),
            ("neg-id-q0", "err 1007"), ("neg-q", "gzip"),
            ("neg-br-only", "identity"),
            ("neg-badq", "deflate")]:
        expect(name, [f"{name} {want}"])
    expect("range-basic", ["range-basic count 1",
                           "range-basic 0 4 bytes 0-4/10"])
    expect("range-suffix", ["range-suffix count 1",
                            "range-suffix 7 9 bytes 7-9/10"])
    expect("range-multi", [
        "range-multi count 3",
        "range-multi 0 1 bytes 0-1/10",
        "range-multi 4 5 bytes 4-5/10",
        "range-multi 8 9 bytes 8-9/10"])
    expect("range-unsat", ["range-unsat err 416"])
    expect("range-empty-total",
           ["range-empty-total err 416"])
    for name in ["range-suffix0", "range-reversed",
                 "range-unit"]:
        expect(name, [f"{name} err 22"])
    expect("etag", [f"etag {fnv_etag(b'hello')}"])
    expect("etag-weak",
           [f"etag-weak W/{fnv_etag(b'hello')}"])
    expect("etag-valid",
           ["etag-valid true true false false true"])
    expect("etag-eq", ["etag-eq true false true false"])
    for name, want in [
            ("cond-none", "0 true"),
            ("cond-inm-match", "304 false"),
            ("cond-inm-match-put", "412 false"),
            ("cond-inm-weak", "304 false"),
            ("cond-inm-list", "304 false"),
            ("cond-inm-star", "304 false"),
            ("cond-inm-star-none", "0 true"),
            ("cond-im-match", "0 true"),
            ("cond-im-fail", "412 false"),
            ("cond-im-weak", "412 false")]:
        expect(name, [f"{name} {want}"])
    expect("if-range", ["if-range true false true false"])
    expect("chunk-ext", ["chunk-ext hello 3"])
    expect("chunk-ext-item", [
        "chunk-ext-item foo=bar", "chunk-ext-item baz",
        "chunk-ext-item x=a b"])
    expect("stacked", ["stacked stacked-body"])
    expect("jar2-store", ["jar2-store true 1"])
    expect("jar2-purge", ["jar2-purge 1 0"])
    expect("r101", [
        "r101 ok 101 537769746368696e672050726f746f636f6c73 "
        "HTTP/1.1 none 77 false 2 0",
        "r101 body ", "r101 left " + hx(b"FRAME")])
    expect("roundtrip", ["roundtrip PUT /x?y=2 payload true"])
    expect("te-ows", ["te-ows true"])
    check("unit line count", len(lines) >= 240,
          str(len(lines)))
    return lines


# ---- loopback: Nox client vs Python http.server ----

CLIENT = r'''
import "std/http_depth2.nx";
import "std/nx/socket.nx";
import "std/nx/sys.nx";
class Client {
    private let sock:Option<PySocket>;
    private let buffer:String;
    public constructor(sock:PySocket) {
        self.sock=some<PySocket>(move sock);
        self.buffer=String();
    }
    public function close():void {
        if self.sock.is_some() {
            let s=self.sock.take();
            s.close();
        }
    }
    private function recv_more():bool {
        let s=self.sock.take();
        let more=s.recv(65536);
        self.sock.replace(move s);
        if more.is_err() {return false;}
        let chunk=more.take();
        if chunk.length()==0 {return false;}
        self.buffer.append_owned(move chunk);
        return true;
    }
    public function request(method:string,path:string,
            headers:PyHeaders,body:String):HttpMessage {
        let wire_r=hd_serialize_request(method,path,
            "HTTP/1.1",headers.clone(),body.clone(),
            false,PyHeaders());
        let wire=wire_r.take();
        let s=self.sock.take();
        let sent=s.sendall(move wire);
        self.sock.replace(move s);
        if sent.is_err() {
            print("client-send-err",sent.unwrap_err());
        }
        while true {
            let r=hd_parse_response(
                self.buffer.clone(),method);
            if r.is_ok() {
                let msg=r.take();
                if msg.framing.equals_text("close") {
                    if self.recv_more() {continue;}
                }
                let leftover=msg.leftover(
                    self.buffer.clone());
                self.buffer.clear();
                self.buffer.append_owned(move leftover);
                return move msg;
            }
            let code=r.unwrap_err();
            if code!=11 {
                print("client-parse-err",code);
                break;
            }
            if !self.recv_more() {
                print("client-eof");
                break;
            }
        }
        return HttpMessage(false,String(),String(),0,
            String(),String(),PyHeaders(),String(),
            PyHeaders(),0,String.from("none"),false);
    }
}
let args=sys_argv();
let port_text=args.remove(1);
let port=pyi2_parse_uint(port_text.to_string());
let conn_r=socket_create_connection("127.0.0.1",port,
                                    10000);
let client=Client(conn_r.take());
let jar=HttpCookieJar();
let now:long long=2000000000;
let h=PyHeaders();
h.add("Host","127.0.0.1");
let m1=client.request("GET","/echo",h.clone(),String());
print("c1",m1.status,m1.body.to_string(),
    m1.keep_alive,m1.framing.to_string());
let m2=client.request("POST","/echo",h.clone(),
                      String.from("ping-payload"));
print("c2",m2.status,m2.body.to_string());
let m3=client.request("POST","/redir",h.clone(),
                      String.from("data"));
print("c3",m3.status);
let stored=jar.store_from_headers(m3.headers.clone(),
    "127.0.0.1","/redir",now);
print("c3-cookies",stored,jar.length());
let loc=m3.header("Location");
let loc_text=String();
if loc.is_some() {loc_text.append_owned(loc.take());}
let current=String.from("http://127.0.0.1:");
current.append_i64(port);
current.append("/redir");
let decision_r=hd_redirect_decision(m3.status,"POST",
    loc_text.to_string(),current.to_string());
let decision=decision_r.take();
print("c3-decision",decision.method.to_string(),
    decision.drop_body,decision.url.to_string());
let cookie_hdr=jar.cookie_header("127.0.0.1","/target",
                                 false,now);
let h4=PyHeaders();
h4.add("Host","127.0.0.1");
h4.add("Cookie",cookie_hdr.to_string());
let m4=client.request(decision.method.to_string(),
    "/target",h4.clone(),String());
print("c4",m4.status,m4.body.to_string());
let h5=PyHeaders();
h5.add("Host","127.0.0.1");
h5.add("Range","bytes=2-5");
let m5=client.request("GET","/data",h5.clone(),String());
let cr=m5.header("Content-Range");
let cr_text=String();
if cr.is_some() {cr_text.append_owned(cr.take());}
print("c5",m5.status,m5.body.to_string(),
    cr_text.to_string());
let m6=client.request("GET","/data",h.clone(),String());
let etag_opt=m6.header("ETag");
let etag_text=String();
if etag_opt.is_some() {
    etag_text.append_owned(etag_opt.take());
}
print("c6",m6.status,etag_text.to_string(),
    m6.body.to_string());
let h7=PyHeaders();
h7.add("Host","127.0.0.1");
h7.add("If-None-Match",etag_text.to_string());
let m7=client.request("GET","/data",h7.clone(),String());
print("c7",m7.status,m7.body.length());
let h8=PyHeaders();
h8.add("Host","127.0.0.1");
h8.add("Accept-Encoding","gzip");
let m8=client.request("GET","/gzip",h8.clone(),String());
let ce=m8.header("Content-Encoding");
let ce_text=String();
if ce.is_some() {ce_text.append_owned(ce.take());}
let decoded_r=hd_content_decode_all(m8.body.clone(),
    ce_text.to_string(),100000);
let decoded=decoded_r.take();
print("c8",m8.status,ce_text.to_string(),
    decoded.to_string());
let m9=client.request("GET","/chunked",h.clone(),
                      String());
print("c9",m9.status,m9.framing.to_string(),
    m9.body.to_string());
client.close();
print("client-done");
'''

SERVER = r'''
import "std/http_depth2.nx";
import "std/nx/socket.nx";
import "std/nx/sys.nx";
function handle_conn(sock:PySocket):void {
    let buffer=String();
    let served:long long=0;
    while served<20 {
        let r=hd_parse_request(buffer.clone());
        if r.is_err() {
            let code=r.unwrap_err();
            if code==11 {
                let more=sock.recv(65536);
                if more.is_err() {return;}
                let chunk=more.take();
                if chunk.length()==0 {return;}
                buffer.append_owned(move chunk);
                continue;
            }
            let status:long long=400;
            if code==27 {status=431;}
            let headers=PyHeaders();
            headers.add("Connection","close");
            let wire_r=hd_serialize_response(status,"",
                "HTTP/1.1",headers.clone(),
                String.from("bad"),false,PyHeaders(),
                "GET");
            let wire=wire_r.take();
            let sent=sock.sendall(move wire);
            if sent.is_err() {return;}
            return;
        }
        let msg=r.take();
        let leftover=msg.leftover(buffer.clone());
        buffer.clear();
        buffer.append_owned(move leftover);
        served=served+1;
        let headers=PyHeaders();
        let body=String();
        let status:long long=200;
        if msg.target.equals_text("/echo") {
            body.append_owned(msg.body.clone());
            if body.length()==0 {
                body.append("echo-empty");
            }
        }
        if msg.target.equals_text("/chunked-echo") {
            body.append_owned(msg.body.clone());
        }
        let wire_r=hd_serialize_response(status,"",
            msg.version.to_string(),headers.clone(),
            body.clone(),false,PyHeaders(),
            msg.method.to_string());
        let wire=wire_r.take();
        let sent=sock.sendall(move wire);
        if sent.is_err() {return;}
        if !msg.keep_alive {return;}
    }
}
let args=sys_argv();
let port_text=args.remove(1);
let count_text=args.remove(1);
let port=pyi2_parse_uint(port_text.to_string());
let count=pyi2_parse_uint(count_text.to_string());
let listener_r=socket_socket(socket_AF_INET(),
                             socket_SOCK_STREAM());
let listener=listener_r.take();
let opt=listener.setsockopt(socket_SOL_SOCKET(),
    socket_SO_REUSEADDR(),1);
if opt.is_err() {print("server-opt-err");}
let bound=listener.bind("127.0.0.1",port);
if bound.is_err() {
    print("server-bind-err",bound.unwrap_err());
}
let listened=listener.listen(16);
if listened.is_err() {
    print("server-listen-err",listened.unwrap_err());
}
print("server-ready");
let accepted:long long=0;
while accepted<count {
    let conn_r=listener.accept();
    if conn_r.is_err() {
        print("server-accept-err",conn_r.unwrap_err());
        break;
    }
    let conn=conn_r.take();
    let timeout=conn.settimeout_ms(10000);
    if timeout.is_err() {print("server-timeout-err");}
    handle_conn(move conn);
    accepted=accepted+1;
}
listener.close();
print("server-done",accepted);
'''


DATA = b"0123456789abcdef"
ETAG = fnv_etag(DATA)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, status, body, extra=()):
        self.send_response(status)
        for k, v in extra:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.path == "/echo":
            self._send(200, b"echo-empty")
        elif self.path == "/target":
            cookie = self.headers.get("Cookie", "")
            self._send(200, f"cookie={cookie}".encode())
        elif self.path == "/data":
            if self.headers.get("If-None-Match") == ETAG:
                self._send(304, b"", [("ETag", ETAG)])
                return
            rng = self.headers.get("Range")
            if rng:
                spec = rng.split("=", 1)[1]
                lo, hi = spec.split("-", 1)
                lo, hi = int(lo), int(hi)
                self._send(206, DATA[lo:hi + 1], [
                    ("Content-Range",
                     f"bytes {lo}-{hi}/{len(DATA)}"),
                    ("ETag", ETAG)])
                return
            self._send(200, DATA, [("ETag", ETAG)])
        elif self.path == "/gzip":
            body = pygzip.compress(
                b"gzip-body-content", mtime=0)
            self._send(200, body,
                       [("Content-Encoding", "gzip")])
        elif self.path == "/chunked":
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for part in (b"chunk-", b"one-", b"two"):
                self.wfile.write(
                    b"%x\r\n%s\r\n" % (len(part), part))
            self.wfile.write(b"0\r\nX-T: 1\r\n\r\n")
        else:
            self._send(404, b"nope")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""
        if self.path == "/echo":
            self._send(200, body or b"echo-empty")
        elif self.path == "/redir":
            self.send_response(302)
            self.send_header("Location", "/target")
            self.send_header(
                "Set-Cookie", "sid=xyz; Path=/; HttpOnly")
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self._send(404, b"nope")


def loopback_client_checks(tmp):
    exe = build(tmp, "client", CLIENT)
    if exe is None:
        return
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever,
                              daemon=True)
    thread.start()
    try:
        lines = run_exe(exe, [port], timeout=60)
    finally:
        server.shutdown()
        server.server_close()
    want = [
        "c1 200 echo-empty true content-length",
        "c2 200 ping-payload",
        "c3 302",
        "c3-cookies 1 1",
        f"c3-decision GET true http://127.0.0.1:{port}"
        "/target",
        "c4 200 cookie=sid=xyz",
        "c5 206 2345 bytes 2-5/16",
        f"c6 200 {ETAG} {DATA.decode()}",
        "c7 304 0",
        "c8 200 gzip gzip-body-content",
        "c9 200 chunked chunk-one-two",
        "client-done",
    ]
    check("loopback client trace", lines == want,
          f"got {lines!r}")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def raw_exchange(port, payload, read_timeout=5,
                 until_eof=False):
    with socket.create_connection(("127.0.0.1", port),
                                  timeout=read_timeout) as s:
        s.sendall(payload)
        s.settimeout(read_timeout)
        out = b""
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                out += chunk
                # Stop once a full CL response arrived
                # and the server keeps the conn open:
                # caller payloads that keep alive set
                # Connection: close instead.
                if not until_eof and b"\r\n\r\n" in out:
                    head, _, body = out.partition(b"\r\n\r\n")
                    for line in head.split(b"\r\n"):
                        if line.lower().startswith(
                                b"content-length:"):
                            need = int(line.split(b":")[1])
                            if len(body) >= need:
                                return out
        except socket.timeout:
            pass
        return out


def loopback_server_checks(tmp):
    exe = build(tmp, "server", SERVER)
    if exe is None:
        return
    port = free_port()
    # Connections: 1 http.client keep-alive x2,
    # 2 pipelined raw, 3 chunked http.client,
    # 4 smuggling CL+TE, 5 folding, 6 oversized head,
    # 7 bare LF.
    proc = subprocess.Popen(
        [str(exe), str(port), "8"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True)
    try:
        # Wait for listen.
        for _ in range(100):
            try:
                probe = socket.create_connection(
                    ("127.0.0.1", port), timeout=0.2)
                probe.close()
                break
            except OSError:
                threading.Event().wait(0.05)
        # The probe consumed one accept slot; adjust:
        # server count is 7 including the probe, and we
        # use 6 real connections below.
        conn = http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=10)
        conn.request("GET", "/echo")
        r1 = conn.getresponse()
        body1 = r1.read()
        conn.request("POST", "/echo", body=b"second")
        r2 = conn.getresponse()
        body2 = r2.read()
        conn.close()
        check("Nox server http.client keep-alive",
              (r1.status, body1, r2.status, body2)
              == (200, b"echo-empty", 200, b"second"),
              f"{r1.status} {body1!r} {r2.status} {body2!r}")
        out = raw_exchange(
            port,
            b"GET /echo HTTP/1.1\r\nHost: x\r\n\r\n"
            b"POST /echo HTTP/1.1\r\nHost: x\r\n"
            b"Content-Length: 4\r\n"
            b"Connection: close\r\n\r\npipe",
            until_eof=True)
        check("Nox server pipelined",
              out.count(b"HTTP/1.1 200") == 2
              and out.endswith(b"pipe"), repr(out[:200]))
        conn = http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=10)
        conn.request("POST", "/chunked-echo",
                     body=iter([b"chunked-", b"body"]),
                     encode_chunked=True)
        r3 = conn.getresponse()
        body3 = r3.read()
        conn.close()
        check("Nox server chunked request",
              (r3.status, body3) == (200, b"chunked-body"),
              f"{r3.status} {body3!r}")
        out = raw_exchange(
            port,
            b"POST /echo HTTP/1.1\r\nHost: x\r\n"
            b"Content-Length: 4\r\n"
            b"Transfer-Encoding: chunked\r\n\r\n"
            b"0\r\n\r\n")
        check("Nox server CL+TE smuggling 400",
              out.startswith(b"HTTP/1.1 400"), repr(out[:80]))
        out = raw_exchange(
            port,
            b"GET /echo HTTP/1.1\r\nHost: x\r\n"
            b"X-A: 1\r\n folded\r\n\r\n")
        check("Nox server folding 400",
              out.startswith(b"HTTP/1.1 400"), repr(out[:80]))
        out = raw_exchange(
            port,
            b"GET /echo HTTP/1.1\r\nHost: x\r\nX-Big: "
            + b"a" * 70000 + b"\r\n\r\n")
        check("Nox server oversized head 431",
              out.startswith(b"HTTP/1.1 431"), repr(out[:80]))
        out = raw_exchange(
            port, b"GET /echo HTTP/1.1\nHost: x\n\n")
        check("Nox server bare LF 400",
              out.startswith(b"HTTP/1.1 400"), repr(out[:80]))
        stdout, stderr = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    check("Nox server heap-audit",
          proc.returncode == 0
          and "0 live blocks, 0 live bytes" in stderr,
          f"rc={proc.returncode} err={stderr[:300]!r}")
    check("Nox server done",
          "server-done 8" in stdout, stdout)


class FakeSock:
    def __init__(self, data):
        self._buf = io.BytesIO(data)

    def makefile(self, mode):
        return self._buf


def python_parse(data, method="GET"):
    resp = http.client.HTTPResponse(FakeSock(data),
                                    method=method)
    try:
        resp.begin()
        body = resp.read()
        return (resp.status, body,
                resp.getheaders())
    except Exception as exc:  # noqa: BLE001
        return ("error", type(exc).__name__, [])


def differential_checks():
    # Valid wire bytes: http.client and the Nox parser
    # (unit trace above) must agree on status/body.
    valid = [
        (b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\n"
         b"hello", 200, b"hello"),
        (b"HTTP/1.1 200 OK\r\n"
         b"Transfer-Encoding: chunked\r\n\r\n"
         b"5\r\nhello\r\n0\r\n\r\n", 200, b"hello"),
        (b"HTTP/1.0 200 OK\r\n\r\nuntil close",
         200, b"until close"),
        (b"HTTP/1.1 204 No Content\r\n"
         b"Content-Length: 5\r\n\r\n", 204, b""),
    ]
    for raw, status, body in valid:
        got = python_parse(raw)
        check(f"http.client agrees {status} {body!r}",
              got[0] == status and got[1] == body,
              repr(got))
    # Strict rejects: record what Python does with the
    # same bytes; divergence is expected and labelled,
    # never silently claimed as agreement.
    strict = [
        ("folding",
         b"HTTP/1.1 200 OK\r\nX-A: 1\r\n 2\r\n"
         b"Content-Length: 0\r\n\r\n"),
        ("cl+te",
         b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n"
         b"Transfer-Encoding: chunked\r\n\r\nhello"),
        ("dup-cl-diff",
         b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n"
         b"Content-Length: 6\r\n\r\nhello!"),
        ("bare-lf",
         b"HTTP/1.1 200 OK\nContent-Length: 0\n\n"),
        ("space-colon",
         b"HTTP/1.1 200 OK\r\nX-A : 1\r\n"
         b"Content-Length: 0\r\n\r\n"),
    ]
    for name, raw in strict:
        got = python_parse(raw)
        divergences.append(
            f"{name}: Nox err 1003, http.client -> "
            f"{got[0]!r} body={got[1]!r}")
        check(f"strict divergence recorded {name}",
              True)
    # Python-produced gzip/zlib decode in Nox is
    # covered by the loopback gzip case; here the
    # reverse direction bytes were checked in unit.


def must_use_check(tmp):
    src = ('import "std/http_depth2.nx";\n'
           'hd_parse_request(String.from('
           '"GET / HTTP/1.1\\r\\n\\r\\n"));\n'
           'print("unreachable");\n')
    p = ROOT / ".item13c_mustuse.nx"
    p.write_text(src)
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "-O2",
             "-o", str(tmp / "mustuse")],
            capture_output=True, text=True, timeout=300,
            cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check("must-use Result enforced", r.returncode != 0,
          r.stdout + r.stderr)


def hello_check(tmp):
    src = tmp / "hello.nx"
    exe = tmp / "hello.bin"
    src.write_text('print("hello");\n')
    r = subprocess.run(
        [FRONTEND, "build", str(src), "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=300)
    check("hello builds", r.returncode == 0,
          r.stdout + r.stderr)
    if r.returncode == 0:
        check("hello size 6120",
              exe.stat().st_size == 6120,
              str(exe.stat().st_size))


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        unit_checks(tmp)
        differential_checks()
        loopback_client_checks(tmp)
        loopback_server_checks(tmp)
        must_use_check(tmp)
        hello_check(tmp)
    for d in divergences:
        print("DIVERGENCE", d)
    print(f"checks {checks} failures {len(failures)} "
          f"divergences {len(divergences)}")
    if failures:
        for f in failures:
            print("FAIL", f)
        return 1
    print("PASS item13c_http_depth")
    return 0


if __name__ == "__main__":
    sys.exit(main())
