#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""nx compile content-hash cache (tranche A).

Direct driver builds (`nxc-self build app.nx -o app`) recompiled the
full transitive import closure every time. `nx compile` caches the
artifact keyed by entry + transitive imports + mode/options +
compiler identity. These checks prove: unchanged hits with
byte-identical output, changed source/import/flags miss, corrupted
entries are rebuilt never delivered, failures and uncacheable
invocations fall through to the driver uncached, and the cached
program keeps top-level print, `function`, and checked arithmetic.
Eviction: size/entry caps (env or flags) with LRU order, a hit
refreshes recency, the just-used entry is never evicted even if
it alone exceeds the byte cap, and invalid cap values disable
that cap with a warning instead of deleting anything.
"""
import hashlib
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NX = str(ROOT / "nx")
DRIVER = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def compile_(tmp, cache, *args):
    return subprocess.run(
        [NX, "compile", "--cache-dir", str(cache), *args],
        capture_output=True, text=True, timeout=120, cwd=tmp)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp, cache = Path(td), Path(td) / "cache"
        (tmp / "sub").mkdir()
        (tmp / "sub" / "inner.nx").write_text(
            "namespace inner;\n"
            "public function value():int {return 40;}\n")
        (tmp / "lib.nx").write_text(
            "namespace lib;\n"
            'import "sub/inner.nx" as inner;\n'
            "public function answer():int {return inner::value()+2;}\n")
        app = tmp / "app.nx"
        app.write_text(
            'import "lib.nx" as lib;\n'
            "function show(n:int):void {print(n);}\n"
            "show(lib::answer());\n")
        out = tmp / "app"

        r = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("first build is a miss", r.returncode == 0
              and r.stderr.startswith("compiled"), r.stderr)
        check("miss output runs (top-level print + function)",
              subprocess.run([str(out)], capture_output=True,
                             text=True).stdout == "42\n")
        check("miss output is executable", os.access(out, os.X_OK))
        first = sha(out)
        direct = subprocess.run([DRIVER, "build", "app.nx", "-o", "direct"],
                                capture_output=True, text=True, cwd=tmp)
        # Item 22: def-level codegen may produce a different
        # binary (lost cross-unit inlining); output must match.
        # --no-defcache keeps the exact driver binary (item22
        # suite proves byte identity there).
        check("cached-path output matches direct driver",
              direct.returncode == 0
              and subprocess.run([str(tmp / "direct")],
                                 capture_output=True,
                                 text=True).stdout == "42\n")

        out.unlink()
        r = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("unchanged rebuild hits", r.returncode == 0
              and r.stderr.startswith("cached"), r.stderr)
        check("hit output byte-identical", sha(out) == first)

        r = compile_(tmp, cache, "build", "app.nx", "-O0", "-o", "app")
        check("changed flags miss", r.returncode == 0
              and r.stderr.startswith("compiled"), r.stderr)
        r = compile_(tmp, cache, "build", "app.nx", "-O0", "-o", "app")
        check("same flags hit again", r.returncode == 0
              and r.stderr.startswith("cached"), r.stderr)

        (tmp / "sub" / "inner.nx").write_text(
            "namespace inner;\n"
            "public function value():int {return 41;}\n")
        r = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("changed transitive import misses", r.returncode == 0
              and r.stderr.startswith("compiled"), r.stderr)
        check("import change reaches output",
              subprocess.run([str(out)], capture_output=True,
                             text=True).stdout == "43\n")
        changed = sha(out)

        app.write_text(
            'import "lib.nx" as lib;\n'
            "print(lib::answer()+1);\n")
        r = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("changed entry source misses", r.returncode == 0
              and r.stderr.startswith("compiled"), r.stderr)
        check("source change reaches output",
              subprocess.run([str(out)], capture_output=True,
                             text=True).stdout == "44\n")
        good = sha(out)
        check("changed output differs", good != changed)

        for artifact in cache.glob("*.out"):
            data = bytearray(artifact.read_bytes())
            data[0] ^= 0xFF
            artifact.write_bytes(bytes(data))
        r = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("corrupted cache entry is rebuilt, not delivered",
              r.returncode == 0 and r.stderr.startswith("compiled")
              and sha(out) == good, r.stderr)

        r = subprocess.run([NX, "compile", "--rebuild", "--cache-dir",
                            str(cache), "build", "app.nx", "-o", "app"],
                           capture_output=True, text=True, cwd=tmp)
        check("--rebuild forces a miss", r.returncode == 0
              and r.stderr.startswith("compiled"), r.stderr)
        # The driver refuses to overwrite an existing output; the
        # cache path replaces atomically (like nx build), while
        # --no-cache keeps the driver's exact behavior.
        r = subprocess.run([NX, "compile", "--no-cache", "build",
                            "app.nx", "-o", "app_nocache"],
                           capture_output=True, text=True, cwd=tmp)
        check("--no-cache passes through silently", r.returncode == 0
              and "cached" not in r.stderr
              and "compiled" not in r.stderr, r.stderr)

        for mode, name in (("obj", "app.o"), ("asm", "app.s")):
            r = compile_(tmp, cache, mode, "app.nx", "-o", name)
            one = sha(tmp / name)
            r2 = compile_(tmp, cache, mode, "app.nx", "-o", name)
            check(f"{mode} mode caches byte-identically",
                  r.stderr.startswith("compiled")
                  and r2.stderr.startswith("cached")
                  and sha(tmp / name) == one,
                  r.stderr + r2.stderr)

        (tmp / "bad.nx").write_text("print(;\n")
        r = compile_(tmp, cache, "build", "bad.nx", "-o", "bad")
        check("failed compile keeps driver diagnostic, uncached",
              r.returncode != 0 and "error" in (r.stdout + r.stderr)
              and not r.stderr.startswith("cached"),
              r.stdout + r.stderr)
        (tmp / "bad.nx").write_text('print("fixed");\n')
        r = compile_(tmp, cache, "build", "bad.nx", "-o", "bad")
        check("fixed source compiles after failure",
              r.returncode == 0 and r.stderr.startswith("compiled"),
              r.stderr)

        (tmp / "missing.nx").write_text('import "nope.nx";\nprint(1);\n')
        r = compile_(tmp, cache, "build", "missing.nx", "-o", "missing")
        check("missing import falls through to driver error",
              r.returncode != 0
              and "unreadable module" in (r.stdout + r.stderr),
              r.stdout + r.stderr)

        (tmp / "a.nx").write_text('import "b.nx";\nprint(1);\n')
        (tmp / "b.nx").write_text('import "a.nx";\nprint(2);\n')
        r = compile_(tmp, cache, "build", "a.nx", "-o", "cyc")
        check("import cycle falls through to driver error",
              r.returncode != 0 and "cycle" in (r.stdout + r.stderr),
              r.stdout + r.stderr)

        r = compile_(tmp, cache, "build", "app.nx", "--bogus", "-o", "app")
        check("unknown option falls through to driver usage",
              r.returncode == 2, f"rc={r.returncode} {r.stderr}")

        (tmp / "trap.nx").write_text(
            "let big=9223372036854775807;\nprint(big+1);\n")
        r = compile_(tmp, cache, "build", "trap.nx", "-o", "trap")
        q = subprocess.run([str(tmp / "trap")], capture_output=True,
                           text=True)
        check("checked arithmetic still panics (exit 101)",
              r.returncode == 0 and q.returncode == 101,
              f"build rc={r.returncode} run rc={q.returncode}")

    # Key identity: compiler bytes and environment are key inputs,
    # so a rebuilt driver or a different cross-linker cannot hit a
    # stale entry. Exercised at unit level; swapping the real
    # driver binary in a gate would be destructive.
    loader = importlib.machinery.SourceFileLoader("nxmod", NX)
    spec = importlib.util.spec_from_loader("nxmod", loader)
    nxmod = importlib.util.module_from_spec(spec)
    loader.exec_module(nxmod)
    modules = [("app.nx", "0" * 64)]
    base = nxmod._compile_key("build", [], "app.nx", modules,
                              driver_digest="a" * 64)
    check("key changes with compiler identity",
          base != nxmod._compile_key("build", [], "app.nx", modules,
                                     driver_digest="b" * 64))
    check("key changes with mode and options",
          base != nxmod._compile_key("obj", [], "app.nx", modules,
                                     driver_digest="a" * 64)
          and base != nxmod._compile_key("build", ["-O0"], "app.nx",
                                         modules,
                                         driver_digest="a" * 64))
    check("key changes with module content",
          base != nxmod._compile_key("build", [], "app.nx",
                                     [("app.nx", "1" * 64)],
                                     driver_digest="a" * 64))
    check("logical std/pkg/relative resolution mirrors frontend",
          nxmod._module_logical("app.nx", "std:web/web")
          == "std/web/web.nx"
          and nxmod._module_logical("app.nx", "pkg:foo")
          == "packages/foo/main.nx"
          and nxmod._module_logical("sub/app.nx", "../lib.nx")
          == "lib.nx"
          and nxmod._module_logical("app.nx", "../escape.nx") is None
          and nxmod._module_logical("app.nx", "std:py/json") is None)

    # Fast in-process header parser: exact imports for the header
    # grammar, [] once the header ends (frontend loads imports
    # only there), None (passthrough) on anything ambiguous.
    fi = nxmod._fast_imports
    check("fast imports namespace/as/selection/comments",
          fi(b'// c\nnamespace foo; import "std:bit";'
             b'import "x.nx" as y; import "z.nx" {a, b as c};'
             b'print(1);') == ["std:bit", "x.nx", "z.nx"])
    check("fast imports stop at body, strings are not imports",
          fi(b'print("import \\"x.nx\\";");') == []
          and fi(b'print(1); import "x.nx";') == []
          and fi(b'f"{1}"; import "x.nx";') == [])
    check("fast imports bail on abi/escapes/keywords/no-semicolon",
          fi(b'abi a1; namespace foo; import "x.nx";') is None
          and fi(b'import "a\\\\.nx";') is None
          and fi(b'namespace import; import "x.nx";') is None
          and fi(b'import "x.nx"') is None
          and fi(b'import "x.nx" {a,};') is None)
    check("fast imports no-space import",
          fi(b'import"x.nx";') == ["x.nx"])
    # Toolchain stat fingerprint + backend manifest.
    fp = nxmod._toolchain_fingerprint()
    check("toolchain fingerprint stable and hex",
          fp == nxmod._toolchain_fingerprint()
          and len(fp) == 64)
    check("key changes with fingerprint and backend",
          base != nxmod._compile_key(
              "build", [], "app.nx", modules,
              driver_digest="a" * 64, fingerprint="0" * 64)
          and base != nxmod._compile_key(
              "build", [], "app.nx", modules,
              driver_digest="a" * 64, backend="other backend"))
    with tempfile.TemporaryDirectory() as td:
        cache = Path(td)
        backend, mkey = nxmod._backend_cached(cache, fp)
        check("backend manifest miss on empty cache",
              backend is None and len(mkey) == 64)
        nxmod._backend_store(cache, mkey, "Nox driver (LLVM 0)")
        check("backend manifest roundtrip",
              nxmod._backend_cached(cache, fp)[0]
              == "Nox driver (LLVM 0)"
              and nxmod._backend_cached(cache, "0" * 64)[0] is None)
        (cache / "toolchain-manifest.json").write_text("garbage{")
        check("corrupted backend manifest ignored",
              nxmod._backend_cached(cache, fp)[0] is None)
    # Lazy imports: loading nx must not pull heavy modules.
    probe = subprocess.run(
        [sys.executable, "-c",
         "import importlib.machinery,importlib.util,sys;"
         "loader=importlib.machinery.SourceFileLoader('nxmod',"
         + repr(NX) + ");"
         "spec=importlib.util.spec_from_loader('nxmod',loader);"
         "m=importlib.util.module_from_spec(spec);"
         "loader.exec_module(m);"
         "print([x for x in ('argparse','dataclasses','tempfile',"
         "'shutil','concurrent.futures') if x in sys.modules])"],
        capture_output=True, text=True)
    check("nx load defers argparse/dataclasses/tempfile/shutil",
          probe.stdout.strip() == "[]", probe.stdout + probe.stderr)
    # Changed std module invalidates (std/ under the entry dir,
    # resolved exactly as the frontend resolves std: imports).
    with tempfile.TemporaryDirectory() as td:
        tmp, cache = Path(td), Path(td) / "cache"
        (tmp / "std").mkdir()
        (tmp / "std" / "bit.nx").write_text(
            "function answer():int {return 42;}\n")
        (tmp / "app.nx").write_text(
            'import "std:bit";\nprint(answer());\n')
        r = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        r2 = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("std import builds then hits",
              r.stderr.startswith("compiled")
              and r2.stderr.startswith("cached"),
              r.stderr + r2.stderr)
        (tmp / "std" / "bit.nx").write_text(
            "function answer():int {return 43;}\n")
        r = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("changed std module misses and reaches output",
              r.stderr.startswith("compiled")
              and subprocess.run([str(tmp / "app")],
                                 capture_output=True,
                                 text=True).stdout == "43\n",
              r.stderr)

    eviction_checks()
    print(f"compile_cache: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)




def eviction_checks():
    sys.path.insert(0, str(ROOT / "tools"))
    from tooling import compile_cache as cc
    # Limit parsing: defaults, env, flag override, 0, invalid.
    check("evict defaults", cc.limits(env={})
          == (512 * 1024 * 1024, 256, []))
    check("evict env caps", cc.limits(env={
        "NIX_COMPILE_CACHE_MAX_BYTES": "1000",
        "NIX_COMPILE_CACHE_MAX_ENTRIES": "3"}) == (1000, 3, []))
    check("evict flag overrides env", cc.limits(
        env={"NIX_COMPILE_CACHE_MAX_ENTRIES": "3"},
        max_entries_flag="7") == (512 * 1024 * 1024, 7, []))
    check("evict zero disables cap", cc.limits(env={
        "NIX_COMPILE_CACHE_MAX_BYTES": "0",
        "NIX_COMPILE_CACHE_MAX_ENTRIES": "0"}) == (None, None, []))
    bad = cc.limits(env={"NIX_COMPILE_CACHE_MAX_BYTES": "banana",
                         "NIX_COMPILE_CACHE_MAX_ENTRIES": "-2"})
    check("evict invalid caps disabled with warnings",
          bad[0] is None and bad[1] is None and len(bad[2]) == 2,
          repr(bad))
    with tempfile.TemporaryDirectory() as td:
        cache = Path(td)
        keys = [f"{i:064x}" for i in range(4)]
        for i, key in enumerate(keys):
            (cache / f"{key}.out").write_bytes(b"x" * 100)
            (cache / f"{key}.json").write_text("{}")
            old = time.time() - 1000 + i * 100
            os.utime(cache / f"{key}.out", (old, old))
            os.utime(cache / f"{key}.json", (old, old))
        # Orphan stamp (crash mid-store) counts and evicts.
        orphan = "f" * 64
        (cache / f"{orphan}.json").write_text("{}")
        old = time.time() - 2000
        os.utime(cache / f"{orphan}.json", (old, old))
        # Foreign files and symlinks are left alone.
        (cache / "keep.txt").write_text("keep")
        link = cache / ("e" * 64 + ".out")
        try:
            link.symlink_to(cache / "keep.txt")
        except OSError:
            link = None
        stale = cache / ".nx-compile-stale"
        stale.write_text("x")
        os.utime(stale, (time.time() - 7200,) * 2)
        fresh_tmp = cache / ".nx-compile-fresh"
        fresh_tmp.write_text("x")
        evicted = cc.evict(cache, max_bytes=250, max_entries=None,
                           protect_key=keys[0])
        names = sorted(p.name for p in cache.iterdir())
        check("evict byte cap removes orphan+oldest, protects key",
              evicted == 3
              and f"{keys[0]}.out" in names
              and f"{keys[3]}.out" in names
              and f"{keys[1]}.out" not in names
              and f"{orphan}.json" not in names, repr(names))
        check("evict leaves foreign/symlink/fresh temp, drops stale",
              "keep.txt" in names and fresh_tmp.exists()
              and not stale.exists()
              and (link is None or link.is_symlink()), repr(names))
        check("evict entry cap", cc.evict(
            cache, max_bytes=None, max_entries=1,
            protect_key=keys[3]) == 1
            and (cache / f"{keys[3]}.out").exists()
            and not (cache / f"{keys[0]}.out").exists())
        check("evict uncapped is a no-op",
              cc.evict(cache, None, None) == 0
              and (cache / f"{keys[3]}.out").exists())
    # Integration: entry cap + LRU touch on hit, through nx.
    with tempfile.TemporaryDirectory() as td:
        tmp, cache = Path(td), Path(td) / "cache"
        env = dict(os.environ,
                   NIX_COMPILE_CACHE_MAX_ENTRIES="2")
        def build(value, extra=(), use_env=env):
            (tmp / "app.nx").write_text(f"print({value});\n")
            return subprocess.run(
                [NX, "compile", "--cache-dir", str(cache),
                 *extra, "build", "app.nx", "-o", "app"],
                capture_output=True, text=True, timeout=120,
                cwd=tmp, env=use_env)
        def entries():
            return len(list(cache.glob("*.out")))
        seq = [build(1), build(2), build(3)]
        check("entry cap bounds cache to 2",
              all(r.stderr.startswith("compiled") for r in seq)
              and entries() == 2,
              f"{[r.stderr for r in seq]} entries={entries()}")
        hit2 = build(2)          # touch: 2 becomes newest
        miss1 = build(1)         # evicts 3, the LRU entry
        check("hit refreshes LRU recency",
              hit2.stderr.startswith("cached")
              and miss1.stderr.startswith("compiled")
              and entries() == 2,
              f"{hit2.stderr} {miss1.stderr} entries={entries()}")
        check("recently used entry survives, LRU entry evicted",
              build(2).stderr.startswith("cached")
              and build(3).stderr.startswith("compiled"))
        # Byte cap of 1: the single oversized entry is kept
        # (and hits), but storing another evicts the first.
        tiny = ("--cache-max-bytes", "1",
                "--cache-max-entries", "0")
        check("oversized single entry retained under byte cap",
              build(4, tiny).stderr.startswith("compiled")
              and entries() == 1
              and build(4, tiny).stderr.startswith("cached"))
        check("byte cap evicts previous entry on next store",
              build(5, tiny).stderr.startswith("compiled")
              and entries() == 1
              and build(4, tiny).stderr.startswith("compiled"))
        bad_env = dict(os.environ,
                       NIX_COMPILE_CACHE_MAX_ENTRIES="banana")
        r = build(6, use_env=bad_env)
        check("invalid env cap warns, builds, keeps entry",
              r.returncode == 0
              and "ignoring invalid" in r.stderr
              and "compiled" in r.stderr and entries() >= 1,
              r.stderr)

if __name__ == "__main__":
    main()
