#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Ecosystem proof (0.99): a real Go net/http JSON API
(examples/ecosystem/go) and its Nox twin
(examples/ecosystem/nix: std/web + std/sql + observability)
run the identical contract — same requests, byte-identical
API responses (status, body, X-Service/X-Request-Id).
/healthz and /metrics are compared semantically (probe body
shape and Prometheus exposition differ by design; both must
report up and expose http_requests_total). Loopback only.

The Go half runs when a Go toolchain is present (PATH or the
user-local extracts below) and is a labelled SKIP otherwise;
the Nox half always runs. Load numbers live in ECOSYSTEM.md
(examples/ecosystem/load.py, manual, serialized).
"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ECO = ROOT / "examples" / "ecosystem"
checks = 0
skipped = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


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
    for cand in (Path.home() / "workspace/go-local/root/usr/lib"
                 "/go-1.22/bin/go",
                 Path.home() / "workspace/ni-bench-2026-12-15/bin/go"):
        if cand.is_file():
            return str(cand)
    return None


AUTH = {"Authorization": "Bearer secret-token"}
# (method, path, headers, body) — one deterministic sequence
# against a fresh database on each side.
SEQUENCE = [
    ("GET", "/api/items", {}, None),                       # 401
    ("GET", "/api/items", {"Authorization": "Bearer x"}, None),
    ("GET", "/api/items", AUTH, None),                     # []
    ("POST", "/api/items", AUTH, '{"name":"apple","qty":3}'),
    ("POST", "/api/items", dict(AUTH, **{"X-Request-Id": "r-1"}),
     '{"name":"pear","qty":0}'),
    ("GET", "/api/items", AUTH, None),
    ("GET", "/api/items/1", AUTH, None),
    ("GET", "/api/items/99", AUTH, None),                  # 404 item
    ("GET", "/api/items/abc", AUTH, None),                 # 404 item
    ("PUT", "/api/items/2", AUTH, '{"name":"plum","qty":7}'),
    ("PUT", "/api/items/99", AUTH, '{"name":"plum","qty":7}'),
    ("GET", "/api/stats", AUTH, None),
    ("POST", "/api/items", AUTH, '{"name":"","qty":1}'),   # 400
    ("POST", "/api/items", AUTH, '{"name":"x","qty":-1}'),
    ("POST", "/api/items", AUTH, '{"name":"x"}'),
    ("POST", "/api/items", AUTH, '{"qty":1}'),
    ("POST", "/api/items", AUTH, 'not json'),
    ("POST", "/api/items", AUTH, '{"name":5,"qty":1}'),
    ("DELETE", "/api/items/1", AUTH, None),
    ("DELETE", "/api/items/1", AUTH, None),                # 404
    ("GET", "/api/items", AUTH, None),
    ("GET", "/api/stats", AUTH, None),
    ("GET", "/nope", AUTH, None),                          # 404
    ("PATCH", "/api/items", AUTH, None),                   # 405
    ("POST", "/api/stats", AUTH, '{}'),                    # 405
    ("PATCH", "/api/items/2", AUTH, None),                 # 405
    ("GET", "/metrics", {}, None),                         # 401
]


def run_sequence(port):
    out = []
    for method, path, headers, body in SEQUENCE:
        conn = http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=10)
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        data = resp.read()
        out.append((resp.status, data,
                    resp.getheader("X-Service"),
                    resp.getheader("X-Request-Id"),
                    resp.getheader("Content-Type")))
        conn.close()
    return out


def probe(port, path, headers):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", path, headers=headers)
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, data


def serve(exe, args, tmp, label):
    port = free_port()
    db = tmp / f"{label}.db"
    proc = subprocess.Popen(
        [str(exe), str(port), str(db), "secret-token"] + args,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True)
    deadline = time.time() + 20
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        try:
            status, _ = probe(port, "/healthz", {})
            if status == 200:
                return proc, port
        except OSError:
            time.sleep(0.05)
    out = ""
    try:
        proc.kill()
        out = proc.stdout.read()[:800]
    except Exception:
        pass
    check(f"{label} starts", False, out)
    return None, port


def stop(proc):
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)


def exercise(exe, args, tmp, label):
    proc, port = serve(exe, args, tmp, label)
    if proc is None:
        return None
    try:
        results = run_sequence(port)
        status, health = probe(port, "/healthz", {})
        check(f"{label} healthz open 200", status == 200)
        body = json.loads(health)
        check(f"{label} healthz up",
              body.get("status") == "up"
              and body.get("checks", {}).get("db", {})
              .get("status") == "up", health[:200])
        status, metrics = probe(port, "/metrics", AUTH)
        check(f"{label} metrics 200", status == 200)
        check(f"{label} metrics exposition",
              b"# TYPE http_requests_total counter" in metrics
              and b"http_requests_total" in metrics)
        return results
    finally:
        stop(proc)


def main():
    # Source-shape checks: the sample is the deliverable.
    for rel in ("go/main.go", "go/sqlite_driver.go", "go/go.mod",
                "nix/main.nx", "nix/nix.toml", "nix/nix.lock",
                "README.md", "load.py"):
        check(f"ecosystem ships {rel}", (ECO / rel).is_file())
    check("ECOSYSTEM.md report", (ROOT / "ECOSYSTEM.md").is_file())
    go_src = (ECO / "go/main.go").read_text()
    nix_src = (ECO / "nix/main.nx").read_text()
    for needle in ("/api/items", "/api/stats", "/metrics",
                   "/healthz"):
        check(f"go sample has {needle}", needle in go_src)
        check(f"Nox sample has {needle}", needle in nix_src)

    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        tmp = Path(td)
        # Build the Nox twin from a copy so the gate leaves
        # no build/ directory in the shipped tree.
        proj = tmp / "nixproj"
        shutil.copytree(ECO / "nix", proj,
                        ignore=shutil.ignore_patterns("build"))
        r = subprocess.run([str(ROOT / "nx"), "build"], cwd=proj,
                           capture_output=True, text=True,
                           timeout=600)
        check("Nox twin builds", r.returncode == 0,
              (r.stdout + r.stderr)[-800:])
        nix_results = None
        if r.returncode == 0:
            nix_results = exercise(proj / "build/ecosystem",
                                   ["4"], tmp, "Nox")
        if nix_results:
            check("Nox sequence length",
                  len(nix_results) == len(SEQUENCE))
            check("Nox create body",
                  nix_results[3][1] ==
                  b'{"id":1,"name":"apple","qty":3}',
                  nix_results[3][1])
            check("Nox request-id echo",
                  nix_results[4][3] == "r-1")
            check("Nox service header",
                  all(r[2] == "ecosystem" for r in nix_results))

        go = find_go()
        if not go:
            global skipped
            skipped += 1
            print("SKIP go twin (no Go toolchain found)")
        else:
            env = dict(os.environ, GOCACHE=str(tmp / "gocache"),
                       GOPATH=str(tmp / "gopath"),
                       GOFLAGS="-mod=mod", GOPROXY="off")
            exe = tmp / "go-service"
            r = subprocess.run([go, "build", "-o", str(exe), "."],
                               cwd=ECO / "go", env=env,
                               capture_output=True, text=True,
                               timeout=600)
            check("go twin builds offline", r.returncode == 0,
                  r.stderr[-800:])
            if r.returncode == 0:
                go_results = exercise(exe, [], tmp, "go")
                if go_results and nix_results:
                    for i, (g, n) in enumerate(
                            zip(go_results, nix_results)):
                        check(f"contract[{i}] identical",
                              g == n,
                              f"go={g} Nox={n} "
                              f"req={SEQUENCE[i][:2]}")
    print(f"ecosystem: {checks} PASS, {skipped} skipped"
          + (f", {len(failures)} FAIL" if failures else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
