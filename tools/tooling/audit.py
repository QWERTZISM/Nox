#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fail-closed audit / verification tooling (Xu-queue tranche D).

Clean-room tooling layer only: no compiler, stdlib or driver change.
Every check is lexical/graph level and labelled as such; nothing here
proves a semantic property of compiled code. The gate is fail-closed:
a missing path, an unparseable file, an unknown check/kill-switch, an
empty file set, or a driver that cannot run is a failure, never a
silent skip. A check can only be turned off by naming it in
--disable / NIX_AUDIT_DISABLE, and disabled checks are printed in
every report so a green run cannot hide them.

Subcommands (also: python3 -m tools.tooling.audit ... from repo root,
or python3 tools/tooling/audit.py ...):
  gate      4.3  run named checks over paths, one verdict
  todo      4.23 TODO/FIXME/stub scan; markers need owner + expiry
  ct        4.22 constant-time labelling audit
  stats     4.8  source/pass stats + optional driver timing;
                 kill switches for tooling checks (driver pass
                 kill switches need a bootstrap change: not claimed)
  fuzz      4.9  seeded differential harness (two driver configs)
  semantics 4.10 SEMANTICS.md rule -> test citation coverage report
  caps      4.20 transitive capability report / --deny-cap denial
  pkg       4.21 package frozen/offline hygiene (nix.toml + nix.lock)
  migrate   4.7  migration hints for fn/main/Rust/Go shapes (hints
                 only; main() is deliberately NOT implemented)
  lint-codes 4.17 lint/vet code registry, gaps and autofix table
  fix       4.17 the two safe autofixes (see lint-codes), --write
  generics  4.18 generic-instantiation count vs the driver cap (512)
  profile   6.2/6.5 named size/speed/debug/PGO profiles: report +
                 kill-switch documentation (driver has no -Os/PGO
                 flags yet; unsupported is reported, never faked)
  diag-golden 4.4 golden corpus for driver --diag-json diagnostics
Global --diag-json: findings as one JSON object per line (4.4).
Exit: 0 clean, 1 findings, 2 usage / fail-closed input error.
"""
import argparse
import datetime
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ("todo", "ct", "migrate", "caps", "pkg", "generics")
CAPS = ("net", "fs", "process", "env", "ffi", "thread", "random")


class FailClosed(Exception):
    """Input that cannot be audited; the gate must not pass."""


def finding(path, line, code, severity, message):
    return dict(file=str(path), line=line, code=code,
                severity=severity, message=message)


def expand(paths, suffix=".nx"):
    """Files/dirs -> sorted file list; missing or empty fails closed."""
    if not paths:
        raise FailClosed("no input paths (empty audit never passes)")
    out = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            raise FailClosed(f"input path does not exist: {raw}")
        if p.is_dir():
            out += sorted(q for q in p.rglob(f"*{suffix}")
                          if "__pycache__" not in q.parts)
        else:
            out.append(p)
    seen, uniq = set(), []
    for p in out:
        if str(p) not in seen:
            seen.add(str(p))
            uniq.append(p)
    if not uniq:
        raise FailClosed(f"no {suffix} files under {paths}")
    return uniq


def read(p):
    try:
        return Path(p).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FailClosed(f"cannot read {p}: {exc}") from exc


def strip_strings(line):
    return re.sub(r'"(?:\\.|[^"\\])*"', '""', line)


# ---------------------------------------------------------------- 4.23
_MARKER = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
_ANNOTATED = re.compile(
    r"\b(TODO|FIXME)\(([A-Za-z0-9_.-]+),\s*expires=(\d{4}-\d{2}-\d{2})\)"
    r"\s*:\s*\S")
_STUB = re.compile(
    r'panic\(\s*"[^"]*\b(not implemented|unimplemented|todo|stub)\b',
    re.IGNORECASE)


def check_todo(paths, today=None):
    """Markers need TODO(owner, expires=YYYY-MM-DD): reason.

    Expired, malformed or unannotated markers and panic-stubs are
    errors; a live annotated marker is info, so debt stays visible.
    """
    today = today or datetime.date.today()
    out = []
    for p in expand(paths):
        for n, line in enumerate(read(p).splitlines(), 1):
            comment = line.split("//", 1)[1] if "//" in line else ""
            for m in _MARKER.finditer(comment):
                a = _ANNOTATED.search(comment)
                if not a:
                    out.append(finding(p, n, "A2301", "error",
                        f"{m.group(1)} without owner/expiry; use "
                        f"{m.group(1)}(owner, expires=YYYY-MM-DD): why"))
                    continue
                try:
                    expiry = datetime.date.fromisoformat(a.group(3))
                except ValueError:
                    out.append(finding(p, n, "A2302", "error",
                                       f"bad expiry date {a.group(3)}"))
                    continue
                if expiry < today:
                    out.append(finding(p, n, "A2303", "error",
                        f"{a.group(1)}({a.group(2)}) expired {expiry}"))
                else:
                    out.append(finding(p, n, "A2304", "info",
                        f"{a.group(1)}({a.group(2)}) expires {expiry}"))
            if _STUB.search(line):
                out.append(finding(p, n, "A2305", "error",
                    "panic stub (not implemented/TODO): implement it "
                    "or gate it behind a labelled error Result"))
    return out


# ---------------------------------------------------------------- 4.22
_CT_CLAIM = re.compile(r"constant[- ]time", re.IGNORECASE)
_CT_QUALIFIER = re.compile(
    r"source[- ]level|not a (machine|constant)|machine-level|"
    r"lengths are (public|not secret)|best-effort|see CRYPTO|"
    r"header for the .*labels", re.IGNORECASE)
_CT_DEF = re.compile(r"function\s+(\w+)\s*\(")
_SECRET = re.compile(
    r"(?:^|_)(token|secret|password|passwd|signature|digest|hmac)"
    r"(?:_|$)")
_CMP = re.compile(r"([A-Za-z_][\w.]*)\s*(==|!=)\s*([A-Za-z_][\w.]*)")


def check_ct(paths):
    """A constant-time claim/definition needs an honest qualifier in
    the same file, and secret-named values must not be compared with
    ==/!= (early-exit). Lexical only: passing proves labelling, not
    machine-level constant time."""
    out = []
    for p in expand(paths):
        text = read(p)
        lines = text.splitlines()
        qualified = bool(_CT_QUALIFIER.search(text))
        for n, line in enumerate(lines, 1):
            if _CT_CLAIM.search(line) and not qualified:
                out.append(finding(p, n, "A2201", "error",
                    "constant-time claim without qualifier (source-"
                    "level? lengths public? not machine-level?)"))
            d = _CT_DEF.search(line)
            if d and not qualified and re.search(
                    r"(?:^|_)ct_|compare_digest", d.group(1)):
                out.append(finding(p, n, "A2202", "error",
                    f"{d.group(1)} defined without a constant-time "
                    "labelling qualifier in this file"))
            code = strip_strings(line.split("//", 1)[0])
            for m in _CMP.finditer(code):
                sides = (m.group(1).rsplit(".", 1)[-1],
                         m.group(3).rsplit(".", 1)[-1])
                if any(_SECRET.search(s) for s in sides) and \
                        not any(s in ("true", "false", "none")
                                for s in sides):
                    out.append(finding(p, n, "A2203", "error",
                        f"secret-named value compared with {m.group(2)}"
                        "; use ct_equal/compare_digest"))
    return out


# ----------------------------------------------------------------- 4.7
# (code, regex, hint) -- diagnostic hints only. In particular the
# main() shapes are pointed at top-level code; no main() entry point
# is implemented or promised here (deferred by owner decision).
MIGRATIONS = (
    ("A0701", re.compile(r"^\s*(?:pub\s+)?fn\s+main\s*\("),
     "Rust fn main(): Nox has no main(); move the body to top level"),
    ("A0702", re.compile(r"^\s*(?:pub\s+)?fn\s+(?!main\b)\w+\s*[(<]"),
     "Rust fn: Nox keyword is `function name(args):type { ... }`"),
    ("A0703", re.compile(r"^\s*func\s+(?:\(\w+\s+\*?\w+\)\s*)?\w+\s*\("),
     "Go func: Nox keyword is `function name(args):type { ... }`"),
    ("A0704", re.compile(r"^\s*func\s+main\s*\("),
     "Go func main(): Nox has no main(); use top-level statements"),
    ("A0705", re.compile(r"^\s*(?:int|void)\s+main\s*\("),
     "C main(): Nox has no main(); use top-level statements, "
     "print(...) needs no entry point"),
    ("A0706", re.compile(r"\bprintln!\s*\("),
     "Rust println!: Nox is print(value);"),
    ("A0707", re.compile(r"\blet\s+mut\s+\w+"),
     "Rust let mut: Nox let bindings are mutable by default; "
     "use const for immutable"),
    ("A0708", re.compile(r"^\s*\w+\s*:="),
     "Go := : Nox is let name = value; (type inferred)"),
    ("A0709", re.compile(r"^\s*package\s+\w+\s*;?\s*$"),
     "Go package clause: Nox uses namespace name; or no clause"),
    ("A0710", re.compile(r'^\s*import\s+"(fmt|os|net/http)"'),
     "Go std import: Nox imports are paths, e.g. "
     'import "std/io.nx"; / import "std/nx/os.nx";'),
    ("A0711", re.compile(r"->\s*(i32|i64|u32|u64|usize|bool|String)\b"),
     "Rust return type: Nox writes function f():long long / :bool / "
     ":String (colon before the type, no ->)"),
    ("A0712", re.compile(r"\bString::from\s*\("),
     "Rust String::from: Nox is String.from(text)"),
    ("A0713", re.compile(r"\bvec!\s*\["),
     "Rust vec!: Nox is a Vector literal / Vector<T>() + append"),
    ("A0714", re.compile(r"\bfmt\.Print"),
     "Go fmt.Print*: Nox is print(value);"),
)


def check_migrate(paths):
    out = []
    for p in expand(paths):
        for n, line in enumerate(read(p).splitlines(), 1):
            code = strip_strings(line.split("//", 1)[0])
            for code_id, rx, hint in MIGRATIONS:
                if rx.search(code):
                    out.append(finding(p, n, code_id, "warning", hint))
    return out


# ---------------------------------------------------------------- 4.20
# Capability inference is by imported module basename + extern/unsafe
# use in the file itself. It is a denial/reporting aid over the
# import graph, not a sandbox: a module that reaches the OS through
# an unlisted seam will be missed, so unknown std imports are
# reported (info) instead of assumed pure.
_CAP_BY_MODULE = {
    "socket": "net", "ssl": "net", "tls": "net", "http_client": "net",
    "http_server": "net", "http_common": "net", "ftplib": "net",
    "smtplib": "net", "web": "net", "grpc": "net", "http2": "net",
    "fs": "fs", "pathlib": "fs", "shutil": "fs", "glob": "fs",
    "tempfile": "fs", "os": "fs", "sqlite3": "fs", "sql": "fs",
    "subprocess": "process", "ctypes": "ffi", "cinterop": "ffi",
    "threading": "thread", "async": "thread", "asyncio": "thread",
    "sync": "thread", "sync_go": "thread", "secrets": "random",
    "crypto_rng": "random", "random": "random",
}
_IMPORT = re.compile(r'import\s+"([^"]+)"\s*;')


def _resolve_import(spec, importer):
    """Resolve an import spec to a path, or None if not on disk."""
    if spec.startswith("pkg:"):
        return None  # vendored package: capability unknown, reported
    cands = []
    if spec.startswith("std/") or spec.startswith("std:"):
        rel = spec[4:].lstrip("/")
        cands += [ROOT / "std" / rel, ROOT / rel]
    cands += [importer.parent / spec, ROOT / spec]
    for c in cands:
        c = Path(os.path.normpath(c))
        if c.is_file():
            return c
    return None


def capability_closure(entry):
    """(caps: {cap: [chain,...]}, files, unknown_imports)."""
    entry = Path(entry)
    if not entry.is_file():
        raise FailClosed(f"entry does not exist: {entry}")
    caps, unknown, seen = {}, [], {}
    stack = [(entry.resolve(), [str(entry)])]
    while stack:
        path, chain = stack.pop()
        if path in seen:
            continue
        seen[path] = chain
        text = read(path)
        base = path.stem
        if base in _CAP_BY_MODULE:
            caps.setdefault(_CAP_BY_MODULE[base], chain)
        if re.search(r"^\s*extern\s+function", text, re.M):
            caps.setdefault("ffi", chain + ["extern declaration"])
        if re.search(r"\bgetenv\s*\(|\benviron\b", text):
            caps.setdefault("env", chain + ["getenv/environ"])
        for spec in _IMPORT.findall(text):
            target = _resolve_import(spec, path)
            if target is None:
                unknown.append((str(path), spec))
            else:
                stack.append((target.resolve(),
                              chain + [f'import "{spec}"']))
    return caps, sorted(str(p) for p in seen), unknown


def check_caps(entries, deny=()):
    bad = [d for d in deny if d not in CAPS]
    if bad:
        raise FailClosed(f"unknown capability {bad}; known: {CAPS}")
    out, report = [], {}
    for entry in entries:
        caps, files, unknown = capability_closure(entry)
        report[str(entry)] = dict(
            capabilities={c: caps[c] for c in sorted(caps)},
            files=len(files),
            unknown_imports=[f"{f}: {s}" for f, s in unknown])
        for cap in deny:
            if cap in caps:
                out.append(finding(entry, 1, "A2001", "error",
                    f"denied capability {cap!r} reachable via "
                    + " -> ".join(caps[cap])))
        for f, spec in unknown:
            out.append(finding(f, 1, "A2002", "info",
                f'import "{spec}" not resolved on disk; its '
                "capabilities are unknown, not assumed pure"))
    return out, report


# ---------------------------------------------------------------- 4.21
_SHA = re.compile(r"^[0-9a-f]{64}$")
_URL = re.compile(r"https?://")


def check_pkg(paths):
    """Frozen/offline hygiene for a project dir (or nix.toml path):
    lockfile present and parseable, root/locked_by recorded, every
    dependency pinned in the lock with version (+ sha256 for
    non-path origins), no floating version specs, no network URLs
    in manifest/lock (offline build must not need the network)."""
    out = []
    for raw in paths:
        p = Path(raw)
        proj = p.parent if p.name == "nix.toml" else p
        manifest, lock = proj / "nix.toml", proj / "nix.lock"
        if not manifest.is_file():
            raise FailClosed(f"no nix.toml in {proj}")
        try:
            data = tomllib.loads(read(manifest))
        except tomllib.TOMLDecodeError as exc:
            out.append(finding(manifest, 1, "A2101", "error",
                               f"nix.toml does not parse: {exc}"))
            continue
        pkg = data.get("package", {})
        for key in ("name", "version"):
            if not pkg.get(key):
                out.append(finding(manifest, 1, "A2102", "error",
                                   f"[package] missing {key}"))
        deps = data.get("dependencies", {})
        for name, spec in deps.items():
            ver = spec.get("version", "") if isinstance(spec, dict) \
                else str(spec)
            if not ver or any(c in ver for c in "*^~<>| "):
                out.append(finding(manifest, 1, "A2103", "error",
                    f"dependency {name} has floating/absent version "
                    f"{ver!r}; frozen builds need an exact pin"))
        for f in (manifest, lock):
            if f.is_file() and _URL.search(read(f)):
                out.append(finding(f, 1, "A2104", "error",
                    "network URL in manifest/lock; offline/frozen "
                    "builds must resolve from path/vendor/cache"))
        if not lock.is_file():
            out.append(finding(lock, 1, "A2105", "error",
                "no nix.lock: not frozen (run the locker, commit it)"))
            continue
        try:
            locked = json.loads(read(lock))
        except json.JSONDecodeError as exc:
            out.append(finding(lock, 1, "A2106", "error",
                               f"nix.lock does not parse: {exc}"))
            continue
        if locked.get("root") != pkg.get("name"):
            out.append(finding(lock, 1, "A2107", "error",
                f"lock root {locked.get('root')!r} != package "
                f"{pkg.get('name')!r} (stale lock)"))
        if not locked.get("locked_by"):
            out.append(finding(lock, 1, "A2108", "error",
                               "lock has no locked_by toolchain"))
        packages = locked.get("packages", {})
        for name in deps:
            if name not in packages:
                out.append(finding(lock, 1, "A2109", "error",
                    f"dependency {name} absent from lock (not frozen)"))
        for name, rec in packages.items():
            if not rec.get("version"):
                out.append(finding(lock, 1, "A2110", "error",
                                   f"locked {name} has no version"))
            origin = str(rec.get("origin", ""))
            if origin and not origin.startswith((".", "/")) \
                    and not _SHA.match(str(rec.get("sha256", ""))):
                out.append(finding(lock, 1, "A2111", "error",
                    f"locked {name} from {origin!r} lacks a sha256 pin"))
    return out


# ---------------------------------------------------------------- 4.10
_RULE_DEF = re.compile(r"\*\*(S\d+\.\d+)\*\*")
_RULE_REF = re.compile(r'"(S\d+\.\d+)"')


def semantics_report(semantics=ROOT / "SEMANTICS.md",
                     tests_dir=ROOT / "tests"):
    """Citation coverage: rules defined vs rules cited by tests.
    A rule can be exercised without citing its id, so 'uncovered'
    means 'no citing test found', labelled as such, not 'untested'.
    Orphan citations (test cites an undefined rule) are errors."""
    if not Path(semantics).is_file() or not Path(tests_dir).is_dir():
        raise FailClosed("SEMANTICS.md or tests/ missing")
    defined = set(_RULE_DEF.findall(read(semantics)))
    cited = {}
    for p in sorted(Path(tests_dir).glob("*.py")):
        for rule in _RULE_REF.findall(read(p)):
            cited.setdefault(rule, []).append(p.name)
    key = lambda r: [int(x) for x in r[1:].split(".")]  # noqa: E731
    covered = sorted(defined & set(cited), key=key)
    uncovered = sorted(defined - set(cited), key=key)
    orphans = sorted(set(cited) - defined, key=key)
    return dict(defined=len(defined), cited=len(covered),
                uncovered=uncovered, orphans=orphans,
                citations={r: sorted(set(cited[r])) for r in covered})


# ----------------------------------------------------------------- 4.9
def fuzz_programs(seed, count):
    """Deterministic small programs in the shared seed/frontend
    subset (bounded ints, no overflow/div-zero by construction, so
    any divergence is a real miscompile/reject difference)."""
    rng = random.Random(seed)
    progs = []
    for i in range(count):
        a, b, c = (rng.randint(-50, 50) for _ in range(3))
        op = rng.choice(["+", "-", "*"])
        cmp_op = rng.choice(["<", ">", "==", "!="])
        n = rng.randint(0, 12)
        progs.append(
            f"let a:int={a};let b:int={b};let c:int={c};"
            f"print(a{op}b);print(a-b*c);"
            f"if a{cmp_op}b {{print(1);}} else {{print(0);}}"
            f"let s:int=0;let i:int=0;"
            f"while i<{n} {{s=s+i*a;i=i+1;}}print(s);"
            f"print(a%7);print(b/3);")
    return progs


def _run_driver(driver, args, src, tmp, tag):
    srcp = Path(tmp) / f"{tag}.nx"
    exe = Path(tmp) / f"{tag}.bin"
    srcp.write_text(src)
    try:
        r = subprocess.run([driver, "build", str(srcp), *args,
                            "-o", str(exe)], capture_output=True,
                           text=True, timeout=60, cwd=ROOT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FailClosed(f"driver {driver} cannot run: {exc}") from exc
    if r.returncode != 0:
        return ("reject", r.returncode, "")
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    return ("run", q.returncode, q.stdout)


def fuzz(seed=1, count=20, left=("./nixc", ["-O0"]),
         right=("./nixc", ["-O2"]), dry_run=False, keep_dir=None):
    progs = fuzz_programs(seed, count)
    corpus = hashlib.sha256("\n".join(progs).encode()).hexdigest()
    if dry_run:
        return dict(seed=seed, count=count, corpus_sha256=corpus,
                    dry_run=True, mismatches=[])
    mismatches = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, src in enumerate(progs):
            a = _run_driver(left[0], left[1], src, tmp, f"l{i}")
            b = _run_driver(right[0], right[1], src, tmp, f"r{i}")
            # Reject stderr wording may differ; class+stdout must not.
            if (a[0], a[2]) != (b[0], b[2]) or \
                    (a[0] == "run" and a[1] != b[1]):
                mismatches.append(dict(index=i, source=src,
                                       left=a, right=b))
                if keep_dir:
                    Path(keep_dir).mkdir(parents=True, exist_ok=True)
                    (Path(keep_dir) /
                     f"fuzz-seed{seed}-{i}.nx").write_text(src)
    return dict(seed=seed, count=count, corpus_sha256=corpus,
                dry_run=False, mismatches=mismatches)


# ----------------------------------------------------------------- 4.8
def disabled_checks(cli_disable):
    """Kill switches: --disable a,b and NIX_AUDIT_DISABLE=a,b.
    Unknown names fail closed (a typo must not look like a pass)."""
    raw = list(cli_disable or [])
    env = os.environ.get("NIX_AUDIT_DISABLE", "")
    raw += [x for x in env.split(",") if x]
    out = set()
    for item in raw:
        out |= {x.strip() for x in item.split(",") if x.strip()}
    bad = out - set(CHECKS)
    if bad:
        raise FailClosed(f"unknown kill switch {sorted(bad)}; "
                         f"known checks: {CHECKS}")
    return out


def source_stats(paths):
    files = expand(paths)
    per, totals = {}, dict(files=0, lines=0, functions=0, imports=0)
    for p in files:
        text = read(p)
        row = dict(lines=text.count("\n") + bool(text),
                   functions=len(re.findall(r"\bfunction\s+\w+", text)),
                   imports=len(_IMPORT.findall(text)))
        per[str(p)] = row
        totals["files"] += 1
        for k in row:
            totals[k] += row[k]
    return dict(totals=totals, per_file=per)


def driver_stats(driver, args, entry):
    """Time one driver build. Honest label: this is wall time of the
    whole driver; per-pass timings/kill switches inside the driver
    do not exist yet and need a bootstrap change (not claimed)."""
    if not Path(entry).is_file():
        raise FailClosed(f"entry does not exist: {entry}")
    with tempfile.TemporaryDirectory() as tmp:
        exe = str(Path(tmp) / "out.bin")
        start = time.monotonic()
        try:
            r = subprocess.run([driver, "build", str(entry), *args,
                                "-o", exe], capture_output=True,
                               text=True, timeout=300, cwd=ROOT)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FailClosed(f"driver {driver} cannot run: {exc}") \
                from exc
        elapsed = time.monotonic() - start
        size = Path(exe).stat().st_size if Path(exe).exists() else 0
    return dict(driver=driver, args=args, entry=str(entry),
                exit=r.returncode, seconds=round(elapsed, 3),
                output_bytes=size,
                stderr_tail=r.stderr.strip()[-300:])


# ---------------------------------------------------------------- 4.17
# Autofix table: only transforms that cannot change meaning on a
# token level are offered. Everything else is listed with the reason
# it needs a human/compiler, which is the gap catalogue.
AUTOFIX = {
    "L001": None, "L003": None, "L005": None, "L006": None,
    "L007": None, "L008": None, "L009": None, "L010": None,
    "L011": None,
    "V501": None, "V502": None, "V602": "x == true -> x",
    "A0702": "fn name( -> function name( (never fn main)",
}
_NO_FIX = ("needs type/scope knowledge or a human decision; "
           "report-only")


def lint_code_registry():
    """Extract L/V codes actually emitted by lint.py/vet.py and
    report numbering gaps (retired/never-assigned codes)."""
    here = Path(__file__).parent
    codes = {}
    for name in ("lint.py", "vet.py"):
        text = read(here / name)
        for code in sorted(set(re.findall(r'"([LV][0-9A-Z]+)"', text))):
            codes[code] = name
    # Lint codes are sequential; vet codes are grouped by hundred
    # (V1xx printf, V2xx unreachable, ...), so gaps only count
    # inside a group, not between groups.
    gaps = []
    groups = {}
    for c in codes:
        if not c[1:].isdigit():
            continue  # VA01/VB01 letter groups
        n = int(c[1:])
        groups.setdefault((c[0], n // 100 if c[0] == "V" else 0),
                          []).append(n)
    for (prefix, _), nums in sorted(groups.items()):
        gaps += [f"{prefix}{n:03d}" for n in
                 range(min(nums), max(nums) + 1) if n not in nums]
    return dict(codes={c: dict(source=codes[c],
                               autofix=AUTOFIX.get(c) or _NO_FIX)
                       for c in sorted(codes)},
                gaps=gaps,
                audit_codes=sorted(
                    set(re.findall(r'"(A\d{4})"', read(Path(__file__))))))


def apply_fixes(text):
    """The two safe autofixes; returns (new_text, applied_count).
    fn main is never rewritten (main() is deferred, not emulated)."""
    n = 0
    def _fn(m):
        nonlocal n
        if m.group(2) == "main":
            return m.group(0)
        n += 1
        return f"{m.group(1)}function {m.group(2)}"
    text = re.sub(r"^(\s*(?:pub\s+)?)fn\s+(\w+)(?=\s*[(<])", _fn,
                  text, flags=re.M)
    text, k = re.subn(r"\b([A-Za-z_][\w.]*)\s*==\s*true\b", r"\1", text)
    return text, n + k


# ---------------------------------------------------------------- 4.18
# Driver cap: bootstrap/frontend_types.nx generic_call() rejects
# with a bare "generic instance limit" once emitted_count >= 512
# (distinct emitted generic *function* instances per compilation).
# This audit estimates distinct instantiations lexically (generic
# types included, imports not followed) so it can over-count; it is
# an early-warning/reporting aid, not the driver's own accounting.
GENERIC_CAP = 512
_GENERIC_DEF = re.compile(
    r"\b(?:function|class|struct|interface|trait|enum)\s+"
    r"([A-Za-z_]\w*)\s*<")
_GENERIC_USE = re.compile(r"\b([A-Z][A-Za-z0-9_]*|[a-z_]\w*)\s*<")
_BUILTIN_GENERICS = {"Vector", "HashMap", "Option", "Result", "Box"}
def _balanced_args(text, start):
    """text[start]=='<'; return (args_text, end_index, max_depth)."""
    depth, i = 0, start
    while i < len(text):
        if text[i] == "<":
            depth += 1
        elif text[i] == ">":
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i, \
                    _nesting(text[start + 1:i])
        elif text[i] in ";\n{}" and depth == 1 and \
                text[i] != "\n":
            return None, i, 0
        i += 1
    return None, i, 0
def _nesting(args):
    depth = best = 0
    for ch in args:
        depth += (ch == "<") - (ch == ">")
        best = max(best, depth)
    return best
def generic_report(paths, cap=GENERIC_CAP):
    files = expand(paths)
    texts = {p: read(p) for p in files}
    defined = set(_BUILTIN_GENERICS)
    type_params = set()
    for text in texts.values():
        defined |= set(_GENERIC_DEF.findall(text))
        for m in re.finditer(
                r"\b(?:function|class|struct|interface|trait|enum)"
                r"\s+\w+\s*<([^>]*)>", text):
            type_params |= {a.strip().split(":")[0].strip()
                            for a in m.group(1).split(",")}
    instances, sites, deepest = {}, {}, 0
    for p, text in texts.items():
        for n, line in enumerate(text.splitlines(), 1):
            code = strip_strings(line.split("//", 1)[0])
            for m in _GENERIC_USE.finditer(code):
                name = m.group(1)
                if name not in defined:
                    continue
                # skip the definition site itself: `function f<T>`
                if re.search(r"\b(?:function|class|struct|interface|"
                             r"trait|enum)\s+$", code[:m.start()]):
                    continue
                args, _end, depth = _balanced_args(
                    code, code.index("<", m.start()))
                if args is None or not re.search(
                        r"[A-Za-z_]", args):
                    continue
                if all(a.strip() in type_params
                       for a in args.split(",")):
                    continue  # template body, e.g. Box<T> in Box<T>
                key = f"{name}<{re.sub(r' ', '', args)}>"
                instances.setdefault(key, []).append(f"{p}:{n}")
                sites[name] = sites.get(name, 0) + 1
                deepest = max(deepest, depth + 1)
    # Diagnostic quality: is the driver's cap message informative?
    diag_gap = None
    driver_src = ROOT / "bootstrap" / "frontend_types.nx"
    if driver_src.is_file():
        src = read(driver_src)
        m = re.search(r'reject\("generic instance limit"\)', src)
        if m:
            diag_gap = ("driver reject is the bare string 'generic "
                        "instance limit': no instance name, count, "
                        "cap value or instantiation site (generic_"
                        "site note is only set later, in instances())")
    return dict(cap=cap, distinct=len(instances),
                total_sites=sum(sites.values()),
                by_name=dict(sorted(sites.items(),
                                    key=lambda kv: -kv[1])),
                deepest_nesting=deepest,
                instances={k: instances[k][:3]
                           for k in sorted(instances)},
                diagnostic_gap=diag_gap,
                note="lexical estimate incl. generic types, imports "
                     "not followed; driver cap counts emitted "
                     "generic function instances per compilation")
def check_generics(paths, cap=GENERIC_CAP):
    report = generic_report(paths, cap)
    out, first = [], str(expand(paths)[0])
    if report["distinct"] > cap:
        out.append(finding(first, 1, "A1801", "error",
            f"{report['distinct']} distinct generic instantiations "
            f"estimated, over the driver cap {cap}: compilation "
            "will reject with 'generic instance limit'"))
    elif report["distinct"] >= cap * 3 // 4:
        out.append(finding(first, 1, "A1802", "warning",
            f"{report['distinct']} distinct generic instantiations "
            f"estimated, >=75% of the driver cap {cap}"))
    if report["deepest_nesting"] >= 4:
        out.append(finding(first, 1, "A1803", "warning",
            f"generic nesting depth {report['deepest_nesting']} "
            "(>=4): each level multiplies emitted instances"))
    if report["diagnostic_gap"]:
        out.append(finding("bootstrap/frontend_types.nx", 1, "A1804",
                           "info", report["diagnostic_gap"]))
    return out
# Named profiles. The driver today offers -O0/-O2/-g/--cpu/--libc/
# --freestanding/--lib only: no -Os size profile (6.2) and no PGO
# (6.5). A driver change is out of this tranche's scope, so this is
# the profile report + kill-switch documentation, labelled as such:
# requesting an unsupported profile fails (exit 1), it is never
# silently mapped to -O2 and called "size"/"pgo".
PROFILES = {
    "debug": dict(want=["-O0", "-g"], kill_switch="NIX_PROFILE=debug",
                  purpose="fast build, debug info"),
    "speed": dict(want=["-O2"], kill_switch="NIX_PROFILE=speed",
                  purpose="optimised build"),
    "size": dict(want=["-Os"], kill_switch="NIX_PROFILE=size",
                 purpose="6.2 named size profile: -Os + strip + "
                         "dead-section GC (none in driver yet)"),
    "pgo-generate": dict(want=["--pgo-generate"],
                         kill_switch="NIX_PGO=generate",
                         purpose="6.5 instrumented build writing "
                                 "profile data (not in driver yet)"),
    "pgo-use": dict(want=["--pgo-use"],
                    kill_switch="NIX_PGO=use:<file> / NIX_PGO=off",
                    purpose="6.5 rebuild using profile data; "
                            "NIX_PGO=off is the kill switch "
                            "(not in driver yet)"),
}
def driver_flags(driver):
    """Flags the driver itself advertises (usage text). Running the
    driver with no args / --help executes the driver, never a target
    program; an unrunnable driver fails closed."""
    out = ""
    for argv in ([driver], [driver, "--help"]):
        try:
            r = subprocess.run(argv, capture_output=True, text=True,
                               timeout=30, cwd=ROOT)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FailClosed(f"driver {driver} cannot run: {exc}") \
                from exc
        out += r.stdout + r.stderr
    flags = sorted(set(re.findall(r"--[a-z][a-z0-9-]*|-O[0-9sz]|-g\b",
                                  out)))
    if not flags:
        raise FailClosed(f"driver {driver} advertises no flags")
    return flags
def profile_report(driver="./nxc-self", name=None):
    flags = driver_flags(driver)
    profiles = {}
    for pname, spec in PROFILES.items():
        missing = [f for f in spec["want"] if f not in flags]
        profiles[pname] = dict(
            want=spec["want"], missing=missing,
            supported=not missing, purpose=spec["purpose"],
            kill_switch=spec["kill_switch"],
            kill_switch_status="documented only: driver does not "
                               "read it yet (bootstrap change)")
    if name is not None and name not in PROFILES:
        raise FailClosed(f"unknown profile {name!r}; "
                         f"known: {sorted(PROFILES)}")
    return dict(driver=driver, driver_flags=flags,
                profiles={name: profiles[name]} if name else profiles,
                label="report/documentation only; no driver flag "
                      "was added or emulated by this tranche")
# Golden corpus for structured diagnostics: exact (line,col,
# severity,message) the driver must emit under --diag-json, plus
# schema validation of every object. File paths are normalised.
# Note the duplicate-variable case: the driver reports line 4 for a
# 2-line file -- captured as-is so fixing it updates this corpus
# deliberately, not silently.
DIAG_GOLDEN = (
    ("ok", "print(1);\n", ()),
    ("type-mismatch", 'let x:int="s";\nprint(x);\n',
     ((1, 14, "error", "type mismatch, expected i32, got string"),)),
    ("undefined", "print(nope);\n",
     ((1, 7, "error", "undefined variable (undeclared captures "
       "must be listed in the capture list)"),)),
    ("missing-operand", "let x:int=;\n",
     ((1, 11, "error", "missing operand"),)),
    ("expected-semicolon", "print(1)\nprint(2);\n",
     ((2, 1, "error", "expected ;"),)),
    ("duplicate", "let x:int=1;\nlet x:int=2;\n",
     ((4, 1, "error", "duplicate variable"),)),
    ("generic-arity",
     "function id<T>(x:T):T {return x;}\nprint(id<int,double>(1));\n",
     ((2, 21, "error", "wrong generic argument count"),)),
    ("const-assign", "const x:int=1;\nx=2;\n",
     ((2, 2, "error", "assignment to const"),)),
)
# nix-diag/1 (Phase 4): schema, char_col and span added;
# file/line/col/severity/message unchanged from the
# unversioned shape.
DIAG_SCHEMA = {"schema": str, "file": str, "line": int,
               "col": int, "char_col": int,
               "severity": str, "message": str, "span": dict}
def diag_golden(driver="./nxc-self"):
    cases, mismatches = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for name, source, expected in DIAG_GOLDEN:
            srcp = Path(tmp) / f"{name}.nx"
            srcp.write_text(source)
            try:
                r = subprocess.run(
                    [driver, "check", str(srcp), "--diag-json"],
                    capture_output=True, text=True, timeout=60,
                    cwd=ROOT)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise FailClosed(f"driver {driver} cannot run: "
                                 f"{exc}") from exc
            got, schema_ok = [], True
            for line in (r.stdout + r.stderr).splitlines():
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    schema_ok = False
                    continue
                if set(obj) != set(DIAG_SCHEMA) or any(
                        not isinstance(obj[k], t)
                        for k, t in DIAG_SCHEMA.items()) or \
                        obj["severity"] not in ("error", "note") or \
                        obj["schema"] != "nix-diag/1" or \
                        set(obj["span"]) != {"start", "end"}:
                    schema_ok = False
                else:
                    got.append((obj["line"], obj["col"],
                                obj["severity"], obj["message"]))
            ok = schema_ok and tuple(got) == expected and \
                r.returncode == (1 if expected else 0)
            cases.append(dict(name=name, ok=ok, exit=r.returncode,
                              got=got, expected=[list(e)
                                                 for e in expected]))
            if not ok:
                mismatches.append(name)
    return dict(driver=driver, cases=cases, mismatches=mismatches,
                schema=sorted(DIAG_SCHEMA))
# ----------------------------------------------------------------- 4.3
def run_gate(paths, checks, disable, deny=()):
    """Fail-closed gate: every requested check runs or is named as
    disabled; unknown check names and empty inputs are errors."""
    unknown = set(checks) - set(CHECKS)
    if unknown:
        raise FailClosed(f"unknown checks {sorted(unknown)}; "
                         f"known: {CHECKS}")
    if not checks:
        raise FailClosed("gate with no checks never passes")
    findings, ran = [], []
    for name in checks:
        if name in disable:
            continue
        ran.append(name)
        if name == "todo":
            findings += check_todo(paths)
        elif name == "ct":
            findings += check_ct(paths)
        elif name == "migrate":
            findings += check_migrate(paths)
        elif name == "caps":
            found, _ = check_caps(paths, deny)
            findings += found
        elif name == "pkg":
            findings += check_pkg(paths)
        elif name == "generics":
            findings += check_generics(paths)
    errors = [f for f in findings if f["severity"] == "error"]
    return dict(ok=not errors, ran=ran,
                disabled=sorted(disable & set(checks)),
                findings=findings,
                counts=dict(errors=len(errors),
                            warnings=sum(f["severity"] == "warning"
                                         for f in findings),
                            info=sum(f["severity"] == "info"
                                     for f in findings)))


def _emit(payload, findings, as_json, diag_json=False):
    if diag_json:
        # nix-diag/1 (Phase 4): driver-shaped diagnostics
        # plus code/source extensions.
        for f in findings:
            print(json.dumps(dict(
                schema="nix-diag/1", file=f["file"],
                line=f["line"], col=1, char_col=1,
                span={"start": 0, "end": 0},
                severity=f["severity"], code=f["code"],
                source="nix-audit", message=f["message"]),
                sort_keys=True))
    elif as_json:
        print(json.dumps(payload, indent=2, sort_keys=True,
                         default=str))
    else:
        for f in findings:
            print(f"{f['file']}:{f['line']}: "
                  f"{f['severity']}[{f['code']}]: {f['message']}")
        summary = {k: v for k, v in payload.items()
                   if k != "findings"}
        print(json.dumps(summary, sort_keys=True, default=str))
    return 1 if any(f["severity"] == "error" for f in findings) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="audit.py", description=__doc__)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--diag-json", action="store_true",
                    help="4.4 findings as JSON Lines diagnostics")
    ap.add_argument("--disable", action="append", default=[],
                    help="kill switch: comma list of checks to skip "
                         "(printed in the report)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("gate", "todo", "ct", "migrate", "pkg",
                 "generics"):
        p = sub.add_parser(name)
        p.add_argument("paths", nargs="+")
        if name == "gate":
            p.add_argument("--checks", default="todo,ct,migrate")
            p.add_argument("--deny-cap", action="append", default=[])
    p = sub.add_parser("caps")
    p.add_argument("paths", nargs="+")
    p.add_argument("--deny-cap", action="append", default=[])
    p = sub.add_parser("stats")
    p.add_argument("paths", nargs="+")
    p.add_argument("--driver")
    p.add_argument("--driver-arg", action="append", default=[])
    p.add_argument("--entry")
    p = sub.add_parser("fuzz")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--count", type=int, default=20)
    p.add_argument("--left", default="./nixc")
    p.add_argument("--left-arg", action="append", default=["-O0"])
    p.add_argument("--right", default="./nixc")
    p.add_argument("--right-arg", action="append", default=["-O2"])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--keep-dir")
    p = sub.add_parser("semantics")
    p.add_argument("--min-cited-pct", type=float, default=0)
    sub.add_parser("lint-codes")
    p = sub.add_parser("profile")
    p.add_argument("--name", choices=sorted(PROFILES))
    p.add_argument("--driver", default="./nxc-self")
    p = sub.add_parser("diag-golden")
    p.add_argument("--driver", default="./nxc-self")
    p = sub.add_parser("fix")
    p.add_argument("paths", nargs="+")
    p.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    try:
        disable = disabled_checks(args.disable)
        if args.cmd == "gate":
            checks = [c for c in args.checks.split(",") if c]
            report = run_gate(args.paths, checks, disable,
                              args.deny_cap)
            return _emit(report, report["findings"], args.json,
                         args.diag_json)
        if args.cmd in ("todo", "ct", "migrate", "pkg",
                        "generics"):
            if args.cmd in disable:
                print(f"disabled: {args.cmd} (kill switch)")
                return 0
            fn = dict(todo=check_todo, ct=check_ct,
                      migrate=check_migrate, pkg=check_pkg,
                      generics=check_generics)[args.cmd]
            findings = fn(args.paths)
            payload = dict(check=args.cmd, disabled=sorted(disable))
            if args.cmd == "generics":
                payload["generics"] = generic_report(args.paths)
            return _emit(payload, findings, args.json,
                         args.diag_json)
        if args.cmd == "caps":
            findings, report = check_caps(args.paths, args.deny_cap)
            return _emit(dict(caps=report, deny=args.deny_cap),
                         findings, args.json, args.diag_json)
        if args.cmd == "stats":
            payload = dict(source=source_stats(args.paths),
                           kill_switches=dict(
                               available=list(CHECKS),
                               disabled=sorted(disable),
                               driver_pass_switches=
                               "not available: needs bootstrap change"))
            if args.driver:
                if not args.entry:
                    raise FailClosed("--driver needs --entry")
                payload["driver"] = driver_stats(
                    args.driver, args.driver_arg, args.entry)
                if payload["driver"]["exit"] != 0:
                    print(json.dumps(payload, indent=2, default=str))
                    return 1
            print(json.dumps(payload, indent=2, sort_keys=True,
                             default=str))
            return 0
        if args.cmd == "fuzz":
            if args.count < 1:
                raise FailClosed("--count must be >= 1")
            report = fuzz(args.seed, args.count,
                          (args.left, args.left_arg),
                          (args.right, args.right_arg),
                          args.dry_run, args.keep_dir)
            print(json.dumps(report, indent=2, sort_keys=True,
                             default=str))
            return 1 if report["mismatches"] else 0
        if args.cmd == "semantics":
            report = semantics_report()
            pct = 100.0 * report["cited"] / max(report["defined"], 1)
            report["cited_pct"] = round(pct, 1)
            print(json.dumps(report, indent=2, sort_keys=True))
            if report["orphans"] or pct < args.min_cited_pct:
                return 1
            return 0
        if args.cmd == "lint-codes":
            print(json.dumps(lint_code_registry(), indent=2,
                             sort_keys=True))
            return 0
        if args.cmd == "profile":
            report = profile_report(args.driver, args.name)
            print(json.dumps(report, indent=2, sort_keys=True))
            if args.name and not report["profiles"][args.name][
                    "supported"]:
                return 1  # requested profile does not exist yet
            return 0
        if args.cmd == "diag-golden":
            report = diag_golden(args.driver)
            print(json.dumps(report, indent=2, sort_keys=True,
                             default=str))
            return 1 if report["mismatches"] else 0
        if args.cmd == "fix":
            total = 0
            for p in expand(args.paths):
                new, n = apply_fixes(read(p))
                total += n
                if n and args.write:
                    Path(p).write_text(new)
                print(f"{p}: {n} fix(es)"
                      + (" written" if n and args.write else
                         " (dry run; --write to apply)" if n else ""))
            return 0
    except FailClosed as exc:
        print(f"audit: FAIL-CLOSED: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
