#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Ecosystem load comparison (0.99), manual and serialized:
the Go and Nox twins serve the same seeded database shape
under the same keep-alive client mix, interleaved trials,
one server at a time. Not in make test (timing).

  python3 examples/ecosystem/load.py [seconds] [clients] [trials]

Client ceiling warning: the load generator is Python
threads (GIL) on the same box as the server; absolute req/s
is a client+server number. The comparison is fair (same
client, same mix, interleaved), the ceiling is labelled in
ECOSYSTEM.md. Requires a Go toolchain (PATH or
~/workspace/go-local) for the Go half.
"""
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

ROOT = Path(__file__).resolve().parents[2]
ECO = ROOT / "examples" / "ecosystem"
AUTH = {"Authorization": "Bearer secret-token"}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def find_go():
    found = shutil.which("go")
    if found:
        return found
    cand = (Path.home() / "workspace/go-local/root/usr/lib"
            "/go-1.22/bin/go")
    return str(cand) if cand.is_file() else None


def rss_kb(pid):
    pids = [pid]
    try:
        pids += [int(c) for c in subprocess.run(
            ["pgrep", "-P", str(pid)], capture_output=True,
            text=True).stdout.split()]
    except Exception:
        pass
    total = 0
    for p in pids:
        try:
            for line in Path(f"/proc/{p}/status").read_text(
            ).splitlines():
                if line.startswith("VmRSS:"):
                    total += int(line.split()[1])
        except OSError:
            pass
    return total


def request(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(method, path, body=body, headers=AUTH)
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, data


def load(port, clients, seconds):
    latencies = []
    counts = [0] * clients
    errors = [0] * clients
    stop = time.time() + seconds

    def worker(i):
        conn = http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=10)
        local = []
        n = 0
        while time.time() < stop:
            slot = n % 10
            if slot < 7:
                path = f"/api/items/{(n % 100) + 1}"
            elif slot < 9:
                path = "/api/items"
            else:
                path = "/api/stats"
            started = time.perf_counter()
            try:
                conn.request("GET", path, headers=AUTH)
                resp = conn.getresponse()
                resp.read()
                if resp.status != 200:
                    errors[i] += 1
            except OSError:
                errors[i] += 1
                conn = http.client.HTTPConnection(
                    "127.0.0.1", port, timeout=10)
            local.append((time.perf_counter() - started) * 1000)
            counts[i] += 1
            n += 1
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
        "total": total,
        "errors": sum(errors),
        "p50_ms": latencies[len(latencies) // 2],
        "p99_ms": latencies[int(len(latencies) * 0.99)],
    }


def bench(label, exe, args, tmp, seconds, clients):
    port = free_port()
    db = tmp / f"{label}-{port}.db"
    started = time.perf_counter()
    proc = subprocess.Popen(
        [str(exe), str(port), str(db), "secret-token"] + args,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while True:
            try:
                status, _ = request(port, "GET", "/healthz")
                if status == 200:
                    break
            except OSError:
                if time.perf_counter() - started > 20:
                    raise RuntimeError(f"{label} did not start")
                time.sleep(0.02)
        startup_ms = (time.perf_counter() - started) * 1000
        for i in range(100):
            status, _ = request(
                port, "POST", "/api/items",
                json.dumps({"name": f"item-{i}", "qty": i % 7}))
            assert status == 201, status
        rss_idle = rss_kb(proc.pid)
        result = load(port, clients, seconds)
        result.update(label=label, startup_ms=startup_ms,
                      rss_idle_kb=rss_idle,
                      rss_load_kb=rss_kb(proc.pid),
                      size=Path(exe).stat().st_size)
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
    trials = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    go = find_go()
    if not go:
        print("SKIP: no Go toolchain")
        return 1
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        tmp = Path(td)
        proj = tmp / "nixproj"
        shutil.copytree(ECO / "Nox", proj,
                        ignore=shutil.ignore_patterns("build"))
        subprocess.run([str(ROOT / "nx"), "build"], cwd=proj,
                       check=True, capture_output=True, timeout=600)
        env = dict(os.environ, GOCACHE=str(tmp / "gocache"),
                   GOPATH=str(tmp / "gopath"), GOPROXY="off")
        go_exe = tmp / "go-service"
        subprocess.run([go, "build", "-o", str(go_exe), "."],
                       cwd=ECO / "go", env=env, check=True,
                       capture_output=True, timeout=600)
        ver = subprocess.run([go, "version"], capture_output=True,
                             text=True).stdout.strip()
        print(f"{ver}; {clients} clients, {seconds}s/trial, "
              f"{trials} interleaved trials, mix 70% get-item "
              f"20% list(100) 10% stats, load avg start "
              f"{os.getloadavg()}")
        results = {"go": [], "Nox": []}
        for trial in range(trials):
            order = [("go", go_exe, []),
                     ("Nox", proj / "build/ecosystem", ["4"])]
            if trial % 2:
                order.reverse()
            for label, exe, args in order:
                r = bench(label, exe, args, tmp, seconds, clients)
                results[label].append(r)
                print(f"trial {trial + 1} {label}: "
                      f"{r['req_s']:.0f} req/s "
                      f"p50 {r['p50_ms']:.2f}ms "
                      f"p99 {r['p99_ms']:.2f}ms "
                      f"errors {r['errors']} "
                      f"startup {r['startup_ms']:.0f}ms "
                      f"RSS idle {r['rss_idle_kb'] / 1024:.1f}MiB "
                      f"load {r['rss_load_kb'] / 1024:.1f}MiB "
                      f"size {r['size'] / 1048576:.2f}MiB")
        for label in ("go", "Nox"):
            rates = sorted(r["req_s"] for r in results[label])
            print(f"{label} median {rates[len(rates) // 2]:.0f} "
                  f"req/s (trials "
                  f"{[round(r) for r in rates]})")
        Path("/tmp/nix-ecosystem-load.json").write_text(
            json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
