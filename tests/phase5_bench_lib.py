# SPDX-License-Identifier: MIT
"""Shared helpers for phase5_bench (split for structure gate)."""
import hashlib, json, math, os, re, select, shutil, signal, socket, statistics, subprocess, sys, threading, time
from pathlib import Path
AUDIT_RE = re.compile(r"Nox heap audit: (\d+) live blocks, (\d+) live bytes, (\d+) peak bytes")

class BenchError(RuntimeError):
    pass


def loadavg():
    try:
        one, five, fifteen = os.getloadavg()
    except OSError:
        return None
    return {"1min": round(one, 3), "5min": round(five, 3),
            "15min": round(fifteen, 3)}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def percentile(sorted_vals, pct):
    if not sorted_vals:
        return None
    rank = max(1, math.ceil(pct / 100.0 * len(sorted_vals)))
    return sorted_vals[min(rank, len(sorted_vals)) - 1]


def summarise(samples):
    """samples: list of dicts with wall_ms / rss_kib. Raw kept by caller."""
    walls = sorted(s["wall_ms"] for s in samples)
    rss = sorted(s["rss_kib"] for s in samples if s.get("rss_kib"))
    if not walls:
        return {"n": 0}
    out = {
        "n": len(walls),
        "median_ms": statistics.median(walls),
        "p50_ms": percentile(walls, 50),
        "p95_ms": percentile(walls, 95),
        "min_ms": walls[0],
        "max_ms": walls[-1],
        "mean_ms": statistics.fmean(walls),
    }
    if rss:
        out["rss_median_kib"] = statistics.median(rss)
        out["rss_max_kib"] = rss[-1]
    return out


def run_once(argv, cwd=None, env=None, timeout=300, cpu=None):
    """Fork/exec one process; capture stdout/stderr, wall time and
    wait4 peak RSS. cpu pins via taskset (execs, so rusage is the
    program's) when available, else sched_setaffinity in the child."""
    argv = [str(a) for a in argv]
    pin_method = None
    if cpu is not None:
        taskset = shutil.which("taskset")
        if taskset:
            argv = [taskset, "-c", str(cpu)] + argv
            pin_method = f"taskset -c {cpu}"
        else:
            pin_method = f"sched_setaffinity({cpu})"
    out_r, out_w = os.pipe()
    err_r, err_w = os.pipe()
    start = time.perf_counter()
    pid = os.fork()
    if pid == 0:  # child
        try:
            os.setsid()
            if cpu is not None and pin_method.startswith("sched"):
                try:
                    os.sched_setaffinity(0, {cpu})
                except OSError:
                    pass
            os.dup2(out_w, 1)
            os.dup2(err_w, 2)
            for fd in (out_r, out_w, err_r, err_w):
                try:
                    os.close(fd)
                except OSError:
                    pass
            if cwd:
                os.chdir(str(cwd))
            prog = argv[0] if "/" in argv[0] else shutil.which(argv[0])
            if prog is None:
                os._exit(127)
            os.execve(prog, argv, env if env is not None else os.environ)
        except BaseException:
            os._exit(127)
    os.close(out_w)
    os.close(err_w)
    bufs = {out_r: bytearray(), err_r: bytearray()}
    deadline = start + timeout
    timed_out = False
    open_fds = set(bufs)
    while open_fds:
        remaining = deadline - time.perf_counter()
        if remaining <= 0 and not timed_out:
            timed_out = True
            try:
                os.killpg(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            remaining = 5.0
            deadline = time.perf_counter() + remaining
        elif remaining <= 0:
            break
        ready, _, _ = select.select(list(open_fds), [], [],
                                    min(remaining, 1.0))
        for fd in ready:
            chunk = os.read(fd, 65536)
            if chunk:
                bufs[fd] += chunk
            else:
                open_fds.discard(fd)
                os.close(fd)
    for fd in list(open_fds):
        os.close(fd)
    _, status, usage = os.wait4(pid, 0)
    wall_ms = (time.perf_counter() - start) * 1000.0
    if os.WIFEXITED(status):
        rc = os.WEXITSTATUS(status)
    elif os.WIFSIGNALED(status):
        rc = -os.WTERMSIG(status)
    else:
        rc = status
    return {
        "argv": argv, "rc": rc, "wall_ms": wall_ms,
        "rss_kib": usage.ru_maxrss,
        "cpu_user_s": usage.ru_utime, "cpu_sys_s": usage.ru_stime,
        "stdout": bytes(bufs[out_r]), "stderr": bytes(bufs[err_r]),
        "timed_out": timed_out, "pin": pin_method,
    }


def tail(data, limit=600):
    return data.decode("utf-8", "replace")[-limit:]


def parse_audit(stderr_bytes):
    m = AUDIT_RE.search(stderr_bytes.decode("utf-8", "replace"))
    if not m:
        return None
    return {"live_blocks": int(m.group(1)), "live_bytes": int(m.group(2)),
            "peak_bytes": int(m.group(3)),
            "note": "audit summary reports live/peak bytes only; total "
                    "allocation count is not reported by --audit-heap"}



def latency_client(args):
    """Separate-process load client: threads, fresh connection per
    request, raw latencies to a JSON file. No asyncio."""
    request = (f"GET {args.path} HTTP/1.1\r\nHost: 127.0.0.1\r\n"
               "Connection: close\r\n\r\n").encode()
    latencies = []
    statuses = {}
    errors = [0]
    lock = threading.Lock()
    barrier = threading.Barrier(args.threads) \
        if args.mode == "burst" else None
    deadline = time.perf_counter() + args.duration

    def one_request():
        start = time.perf_counter()
        try:
            with socket.create_connection(("127.0.0.1", args.port),
                                          timeout=10) as conn:
                conn.sendall(request)
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                head, _, body = data.partition(b"\r\n\r\n")
                status = int(head.split()[1])
                length = None
                for line in head.split(b"\r\n")[1:]:
                    if line.lower().startswith(b"content-length:"):
                        length = int(line.split(b":", 1)[1])
                while length is not None and len(body) < length:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    body += chunk
            elapsed_us = (time.perf_counter() - start) * 1e6
            with lock:
                latencies.append(elapsed_us)
                statuses[str(status)] = statuses.get(str(status), 0) + 1
        except Exception:
            with lock:
                errors[0] += 1

    def worker():
        if barrier:
            barrier.wait()
            for _ in range(args.per_thread):
                one_request()
        else:
            while time.perf_counter() < deadline:
                one_request()

    threads = [threading.Thread(target=worker)
               for _ in range(args.threads)]
    start = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - start
    Path(args.out).write_text(json.dumps({
        "latencies_us": latencies, "statuses": statuses,
        "errors": errors[0], "wall_s": wall, "mode": args.mode,
        "threads": args.threads}))
    return 0 if errors[0] == 0 else 1


ROOT = Path(__file__).resolve().parent.parent


class LatencyMixin:
    def section_latency(self):
        a = self.args
        project = self.work / "latency-project"
        if project.exists():
            shutil.rmtree(project)
        shutil.copytree(ROOT / "projects/profile-service", project,
                        ignore=shutil.ignore_patterns("build",
                                                      "__pycache__"))
        build = run_once([ROOT / "nx", "build", "--locked"], cwd=project,
                         env=self.env, timeout=self.args.timeout)
        exe = project / "build/profile-service"
        meta = {
            "project": "projects/profile-service, built with work nx",
            "build_rc": build["rc"],
            "build_wall_ms": build["wall_ms"],
            "server_pin_cpu": a.cpu, "client_pin_cpu": a.client_cpu,
            "workers": a.latency_workers,
            "max_connections_per_worker": a.latency_max_connections,
            "client": "separate process (this file --latency-client), "
                      "Python threads, fresh TCP connection per "
                      "request (connection churn, like the profile "
                      "client); GIL/thread limits apply - client CPU "
                      "time vs wall is recorded so a client-bound run "
                      "is visible; no asyncio",
            "path": a.latency_path,
        }
        self.data["sections"]["n50_latency"] = {"_meta": meta}
        if build["rc"] != 0 or not exe.exists():
            err = (f"profile-service build rc={build['rc']} "
                   f"stderr={tail(build['stderr'])}")
            self.data["sections"]["n50_latency"]["status"] = "failed"
            self.data["sections"]["n50_latency"]["error"] = err
            self.failures.append(f"n50/build: {err}")
            self.save()
            return
        meta["exe_bytes"] = exe.stat().st_size
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        meta["port"] = port
        server_log = open(self.work / "latency-server.log", "wb")
        server_argv = [str(exe), str(port), str(a.latency_workers),
                       str(a.latency_max_connections)]
        taskset = shutil.which("taskset")
        if taskset and a.cpu is not None:
            server_argv = [taskset, "-c", str(a.cpu)] + server_argv
        server = subprocess.Popen(server_argv, cwd=project,
                                  stdout=server_log,
                                  stderr=subprocess.STDOUT,
                                  start_new_session=True, env=self.env)
        try:
            deadline = time.time() + 30
            healthy = False
            while time.time() < deadline:
                if server.poll() is not None:
                    break
                try:
                    with socket.create_connection(("127.0.0.1", port),
                                                  timeout=2) as conn:
                        conn.sendall(b"GET /health HTTP/1.1\r\n"
                                     b"Host: 127.0.0.1\r\n"
                                     b"Connection: close\r\n\r\n")
                        if b" 200" in conn.recv(4096):
                            healthy = True
                            break
                except OSError:
                    time.sleep(0.1)
            if not healthy:
                server_log.flush()
                err = ("server did not become healthy; log tail: " +
                       tail((self.work / "latency-server.log")
                            .read_bytes()))
                self.data["sections"]["n50_latency"]["status"] = "failed"
                self.data["sections"]["n50_latency"]["error"] = err
                self.failures.append(f"n50/health: {err}")
                self.save()
                return
            runs = []
            if not a.quick:
                runs.append(("warmup_steady", "steady", 1.0,
                             a.latency_concurrency, 0, False))
            runs.append(("steady", "steady",
                         1.0 if a.quick else a.latency_duration,
                         4 if a.quick else a.latency_concurrency, 0, True))
            runs.append(("burst", "burst", 0,
                         8 if a.quick else a.latency_burst_threads,
                         5 if a.quick else a.latency_burst_requests,
                         True))
            for name, mode, duration, threads, per_thread, timed in runs:
                if timed:
                    proceed, gate_info = self.gate("n50_latency", name)
                    if not proceed:
                        continue
                else:
                    gate_info = {"load_before": loadavg(),
                                 "contended": False, "forced": False}
                out_file = self.work / f"latency-{name}.json"
                client_argv = [sys.executable, str(Path(__file__).resolve()),
                               "--latency-client", "--port", str(port),
                               "--mode", mode, "--duration", str(duration),
                               "--threads", str(threads),
                               "--per-thread", str(per_thread),
                               "--path", a.latency_path,
                               "--out", str(out_file)]
                if taskset and a.client_cpu is not None:
                    client_argv = [taskset, "-c", str(a.client_cpu)] + \
                        client_argv
                r = run_once(client_argv, cwd=self.work, env=self.env,
                             timeout=self.args.timeout, cpu=None)
                entry = {**gate_info, "mode": mode, "threads": threads,
                         "client_rc": r["rc"],
                         "client_cpu_s": r["cpu_user_s"] + r["cpu_sys_s"],
                         "client_wall_s": r["wall_ms"] / 1000.0,
                         "warmup_excluded": not timed}
                if r["rc"] != 0 or not out_file.exists():
                    entry["status"] = "failed"
                    entry["error"] = (f"client rc={r['rc']} "
                                      f"stderr={tail(r['stderr'])}")
                    if timed:
                        self.failures.append(f"n50/{name}: "
                                             f"{entry['error']}")
                else:
                    raw = json.loads(out_file.read_text())
                    lat = sorted(raw["latencies_us"])
                    done = len(lat)
                    entry.update({
                        "status": "ok",
                        "completed": done,
                        "errors": raw["errors"],
                        "status_histogram": raw["statuses"],
                        "wall_s": raw["wall_s"],
                        "throughput_rps": (done / raw["wall_s"]
                                           if raw["wall_s"] else None),
                        "latency_us": {
                            "p50": percentile(lat, 50),
                            "p95": percentile(lat, 95),
                            "p99": percentile(lat, 99),
                            "max": lat[-1] if lat else None,
                            "mean": (statistics.fmean(lat)
                                     if lat else None)},
                        "raw_latencies_us": raw["latencies_us"],
                        "client_saturation_hint": (
                            "client CPU/wall = "
                            f"{entry['client_cpu_s'] / max(entry['client_wall_s'], 1e-9):.2f}"
                            " (near/above 1.0 on one pinned CPU means "
                            "the client may be the bottleneck)"),
                    })
                    if timed and (raw["errors"] or
                                  set(raw["statuses"]) - {"200"}):
                        entry["status"] = "failed"
                        self.failures.append(
                            f"n50/{name}: errors={raw['errors']} "
                            f"statuses={raw['statuses']}")
                self.data["sections"]["n50_latency"][name] = entry
                print(f"[n50] {name}: {entry['status']} "
                      f"rps={entry.get('throughput_rps')} "
                      f"p50_us={entry.get('latency_us', {}).get('p50')} "
                      f"p95_us={entry.get('latency_us', {}).get('p95')} "
                      f"p99_us={entry.get('latency_us', {}).get('p99')} "
                      f"errors={entry.get('errors')}", flush=True)
                self.save()
        finally:
            try:
                os.killpg(server.pid, signal.SIGTERM)
                server.wait(timeout=10)
            except Exception:
                try:
                    os.killpg(server.pid, signal.SIGKILL)
                except Exception:
                    pass
            server_log.close()
            meta["server_exit_rc"] = server.returncode
            self.save()



