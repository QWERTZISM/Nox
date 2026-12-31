#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bench regression gate: save / compare / run (item 9, P1).

Adopts the Blood-matrix rows "bench statistical harness
compare/save/twin" and "bench compare/save verb" in the form this
tree can support today, reusing the item-4 corpus/runner method
(medians, checksum-gated, interleaved rotating runs, load recorded,
contention-labelled; see evidence/item4-benchmark/run_item4.py).
No Blood code or text is copied.

What it does
------------
  save     Build every corpus program, run it repeatedly, and write a
           baseline JSON: per-program median/min/MAD ms, binary bytes
           (+sha256), compile-ms median, output checksum (sha256 of
           stripped stdout + the output itself), exit code, source
           sha256, host / load / session label, compiler version and
           sha256. Binaries are kept next to the baseline
           (<baseline>.bin/) unless --no-keep-binaries, so a later
           compare can run the *twin* (baseline binary vs current
           binary) interleaved in the same session.
  compare  Rebuild + rerun the corpus and gate against a baseline:
           checksum or exit-code mismatch = FAIL; median regression
           beyond --threshold (default 5%) = FAIL, but only when the
           absolute delta also clears a noise floor
           max(--noise-ms, --mad-factor * combined MAD), so sub-ms
           jitter on tiny programs cannot fail the gate. With twin
           binaries present the verdict ratio is the median of paired
           current/baseline ratios from interleaved alternating runs
           (drift cancels); without them it is current-median /
           saved-median and the receipt labels that weaker method.
           Binary-size and compile-time deltas are reported and WARN
           past their thresholds; they only FAIL with
           --gate-size / --gate-compile. Missing or extra programs
           FAIL (corpus drift) unless --allow-missing.
  run      Measure only; no baseline, no verdict. Still writes a
           receipt.

Every mode writes a receipt (JSON + Markdown) under evidence/
(default <tree>/evidence/item9-bench/, --evidence-dir to move,
--no-receipt to skip). Exit codes: 0 pass/measured, 1 gate failure
(regression, checksum, build failure, corpus drift), 2 usage/tool
error. No telemetry, nothing leaves the machine.

Partial, labelled (not silently absent):
  * Hardware counters: NOT implemented. Timing is wall-clock of the
    whole process (fork/exec to exit, output captured), RSS from
    wait4. The receipt records hw_counters: "not implemented".
  * `nx bench` verb: NOT wired. The verb would live in ./nx (the
    Python project tool), which this change does not own, and
    bootstrap/commands.nx is the compiled nxc driver -- a bench verb
    there would need a driver rebuild and does not belong in the
    compiler. Wiring, when ./nx is in scope, is one subparser that
    forwards argv to this file's main(), e.g.
        nx bench save|compare|run --corpus DIR [--baseline FILE]
    Until then the supported entry point is this script directly.
  * profile asm/prove (P2, adapt): --asm records emitted-assembly
    bytes+sha256 per program (a deterministic codegen fingerprint
    alongside size); "prove" mode is NOT implemented and the receipt
    says so. std/testing_bench.nx (in-language bench) is untouched.

Corpus: --corpus takes one or more paths. A directory is scanned
recursively for *.nx (name = relative path without .nx, so the
item-4 layout corpus/compute/nix/fib.nx is "compute/nix/fib"); a
.nx file is one program; a .json manifest is
{"programs": [{"name": ..., "source": ...}, ...]} with sources
relative to the manifest. --only GLOB (repeatable, comma-separated)
filters program names, which is how a subset is selected.

Coordinator use for the item-9 42-program subset (item-4 corpus:
42 kernels + hello; point at the corpus root, .c files are ignored,
the std/ symlinks in each Nox/ dir resolve std imports):

  python3 tools/bench_gate.py save \\
      --corpus ../evidence/item4-benchmark/corpus \\
      --baseline evidence/item9-bench/baseline-42.json \\
      --session item9-42-baseline
  # ... compiler change ...
  python3 tools/bench_gate.py compare \\
      --corpus ../evidence/item4-benchmark/corpus \\
      --baseline evidence/item9-bench/baseline-42.json \\
      --session item9-42-after --threshold 0.05

Runs per program default to the item-4 policy (15 when the verify
run is <25 ms, else 9; --runs overrides), compile time is the
median of 3 builds (--compile-runs). --cpu N pins runs to one CPU
(item 4 used CPU 2); default is unpinned and labelled as such.
Load average is recorded before/after every program; a program or
session with 1-minute load > 2 is labelled contended -- numbers
from a contended session are evidence of direction, not a quiet-
host claim, and a contended compare that fails should be rerun
before it is believed.
"""
import argparse
import fnmatch
import hashlib
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCHEMA = 1
TREE = Path(__file__).resolve().parent.parent


# ---------- small helpers (pure; unit-tested) ----------

def median(xs):
    return statistics.median(xs) if xs else None


def mad(xs):
    """Median absolute deviation; 0.0 for <2 samples."""
    if len(xs) < 2:
        return 0.0
    m = statistics.median(xs)
    return statistics.median([abs(x - m) for x in xs])


def checksum_of(output):
    return hashlib.sha256(output.strip().encode()).hexdigest()


def contention_label(load1):
    return "contended" if load1 > 2.0 else "low-load"


def evaluate(base, cur, paired_ratios=None, paired_deltas=None,
             threshold=0.05,
             noise_ms=0.5, mad_factor=3.0,
             size_threshold=0.05, compile_threshold=0.20,
             gate_size=False, gate_compile=False):
    """Verdict for one program. base/cur are baseline/current entries.

    Returns dict(status=pass|warn|fail, reasons=[...], ratio,
    delta_ms, noise_floor_ms, method, size_ratio, compile_ratio).
    Checksum/exit mismatch fails regardless of timing. A timing
    regression fails only if ratio > 1+threshold AND delta clears
    the noise floor; a ratio past threshold inside the floor is a
    warn ("within noise"), never a silent pass.
    """
    reasons = []
    status = "pass"
    if cur.get("error"):
        return {"status": "fail", "reasons": [f"build/run error: {cur['error']}"],
                "ratio": None, "delta_ms": None, "noise_floor_ms": None,
                "method": "none", "size_ratio": None, "compile_ratio": None}
    if base.get("checksum_sha256") != cur.get("checksum_sha256"):
        status = "fail"
        reasons.append(
            f"checksum mismatch: baseline output {base.get('output')!r} "
            f"vs current {cur.get('output')!r}")
    if base.get("exit_code") != cur.get("exit_code"):
        status = "fail"
        reasons.append(f"exit code {base.get('exit_code')} -> {cur.get('exit_code')}")
    if cur.get("run_checksum_mismatch"):
        status = "fail"
        reasons.append("output changed between runs of the current binary")

    b_med, c_med = base.get("median_ms"), cur.get("median_ms")
    ratio = delta = floor = None
    method = "saved-median"
    if b_med and c_med:
        delta = c_med - b_med
        if paired_ratios:
            ratio = median(paired_ratios)
            method = "twin-paired"
            if paired_deltas:
                # Noise guard uses the paired delta, not saved-vs-
                # current medians: the saved median came from another
                # session and must not veto a same-session twin ratio.
                delta = median(paired_deltas)
        else:
            ratio = c_med / b_med
        combined_mad = math.hypot(base.get("mad_ms") or 0.0,
                                  cur.get("mad_ms") or 0.0)
        floor = max(noise_ms, mad_factor * combined_mad)
        if ratio > 1.0 + threshold:
            if delta > floor:
                status = "fail"
                reasons.append(
                    f"regression: ratio {ratio:.3f} > {1.0 + threshold:.3f} "
                    f"({method}; saved median {b_med:.2f} ms, current median "
                    f"{c_med:.2f} ms, delta {delta:.2f} ms > noise floor "
                    f"{floor:.2f} ms)")
            else:
                if status == "pass":
                    status = "warn"
                reasons.append(
                    f"ratio {ratio:.3f} past threshold but delta "
                    f"{delta:.2f} ms within noise floor {floor:.2f} ms ({method})")
        elif ratio < 1.0 - threshold and -delta > floor:
            reasons.append(
                f"improvement: ratio {ratio:.3f} ({method}; saved median "
                f"{b_med:.2f} ms, current median {c_med:.2f} ms)")

    size_ratio = compile_ratio = None
    if base.get("binary_bytes") and cur.get("binary_bytes"):
        size_ratio = cur["binary_bytes"] / base["binary_bytes"]
        if size_ratio > 1.0 + size_threshold:
            if gate_size:
                status = "fail"
            elif status == "pass":
                status = "warn"
            reasons.append(
                f"binary size {base['binary_bytes']} -> {cur['binary_bytes']} B "
                f"(ratio {size_ratio:.3f})")
    if base.get("compile_ms_median") and cur.get("compile_ms_median"):
        compile_ratio = cur["compile_ms_median"] / base["compile_ms_median"]
        if compile_ratio > 1.0 + compile_threshold:
            if gate_compile:
                status = "fail"
            elif status == "pass":
                status = "warn"
            reasons.append(
                f"compile time {base['compile_ms_median']:.1f} -> "
                f"{cur['compile_ms_median']:.1f} ms (ratio {compile_ratio:.3f})")
    return {"status": status, "reasons": reasons, "ratio": ratio,
            "delta_ms": delta, "noise_floor_ms": floor, "method": method,
            "size_ratio": size_ratio, "compile_ratio": compile_ratio}


# ---------- corpus ----------

def resolve_corpus(paths, only):
    """-> list of (name, source Path), sorted, de-duplicated by name."""
    programs = {}
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for src in sorted(p.rglob("*.nx")):
                # Skip std symlinks/dirs pulled in for imports: a
                # corpus program is never under a std/ directory.
                if "std" in src.relative_to(p).parts[:-1]:
                    continue
                name = str(src.relative_to(p).with_suffix(""))
                programs.setdefault(name, src)
        elif p.suffix == ".json":
            manifest = json.loads(p.read_text())
            for entry in manifest["programs"]:
                programs.setdefault(entry["name"], p.parent / entry["source"])
        elif p.suffix == ".nx":
            programs.setdefault(p.stem, p)
        else:
            raise ValueError(f"corpus path is not a dir, .nx or .json manifest: {p}")
    if only:
        globs = [g for chunk in only for g in chunk.split(",") if g]
        programs = {n: s for n, s in programs.items()
                    if any(fnmatch.fnmatch(n, g) for g in globs)}
    return sorted(programs.items())


# ---------- build + run ----------

def run_once(path, cpu=None, timeout=60.0):
    """fork/exec like item 4: wall ms, RSS MiB, stdout, exit code."""
    r, w = os.pipe()
    t0 = time.perf_counter()
    pid = os.fork()
    if pid == 0:
        try:
            if cpu is not None:
                os.sched_setaffinity(0, {cpu})
            os.dup2(w, 1)
            os.close(r); os.close(w)
            dn = os.open("/dev/null", os.O_WRONLY)
            os.dup2(dn, 2)
            os.execv(str(path), [str(path)])
        except BaseException:
            os._exit(127)
    os.close(w)
    out = b""
    os.set_blocking(r, False)
    status = ru = None
    deadline = t0 + timeout
    while True:
        try:
            chunk = os.read(r, 65536)
            if chunk:
                out += chunk
        except BlockingIOError:
            pass
        done, st, rsrc = os.wait4(pid, os.WNOHANG)
        if done:
            status, ru = st, rsrc
            # drain whatever is left
            try:
                while True:
                    chunk = os.read(r, 65536)
                    if not chunk:
                        break
                    out += chunk
            except BlockingIOError:
                pass
            break
        if time.perf_counter() > deadline:
            os.kill(pid, 9)
            _, status, ru = os.wait4(pid, 0)
            os.close(r)
            return (timeout * 1000.0, ru.ru_maxrss / 1024.0,
                    out.decode(errors="replace").strip(), -9)
        time.sleep(0.0005)
    os.close(r)
    return ((time.perf_counter() - t0) * 1000.0, ru.ru_maxrss / 1024.0,
            out.decode(errors="replace").strip(),
            os.waitstatus_to_exitcode(status))


def build(compiler, src, out, opt, compile_runs):
    """-> (compile_ms_runs, error). Last build's binary stays at out."""
    times = []
    for _ in range(compile_runs):
        if os.path.exists(out):
            os.remove(out)
        t0 = time.perf_counter()
        p = subprocess.run([str(compiler), "build", str(src), "-o", str(out),
                            f"-O{opt}"], capture_output=True, text=True)
        times.append((time.perf_counter() - t0) * 1000.0)
        if p.returncode != 0 or not os.path.exists(out):
            return times, (p.stdout + p.stderr)[-1500:]
    return times, ""


def measure(name, src, compiler, bindir, args, twin_bin=None):
    """Build + run one program. Returns (entry, paired_ratios|None)."""
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name)
    out = Path(bindir) / safe
    load_before = os.getloadavg()
    entry = {"source": str(src),
             "source_sha256": hashlib.sha256(Path(src).read_bytes()).hexdigest(),
             "load_before": [round(x, 2) for x in load_before]}
    compile_ms, err = build(compiler, src, out, args.opt, args.compile_runs)
    entry["compile_ms_runs"] = [round(t, 1) for t in compile_ms]
    entry["compile_ms_median"] = round(median(compile_ms), 1) if compile_ms else None
    if err:
        entry["error"] = err
        entry["load_after"] = [round(x, 2) for x in os.getloadavg()]
        return entry, None
    entry["binary_bytes"] = out.stat().st_size
    entry["binary_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    if args.asm:
        asm_path = Path(bindir) / (safe + ".s")
        p = subprocess.run([str(compiler), "asm", str(src), "-o", str(asm_path),
                            f"-O{args.opt}"], capture_output=True, text=True)
        if p.returncode == 0 and asm_path.exists():
            entry["asm_bytes"] = asm_path.stat().st_size
            entry["asm_sha256"] = hashlib.sha256(asm_path.read_bytes()).hexdigest()
        else:
            entry["asm_error"] = (p.stdout + p.stderr)[-500:]

    v_ms, _, v_out, v_code = run_once(out, args.cpu, args.timeout)
    entry["output"] = v_out[:200]
    entry["checksum_sha256"] = checksum_of(v_out)
    entry["exit_code"] = v_code
    runs = args.runs if args.runs else (15 if v_ms < 25 else 9)
    entry["runs_planned"] = runs

    cur_ms, rss, paired, paired_deltas = [], [], [], []
    mismatch = False
    for i in range(runs):
        # Interleave current and twin, alternating who goes first,
        # so slow drift hits both sides of each pair (item-4 method).
        order = ["cur", "twin"] if i % 2 == 0 else ["twin", "cur"]
        pair = {}
        for side in order:
            if side == "twin" and twin_bin is None:
                continue
            ms, r, o, code = run_once(out if side == "cur" else twin_bin,
                                      args.cpu, args.timeout)
            pair[side] = ms
            if side == "cur":
                cur_ms.append(ms); rss.append(r)
                if checksum_of(o) != entry["checksum_sha256"] or code != v_code:
                    mismatch = True
        if twin_bin is not None and pair.get("twin"):
            paired.append(pair["cur"] / pair["twin"])
            paired_deltas.append(pair["cur"] - pair["twin"])
    entry["runs_ms"] = [round(t, 2) for t in cur_ms]
    entry["median_ms"] = round(median(cur_ms), 2)
    entry["min_ms"] = round(min(cur_ms), 2)
    entry["mad_ms"] = round(mad(cur_ms), 3)
    entry["rss_median_mib"] = round(median(rss), 1)
    entry["run_checksum_mismatch"] = mismatch
    load_after = os.getloadavg()
    entry["load_after"] = [round(x, 2) for x in load_after]
    entry["contended"] = max(load_before[0], load_after[0]) > 2.0
    return entry, ((paired, paired_deltas) if paired else None)


# ---------- receipts / baseline ----------

def host_info(compiler, session):
    try:
        version = subprocess.run([str(compiler), "--version"],
                                 capture_output=True, text=True).stdout.strip()
    except OSError:
        version = ""
    return {
        "session": session,
        "hostname": platform.node(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "nproc": os.cpu_count(),
        "load_start": [round(x, 2) for x in os.getloadavg()],
        "compiler": str(compiler),
        "compiler_version": version,
        "compiler_sha256": (hashlib.sha256(Path(compiler).read_bytes()).hexdigest()
                            if Path(compiler).exists() else None),
        "hw_counters": "not implemented (partial): wall-clock + RSS only",
        "prove_mode": "not implemented (partial)",
        "nx_bench_verb": "not wired (partial): run tools/bench_gate.py directly",
        "telemetry": "none",
    }


def write_receipt(args, mode, session, payload, verdicts):
    if args.no_receipt:
        return None
    evdir = Path(args.evidence_dir) if args.evidence_dir else TREE / "evidence" / "item9-bench"
    evdir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = evdir / f"bench-{mode}-{stamp}-{session}"
    receipt = {"schema": SCHEMA, "kind": "nix-bench-receipt", "mode": mode,
               "created": time.strftime("%Y-%m-%d %H:%M:%S %Z"), **payload,
               "verdicts": verdicts}
    base.with_suffix(".json").write_text(json.dumps(receipt, indent=1) + "\n")
    lines = [f"# bench {mode} receipt — session {session}",
             f"created {receipt['created']}; contention: {payload.get('contention')}; "
             f"compiler {payload['host']['compiler_version']}",
             f"hw counters: not implemented (partial); prove: not implemented (partial); "
             f"nx bench verb: not wired (partial)", ""]
    for name in sorted(payload["programs"]):
        e = payload["programs"][name]
        v = verdicts.get(name, {})
        if e.get("error"):
            lines.append(f"- {name}: ERROR {e['error'][:200]}")
        else:
            lines.append(
                f"- {name}: {v.get('status', 'measured')} median {e['median_ms']} ms "
                f"(min {e['min_ms']}, MAD {e['mad_ms']}, {e['runs_planned']} runs), "
                f"binary {e['binary_bytes']} B, compile {e['compile_ms_median']} ms, "
                f"checksum {e['checksum_sha256'][:12]} output {e['output']!r}"
                + (" CONTENDED" if e.get("contended") else ""))
        for reason in v.get("reasons", []):
            lines.append(f"  - {reason}")
    if payload.get("overall"):
        lines += ["", f"overall: **{payload['overall']}**"]
    base.with_suffix(".md").write_text("\n".join(lines) + "\n")
    return base.with_suffix(".json")


# ---------- main ----------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["save", "compare", "run"])
    ap.add_argument("--corpus", nargs="+", required=True,
                    help="dir(s) scanned for *.nx, .nx file(s), or .json manifest(s)")
    ap.add_argument("--only", action="append", default=[],
                    help="glob(s) over program names, comma-separated, repeatable")
    ap.add_argument("--baseline", help="baseline JSON (required for save/compare)")
    ap.add_argument("--compiler", default=str(TREE / "nxc-self"))
    ap.add_argument("--opt", type=int, default=2, choices=[0, 2])
    ap.add_argument("--runs", type=int, default=0,
                    help="runs per program (0 = item-4 policy: 15 if verify <25ms else 9)")
    ap.add_argument("--compile-runs", type=int, default=3)
    ap.add_argument("--cpu", type=int, default=None, help="pin runs to this CPU")
    ap.add_argument("--timeout", type=float, default=60.0, help="per-run timeout, seconds")
    ap.add_argument("--threshold", type=float, default=0.05,
                    help="median regression threshold as a fraction (default 0.05)")
    ap.add_argument("--noise-ms", type=float, default=0.5,
                    help="absolute noise floor in ms (default 0.5)")
    ap.add_argument("--mad-factor", type=float, default=3.0)
    ap.add_argument("--size-threshold", type=float, default=0.05)
    ap.add_argument("--compile-threshold", type=float, default=0.20)
    ap.add_argument("--gate-size", action="store_true", help="size regression fails")
    ap.add_argument("--gate-compile", action="store_true", help="compile regression fails")
    ap.add_argument("--asm", action="store_true",
                    help="also record emitted-asm bytes+sha256 (profile-asm adapt)")
    ap.add_argument("--no-keep-binaries", action="store_true",
                    help="save: do not keep twin binaries next to the baseline")
    ap.add_argument("--no-twin", action="store_true",
                    help="compare: ignore kept baseline binaries, use saved medians")
    ap.add_argument("--allow-missing", action="store_true",
                    help="compare: missing/extra programs warn instead of fail")
    ap.add_argument("--session", default=os.environ.get("BENCH_SESSION", ""),
                    help="session label recorded in baseline/receipt")
    ap.add_argument("--evidence-dir", default=None)
    ap.add_argument("--no-receipt", action="store_true")
    args = ap.parse_args(argv)

    if args.mode in ("save", "compare") and not args.baseline:
        ap.error(f"{args.mode} requires --baseline")
    compiler = Path(args.compiler)
    if not compiler.exists():
        print(f"compiler not found: {compiler}", file=sys.stderr)
        return 2
    session = re.sub(r"[^A-Za-z0-9_.-]+", "-",
                     args.session or time.strftime("s%Y%m%d-%H%M%S"))
    try:
        corpus = resolve_corpus(args.corpus, args.only)
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as e:
        print(f"corpus error: {e}", file=sys.stderr)
        return 2
    if not corpus:
        print("corpus is empty after --only filtering", file=sys.stderr)
        return 2

    baseline = None
    twin_dir = None
    if args.mode == "compare":
        try:
            baseline = json.loads(Path(args.baseline).read_text())
        except (OSError, json.JSONDecodeError) as e:
            print(f"cannot read baseline: {e}", file=sys.stderr)
            return 2
        if baseline.get("kind") != "nix-bench-baseline":
            print("baseline is not a nix-bench-baseline file", file=sys.stderr)
            return 2
        cand = Path(str(args.baseline) + ".bin")
        if cand.is_dir() and not args.no_twin:
            twin_dir = cand

    host = host_info(compiler, session)
    programs, verdicts = {}, {}
    with tempfile.TemporaryDirectory(prefix="nix-bench-") as td:
        for name, src in corpus:
            twin_bin = None
            if twin_dir is not None and name in baseline["programs"]:
                cand = twin_dir / re.sub(r"[^A-Za-z0-9_.-]+", "_", name)
                want = baseline["programs"][name].get("binary_sha256")
                if cand.exists() and want and \
                        hashlib.sha256(cand.read_bytes()).hexdigest() == want:
                    twin_bin = cand
                elif cand.exists():
                    print(f"{name}: twin binary sha256 != baseline record; "
                          f"ignoring twin (saved-median method)", file=sys.stderr)
            entry, paired = measure(name, src, compiler, td, args, twin_bin)
            paired_ratios, paired_deltas = paired if paired else (None, None)
            programs[name] = entry
            if args.mode == "compare" and name in baseline["programs"]:
                verdicts[name] = evaluate(
                    baseline["programs"][name], entry, paired_ratios,
                    paired_deltas=paired_deltas,
                    threshold=args.threshold, noise_ms=args.noise_ms,
                    mad_factor=args.mad_factor,
                    size_threshold=args.size_threshold,
                    compile_threshold=args.compile_threshold,
                    gate_size=args.gate_size, gate_compile=args.gate_compile)
            tag = verdicts.get(name, {}).get("status", "measured")
            if entry.get("error"):
                print(f"{name}: ERROR {entry['error'][:200]}")
            else:
                print(f"{name}: {tag} median {entry['median_ms']} ms "
                      f"binary {entry['binary_bytes']} B "
                      f"compile {entry['compile_ms_median']} ms "
                      f"checksum {entry['checksum_sha256'][:12]}"
                      + (" CONTENDED" if entry.get("contended") else ""))
            for reason in verdicts.get(name, {}).get("reasons", []):
                print(f"  {reason}")
        # Keep binaries for twin compare before the temp dir vanishes.
        if args.mode == "save" and not args.no_keep_binaries and \
                not any(e.get("error") or e.get("run_checksum_mismatch")
                        for e in programs.values()):
            dest = Path(str(args.baseline) + ".bin")
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(td, dest, ignore=shutil.ignore_patterns('*.s'))

    load_end = os.getloadavg()
    contended_any = any(e.get("contended") for e in programs.values())
    payload = {
        "host": host,
        "flags": {"opt": args.opt, "runs": args.runs or "auto(15<25ms else 9)",
                  "compile_runs": args.compile_runs, "cpu": args.cpu,
                  "threshold": args.threshold, "noise_ms": args.noise_ms,
                  "mad_factor": args.mad_factor, "asm": args.asm,
                  "twin": bool(twin_dir)},
        "contention": "contended" if contended_any else "low-load",
        "load_end": [round(x, 2) for x in load_end],
        "programs": programs,
    }

    exit_code = 0
    if args.mode == "save":
        bad = [n for n, e in programs.items()
               if e.get("error") or e.get("run_checksum_mismatch")]
        if bad:
            payload["overall"] = f"FAIL: baseline not written; broken: {', '.join(bad)}"
            exit_code = 1
        else:
            doc = {"schema": SCHEMA, "kind": "nix-bench-baseline",
                   "created": time.strftime("%Y-%m-%d %H:%M:%S %Z"), **payload}
            Path(args.baseline).parent.mkdir(parents=True, exist_ok=True)
            Path(args.baseline).write_text(json.dumps(doc, indent=1) + "\n")
            payload["overall"] = (f"baseline saved: {args.baseline} "
                                  f"({len(programs)} programs, {payload['contention']})")
    elif args.mode == "compare":
        drift = []
        for name in baseline["programs"]:
            if name not in programs:
                drift.append(f"missing from corpus: {name}")
        for name in programs:
            if name not in baseline["programs"]:
                drift.append(f"not in baseline: {name}")
                verdicts.setdefault(name, {"status": "warn" if args.allow_missing else "fail",
                                           "reasons": ["not in baseline"]})
        fails = [n for n, v in verdicts.items() if v["status"] == "fail"]
        warns = [n for n, v in verdicts.items() if v["status"] == "warn"]
        if drift and not args.allow_missing:
            fails.append("<corpus-drift>")
        payload["drift"] = drift
        payload["baseline"] = {"path": args.baseline,
                               "session": baseline.get("host", {}).get("session"),
                               "compiler_version":
                                   baseline.get("host", {}).get("compiler_version"),
                               "contention": baseline.get("contention")}
        payload["overall"] = (
            f"{'FAIL' if fails else 'PASS'}: {len(programs)} programs, "
            f"fail={fails or '[]'} warn={warns or '[]'} drift={drift or '[]'} "
            f"({payload['contention']}, method="
            f"{'twin-paired' if twin_dir else 'saved-median'})")
        exit_code = 1 if fails else 0
    else:  # run
        bad = [n for n, e in programs.items() if e.get("error")]
        payload["overall"] = f"measured {len(programs)} programs ({payload['contention']})" \
            + (f"; errors: {bad}" if bad else "")
        exit_code = 1 if bad else 0

    receipt = write_receipt(args, args.mode, session, payload, verdicts)
    print(payload["overall"])
    if receipt:
        print(f"receipt: {receipt} (+ .md)")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
