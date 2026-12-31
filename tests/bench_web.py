#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Load-test proof vs Go net/http (0.68 claim gate).

Same JSON API (/health, /users/:id) in Nox (projects/web-api)
and Go. Loopback, keep-alive clients, identical responses
verified before timing. Not in make test (timing); run manually:
  python3 tests/bench_web.py [seconds] [clients]
"""
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GO_SRC = r'''
package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"strings"
)

func main() {
	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]string{"status": "ok"})
	})
	mux.HandleFunc("/users/", func(w http.ResponseWriter, r *http.Request) {
		id := strings.TrimPrefix(r.URL.Path, "/users/")
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprintf(w, "{\"id\": %q, \"name\": \"Nox\"}\n", id)
	})
	port := os.Args[1]
	http.ListenAndServe("127.0.0.1:"+port, mux)
}
'''


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_port(port):
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), 0.5):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def rss_kb(pid):
    total = 0
    # Sum RSS of process + children (supervisor + workers).
    pids = [pid]
    try:
        children = subprocess.run(
            ["pgrep", "-P", str(pid)], capture_output=True,
            text=True).stdout.split()
        pids += [int(c) for c in children]
    except Exception:
        pass
    for p in pids:
        try:
            for line in Path(f"/proc/{p}/status").read_text(
                    ).splitlines():
                if line.startswith("VmRSS:"):
                    total += int(line.split()[1])
        except OSError:
            pass
    return total


def load(port, clients, seconds):
    latencies = []
    counts = [0] * clients
    stop = time.time() + seconds

    def worker(i):
        conn = http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=10)
        local = []
        while time.time() < stop:
            started = time.perf_counter()
            conn.request("GET", "/users/42")
            resp = conn.getresponse()
            body = resp.read()
            assert resp.status == 200, resp.status
            assert json.loads(body)["id"] == "42"
            local.append((time.perf_counter() - started) * 1000)
            counts[i] += 1
        conn.close()
        latencies.extend(local)

    threads = [threading.Thread(target=worker, args=(i,))
               for i in range(clients)]
    started = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.time() - started
    latencies.sort()
    total = sum(counts)
    return {
        "req_s": total / elapsed,
        "p50_ms": latencies[len(latencies) // 2],
        "p99_ms": latencies[int(len(latencies) * 0.99)],
        "total": total,
    }


def idle_connections(port, count):
    socks = []
    for _ in range(count):
        s = socket.create_connection(("127.0.0.1", port), timeout=10)
        s.sendall(b"GET /health HTTP/1.1\r\nHost: x\r\n\r\n")
        data = b""
        while b"\r\n\r\n" not in data:
            data += s.recv(4096)
        socks.append(s)
    return socks


def bench(name, exe, args, seconds, clients):
    port = free_port()
    started = time.perf_counter()
    proc = subprocess.Popen([str(exe), str(port), *args],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        assert wait_port(port), f"{name} did not start"
        startup_ms = (time.perf_counter() - started) * 1000
        # Identical response check.
        conn = http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=10)
        conn.request("GET", "/users/42")
        resp = conn.getresponse()
        body = json.loads(resp.read())
        conn.close()
        assert body == {"id": "42", "name": "Nox"}, body
        result = load(port, clients, seconds)
        result["rss_kb"] = rss_kb(proc.pid)
        result["startup_ms"] = startup_ms
        result["size"] = Path(exe).stat().st_size
        idle = idle_connections(port, 1000)
        time.sleep(0.3)
        result["rss_1k_idle_kb"] = rss_kb(proc.pid)
        for s in idle:
            s.close()
        return result
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 5
    clients = int(sys.argv[2]) if len(sys.argv) > 2 else 32
    go = shutil_which_go()
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        tmp = Path(td)
        src = ROOT / ".web-bench-main.nx"
        src.write_text((ROOT / "projects/web-api/main.nx")
                       .read_text())
        nix_exe = tmp / "web-api"
        try:
            subprocess.run(
                [str(ROOT / "nxc-self"), "build", str(src), "-O2",
                 "--strict-threads", "-o", str(nix_exe)],
                check=True, cwd=ROOT, capture_output=True,
                timeout=300)
        finally:
            src.unlink(missing_ok=True)
        results = {}
        for workers in ("1", "2", "4"):
            results[f"nix-{workers}w"] = bench(
                "Nox", nix_exe, [workers], seconds, clients)
        if go:
            go_src = tmp / "main.go"
            go_src.write_text(GO_SRC)
            go_exe = tmp / "go-api"
            env = dict(os.environ, 
                       GOCACHE=str(tmp / "gocache"),
                       GOPATH=str(tmp / "gopath"), TMPDIR=str(tmp))
            built = subprocess.run(
                [go, "build", "-o", str(go_exe), str(go_src)],
                env=env, capture_output=True, text=True,
                timeout=300)
            if built.returncode != 0:
                print("go build failed:", built.stderr[:500])
                raise SystemExit(1)
            results["go"] = bench("go", go_exe, [], seconds,
                                  clients)
        else:
            print("SKIP go (toolchain absent)")
        for name, r in results.items():
            print(f"{name}: {r['req_s']:.0f} req/s "
                  f"p50 {r['p50_ms']:.2f}ms p99 {r['p99_ms']:.2f}ms "
                  f"RSS {r['rss_kb'] / 1024:.1f}MiB "
                  f"RSS@1k-idle {r['rss_1k_idle_kb'] / 1024:.1f}MiB "
                  f"startup {r['startup_ms']:.0f}ms "
                  f"size {r['size'] / 1024:.0f}KiB "
                  f"total {r['total']}")
        Path("/tmp/nix-web-bench.json").write_text(
            json.dumps(results, indent=1))


def shutil_which_go():
    import shutil
    found = shutil.which("go")
    if found:
        return found
    for candidate in (Path.home() / "workspace" /
                      "ni-bench-2026-12-15/bin/go",):
        if candidate.exists():
            return str(candidate)
    return None


if __name__ == "__main__":
    main()
