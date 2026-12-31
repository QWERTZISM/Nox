"""P2 item 5: reference/policy docs, licensing, shipped project+library.

- Docs consistency: required documents exist, cross-links resolve,
  version strings agree with the nx launcher, LICENSE is the full
  MIT text and NOTICE present, SPDX headers on
  core sources.
- LANGUAGE.md examples: every ```Nox block is checked by the real
  driver.
- projects/ta-engine: lock --locked, run golden output, nx test,
  fmt --check, lint clean, doc generation; compute core built with
  --audit-heap must report zero live blocks.
- projects/nixstats: --lib object, static archive and shared
  library, C consumer executed against both with golden output.
- Packaging compression (item 11): a real release.py archive has
  every entry ZIP_DEFLATED, is under 40% of its summed
  uncompressed size, and its .sha256 sidecar matches; the
  release.py self-check rejects stored and incompressible
  archives. (Regression: an item-10 zip made outside release.py
  was stored uncompressed at 15.5 MB.)
"""
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0


def check(condition, why=""):
    global checks
    assert condition, why
    checks += 1


def run(*cmd, cwd=ROOT, ok=True, env=None):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          timeout=120, env=env)
    assert (proc.returncode == 0) == ok, (cmd, proc.returncode,
                                           proc.stdout, proc.stderr)
    return proc


NX = ROOT / "nx"
DRIVER = ROOT / "nxc-self"
VERSION = re.search(r'VERSION = "([^"]+)"', NX.read_text()).group(1)

# ------------------------------------------------------------ documents
DOCS = ["BUILDING.md", "LANGUAGE.md", "COMPATIBILITY.md", "MIGRATION.md",
        "SECURITY.md", "MAINTENANCE.md", "CONTRIBUTING.md",
        "CHANGELOG.md", "LICENSE", "AGENTS.md",
        "NOTICE", "SEMANTICS.md", "README.md", "STRUCTURE.md"]
for name in DOCS:
    check((ROOT / name).is_file() and (ROOT / name).stat().st_size > 200,
          f"missing/short doc {name}")

check("MIT License" in (ROOT / "LICENSE").read_text()
      and "Copyright (c) 2026 Qwert" in (ROOT / "LICENSE").read_text(),
      "LICENSE is not MIT text")
check("MIT License" in (ROOT / "NOTICE").read_text()
      and "LLVM" in (ROOT / "NOTICE").read_text(),
      "NOTICE incomplete")
check(VERSION in (ROOT / "LANGUAGE.md").read_text(),
      "LANGUAGE.md version mismatch")
check("not a stable" in (ROOT / "CHANGELOG.md").read_text()
      and "15/15" in (ROOT / "CHANGELOG.md").read_text(),
      "CHANGELOG verdict missing")
# N60: while the owner-to-fill placeholder remains, the
# release gate must refuse to package (no invented contact);
# once a real channel replaces it, packaging may proceed.
if "Private reporting verified: QWERTZISM/Nox" not in (ROOT / "SECURITY.md").read_text().splitlines():
    with tempfile.TemporaryDirectory() as _tmp:
        _proc = subprocess.run(
            ["python3", str(ROOT / "release.py"),
             "--out", _tmp],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        check(_proc.returncode != 0
              and ("placeholder" in _proc.stderr or "reporting pending" in _proc.stderr),
              "release gate did not reject security placeholder")

# ------------------------------------------- packaging compression
# Item 11 regression: release.py already wrote ZIP_DEFLATED level 9,
# but nothing pinned it, and a zip made outside release.py shipped
# stored at 15.5 MB. Pin the real archive's compression, size ratio
# and sidecar here, and unit-check the release.py self-check guard
# against stored / incompressible / compressible synthetic archives.
# Bound justification: the tree is mostly text; the 0.122.0 dist
# archive measured 0.282 of uncompressed, a stored archive is ~1.0,
# so 0.40 catches stored packaging with headroom for binary assets.
_spec = importlib.util.spec_from_file_location(
    "nix_release_packaging", ROOT / "release.py")
_release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_release)

# Compare Make's effective prerequisites, including targets with multiple rules.
database = run("make", "-np", "-o", ".nix-build-config", "ir-object").stdout
for target in ("nxc", "nxc-hybrid", "nxc-self", "ir-object"):
    check(any(line.startswith(target + ": ") and
              "bootstrap/tiny_backend.inc" in line.split()
              for line in database.splitlines()), target + " misses tiny_backend.inc")

from unittest.mock import patch
with tempfile.TemporaryDirectory() as tmp, patch.object(_release, "ROOT", Path(tmp)):
    root = Path(tmp)
    for name in ("bootstrap/stage2.o.tmp.random", "out.ll", "evidence/private.md",
                 "src/keep.c"):
        file = root / name
        file.parent.mkdir(exist_ok=True)
        file.write_text("test")
    check(_release.sources() == [Path("src/keep.c")], "archive filtering")
    try:
        _release.public_checks(_release.sources(), "test run")
        check(False, "missing reports accepted")
    except SystemExit as exc:
        check("missing reviewed reports" in str(exc))
    for name in _release.REPORTS:
        (root / name).write_text("fixture")
    for code, output in [(1, "true"), (0, "false"), (0, "true")]:
        result = subprocess.CompletedProcess([], code, stdout=output)
        with patch.object(subprocess, "run", return_value=result):
            try:
                _release.public_checks(_release.sources(), "test run")
                check(code == 0 and output == "true", "unverified reporting accepted")
            except SystemExit as exc:
                check((code or output == "false") and "reporting" in str(exc))
check(_release.MAX_ARCHIVE_RATIO <= 0.40,
      f"archive ratio bound loosened: {_release.MAX_ARCHIVE_RATIO}")
with tempfile.TemporaryDirectory() as tmp:
    stored = Path(tmp) / "stored.zip"
    with zipfile.ZipFile(stored, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("a.txt", "hello " * 1000)
    try:
        _release.verify_archive(stored)
        check(False, "stored archive passed verify_archive")
    except SystemExit as exc:
        check("ZIP_DEFLATED" in str(exc),
              f"stored archive rejected for wrong reason: {exc}")
    # Deflated but incompressible payload: ratio guard must fire.
    payload = b"".join(hashlib.sha256(str(i).encode()).digest()
                       for i in range(512))
    bloated = Path(tmp) / "bloated.zip"
    with zipfile.ZipFile(bloated, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as zf:
        zf.writestr("random.bin", payload)
    try:
        _release.verify_archive(bloated)
        check(False, "incompressible archive passed verify_archive")
    except SystemExit as exc:
        check("uncompressed" in str(exc),
              f"incompressible archive rejected wrongly: {exc}")
    good = Path(tmp) / "good.zip"
    with zipfile.ZipFile(good, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as zf:
        zf.writestr("a.txt", "hello " * 1000)
    _entries, _bytes, _uncompressed, _ratio = \
        _release.verify_archive(good)
    check(_entries == 1 and _uncompressed == 6000
          and _bytes == good.stat().st_size and _ratio < 0.40,
          f"verify_archive(good) = {_entries}, {_bytes}, "
          f"{_uncompressed}, {_ratio}")
# Real archive built by release.py itself (development-snapshot flag
# only while the N60 security placeholder remains; the gate above
# already proved packaging without it is refused).
with tempfile.TemporaryDirectory() as tmp:
    _cmd = ["python3", str(ROOT / "release.py"),
            "--gates", "tests/release.py compression regression",
            "--out", tmp]
    _cmd.append("--snapshot")
    run(*_cmd)
    checks += 1
    archive = Path(tmp) / f"Nox-{VERSION}.zip"
    check(archive.is_file(), f"release archive missing: {archive}")
    with zipfile.ZipFile(archive) as zf:
        infos = zf.infolist()
        import posixpath
        names = set(zf.namelist())
        for doc in ("README.md", "docs/verification/README.md",
                    "docs/verification/REPORT.md", "docs/verification/SNAPSHOT.md",
                    f"RELEASE-NOTES-{VERSION}.md"):
            path = "nox/" + doc
            for link in re.findall(r"\]\(([^)#]+)", zf.read(path).decode()):
                if ":" not in link:
                    dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), link))
                    check(dest in names or any(n.startswith(dest + "/") for n in names),
                          f"archive link missing from {doc}: {link}")
    check(len(infos) > 0, "release archive has no entries")
    _bad = [(info.filename, info.compress_type) for info in infos
            if info.compress_type != zipfile.ZIP_DEFLATED]
    check(not _bad,
          f"{len(_bad)} non-deflated entries, first: {_bad[:5]}")
    _uncompressed = sum(info.file_size for info in infos)
    check(_uncompressed > 0, "release archive uncompressed size 0")
    _ratio = archive.stat().st_size / _uncompressed
    check(_ratio < 0.40,
          f"release archive ratio {_ratio:.3f} "
          f"({archive.stat().st_size}/{_uncompressed} bytes) "
          f"is not under 0.40")
    check(_release.verify_archive(archive)[3] == _ratio,
          "release.py self-check ratio disagrees with test")
    sidecar = Path(tmp) / (archive.name + ".sha256")
    check(sidecar.is_file(), f"sidecar missing: {sidecar}")
    _fields = sidecar.read_text().split()
    check(len(_fields) == 2 and _fields[1] == archive.name,
          f"sidecar malformed: {sidecar.read_text()!r}")
    check(_fields[0]
          == hashlib.sha256(archive.read_bytes()).hexdigest(),
          "sidecar digest does not match archive")

# Cross-links between top-level docs resolve.
for name in DOCS:
    if not name.endswith(".md"):
        continue
    for target in re.findall(r"\]\(([^)#]+)\)", (ROOT / name).read_text()):
        if "://" in target:
            continue
        check((ROOT / target).exists(), f"{name} links missing {target}")

# SPDX headers on core sources.
for pat in ["bootstrap/*.nx", "std/*.nx", "std/*.c", "src/*.c",
            "src/*.h", "tools/*.py", "tools/tooling/*.py",
            "std/nx_host/*.inc", "std/web/*.nx", "projects/**/*.nx",
            "projects/**/*.c", "projects/**/*.h"]:
    for path in sorted(ROOT.glob(pat)):
        check("SPDX-License-Identifier: MIT"
              in path.read_text(errors="replace"),
              f"SPDX header missing: {path.relative_to(ROOT)}")

# ------------------------------------------------- LANGUAGE.md examples
blocks = re.findall(r"```Nox\n(.*?)```",
                    (ROOT / "LANGUAGE.md").read_text(), re.S)
check(len(blocks) >= 6, f"only {len(blocks)} LANGUAGE examples")
with tempfile.TemporaryDirectory() as tmp:
    # LANGUAGE examples may import std modules (0.78 async).
    (Path(tmp) / "std").symlink_to(ROOT / "std",
                                   target_is_directory=True)
    for i, block in enumerate(blocks):
        src = Path(tmp) / f"example{i}.nx"
        src.write_text(block)
        run(DRIVER, "check", src)
        checks += 1

# ------------------------------------------------------------ ta-engine
APP = ROOT / "projects" / "ta-engine" / "app"
GOLDEN = "10877\n10660\n8846\n8\n0\n3\n11\n1\n42\n10000\n"
run(NX, "lock", "--locked", cwd=APP)
checks += 1
proc = run(NX, "run", "--locked", cwd=APP)
check(proc.stdout == GOLDEN, f"ta-engine golden mismatch: {proc.stdout!r}")
proc = run(NX, "test", "--locked", cwd=APP)
check("PASS indicators.nx" in proc.stdout, proc.stdout)
run(NX, "fmt", "--check", "main.nx", "src/series.nx",
    "../indicators/main.nx", cwd=APP)
checks += 1
run(NX, "lint", "main.nx", "src/series.nx",
    "../indicators/main.nx", cwd=APP)
checks += 1
proc = run(NX, "doc", "../indicators/main.nx", cwd=APP)
check("ema_step" in proc.stdout and "pinbar_score" in proc.stdout,
      proc.stdout)

# Heap audit of the compute core: stage series.nx beside a std/
# symlink so the driver resolves std imports, rewrite std: imports
# to paths, and drive every allocation path.
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    series = (APP / "src" / "series.nx").read_text()
    series = series.replace('"std:hashmap"', '"std/hashmap.nx"')
    series = series.replace('"std:threads"', '"std/threads.nx"')
    (stage / "audit_main.nx").write_text(series + """
let closes = sample_closes();
print(closes.length());
let reports = Vector<Report>();
reports.push(Report(1, 42));
let last = reports.pop();
print(last.score);
let counts = HashMap<string,int>();
counts.put("long", 8);
print(counts.get_or("long", 0));
print(parallel_checksum());
""")
    os.symlink(ROOT / "std", stage / "std")
    out = stage / "audit_main"
    run(DRIVER, "build", stage / "audit_main.nx", "--audit-heap",
        "-o", out)
    checks += 1
    proc = run(out)
    check(proc.stdout == "12\n42\n8\n10000\n", proc.stdout)
    check("0 live blocks" in proc.stderr,
          f"heap audit not clean: {proc.stderr!r}")

# ------------------------------------------------------------- nixstats
LIB = ROOT / "projects" / "nixstats"
LIB_GOLDEN = "600 8 5.00 4.00\n100.0000\n105.0000\n8 81.0\n"
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    obj = stage / "nixstats.o"
    run(DRIVER, "obj", LIB / "nixstats.nx", "--lib", "-O2", "-o", obj)
    checks += 1
    # Static archive consumer.
    static_dir = stage / "static"
    static_dir.mkdir()
    run("ar", "rcs", static_dir / "libnixstats.a", obj)
    checks += 1
    run("cc", LIB / "consumer.c", "-I", LIB, "-L", static_dir,
        "-lnixstats", "-lm", "-o", static_dir / "consumer")
    checks += 1
    proc = run(static_dir / "consumer")
    check(proc.stdout == LIB_GOLDEN, proc.stdout)
    # Shared library consumer (separate dir so -l cannot pick .a).
    shared_dir = stage / "shared"
    shared_dir.mkdir()
    run("cc", "-shared", obj, "-o", shared_dir / "libnixstats.so")
    checks += 1
    run("cc", LIB / "consumer.c", "-I", LIB, "-L", shared_dir,
        "-lnixstats", f"-Wl,-rpath,{shared_dir}", "-lm",
        "-o", shared_dir / "consumer")
    checks += 1
    proc = run(shared_dir / "consumer")
    check(proc.stdout == LIB_GOLDEN, proc.stdout)
    # Exported symbol set is exactly the documented API.
    proc = run("nm", "-D", "--defined-only",
               shared_dir / "libnixstats.so")
    exported = sorted(re.findall(r" T (mini_nixstats_\w+)", proc.stdout))
    check(len(exported) == 10, f"exports: {exported}")

print(f"release: {checks} PASS")
