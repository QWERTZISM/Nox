#!/usr/bin/env python3
"""Measurement vs C (P1 item 5): runtime, compile time, peak memory,
binary size and startup for Nox vs equivalent C on fixed workloads.

Run from the source root after building ./nxc-self:

    python3 tests/measure.py [--trials N] [--out DIR] [--quick]

Workload sources live in tests/bench/ (the established six kernels
plus text, churn and alloc_rec; *_checked.c / *_faithful.c are
decomposition variants, not headline C). Outputs are verified
identical before any timing. Trials are CPU-pinned, interleaved in
rotating order, with one warmup; median/min/IQR are reported.
Peak RSS comes from wait4 rusage. Raw samples and machine metadata
are written as JSON to the output directory. This harness is NOT
part of `make test`: timings on a contended machine are not a gate.
"""
import argparse
import json
import math
import os
import pathlib
import platform
import shutil
import statistics
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "tests" / "bench"
KERNELS = ["fib", "int_loop", "float_loop", "vector", "map",
           "struct_loop", "text", "churn", "alloc_rec"]
# Decomposition variants: kernel -> (label, C source)
VARIANTS = {
    "int_loop": ("cchecked", "int_loop_checked.c"),
    "vector": ("cchecked", "vector_checked.c"),
    "text": ("cfaithful", "text_faithful.c"),
    "alloc_rec": ("cchecked", "alloc_rec_checked.c"),
}
# Nox variants: kernel -> (label, Nox source in tests/bench)
NIX_VARIANTS = {
    "text": ("nixstring", "text_string.nx"),
}
PIN_CPU = 2


def run_timed(argv, cwd=None):
    """Fork/exec pinned to PIN_CPU; return (wall_s, maxrss_kib, stdout)."""
    rfd, wfd = os.pipe()
    start = time.perf_counter()
    pid = os.fork()
    if pid == 0:
        try:
            os.sched_setaffinity(0, {PIN_CPU})
        except OSError:
            pass
        os.dup2(wfd, 1)
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 2)
        if cwd:
            os.chdir(cwd)
        prog = argv[0] if "/" in argv[0] else shutil.which(argv[0])
        os.execv(prog, argv)
    os.close(wfd)
    chunks = []
    while True:
        data = os.read(rfd, 65536)
        if not data:
            break
        chunks.append(data)
    os.close(rfd)
    _, status, usage = os.wait4(pid, 0)
    wall = time.perf_counter() - start
    if status != 0:
        raise RuntimeError(f"{argv} exited with status {status}")
    return wall, usage.ru_maxrss, b"".join(chunks).decode()


def stats(samples):
    s = sorted(samples)
    q = statistics.quantiles(s, n=4) if len(s) >= 4 else [s[0], s[-1], s[-1]]
    return {
        "n": len(s),
        "median": statistics.median(s),
        "min": s[0],
        "q1": q[0],
        "q3": q[2],
        "iqr": q[2] - q[0],
        "samples": samples,
    }


def geomean(values):
    return math.exp(sum(math.log(v) for v in values) / len(values))


class Measure:
    def __init__(self, out, trials, quick):
        self.out = out
        self.bin = out / "bin"
        self.bin.mkdir(parents=True, exist_ok=True)
        self.trials = trials
        self.quick = quick
        self.data = {"machine": self.machine(), "load": {}}
        self.entry = out / "entry"
        self.entry.mkdir(exist_ok=True)
        link = self.entry / "std"
        if not link.exists():
            link.symlink_to(ROOT / "std")
        shutil.copy(SRC / "churn.nx", self.entry / "churn.nx")
        shutil.copy(SRC / "text_string.nx", self.entry / "text_string.nx")

    def machine(self):
        cpu = ""
        for line in pathlib.Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
        def version(cmd):
            try:
                return subprocess.check_output(cmd, text=True).splitlines()[0]
            except Exception:
                return "absent"
        llvm = "unknown"
        try:
            ldd = subprocess.check_output(
                ["ldd", str(ROOT / "nxc-self")], text=True)
            for line in ldd.splitlines():
                if "libLLVM" in line:
                    llvm = line.strip()
        except Exception:
            pass
        return {
            "cpu": cpu,
            "cpus_visible": os.cpu_count(),
            "pin_cpu": PIN_CPU,
            "ram_kib": int([l for l in pathlib.Path("/proc/meminfo")
                            .read_text().splitlines()
                            if l.startswith("MemTotal")][0].split()[1]),
            "os": platform.platform(),
            "kernel": platform.release(),
            "clang": version(["clang", "--version"]),
            "gcc": version(["gcc", "--version"]),
            "python": platform.python_version(),
            "nxc_self_llvm": llvm,
            "load_start": os.getloadavg(),
        }

    def nix_src(self, kernel, lang="Nox"):
        if lang in [v[0] for v in NIX_VARIANTS.values()]:
            return self.entry / NIX_VARIANTS[kernel][1]
        if kernel == "churn":
            return self.entry / "churn.nx"
        return SRC / f"{kernel}.nx"

    def build_cmd(self, kernel, lang, out_path):
        if lang == "Nox" or kernel in NIX_VARIANTS and lang == NIX_VARIANTS[kernel][0]:
            return [str(ROOT / "nxc-self"), "build",
                    str(self.nix_src(kernel, lang)), "-O2", "-o", str(out_path)]
        if lang == "c":
            return ["clang", "-O2", str(SRC / f"{kernel}.c"),
                    "-o", str(out_path)]
        label, source = VARIANTS[kernel]
        assert lang == label
        return ["clang", "-O2", str(SRC / source), "-o", str(out_path)]

    def langs(self, kernel):
        langs = ["Nox", "c"]
        if kernel in VARIANTS:
            langs.append(VARIANTS[kernel][0])
        if kernel in NIX_VARIANTS:
            langs.append(NIX_VARIANTS[kernel][0])
        return langs

    def build_all(self):
        for kernel in KERNELS + ["hello", "empty"]:
            for lang in self.langs(kernel) if kernel in KERNELS else ["Nox", "c"]:
                out = self.bin / f"{kernel}-{lang}"
                out.unlink(missing_ok=True)
                p = subprocess.run(self.build_cmd(kernel, lang, out),
                                   capture_output=True, text=True, cwd=ROOT)
                if p.returncode != 0:
                    sys.exit(f"build failed {kernel}-{lang}: {p.stdout} {p.stderr}")
        print("built", len(list(self.bin.iterdir())), "binaries", flush=True)

    def verify(self):
        outputs = {}
        for kernel in KERNELS + ["hello"]:
            ref = None
            for lang in self.langs(kernel) if kernel in KERNELS else ["Nox", "c"]:
                _, _, out = run_timed([str(self.bin / f"{kernel}-{lang}")])
                outputs[f"{kernel}-{lang}"] = out
                if ref is None:
                    ref = out
                elif out != ref:
                    sys.exit(f"output mismatch {kernel}: {lang} {out!r} != {ref!r}")
            print(kernel, "outputs identical:", ref.split(), flush=True)
        self.data["outputs"] = outputs

    def runtime(self):
        trials = 3 if self.quick else self.trials
        results = {k: {l: {"wall": [], "rss": []} for l in self.langs(k)}
                   for k in KERNELS}
        for k in KERNELS:  # warmup
            for l in self.langs(k):
                run_timed([str(self.bin / f"{k}-{l}")])
        self.data["load"]["runtime_start"] = os.getloadavg()
        for t in range(trials):
            for k in KERNELS:
                langs = self.langs(k)
                order = langs[t % len(langs):] + langs[:t % len(langs)]
                for l in order:
                    wall, rss, _ = run_timed([str(self.bin / f"{k}-{l}")])
                    results[k][l]["wall"].append(round(wall * 1000, 3))
                    results[k][l]["rss"].append(rss)
            print(f"runtime trial {t + 1}/{trials} load={os.getloadavg()}",
                  flush=True)
        self.data["load"]["runtime_end"] = os.getloadavg()
        summary = {}
        ratios = []
        for k in KERNELS:
            summary[k] = {}
            for l in self.langs(k):
                summary[k][l] = {
                    "wall_ms": stats(results[k][l]["wall"]),
                    "rss_kib": stats(results[k][l]["rss"]),
                }
            ratio = (summary[k]["Nox"]["wall_ms"]["median"] /
                     summary[k]["c"]["wall_ms"]["median"])
            summary[k]["ratio_nix_c"] = ratio
            ratios.append(ratio)
            print(k, f"Nox {summary[k]['Nox']['wall_ms']['median']:.1f}ms",
                  f"c {summary[k]['c']['wall_ms']['median']:.1f}ms",
                  f"xC={ratio:.3f}", flush=True)
        summary["geomean_9"] = geomean(ratios)
        summary["geomean_6kernels"] = geomean(ratios[:6])
        summary["geomean_6_ex_fib"] = geomean(ratios[1:6])
        print("geomean 9", round(summary["geomean_9"], 3),
              "6 kernels", round(summary["geomean_6kernels"], 3),
              "ex-fib", round(summary["geomean_6_ex_fib"], 3), flush=True)
        self.data["runtime"] = summary

    def startup(self):
        trials = 50 if self.quick else 300
        results = {}
        for kernel in ("empty", "hello"):
            samples = {"Nox": [], "c": []}
            for l in samples:
                run_timed([str(self.bin / f"{kernel}-{l}")])
            for t in range(trials):
                order = ["Nox", "c"] if t % 2 == 0 else ["c", "Nox"]
                for l in order:
                    wall, _, _ = run_timed([str(self.bin / f"{kernel}-{l}")])
                    samples[l].append(round(wall * 1e6, 1))
            results[kernel] = {l: stats(samples[l]) for l in samples}
            results[kernel]["ratio_nix_c"] = (
                results[kernel]["Nox"]["median"] /
                results[kernel]["c"]["median"])
            print(kernel, "startup us Nox",
                  round(results[kernel]["Nox"]["median"], 1), "c",
                  round(results[kernel]["c"]["median"], 1), flush=True)
        self.data["startup_us"] = results

    def sizes(self):
        results = {}
        for kernel in KERNELS + ["hello", "empty"]:
            results[kernel] = {}
            for lang in ("Nox", "c"):
                path = self.bin / f"{kernel}-{lang}"
                stripped = self.out / f"{kernel}-{lang}.stripped"
                shutil.copy(path, stripped)
                subprocess.run(["strip", str(stripped)], check=True)
                ldd = subprocess.check_output(["ldd", str(path)], text=True)
                deps = [l.strip().split(" (")[0] for l in ldd.splitlines()
                        if "=>" in l]
                results[kernel][lang] = {
                    "bytes": path.stat().st_size,
                    "stripped_bytes": stripped.stat().st_size,
                    "deps": deps,
                }
            print(kernel, "size Nox", results[kernel]["Nox"]["bytes"],
                  "c", results[kernel]["c"]["bytes"], flush=True)
        self.data["sizes"] = results

    def compile_one(self, argv, cwd=ROOT):
        wall, rss, _ = run_timed(argv, cwd=str(cwd))
        return wall, rss

    def compile_axis(self):
        reps = 2 if self.quick else 5
        results = {"kernels": {}}
        for kernel in KERNELS + ["hello"]:
            entry = {}
            commands = {
                "nix_O2": lambda o: [str(ROOT / "nxc-self"), "build",
                                      str(self.nix_src(kernel)), "-O2",
                                      "-o", str(o)],
                "clang_O2": lambda o: ["clang", "-O2",
                                       str(SRC / f"{kernel}.c"),
                                       "-o", str(o)],
                "clang_O0": lambda o: ["clang", "-O0",
                                       str(SRC / f"{kernel}.c"),
                                       "-o", str(o)],
                "gcc_O2": lambda o: ["gcc", "-O2",
                                     str(SRC / f"{kernel}.c"),
                                     "-o", str(o)],
            }
            for label, make in commands.items():
                walls, rsss = [], []
                for i in range(reps):
                    out = self.out / f"compile-{kernel}-{label}-{i}"
                    out.unlink(missing_ok=True)
                    wall, rss = self.compile_one(make(out))
                    walls.append(round(wall * 1000, 2))
                    rsss.append(rss)
                    out.unlink(missing_ok=True)
                entry[label] = {"wall_ms": stats(walls),
                                "rss_kib": stats(rsss)}
            results["kernels"][kernel] = entry
            print("compile", kernel,
                  {l: round(entry[l]["wall_ms"]["median"], 1)
                   for l in entry}, flush=True)
        # Compiler self-build phases (Nox only) + dense input.
        phases = {}
        dense = self.out / "dense900.nx"
        dense.write_text("".join(
            f"function dt{i}(x:int):int{{let a=x+{i % 97};let b=a*2;"
            f"if b>{i % 89} {{return b;}} return a;}}\n"
            for i in range(11838)) + "print(dt0(1));\n")
        jobs = {
            "self_check": lambda o: [str(ROOT / "nxc-self"), "check",
                                     "compiler.nx"],
            "self_ir": lambda o: [str(ROOT / "nxc-self"), "ir",
                                  "compiler.nx"],
            "self_obj": lambda o: [str(ROOT / "nxc-self"), "obj",
                                   "compiler.nx", "-o", str(o)],
            "dense900_check": lambda o: [str(ROOT / "nxc-self"), "check",
                                         str(dense)],
            "dense900_obj": lambda o: [str(ROOT / "nxc-self"), "obj",
                                       str(dense), "-o", str(o)],
            "seed_c_clang_O2": lambda o: ["clang", "-O2", "-std=c17", "-c",
                                          "src/nix.c", "-o", str(o)],
            "seed_c_gcc_O2": lambda o: ["gcc", "-O2", "-std=c17", "-c",
                                        "src/nix.c", "-o", str(o)],
        }
        for label, make in jobs.items():
            walls, rsss = [], []
            for i in range(2 if self.quick else 3):
                out = self.out / f"phase-{label}-{i}.o"
                out.unlink(missing_ok=True)
                wall, rss = self.compile_one(make(out))
                walls.append(round(wall * 1000, 2))
                rsss.append(rss)
                out.unlink(missing_ok=True)
            phases[label] = {"wall_ms": stats(walls), "rss_kib": stats(rsss)}
            print("phase", label,
                  round(phases[label]["wall_ms"]["median"], 1), "ms",
                  round(phases[label]["rss_kib"]["median"] / 1024, 1),
                  "MiB", flush=True)
        results["phases"] = phases
        results["dense900_bytes"] = dense.stat().st_size
        results["compiler_nx_bytes"] = sum(
            p.stat().st_size for p in (ROOT / "bootstrap").glob("*.nx"))
        self.data["compile"] = results

    def main(self):
        self.build_all()
        self.verify()
        self.runtime()
        self.startup()
        self.sizes()
        self.compile_axis()
        self.data["load"]["end"] = os.getloadavg()
        path = self.out / "results.json"
        path.write_text(json.dumps(self.data, indent=1))
        print("wrote", path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=15)
    parser.add_argument("--out", default="/tmp/nix-measure")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    Measure(out, args.trials, args.quick).main()
