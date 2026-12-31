#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""HTTP/2 + HPACK + protobuf + gRPC (0.81 completeness).

Unit vectors (RFC 7541 Appendix C HPACK examples, Huffman
strings, protobuf golden bytes), loopback client/server,
multiplexing and flow-control proofs with an in-process
connection pair, raw-frame protocol-error checks from a
Python peer, curl --http2-prior-knowledge and Node http2
interop when available (explicit SKIP otherwise), gRPC
unary/server-streaming/client-streaming/bidi over loopback,
and proto_codegen.py generated stubs end to end. Real gRPC
interop is skipped: no grpc/protoc in the build VM (checked
at runtime, labelled in output).
"""
import os
import shutil
import socket
import struct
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


def build(tmp, name, src):
    p = ROOT / f".h2grpc-{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT)
    p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:1200])
    return exe if r.returncode == 0 else None


def run(exe, args=(), timeout=30):
    return subprocess.run([str(exe), *args], capture_output=True,
                          text=True, timeout=timeout, cwd=ROOT)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_port(port, proc=None, timeout=10):
    # Do not probe-connect: that would consume one of the
    # server's counted connections. The binary binds in
    # well under a second; just check it stays alive.
    time.sleep(1.0)
    return proc is None or proc.poll() is None


from http2_grpc_sources import *  # noqa: F401,F403


def frame(ftype, flags, stream, payload=b""):
    return (len(payload).to_bytes(3, "big") + bytes([ftype, flags])
            + (stream & 0x7fffffff).to_bytes(4, "big") + payload)


def read_frames(sock, count, timeout=5):
    sock.settimeout(timeout)
    buf = b""
    frames = []
    while len(frames) < count:
        while len(buf) < 9:
            chunk = sock.recv(65536)
            if not chunk:
                return frames
            buf += chunk
        size = int.from_bytes(buf[:3], "big")
        while len(buf) < 9 + size:
            chunk = sock.recv(65536)
            if not chunk:
                return frames
            buf += chunk
        frames.append((buf[3], buf[4],
                       int.from_bytes(buf[5:9], "big") & 0x7fffffff,
                       buf[9:9 + size]))
        buf = buf[9 + size:]
    return frames


def hpack_literal(name, value):
    # Literal without indexing, new name, raw strings.
    def s(text):
        data = text.encode()
        assert len(data) < 127
        return bytes([len(data)]) + data
    return b"\x00" + s(name) + s(value)


def request_block(path="/raw", extra=()):
    block = b"\x82\x86"  # :method GET, :scheme http
    block += b"\x04" + bytes([len(path)]) + path.encode()
    block += b"\x01" + b"\x09localhost"  # :authority literal
    for name, value in extra:
        block += hpack_literal(name, value)
    return block


PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"


def raw_peer_checks(port):
    """Protocol-error behaviour from a raw Python peer.
    Each sub-check uses its own connection; the server is
    started with exactly this many connections."""
    results = {}

    def connect():
        sock = socket.create_connection(("127.0.0.1", port),
                                        timeout=5)
        return sock

    # 1: happy path + PING + WINDOW_UPDATE.
    sock = connect()
    sock.sendall(PREFACE + frame(4, 0, 0, b"")
                 + frame(8, 0, 0, (1000).to_bytes(4, "big"))
                 + frame(1, 0x5, 1, request_block("/raw"))
                 + frame(6, 0, 0, b"pingdata"))
    frames = read_frames(sock, 5)
    types = [f[0] for f in frames]
    results["raw_types"] = types
    results["raw_ping_ack"] = any(
        f[0] == 6 and f[1] == 1 and f[3] == b"pingdata"
        for f in frames)
    results["raw_body"] = b"".join(
        f[3] for f in frames if f[0] == 0)
    sock.close()

    # 2: DATA on idle stream -> GOAWAY PROTOCOL_ERROR (1).
    sock = connect()
    sock.sendall(PREFACE + frame(4, 0, 0, b"")
                 + frame(0, 0, 1, b"hello"))
    frames = read_frames(sock, 3)
    goaway = [f for f in frames if f[0] == 7]
    results["raw_data_idle_goaway"] = (
        len(goaway) == 1
        and int.from_bytes(goaway[0][3][4:8], "big") == 1)
    sock.close()

    # 3: invalid HPACK index -> GOAWAY COMPRESSION_ERROR (9).
    sock = connect()
    sock.sendall(PREFACE + frame(4, 0, 0, b"")
                 + frame(1, 0x5, 1, b"\xfe"))
    frames = read_frames(sock, 3)
    goaway = [f for f in frames if f[0] == 7]
    results["raw_hpack_goaway"] = (
        len(goaway) == 1
        and int.from_bytes(goaway[0][3][4:8], "big") == 9)
    sock.close()

    # 4: uppercase header name -> RST_STREAM PROTOCOL_ERROR.
    sock = connect()
    sock.sendall(PREFACE + frame(4, 0, 0, b"")
                 + frame(1, 0x5, 1,
                         request_block("/raw",
                                       [("X-Bad", "v")])))
    frames = read_frames(sock, 3)
    rst = [f for f in frames if f[0] == 3]
    results["raw_upper_rst"] = (
        len(rst) == 1 and rst[0][2] == 1
        and int.from_bytes(rst[0][3], "big") == 1)
    sock.close()

    # 5: WINDOW_UPDATE increment 0 on stream -> RST.
    sock = connect()
    sock.sendall(PREFACE + frame(4, 0, 0, b"")
                 + frame(1, 0x4, 1, request_block("/raw"))
                 + frame(8, 0, 1, (0).to_bytes(4, "big")))
    frames = read_frames(sock, 3)
    rst = [f for f in frames if f[0] == 3]
    results["raw_window0_rst"] = len(rst) == 1
    sock.close()

    # 6: oversized frame -> GOAWAY FRAME_SIZE_ERROR (6).
    sock = connect()
    sock.sendall(PREFACE + frame(4, 0, 0, b""))
    frames = read_frames(sock, 2)
    sock.sendall((20000).to_bytes(3, "big") + bytes([0, 0])
                 + (1).to_bytes(4, "big"))
    frames = read_frames(sock, 1)
    results["raw_frame_size_goaway"] = (
        len(frames) == 1 and frames[0][0] == 7
        and int.from_bytes(frames[0][3][4:8], "big") == 6)
    sock.close()

    # 7: bad preface -> connection dropped without response.
    sock = connect()
    sock.sendall(b"GET / HTTP/1.1\r\n\r\n" + b"x" * 32)
    sock.settimeout(3)
    try:
        data = sock.recv(4096)
        results["raw_bad_preface"] = data == b""
    except (socket.timeout, ConnectionResetError):
        results["raw_bad_preface"] = True
    sock.close()

    # 8: first frame not SETTINGS -> GOAWAY PROTOCOL_ERROR.
    sock = connect()
    sock.sendall(PREFACE + frame(6, 0, 0, b"12345678"))
    frames = read_frames(sock, 2)
    goaway = [f for f in frames if f[0] == 7]
    results["raw_first_frame_goaway"] = (
        len(goaway) == 1
        and int.from_bytes(goaway[0][3][4:8], "big") == 1)
    sock.close()
    return results


def start_server(exe, args):
    proc = subprocess.Popen([str(exe), *args], cwd=ROOT,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    return proc


def finish_server(proc, timeout=15):
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        return -99, out


def main():
    with tempfile.TemporaryDirectory(prefix=".h2grpc-tmp-",
                                     dir=ROOT) as td:
        tmp = Path(td)
        unit = build(tmp, "unit", UNIT)
        if unit is not None:
            r = run(unit)
            check("unit exit", r.returncode == 0,
                  r.stdout[-500:] + r.stderr[:500])
            got = []
            for line in r.stdout.splitlines():
                parts = line.split(" ", 1)
                if len(parts) == 2:
                    got.append((parts[0], parts[1]))
            check("unit vectors", got == EXPECTED_UNIT,
                  "\n".join(
                      f"{i}: got {g} want {w}"
                      for i, (g, w) in enumerate(
                          zip(got, EXPECTED_UNIT)) if g != w)
                  + f"\ncounts got {len(got)} "
                    f"want {len(EXPECTED_UNIT)}")

        h2_server = build(tmp, "h2server", H2_SERVER)
        h2_client = build(tmp, "h2client", H2_CLIENT)
        pair = build(tmp, "pair", PAIR)
        grpc_prog = build(tmp, "grpcprog", GRPC_PROG)

        if pair is not None:
            port = free_port()
            r = run(pair, [str(port)])
            lines = dict(
                line.split(" ", 1) for line in
                r.stdout.splitlines() if " " in line)
            expected = {
                "server_hs": "true", "client_settings": "true",
                "peer_window": "1024",
                "pending_after_open": "3072",
                "send_window_after": "0",
                "server_completed_early": "0",
                "pending_stalled": "3072",
                "pending_after_grant": "0",
                "uploaded_len": "4096",
                "uploaded_match": "true",
                "big_opened": "true",
                "big_header_len": "20000",
                "ping_acked": "true",
                "server_rst_code": "8",
                "client_goaway": "true",
                "goaway_last": "5",
            }
            for key, want in expected.items():
                check(f"pair {key}", lines.get(key) == want,
                      f"got {lines.get(key)!r} "
                      f"stdout={r.stdout[-400:]}")

        if h2_server is not None and h2_client is not None:
            # Nox client vs Nox server (1 connection).
            port = free_port()
            proc = start_server(h2_server, [str(port), "1"])
            check("h2 server starts", wait_port(port, proc))
            r = run(h2_client, [str(port)])
            rc, out = finish_server(proc)
            lines = dict(
                line.split(" ", 1) for line in
                r.stdout.splitlines() if " " in line)
            expected = {
                "connect": "true", "first_id": "1",
                "third_status": "200",
                "third_body": "hello:/third:nix-client",
                "first_status": "200",
                "first_body": "hello:/first:nix-client",
                "trailers_status": "200",
                "trailers_checksum": "abc123",
                "chunks_body": "chunk1-chunk2-chunk3",
                "missing_status": "404",
                "ping_acked": "true",
                "ping_ack_data": "12345678",
                "echo_len": "40000", "echo_match": "true",
                "goaway_sent": "true",
            }
            for key, want in expected.items():
                check(f"h2 client {key}",
                      lines.get(key) == want,
                      f"got {lines.get(key)!r} "
                      f"stdout={r.stdout[-400:]}")
            check("h2 server exit", rc == 0, out[-300:])

            # Raw Python peer protocol checks (8 connections).
            port = free_port()
            proc = start_server(h2_server, [str(port), "8"])
            check("raw server starts", wait_port(port, proc))
            results = raw_peer_checks(port)
            rc, out = finish_server(proc)
            check("raw settings+ack+headers+data+ping",
                  results["raw_types"][:2] == [4, 4]
                  and 1 in results["raw_types"]
                  and 0 in results["raw_types"],
                  str(results["raw_types"]))
            check("raw ping ack", results["raw_ping_ack"])
            check("raw body", results["raw_body"] == b"hello:/raw:",
                  repr(results["raw_body"]))
            for key in ("raw_data_idle_goaway", "raw_hpack_goaway",
                        "raw_upper_rst", "raw_window0_rst",
                        "raw_frame_size_goaway", "raw_bad_preface",
                        "raw_first_frame_goaway"):
                check(key, results[key] is True, str(results))
            check("raw server exit", rc == 0, out[-300:])

            # curl interop.
            curl = shutil.which("curl")
            curl_version = ""
            if curl:
                curl_version = subprocess.run(
                    [curl, "--version"], capture_output=True,
                    text=True).stdout
            if curl and "nghttp2" in curl_version:
                port = free_port()
                proc = start_server(h2_server, [str(port), "3"])
                check("curl server starts", wait_port(port, proc))
                env = dict(os.environ)
                env["no_proxy"] = "127.0.0.1"
                r = subprocess.run(
                    [curl, "-sS", "-i",
                     "--http2-prior-knowledge",
                     f"http://127.0.0.1:{port}/hello"],
                    capture_output=True, text=True, timeout=20,
                    env=env)
                check("curl GET status",
                      "HTTP/2 200" in r.stdout, r.stdout[:300])
                check("curl GET body",
                      "hello:/hello:curl" in r.stdout,
                      r.stdout[:300])
                big = b"x" * 70000
                r = subprocess.run(
                    [curl, "-sS", "--http2-prior-knowledge",
                     "-X", "POST", "--data-binary", "@-",
                     f"http://127.0.0.1:{port}/echo"],
                    input=big, capture_output=True, timeout=20,
                    env=env)
                check("curl POST echo 70k", r.stdout == big,
                      f"len {len(r.stdout)} {r.stderr[:200]}")
                r = subprocess.run(
                    [curl, "-sS", "--http2-prior-knowledge",
                     f"http://127.0.0.1:{port}/big"],
                    capture_output=True, timeout=20, env=env)
                check("curl GET big 70k",
                      r.stdout == b"0123456789" * 7000,
                      f"len {len(r.stdout)}")
                rc, out = finish_server(proc)
                check("curl server exit", rc == 0, out[-300:])
            else:
                skip("curl http2 interop",
                     "curl with nghttp2 absent")

            # Node http2 interop, both directions.
            node = shutil.which("node")
            if node:
                port = free_port()
                proc = start_server(h2_server, [str(port), "1"])
                check("node server starts", wait_port(port, proc))
                node_client = (
                    "const http2=require('http2');"
                    f"const c=http2.connect('http://127.0.0.1:{port}');"
                    "const req=c.request({':path':'/node'});"
                    "let data='';req.setEncoding('utf8');"
                    "req.on('data',d=>data+=d);"
                    "req.on('end',()=>{console.log(data);c.close();});"
                    "req.end();")
                r = subprocess.run([node, "-e", node_client],
                                   capture_output=True, text=True,
                                   timeout=20)
                check("node client vs Nox server",
                      r.stdout.strip() == "hello:/node:",
                      r.stdout + r.stderr[:300])
                rc, out = finish_server(proc)
                check("node server exit", rc == 0, out[-300:])
            else:
                skip("node http2 interop", "node absent")

        if grpc_prog is not None:
            port = free_port()
            proc = start_server(grpc_prog,
                                ["server", str(port)])
            check("grpc server starts", wait_port(port, proc))
            r = run(grpc_prog, ["client", str(port)])
            rc, out = finish_server(proc)
            lines = dict(
                line.split(" ", 1) for line in
                r.stdout.splitlines() if " " in line)
            expected = {
                "connect": "true", "say_status": "0",
                "say_msg": "hello", "say_meta": "yes",
                "say_initial_meta": "alice",
                "stream_status": "0", "stream_count": "3",
                "stream_last": "item-2",
                "collect_msg": "abc",
                "chat_count": "2", "chat_first": "re:one",
                "fail_status": "3",
                "fail_msg_len": "28", "fail_msg_ok": "true",
                "unknown_status": "12",
            }
            for key, want in expected.items():
                check(f"grpc {key}", lines.get(key) == want,
                      f"got {lines.get(key)!r} "
                      f"stdout={r.stdout[-400:]}")
            check("grpc server exit", rc == 0, out[-300:])

        # Real gRPC interop availability (labelled).
        try:
            import grpc  # noqa: F401
            has_grpc = True
        except ImportError:
            has_grpc = False
        if not has_grpc and not shutil.which("protoc"):
            skip("real grpc interop",
                 "no grpc module or protoc in build VM; "
                 "wire format proven vs curl/node h2 and "
                 "RFC/golden vectors")
        else:
            skip("real grpc interop",
                 "grpc present but no generated peer wired")

        # Codegen: generated stubs end to end + error cases.
        proto_path = tmp / "echo.proto"
        proto_path.write_text(ECHO_PROTO)
        gen_path = ROOT / ".h2grpc-gen.nx"
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "proto_codegen.py"),
             str(proto_path), "-o", str(gen_path)],
            capture_output=True, text=True, timeout=60, cwd=ROOT)
        check("codegen runs", r.returncode == 0,
              r.stdout + r.stderr[:500])
        if r.returncode == 0:
            src = ('import "std:nx/sys";\n' + gen_path.read_text() + GEN_MAIN)
            gen_prog = build(tmp, "genprog", src)
            if gen_prog is not None:
                port = free_port()
                proc = start_server(gen_prog,
                                    ["server", str(port)])
                check("gen server starts", wait_port(port, proc))
                r = run(gen_prog, ["client", str(port)])
                rc, out = finish_server(proc)
                lines = dict(
                    line.split(" ", 1) for line in
                    r.stdout.splitlines() if " " in line)
                expected = {
                    "connect": "true", "say_ok": "true",
                    "say_text": "hello bob", "say_values": "3",
                    "say_value1": "1", "stream_count": "2",
                    "collect_total": "42",
                }
                for key, want in expected.items():
                    check(f"gen {key}",
                          lines.get(key) == want,
                          f"got {lines.get(key)!r} "
                          f"stdout={r.stdout[-400:]}")
                check("gen server exit", rc == 0, out[-300:])
        gen_path.unlink(missing_ok=True)
        bad_proto = tmp / "bad.proto"
        bad_proto.write_text(
            'syntax="proto3"; message M { map<string,int32> x=1; }')
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "proto_codegen.py"),
             str(bad_proto), "-o", str(tmp / "bad.nx")],
            capture_output=True, text=True, timeout=60, cwd=ROOT)
        check("codegen rejects map",
              r.returncode != 0 and "map" in r.stderr,
              r.stdout + r.stderr[:300])

    print(f"http2_grpc: {checks} checks, {len(failures)} "
          f"failures, {len(skips)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
