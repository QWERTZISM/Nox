#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phase 5 rerunnable benchmark suite (N47-N52). NOT part of `make test`:
timings on a contended machine are evidence, not a gate.

    python3 tests/phase5_bench.py --baseline <tree> --out <json> [--quick]
    python3 tests/phase5_bench.py --latency --out <json> [--quick]

Sections (default run: all but latency; --only n47,n48,n49,n51,n52):
  N47 paired work-vs-baseline: check small, check compiler.nx, build
      small, nx-compile cache hit, integer, vector 1M, NUI dash frame
      (scene extracted from tests/nui.py exactly like tests/bench_rc.py).
  N48 compile time on projects/profile-service: clean, no-op, impl
      edit, interface edit, link-only if separable units exist.
  N49 binary size, cold startup (hello), peak RSS, --audit-heap
      allocation summary where available.
  N51 competitive matched kernels (integer, vector push+sum, float,
      fib, text/string, map): Nox vs C clang -O2 -march=x86-64
      (unchecked, labelled) + C checked variant where feasible, C gcc,
      Rust -O (release wrapping, labelled) + overflow-checks=on
      variant, Go. Same algorithm/inputs; stdout checksum verified on
      every run; representation differences recorded in JSON metadata.
  N52 abstraction cost pairs: views vs plain index, generics vs
      concrete, closures vs direct, iterators vs loop; IR size,
      audit-heap summary and time per side.
  N50 latency (--latency): profile-service steady + burst load,
      throughput/errors/p50/p95/p99; client is a separate process
      (this file re-invoked) pinned to a different CPU than the server.

Method: timed runs are CPU-pinned with `taskset -c <cpu>` (default 0,
--cpu to change; falls back to sched_setaffinity, recorded), contenders
interleave with alternating/rotating order, warmup runs are excluded,
stdout checksum (SHA-256) is verified on every warmup and timed run,
peak RSS comes from wait4 rusage, raw samples plus median/p95 are
written to JSON (atomically, after every set). Load (1-min) is
recorded before every set; a set is skipped and marked contended when
load exceeds --load-threshold (default 2.0) unless --force is given,
in which case it runs and is labelled contended-forced. --quick uses
tiny reps and labels the whole output smoke, not benchmark results.

Exit codes: 0 = every executed set verified; 1 = build/checksum/run
failure in some set; 3 = some sets skipped as contended (no --force).
No network use except loopback in --latency mode.
"""
import argparse
import ast
import hashlib
import json
import math
import os
import platform
import re
import select
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "tests" / "bench"
BENCH5 = ROOT / "tests" / "bench_phase5"
DEFAULT_RUSTC = (Path.home() / "workspace/toolchains/rustup/toolchains"
                 / "stable-x86_64-unknown-linux-gnu/bin/rustc")
DEFAULT_GO = Path.home() / "workspace/toolchains/go/bin/go"
AUDIT_RE = re.compile(
    r"Nox heap audit: (\d+) live blocks, (\d+) live bytes, "
    r"(\d+) peak bytes")


sys.path.insert(0, str(Path(__file__).resolve().parent))
from phase5_bench_lib import (BenchError, loadavg, sha256_bytes, sha256_file,
    percentile, summarise, run_once, tail, parse_audit, latency_client,
    LatencyMixin)

class Suite(LatencyMixin):
    def __init__(self, args, workdir):
        self.args = args
        self.work = Path(workdir)
        self.baseline = Path(args.baseline).resolve() if args.baseline \
            else ROOT
        self.failures = []
        self.skipped_contended = []
        self.env = dict(os.environ, LC_ALL="C")
        self.go_env = dict(
            self.env, CGO_ENABLED="0", GOFLAGS="-buildvcs=false",
            GOCACHE=str(self.work / "gocache"),
            GOPATH=str(self.work / "gopath"),
            GOMODCACHE=str(self.work / "gomodcache"))
        self.data = {
            "suite": "phase5_bench",
            "label": ("smoke (quick reps; not benchmark results)"
                      if args.quick else "benchmark"),
            "started_unix": time.time(),
            "argv": sys.argv,
            "machine": self.machine(),
            "config": {
                "work_tree": str(ROOT), "baseline_tree": str(self.baseline),
                "baseline_is_work_tree": self.baseline == ROOT,
                "cpu_pin": args.cpu, "client_cpu_pin": args.client_cpu,
                "load_threshold_1min": args.load_threshold,
                "force": args.force, "quick": args.quick,
                "warmup_runs": args.warmup, "reps_override": args.reps,
                "timeout_s": args.timeout,
                "load_at_start": loadavg(),
            },
            "versions": {}, "flags": {}, "sections": {},
        }

    def machine(self):
        cpu = ""
        mem_kib = None
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    cpu = line.split(":", 1)[1].strip()
                    break
        except OSError:
            pass
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    mem_kib = int(line.split()[1])
                    break
        except OSError:
            pass
        return {"platform": platform.platform(),
                "kernel": platform.release(), "cpu_model": cpu,
                "cpu_count": os.cpu_count(), "mem_total_kib": mem_kib,
                "python": platform.python_version()}

    def version_of(self, label, argv):
        try:
            r = run_once(argv, env=self.env, timeout=30)
            text = (r["stdout"] + r["stderr"]).decode("utf-8", "replace")
            first = text.strip().splitlines()[0] if text.strip() else ""
            self.data["versions"][label] = {
                "argv": [str(a) for a in argv], "version": first,
                "rc": r["rc"]}
        except Exception as exc:  # version probe must never kill the run
            self.data["versions"][label] = {"argv": [str(a) for a in argv],
                                            "error": str(exc)}

    def record_versions_and_flags(self):
        a = self.args
        self.version_of("work_nxc_self", [ROOT / "nxc-self", "--version"])
        self.version_of("baseline_nxc_self",
                        [self.baseline / "nxc-self", "--version"])
        self.version_of("clang", [a.clang, "--version"])
        self.version_of("gcc", [a.gcc, "--version"])
        self.version_of("rustc", [a.rustc, "--version"])
        self.version_of("go", [a.go, "version"])
        for label, tree in (("work", ROOT), ("baseline", self.baseline)):
            drv = tree / "nxc-self"
            self.data["versions"][f"{label}_driver_file"] = {
                "path": str(drv),
                "bytes": drv.stat().st_size if drv.exists() else None,
                "sha256": sha256_file(drv) if drv.exists() else None}
        self.data["flags"] = {
            "Nox": "nxc-self build <src> -O2 (checked arithmetic, "
                   "bounds-checked indexing; generic x86-64 default)",
            "c_clang": f"{a.clang} -O2 -march=x86-64 (UNCHECKED: signed "
                       "overflow is UB, no bounds checks)",
            "c_gcc": f"{a.gcc} -O2 -march=x86-64 (UNCHECKED, as clang)",
            "c_checked": "clang -O2 -march=x86-64 on *_checked.c twin "
                         "(overflow-checked arithmetic, bounds checks "
                         "where the twin has them; trap = abort)",
            "rust": f"{a.rustc} --edition=2021 -O -C target-cpu=x86-64 "
                    "(release: integer overflow WRAPS, bounds checks on)",
            "rust_checked": "rust flags + -C overflow-checks=on "
                            "(overflow panics)",
            "go": f"{a.go} build, CGO_ENABLED=0 (int64 overflow wraps "
                  "by definition, bounds checks on, GC runtime)",
        }
        self.save()

    def save(self):
        out = Path(self.args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, default=str))
        tmp.replace(out)

    def reps_for(self, default):
        if self.args.reps:
            return self.args.reps
        return 2 if self.args.quick else default

    def gate(self, section, name):
        """Load gate before a set. Returns (proceed, info)."""
        load = loadavg()
        contended = bool(load and load["1min"] > self.args.load_threshold)
        info = {"load_before": load, "contended": contended,
                "forced": bool(contended and self.args.force)}
        if contended and not self.args.force:
            self.skipped_contended.append(f"{section}/{name}")
            self.data["sections"].setdefault(section, {})[name] = {
                "status": "skipped_contended", **info,
                "note": "1-min load above threshold; rerun when quiet "
                        "or pass --force (labelled)"}
            print(f"[{section}] {name}: SKIPPED contended "
                  f"load1={load['1min']}", flush=True)
            self.save()
            return False, info
        return True, info

    def timed_set(self, section, name, contenders, reps, meta=None):
        """Interleaved timed set. Each contender: {label, run, prepare?,
        verify?}. run() -> run_once dict plus optional checksum_source
        bytes and extra dict. verify(result) -> error str or None.
        Checksum = SHA-256 of checksum_source (default stdout); the
        first warmup establishes the expected value for the whole set.
        """
        proceed, gate_info = self.gate(section, name)
        if not proceed:
            return None
        entry = {"status": "running", **gate_info, "reps": reps,
                  "warmup_runs": self.args.warmup,
                  "meta": meta or {}, "contenders": {}}
        self.data["sections"].setdefault(section, {})[name] = entry
        expected = {"checksum": None, "stdout": None}
        samples = {c["label"]: [] for c in contenders}
        errors = []

        def one(contender, timed):
            if contender.get("prepare"):
                contender["prepare"]()
            result = contender["run"]()
            source = result.get("checksum_source", result["stdout"])
            checksum = sha256_bytes(source)
            err = None
            if result["timed_out"]:
                err = f"timeout after {self.args.timeout}s"
            elif result["rc"] != 0:
                err = (f"rc={result['rc']} stderr={tail(result['stderr'])}"
                       f" stdout={tail(result['stdout'])}")
            elif contender.get("verify"):
                err = contender["verify"](result)
            if err is None:
                if expected["checksum"] is None:
                    expected["checksum"] = checksum
                    expected["stdout"] = tail(result["stdout"], 200)
                elif checksum != expected["checksum"]:
                    err = (f"checksum mismatch: got {checksum} "
                           f"stdout={tail(result['stdout'], 200)!r}, "
                           f"expected {expected['checksum']} "
                           f"stdout={expected['stdout']!r}")
            if err:
                errors.append(f"{contender['label']}: {err}")
                return False
            if timed:
                sample = {"wall_ms": result["wall_ms"],
                          "rss_kib": result["rss_kib"],
                          "checksum": checksum}
                if result.get("extra"):
                    sample["extra"] = result["extra"]
                samples[contender["label"]].append(sample)
            return True

        ok = True
        for contender in contenders:  # warmup, excluded from samples
            for _ in range(self.args.warmup):
                ok = one(contender, timed=False) and ok
        n = len(contenders)
        for rep in range(reps):
            order = [(rep + i) % n for i in range(n)]
            if n > 1 and (rep // n) % 2 == 1:
                order.reverse()
            for idx in order:
                ok = one(contenders[idx], timed=True) and ok
        entry["expected_checksum_sha256"] = expected["checksum"]
        entry["expected_stdout_tail"] = expected["stdout"]
        for contender in contenders:
            label = contender["label"]
            entry["contenders"][label] = {
                **summarise(samples[label]), "samples": samples[label]}
            if contender.get("meta"):
                entry["contenders"][label]["meta"] = contender["meta"]
        if errors:
            entry["status"] = "failed"
            entry["errors"] = errors
            self.failures.append(f"{section}/{name}: {errors[0]}")
        else:
            entry["status"] = "ok"
        medians = {label: round(c["median_ms"], 3)
                   for label, c in entry["contenders"].items()
                   if c.get("n")}
        print(f"[{section}] {name}: {entry['status']} "
              f"median_ms={medians}"
              f"{' CONTENDED-FORCED' if gate_info['forced'] else ''}",
              flush=True)
        self.save()
        return entry

    # -- untimed build helpers (build wall recorded, not comparable) --
    def build(self, label, argv, exe, cwd=None, env=None):
        exe = Path(exe)
        exe.unlink(missing_ok=True)
        r = run_once(argv, cwd=cwd or ROOT, env=env or self.env,
                     timeout=self.args.timeout)
        info = {"label": label, "argv": r["argv"], "rc": r["rc"],
                "build_wall_ms": r["wall_ms"],
                "stderr_tail": tail(r["stderr"])}
        if r["rc"] != 0 or not exe.exists():
            info["error"] = (f"build failed rc={r['rc']} "
                             f"stdout={tail(r['stdout'])} "
                             f"stderr={tail(r['stderr'])}")
        else:
            info["exe_bytes"] = exe.stat().st_size
            info["exe_sha256"] = sha256_file(exe)
        return info

    def build_nix(self, tree, src, exe, extra=(), cwd=None):
        return self.build(f"Nox:{Path(src).name}",
                          [Path(tree) / "nxc-self", "build", src, "-O2",
                           *extra, "-o", exe], exe, cwd=cwd)

    def build_c(self, compiler, src, exe):
        return self.build(f"c:{Path(src).name}",
                          [compiler, "-O2", "-march=x86-64", src,
                           "-o", exe], exe)

    def build_rust(self, src, exe, checked=False):
        argv = [self.args.rustc, "--edition=2021", "-O",
                "-C", "target-cpu=x86-64"]
        if checked:
            argv += ["-C", "overflow-checks=on"]
        return self.build(f"rust:{Path(src).name}", argv + [src, "-o", exe],
                          exe)

    def build_go(self, src, exe):
        return self.build(f"go:{Path(src).name}",
                          [self.args.go, "build", "-o", exe, src], exe,
                          env=self.go_env)

    def exe_contender(self, label, exe, cwd=None, meta=None, verify=None):
        def run():
            return run_once([exe], cwd=cwd or ROOT, env=self.env,
                            timeout=self.args.timeout, cpu=self.args.cpu)
        return {"label": label, "run": run, "meta": meta or {},
                "verify": verify}

    def entry_dir(self, name):
        """Temp dir with std/ symlinked to the work tree, so copied
        sources importing "std/..." resolve like in tests/measure.py."""
        path = self.work / name
        path.mkdir(parents=True, exist_ok=True)
        link = path / "std"
        if not link.exists():
            link.symlink_to(ROOT / "std")
        return path


    # ---------------- N47: paired work vs baseline ----------------
    def section_n47(self):
        trees = [("work", ROOT), ("baseline", self.baseline)]
        dirs = {}
        builds = {}
        dash_scene = None
        dash_error = None
        try:
            for node in ast.walk(ast.parse(
                    (ROOT / "tests/nui.py").read_text())):
                if (isinstance(node, ast.Assign)
                        and getattr(node.targets[0], "id", None) == "dash"):
                    dash_scene = ('import "std/nui/nui.nx";\n'
                                  + node.value.right.value)
            if dash_scene is None:
                dash_error = "dash scene not found in tests/nui.py"
        except Exception as exc:
            dash_error = f"dash extraction failed: {exc}"
        srcs = {
            "integer": ("let x:long long=7;\n"
                        "for i in range(0,5000000)"
                        "{x=(x*17+31)%1000000007;}\nprint(x);\n"),
            "vector": ('import "std/vector.nx";\n'
                       "let items=Vector<long long>();\n"
                       "for i in range(0,1000000){items.push(i);}\n"
                       "let total:long long=0;\n"
                       "for j in range(0,items.length())"
                       "{total=total+items.at(j);}\nprint(total);\n"),
        }
        if dash_scene:
            srcs["dash"] = dash_scene
        for label, tree in trees:
            work = self.work / f"n47-{label}"
            work.mkdir(parents=True, exist_ok=True)
            if not (work / "std").exists():
                (work / "std").symlink_to(tree / "std")
            dirs[label] = work
            builds[label] = {}
            for name, src in srcs.items():
                path = work / f"{name}.nx"
                path.write_text(src)
                extra = ("--audit-heap",) if name == "dash" else ()
                builds[label][name] = self.build_nix(
                    tree, path, work / name, extra=extra, cwd=tree)
        self.data["sections"]["n47"] = {
            "_prepare": {"builds": builds, "dash_error": dash_error,
                         "note": "untimed preparation builds; dash is "
                                 "the 60-frame NUI dashboard scene from "
                                 "tests/nui.py, built --audit-heap"}}
        self.save()
        sample = "examples/mini_records.nx"
        known = {"vector": "499999500000",
                 "dash": "-6631664224667328633"}
        x = 7
        for i in range(5000000):
            x = (x * 17 + 31) % 1000000007
        known["integer"] = str(x)

        def normalised(tree, result):
            src = result["stdout"] + b"\0" + result["stderr"]
            return src.replace(str(tree).encode(), b"<tree>")

        def driver_contender(label, tree, argv, cwd=None, prepare=None,
                             verify=None, checksum_tree=None):
            def run():
                r = run_once(argv, cwd=cwd or tree, env=self.env,
                             timeout=self.args.timeout, cpu=self.args.cpu)
                r["checksum_source"] = normalised(
                    checksum_tree or tree, r)
                return r
            return {"label": label, "run": run, "prepare": prepare,
                    "verify": verify}

        for name, reps, make in [
            ("check_small", 11, lambda label, tree: driver_contender(
                label, tree, [tree / "nxc-self", "check", sample])),
            ("check_compiler", 5, lambda label, tree: driver_contender(
                label, tree, [tree / "nxc-self", "check", "compiler.nx"])),
        ]:
            self.timed_set("n47", name,
                           [make(label, tree) for label, tree in trees],
                           self.reps_for(reps),
                           meta={"paired": "work vs baseline driver"})

        # build small + cache hit: verify the produced binary's output
        # on every run (untimed verification run, pinned).
        def exe_output_check(exe, tree):
            def verify(result):
                if not Path(exe).exists():
                    return "build produced no executable"
                r = run_once([exe], cwd=tree, env=self.env,
                             timeout=self.args.timeout, cpu=self.args.cpu)
                if r["rc"] != 0 or r["stdout"] != b"sample\n42\n2\n":
                    return (f"built exe output rc={r['rc']} "
                            f"stdout={tail(r['stdout'])!r}")
                return None
            return verify

        contenders = []
        for label, tree in trees:
            exe = dirs[label] / "mini"
            contenders.append(driver_contender(
                label, tree,
                [tree / "nxc-self", "build", sample, "-O2", "-o", exe],
                prepare=lambda exe=exe: Path(exe).unlink(missing_ok=True),
                verify=exe_output_check(exe, tree)))
        self.timed_set("n47", "build_small", contenders, self.reps_for(7),
                       meta={"note": "exe deleted before each run; exe "
                                     "stdout verified after each run"})

        contenders = []
        prime = {}
        for label, tree in trees:
            exe = dirs[label] / "mini-cached"
            cache = dirs[label] / "cache"
            argv = [tree / "nx", "compile", "--cache-dir", cache,
                    "build", sample, "-o", exe]
            r = run_once(argv, cwd=tree, env=self.env,
                         timeout=self.args.timeout)
            prime[label] = {"rc": r["rc"], "stderr_tail": tail(r["stderr"])}
            base_verify = exe_output_check(exe, tree)

            def verify(result, base_verify=base_verify):
                if b"cached" not in result["stderr"]:
                    return (f"expected cache hit, stderr="
                            f"{tail(result['stderr'])!r}")
                return base_verify(result)
            contenders.append(driver_contender(
                label, tree, argv,
                prepare=lambda exe=exe: Path(exe).unlink(missing_ok=True),
                verify=verify))
        self.data["sections"]["n47"]["_cache_prime"] = prime
        self.timed_set("n47", "cache_hit", contenders, self.reps_for(11),
                       meta={"note": "nx compile content-hash cache, "
                                     "primed untimed; stderr must say "
                                     "cached; exe stdout verified"})

        for name, reps in (("integer", 11), ("vector", 11), ("dash", 5)):
            if name == "dash" and dash_error:
                self.data["sections"]["n47"]["dash"] = {
                    "status": "unavailable", "error": dash_error}
                self.save()
                continue
            contenders = []
            unavailable = []
            for label, tree in trees:
                info = builds[label].get(name, {})
                if info.get("error"):
                    unavailable.append(f"{label}: {info['error']}")
                    continue
                verify = None
                if name == "dash":
                    def verify(result):
                        if b"0 live blocks" not in result["stderr"]:
                            return ("dash audit: expected 0 live blocks, "
                                    f"stderr={tail(result['stderr'])!r}")
                        return None
                c = self.exe_contender(label, dirs[label] / name,
                                       cwd=tree, verify=verify)
                if name == "dash":
                    inner = c["run"]

                    def run(inner=inner):
                        r = inner()
                        r["extra"] = {"per_frame_ms": r["wall_ms"] / 60.0,
                                      "frames": 60}
                        return r
                    c["run"] = run
                contenders.append(c)
            if unavailable:
                self.data["sections"]["n47"][name] = {
                    "status": "unavailable", "errors": unavailable}
                self.failures.append(f"n47/{name}: {unavailable[0]}")
                self.save()
                continue
            entry = self.timed_set(
                "n47", name, contenders, self.reps_for(reps),
                meta={"known_expected_stdout": known.get(name),
                      "note": "cross-tree checksum equality is the "
                              "gate; known_expected_stdout is the "
                              "bench_rc.py value, recorded for drift "
                              "detection"})
            if entry and name == "dash":
                for c in entry["contenders"].values():
                    if c.get("median_ms"):
                        c["median_per_frame_ms"] = c["median_ms"] / 60.0
                self.save()

    # ---------------- N51: competitive matched kernels ----------------
    def section_n51(self):
        a = self.args
        entry = self.entry_dir("n51-entry")
        for src in ("churn.nx", "text_string.nx"):
            shutil.copy(BENCH / src, entry / src)
        # workload -> (Nox src, c src, c_checked src or None, notes)
        workloads = {
            "integer": (BENCH / "int_loop.nx", BENCH / "int_loop.c",
                        BENCH / "int_loop_checked.c",
                        "i64 recurrence, 200M iterations, masked to "
                        "31 bits each step"),
            "vector": (BENCH / "vector.nx", BENCH / "vector.c",
                       BENCH / "vector_checked.c",
                       "push 10M i64 + index sum, 4 rounds. "
                       "Representation: Nox vector() grows (min-8 then "
                       "triple), Rust Vec/Go slice grow ~doubling, "
                       "headline C is PRE-SIZED malloc (no growth, "
                       "unchecked); c_checked grows like Nox with "
                       "bounds+overflow checks"),
            "float": (BENCH / "float_loop.nx", BENCH / "float_loop.c",
                      None,
                      "f64 recurrence 50M iterations; no checked-C "
                      "variant (float overflow checks are not "
                      "meaningful here); results truncated to i64"),
            "fib": (BENCH / "fib.nx", BENCH / "fib.c",
                    BENCH5 / "fib_checked.c",
                    "naive recursive fib(36), i64"),
            "text": (entry / "text_string.nx", BENCH / "text.c",
                     BENCH / "text_faithful.c",
                     "6000x append 'abcdefgh' + byte scan, 2 rounds. "
                     "Representation: Nox owned String / Rust String / "
                     "Go strings.Builder append amortized; headline C "
                     "realloc-append is quadratic-copy; c_checked slot "
                     "holds text_faithful.c (fresh-alloc concat + "
                     "strlen bounds check, mirroring legacy Nox "
                     "strings), not an overflow-checked twin. Extra "
                     "nix_legacy contender is tests/bench/text.nx "
                     "(legacy concat strings)"),
            "map": (BENCH / "map.nx", BENCH / "map.c",
                    BENCH5 / "map_checked.c",
                    "200k inserts (capacity 524288) + 100x200k "
                    "lookups, i64 keys masked to 32 bits. "
                    "Representation: Nox builtin hashmap and C twin "
                    "are open-addressing; Rust std HashMap uses "
                    "SipHash; Go runtime map hashes/grows its own way"),
        }
        for name, (nix_src, c_src, checked_src, note) in workloads.items():
            out = self.work / f"n51-{name}"
            out.mkdir(parents=True, exist_ok=True)
            specs = []  # (label, build info, exe)
            specs.append(("Nox", self.build_nix(ROOT, nix_src,
                                                out / "Nox"), out / "Nox"))
            if name == "text":
                specs.append(("nix_legacy",
                              self.build_nix(ROOT, BENCH / "text.nx",
                                             out / "nix_legacy"),
                              out / "nix_legacy"))
            specs.append(("c_clang", self.build_c(a.clang, c_src,
                                                  out / "c_clang"),
                          out / "c_clang"))
            specs.append(("c_gcc", self.build_c(a.gcc, c_src,
                                                out / "c_gcc"),
                          out / "c_gcc"))
            if checked_src:
                specs.append(("c_checked",
                              self.build_c(a.clang, checked_src,
                                           out / "c_checked"),
                              out / "c_checked"))
            rust_src = BENCH5 / f"{ {'integer':'int_loop','float':'float_loop'}.get(name, name) }.rs"
            go_src = rust_src.with_suffix(".go")
            specs.append(("rust", self.build_rust(rust_src, out / "rust"),
                          out / "rust"))
            specs.append(("rust_checked",
                          self.build_rust(rust_src, out / "rust_checked",
                                          checked=True),
                          out / "rust_checked"))
            specs.append(("go", self.build_go(go_src, out / "go"),
                          out / "go"))
            builds = {label: info for label, info, _ in specs}
            contenders, unavailable = [], []
            for label, info, exe in specs:
                if info.get("error"):
                    unavailable.append(f"{label}: {info['error']}")
                else:
                    contenders.append(self.exe_contender(
                        label, exe, meta={"exe_bytes": info["exe_bytes"]}))
            if unavailable:
                self.data["sections"].setdefault("n51", {})[name] = {
                    "status": "unavailable", "errors": unavailable,
                    "builds": builds, "meta": {"notes": note}}
                self.failures.append(f"n51/{name}: {unavailable[0]}")
                print(f"[n51] {name}: UNAVAILABLE {unavailable[0]}",
                      flush=True)
                self.save()
                continue
            entry_result = self.timed_set(
                "n51", name, contenders, self.reps_for(7),
                meta={"notes": note,
                      "sources": {"Nox": str(nix_src), "c": str(c_src),
                                  "c_checked": str(checked_src),
                                  "rust": str(rust_src),
                                  "go": str(go_src)}})
            if entry_result is not None:
                entry_result["builds"] = builds
                self.save()


    # ---------------- N48: compile time, large project ----------------
    def section_n48(self):
        src_project = ROOT / "projects/profile-service"
        project = self.work / "n48-project"
        if project.exists():
            shutil.rmtree(project)
        shutil.copytree(src_project, project,
                        ignore=shutil.ignore_patterns("build",
                                                      "__pycache__"))
        client = project / "src/client.nx"
        original_client = client.read_bytes()
        exe = project / "build/profile-service"
        scenarios = ["clean", "noop", "impl_edit", "interface_edit",
                     "link_only"]
        samples = {s: [] for s in scenarios}
        separate = {"mode": None, "probe_error": None}
        notes = {
            "project": "projects/profile-service copied to a temp dir; "
                       "built with the work tree's nx (which stages "
                       "std/ and uses the sibling nxc-self)",
            "impl_edit": "toggle the load-client timeout literal "
                         "5000<->5001 in src/client.nx (function-body "
                         "change, interface unchanged)",
            "interface_edit": "append/remove a new top-level function "
                              "profile_bench_extra() in src/client.nx "
                              "(interface surface change)",
            "link_only": "delete only the executable, keep separate "
                         "units, rebuild (all units cached + relink); "
                         "unavailable without separable units",
            "units_counting": "separate mode: units are the "
                              "'compiled <unit>'/'cached <unit>' lines "
                              "on nx build stderr; rebuilt = compiled "
                              "count, total = compiled+cached. "
                              "Non-separate mode: the whole transitive "
                              "closure is one unit (total=1); nx build "
                              "caches whole projects via a stamp file "
                              "(build/.<name>.cache), so rebuilt=0 when "
                              "the executable's mtime+sha256 are "
                              "unchanged across the invocation (cache "
                              "reuse) and rebuilt=1 when it was "
                              "rewritten; link_only unavailable.",
            "warmup": ("skipped in quick/smoke mode (labelled)"
                       if self.args.quick else
                       "one untimed clean+noop cycle before reps"),
        }
        self.data["sections"]["n48"] = {"_meta": notes, "scenarios": {}}
        self.save()

        def build_argv():
            argv = [ROOT / "nx", "build", "--locked"]
            if separate["mode"]:
                argv.append("--separate")
            return argv

        def do_build(scenario, timed):
            proceed, gate_info = (True, {}) if not timed else \
                self.gate("n48", scenario)
            if not proceed:
                return False
            before = None
            if exe.exists():
                before = (exe.stat().st_mtime_ns, sha256_file(exe))
            r = run_once(build_argv(), cwd=project, env=self.env,
                         timeout=self.args.timeout,
                         cpu=self.args.cpu if timed else None)
            stderr = r["stderr"].decode("utf-8", "replace")
            compiled = re.findall(r"^compiled (.+)$", stderr, re.M)
            cached = re.findall(r"^cached (.+)$", stderr, re.M)
            if compiled or cached:
                units = {"total": len(compiled) + len(cached),
                         "rebuilt": len(compiled),
                         "compiled_units": compiled,
                         "cached_units": cached, "method": "separate"}
            else:
                after = ((exe.stat().st_mtime_ns, sha256_file(exe))
                         if exe.exists() else None)
                reused = before is not None and before == after
                units = {"total": 1, "rebuilt": 0 if reused else 1,
                         "exe_unchanged": reused, "method":
                         "whole-program single unit; rebuilt=0 iff "
                         "exe mtime+sha256 unchanged (nx whole-"
                         "project stamp cache reuse)"}
            err = None
            if r["rc"] != 0:
                err = (f"build rc={r['rc']} stdout={tail(r['stdout'])} "
                       f"stderr={tail(r['stderr'])}")
            elif not exe.exists():
                err = "build produced no build/profile-service"
            else:
                check = run_once([exe, "bogus"], cwd=project,
                                 env=self.env, timeout=30)
                if check["rc"] != 2:
                    err = (f"built exe bogus-mode rc={check['rc']} "
                           f"(expected 2) stdout={tail(check['stdout'])}")
            if err:
                self.failures.append(f"n48/{scenario}: {err}")
                print(f"[n48] {scenario}: FAILED {err}", flush=True)
                return False
            if timed:
                samples[scenario].append({
                    "wall_ms": r["wall_ms"], "rss_kib": r["rss_kib"],
                    "units": units, "exe_bytes": exe.stat().st_size,
                    "stdout_tail": tail(r["stdout"], 200),
                    "stderr_tail": tail(r["stderr"], 200),
                    "load_before": gate_info.get("load_before"),
                    "contended_forced": gate_info.get("forced", False)})
            return True

        # Probe separable units on the first clean build; fall back to
        # a whole-program build (labelled) if --separate fails here.
        shutil.rmtree(project / "build", ignore_errors=True)
        separate["mode"] = True
        probe = run_once(build_argv(), cwd=project, env=self.env,
                         timeout=self.args.timeout)
        if probe["rc"] == 0 and exe.exists():
            print("[n48] separate units: supported", flush=True)
        else:
            separate["mode"] = False
            separate["probe_error"] = (
                f"--separate clean build rc={probe['rc']} "
                f"stderr={tail(probe['stderr'])}")
            print("[n48] separate units: NOT supported here, falling "
                  "back to whole-program builds (labelled)", flush=True)
            shutil.rmtree(project / "build", ignore_errors=True)
        self.data["sections"]["n48"]["separate"] = separate
        self.save()

        reps = self.args.reps or (1 if self.args.quick else 3)
        if not self.args.quick:
            shutil.rmtree(project / "build", ignore_errors=True)
            do_build("clean", timed=False)
            do_build("noop", timed=False)
        for _rep in range(reps):
            shutil.rmtree(project / "build", ignore_errors=True)
            if not do_build("clean", timed=True):
                break
            do_build("noop", timed=True)
            edited = original_client.replace(
                b'PyHTTPConnection.http("127.0.0.1",port,5000)',
                b'PyHTTPConnection.http("127.0.0.1",port,5001)', 1)
            assert edited != original_client, "impl-edit anchor missing"
            client.write_bytes(edited)
            do_build("impl_edit", timed=True)
            client.write_bytes(original_client +
                               b"\nfunction profile_bench_extra()"
                               b":long long {return 1;}\n")
            do_build("interface_edit", timed=True)
            client.write_bytes(original_client)
            if separate["mode"]:
                exe.unlink(missing_ok=True)
                do_build("link_only", timed=True)
        for scenario in scenarios:
            if scenario == "link_only" and not separate["mode"]:
                self.data["sections"]["n48"]["scenarios"][scenario] = {
                    "status": "unavailable",
                    "reason": "no separable units for this project "
                              "build; see separate.probe_error"}
                continue
            entry = {**summarise(samples[scenario]),
                     "samples": samples[scenario],
                     "status": "ok" if samples[scenario] else ("skipped_contended" if any(x.startswith("n48/") for x in self.skipped_contended) else "failed")}
            if samples[scenario]:
                entry["units_rebuilt_median"] = statistics.median(
                    s["units"]["rebuilt"] for s in samples[scenario])
                entry["units_total"] = samples[scenario][-1]["units"][
                    "total"]
            self.data["sections"]["n48"]["scenarios"][scenario] = entry
            print(f"[n48] {scenario}: {entry['status']} "
                  f"median_ms={round(entry['median_ms'], 1) if entry.get('n') else None} "
                  f"units_rebuilt={entry.get('units_rebuilt_median')}/"
                  f"{entry.get('units_total')}", flush=True)
        self.save()

    # ---------------- N49: size / startup / RSS / allocations -------
    def section_n49(self):
        a = self.args
        out = self.work / "n49"
        out.mkdir(parents=True, exist_ok=True)
        specs = [
            ("Nox", self.build_nix(ROOT, BENCH / "hello.nx",
                                   out / "hello-nix"), out / "hello-nix"),
            ("c_clang", self.build_c(a.clang, BENCH / "hello.c",
                                     out / "hello-c-clang"),
             out / "hello-c-clang"),
            ("c_gcc", self.build_c(a.gcc, BENCH / "hello.c",
                                   out / "hello-c-gcc"),
             out / "hello-c-gcc"),
            ("rust", self.build_rust(BENCH5 / "hello.rs",
                                     out / "hello-rust"),
             out / "hello-rust"),
            ("go", self.build_go(BENCH5 / "hello.go", out / "hello-go"),
             out / "hello-go"),
        ]
        sizes = {}
        contenders = []
        first_runs = {}
        for label, info, exe in specs:
            entry = {"build": info}
            if not info.get("error"):
                stripped = out / f"{exe.name}.stripped"
                shutil.copy(exe, stripped)
                r = run_once(["strip", "--strip-all", stripped],
                             env=self.env, timeout=30)
                entry["exe_bytes"] = info["exe_bytes"]
                entry["stripped_bytes"] = (stripped.stat().st_size
                                           if r["rc"] == 0 else None)
                # First run after build: labelled cold-start sample
                # (fresh process; page cache cannot be dropped
                # without privileges, so this is not a true cold
                # cache measurement).
                first = run_once([exe], cwd=ROOT, env=self.env,
                                 timeout=self.args.timeout,
                                 cpu=self.args.cpu)
                first_runs[label] = {
                    "wall_ms": first["wall_ms"],
                    "rss_kib": first["rss_kib"], "rc": first["rc"],
                    "stdout": tail(first["stdout"], 100)}
                contenders.append(self.exe_contender(label, exe))
            else:
                self.failures.append(f"n49/{label}: {info['error']}")
            sizes[label] = entry
        self.data["sections"]["n49"] = {
            "_meta": {"note": "hello program per contender; cold "
                              "startup = first run after build (fresh "
                              "process, warm page cache - dropping "
                              "caches needs privileges); steady "
                              "startup = timed set after warmup; peak "
                              "RSS from wait4 rusage"},
            "sizes": sizes, "cold_first_run": first_runs}
        self.save()
        if contenders:
            self.timed_set("n49", "hello_startup", contenders,
                           self.reps_for(21))
        # Allocations via --audit-heap where available (Nox only).
        audit = {}
        for name, src in (("hello", BENCH / "hello.nx"),
                          ("vector", BENCH / "vector.nx")):
            exe = out / f"audit-{name}"
            info = self.build_nix(ROOT, src, exe, extra=("--audit-heap",))
            if info.get("error"):
                audit[name] = {"status": "unavailable",
                               "error": info["error"]}
                continue
            r = run_once([exe], cwd=ROOT, env=self.env,
                         timeout=self.args.timeout, cpu=self.args.cpu)
            parsed = parse_audit(r["stderr"])
            audit[name] = {"status": "ok", "rc": r["rc"],
                           "audit": parsed,
                           "stderr_tail": tail(r["stderr"]),
                           "note": "instrumented audit build; not timed "
                                   "against other contenders"
                                   + ("" if parsed else
                                      "; no audit line emitted "
                                      "(no tracked allocations)")}
        self.data["sections"]["n49"]["audit_heap"] = audit
        self.save()
        print(f"[n49] sizes="
              f"{ {k: v.get('exe_bytes') for k, v in sizes.items()} } "
              f"audit={ {k: (v.get('audit') or {}).get('peak_bytes') for k, v in audit.items()} }",
              flush=True)

    # ---------------- N52: abstraction cost ----------------
    def section_n52(self):
        entry = self.entry_dir("n52-entry")
        pairs = [
            ("views_vs_plain_index", "abs_view.nx", "abs_plain_index.nx",
             "borrowed view subrange sum vs plain at(i) index sum; "
             "wrapping_add isolates copy/index cost"),
            ("generics_vs_concrete", "abs_generic.nx",
             "abs_concrete.nx",
             "generic accum<T> monomorphised at long long vs concrete "
             "long long function (Vector<T> params are move-only, so "
             "the generic surface is a scalar accumulator)"),
            ("closures_vs_direct", "abs_closure.nx", "abs_direct.nx",
             "inferred closure call vs direct function call, 20M "
             "calls, same state/checksum"),
            ("iterators_vs_loop", "abs_iterator.nx", "abs_loop.nx",
             "Vector IndexIterator has_next/next vs range loop, "
             "20 passes over 1M elements"),
        ]
        for name, left, right, note in pairs:
            contenders = []
            details = {}
            unavailable = []
            for src_name in (left, right):
                label = src_name[:-3]
                src = entry / src_name
                shutil.copy(BENCH5 / src_name, src)
                exe = entry / label
                info = self.build_nix(ROOT, src, exe, cwd=entry)
                detail = {"build": info}
                if info.get("error"):
                    unavailable.append(f"{label}: {info['error']}")
                    details[label] = detail
                    continue
                ir = run_once([ROOT / "nxc-self", "ir", src], cwd=entry,
                              env=self.env, timeout=self.args.timeout)
                detail["ir"] = {
                    "rc": ir["rc"], "bytes": len(ir["stdout"]),
                    "lines": ir["stdout"].count(b"\n"),
                    "defines": ir["stdout"].count(b"\ndefine "),
                    "stderr_tail": tail(ir["stderr"], 200)}
                audit_exe = entry / f"{label}-audit"
                audit_info = self.build_nix(
                    ROOT, src, audit_exe, extra=("--audit-heap",),
                    cwd=entry)
                if audit_info.get("error"):
                    detail["audit_heap"] = {"status": "unavailable",
                                            "error": audit_info["error"]}
                else:
                    r = run_once([audit_exe], cwd=entry, env=self.env,
                                 timeout=self.args.timeout,
                                 cpu=self.args.cpu)
                    detail["audit_heap"] = {
                        "status": "ok", "rc": r["rc"],
                        "audit": parse_audit(r["stderr"]),
                        "stdout_tail": tail(r["stdout"], 100)}
                details[label] = detail
                contenders.append(self.exe_contender(
                    label, exe, cwd=entry,
                    meta={"exe_bytes": info["exe_bytes"],
                          "ir_bytes": detail["ir"]["bytes"]}))
            if unavailable:
                self.data["sections"].setdefault("n52", {})[name] = {
                    "status": "unavailable", "errors": unavailable,
                    "details": details, "meta": {"notes": note}}
                self.failures.append(f"n52/{name}: {unavailable[0]}")
                self.save()
                continue
            result = self.timed_set("n52", name, contenders,
                                    self.reps_for(7),
                                    meta={"notes": note})
            if result is not None:
                result["details"] = details
                self.save()


    # ---------------- N50: latency (profile-service) ----------------
def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Phase 5 benchmark suite (N47-N52); not in make test")
    parser.add_argument("--baseline", help="baseline tree for N47 "
                        "(default: the work tree itself, labelled)")
    parser.add_argument("--out", default="phase5_bench.json",
                        help="JSON output path")
    parser.add_argument("--quick", action="store_true",
                        help="tiny reps; output labelled smoke, not "
                             "benchmark results")
    parser.add_argument("--force", action="store_true",
                        help="run even when load exceeds the threshold "
                             "(sets labelled contended-forced)")
    parser.add_argument("--cpu", type=int, default=0,
                        help="CPU to pin timed runs to (taskset -c)")
    parser.add_argument("--client-cpu", type=int, default=None,
                        help="latency client CPU (default: cpu+1 mod "
                             "cpu count)")
    parser.add_argument("--load-threshold", type=float, default=2.0,
                        help="skip/mark a set contended above this "
                             "1-min load (default 2.0)")
    parser.add_argument("--reps", type=int, default=None,
                        help="override reps for every timed set")
    parser.add_argument("--warmup", type=int, default=1,
                        help="warmup runs per contender, excluded")
    parser.add_argument("--timeout", type=float, default=300,
                        help="per-run timeout in seconds")
    parser.add_argument("--only", default=None,
                        help="comma list of n47,n48,n49,n51,n52")
    parser.add_argument("--latency", action="store_true",
                        help="run only the N50 latency mode")
    parser.add_argument("--workdir", default=None,
                        help="scratch dir (default: temp, removed)")
    parser.add_argument("--keep-work", action="store_true")
    parser.add_argument("--clang", default="clang")
    parser.add_argument("--gcc", default="gcc")
    parser.add_argument("--rustc", default=str(DEFAULT_RUSTC))
    parser.add_argument("--go", default=str(DEFAULT_GO))
    parser.add_argument("--latency-duration", type=float, default=5.0)
    parser.add_argument("--latency-concurrency", type=int, default=8)
    parser.add_argument("--latency-burst-threads", type=int, default=32)
    parser.add_argument("--latency-burst-requests", type=int, default=20,
                        help="requests per burst thread")
    parser.add_argument("--latency-workers", type=int, default=2)
    parser.add_argument("--latency-max-connections", type=int, default=64)
    parser.add_argument("--latency-path", default="/health")
    # hidden client mode
    parser.add_argument("--latency-client", action="store_true",
                        help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=0,
                        help=argparse.SUPPRESS)
    parser.add_argument("--mode", default="steady",
                        help=argparse.SUPPRESS)
    parser.add_argument("--duration", type=float, default=1.0,
                        help=argparse.SUPPRESS)
    parser.add_argument("--threads", type=int, default=4,
                        help=argparse.SUPPRESS)
    parser.add_argument("--per-thread", type=int, default=0,
                        help=argparse.SUPPRESS)
    parser.add_argument("--path", default="/health",
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.latency_client:
        return latency_client(args)
    if args.client_cpu is None:
        count = os.cpu_count() or 1
        args.client_cpu = (args.cpu + 1) % count if count > 1 else args.cpu
    sections = (["n50"] if args.latency else
                [s.strip() for s in args.only.split(",")]
                if args.only else ["n47", "n48", "n49", "n51", "n52"])
    unknown = set(sections) - {"n47", "n48", "n49", "n51", "n52", "n50"}
    if unknown:
        parser.error(f"unknown sections: {sorted(unknown)}")
    tmp = None
    if args.workdir:
        workdir = Path(args.workdir)
        workdir.mkdir(parents=True, exist_ok=True)
    else:
        tmp = tempfile.TemporaryDirectory(prefix="phase5-bench-")
        workdir = Path(tmp.name)
    suite = Suite(args, workdir)
    print(f"phase5_bench label={suite.data['label']} sections={sections} "
          f"baseline={suite.baseline} cpu={args.cpu} "
          f"load={loadavg()} out={args.out}", flush=True)
    try:
        suite.record_versions_and_flags()
        dispatch = {"n47": suite.section_n47, "n48": suite.section_n48,
                    "n49": suite.section_n49, "n51": suite.section_n51,
                    "n52": suite.section_n52, "n50": suite.section_latency}
        for section in sections:
            dispatch[section]()
    finally:
        suite.data["finished_unix"] = time.time()
        suite.data["failures"] = suite.failures
        suite.data["skipped_contended"] = suite.skipped_contended
        suite.data["load_at_end"] = loadavg()
        suite.save()
        if tmp and not args.keep_work:
            tmp.cleanup()
        elif tmp:
            print(f"workdir kept: {workdir}", flush=True)
    print(f"done: failures={len(suite.failures)} "
          f"skipped_contended={suite.skipped_contended} out={args.out}",
          flush=True)
    if suite.failures:
        return 1
    if suite.skipped_contended:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
