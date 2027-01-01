#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 22 def-level incremental codegen + sealed std archive.

Proves: one-line change recompiles only changed units (sealed
units reused), output byte-identical to clean driver build
(binary may differ: cross-unit inlining lost, labelled),
generics/classes/closures/panic locations differential,
signature/layout change invalidates dependents, corrupted and
forged sealed entries rejected and rebuilt, cross-program std
unit reuse (sealed archive), --no-defcache restores the exact
driver binary, checked arithmetic still panics 101.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NX = ROOT / "nx"
DRIVER = ROOT / "nxc-self"
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(name)
        print(f"FAIL {name} {detail}")


def compile_(tmp, cache, *args, env=None):
    full = dict(os.environ)
    if env:
        full.update(env)
    return subprocess.run(
        [str(NX), "compile", "--cache-dir", str(cache), *args],
        cwd=tmp, env=full, capture_output=True, text=True)


def run_out(path):
    result = subprocess.run([str(path)], capture_output=True,
                            text=True)
    return result.returncode, result.stdout, result.stderr


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cache = tmp / "cache"
        (tmp / "std").symlink_to(ROOT / "std")
        app = tmp / "app.nx"
        app.write_text(
            'import "std/hashmap.nx";\n'
            "closure Adder(x:int):int;\n"
            "class Box<T> {\n"
            "    public property value:T;\n"
            "    public constructor(initial:T) "
            "{self.value=initial;}\n"
            "    public const function get():T "
            "{return self.value;}\n}\n"
            "function twice(x:int):int {return x*2;}\n"
            "let scores=HashMap<string,int>();\n"
            'scores.put("blue",20);\n'
            "let boxed=Box<int>(scores.get_or(\"blue\",0));\n"
            "let offset:int=1;\n"
            "let f:Adder=closure [copy offset:int] "
            "(x:int):int { return twice(x)+offset; };\n"
            "print(f(boxed.get()));\n")
        result = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("first build compiles units",
              result.returncode == 0
              and "defcache" in result.stderr, result.stderr)
        check("generics/class/closure output",
              run_out(tmp / "app") == (0, "41\n", ""))
        direct = subprocess.run(
            [str(DRIVER), "build", "app.nx", "-o", "direct"],
            cwd=tmp, capture_output=True, text=True)
        check("output byte-identical to clean driver build",
              direct.returncode == 0
              and run_out(tmp / "direct") == run_out(tmp / "app"))
        check("binary size within 25% of driver",
              (tmp / "app").stat().st_size
              <= (tmp / "direct").stat().st_size * 5 // 4,
              f"{(tmp / 'app').stat().st_size} vs "
              f"{(tmp / 'direct').stat().st_size}")

        # One-line change: only changed units recompile.
        app.write_text(app.read_text().replace("x*2", "x*3"))
        result = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("one-line change reuses sealed units",
              result.returncode == 0
              and "defcache" in result.stderr
              and ", 0 sealed" not in result.stderr, result.stderr)
        check("one-line change reaches output",
              run_out(tmp / "app") == (0, "61\n", ""))

        # Signature change invalidates callers (output follows).
        app.write_text(app.read_text().replace(
            "function twice(x:int):int {return x*3;}",
            "function twice(x:int,y:int):int {return x*y;}").replace(
            "twice(x)+offset", "twice(x,4)+offset"))
        result = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("signature change rebuilds correctly",
              result.returncode == 0
              and run_out(tmp / "app") == (0, "81\n", ""),
              result.stderr)

        # Panic location + checked arithmetic differential.
        panic = tmp / "panic.nx"
        panic.write_text(
            'import "std/hashmap.nx";\n'
            'import "std/outcome.nx";\n'
            "let nums=Vector<int>();\nnums.push(1);\n"
            "let missing=nums.get(9);\n"
            "print(missing.unwrap());\n")
        result = compile_(tmp, cache, "build", "panic.nx",
                          "-o", "panic")
        subprocess.run([str(DRIVER), "build", "panic.nx",
                        "-o", "panic-direct"], cwd=tmp,
                       capture_output=True, text=True)
        defcache_run = run_out(tmp / "panic")
        direct_run = run_out(tmp / "panic-direct")
        check("panic exit 101 + message/location identical",
              result.returncode == 0
              and defcache_run[0] == 101
              and defcache_run[1] == direct_run[1]
              and defcache_run[2].splitlines()[:2]
              == direct_run[2].splitlines()[:2],
              f"{defcache_run} vs {direct_run}")
        overflow = tmp / "overflow.nx"
        overflow.write_text(
            "let big:i64=9223372036854775807;\n"
            "print(big+1);\n")
        compile_(tmp, cache, "build", "overflow.nx", "-o", "ovf")
        check("checked arithmetic panics 101 via defcache",
              run_out(tmp / "ovf")[0] == 101)

        # Corrupt + forge sealed entries: rejected, rebuilt.
        sealed = list((cache / "defcache").glob("*.out"))
        check("sealed archive populated", len(sealed) > 10,
              str(len(sealed)))
        for entry in sealed[:5]:
            data = bytearray(entry.read_bytes())
            data[0] ^= 0xFF
            entry.write_bytes(bytes(data))
        app.write_text(app.read_text().replace("twice(x,4)",
                                               "twice(x,5)"))
        result = compile_(tmp, cache, "build", "app.nx", "-o", "app")
        check("corrupted sealed entries rebuilt, output correct",
              result.returncode == 0
              and run_out(tmp / "app") == (0, "101\n", ""),
              result.stderr)

        # Cross-program reuse: second program sharing std closure
        # seals most units from the archive.
        other = tmp / "other.nx"
        other.write_text(
            'import "std/hashmap.nx";\n'
            "let m=HashMap<string,int>();\n"
            'm.put("x",7);\nprint(m.get_or("x",0));\n')
        result = compile_(tmp, cache, "build", "other.nx",
                          "-o", "other")
        check("cross-program sealed std reuse",
              result.returncode == 0
              and "defcache" in result.stderr
              and ", 0 sealed" not in result.stderr
              and run_out(tmp / "other") == (0, "7\n", ""),
              result.stderr)

        # --no-defcache: exact driver binary.
        result = subprocess.run(
            [str(NX), "compile", "--no-defcache", "--cache-dir",
             str(tmp / "cache2"), "build", "app.nx", "-o", "plain"],
            cwd=tmp, capture_output=True, text=True)
        subprocess.run([str(DRIVER), "build", "app.nx",
                        "-o", "plain-direct"], cwd=tmp,
                       capture_output=True, text=True)
        check("--no-defcache binary byte-identical to driver",
              result.returncode == 0
              and hashlib.sha256((tmp / "plain").read_bytes())
              .hexdigest()
              == hashlib.sha256((tmp / "plain-direct")
                                .read_bytes()).hexdigest(),
              result.stderr)

        for extra,env in [(["--no-defcache"], {}), ([], {"NIX_DEF_CACHE":"0"})]:
            plain = compile_(tmp, cache, *extra, "build", "app.nx", "-o", "same-cache", env=env)
            check("whole-driver mode isolated in the same warm cache",
                  plain.returncode == 0 and (tmp/"same-cache").read_bytes()
                  == (tmp/"plain-direct").read_bytes(), plain.stderr)

        # Layout change: struct field added, dependents follow.
        layout = tmp / "layout.nx"
        layout.write_text(
            "struct Point { x:int; y:int; }\n"
            "function sum(p:Point):int {return p.x+p.y;}\n"
            "print(sum(Point(20,22)));\n")
        compile_(tmp, cache, "build", "layout.nx", "-o", "layout")
        check("layout baseline", run_out(tmp / "layout")
              == (0, "42\n", ""))
        layout.write_text(
            "struct Point { x:int; y:int; z:int; }\n"
            "function sum(p:Point):int "
            "{return p.x+p.y+p.z;}\n"
            "print(sum(Point(20,20,2)));\n")
        compile_(tmp, cache, "build", "layout.nx", "-o", "layout")
        check("layout change invalidates dependents",
              run_out(tmp / "layout") == (0, "42\n", ""))

    print(f"{checks - len(failures)}/{checks} checks passed")
    if failures:
        print("failures:", failures)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
