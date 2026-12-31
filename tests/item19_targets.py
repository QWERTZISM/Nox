#!/usr/bin/env python3
"""Item 19 embedded, workstream A: avr/msp430/cortex-m backend.

Freestanding-only tiny targets in the bootstrap driver
(nxc-self): avr (avr-unknown-unknown, 16-bit pointer, generic
CPU), msp430 (msp430-unknown-unknown, 16-bit pointer, generic
CPU), cortex-m (thumbv7em-none-eabihf, 32-bit pointer,
cortex-m4 profile via target-cpu attribute). Objects/asm only;
no executable link, libc, heap, threads, double (any tiny
target), float (avr/msp430) or 64-bit div/rem. Checked
arithmetic is preserved; 32-bit div/mul overflow helpers on
avr/msp430 are libcalls the user's runtime link must provide
(asserted as undefined symbols below, never hidden).

No physical-board claim: objects are verified by ELF machine
type, symbols and asm text only. Driver override for a
not-yet-rebuilt tree: NIX_ITEM19_DRIVER=/path/to/driver.
Missing nm/readelf turns only the symbol checks into SKIP.
"""
import os, shutil, struct, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = os.environ.get("NIX_ITEM19_DRIVER", str(ROOT / "nxc-self"))
checks = 0
failures = []
skipped = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def skip(name, why):
    skipped.append(f"{name}: {why}")

def run(args, timeout=60, env=None):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=ROOT, env=env)

TARGETS = {
    "avr": dict(triple="avr-unknown-unknown", machine=83,
                size_t="i16", div32_undef="__divmodsi4"),
    "msp430": dict(triple="msp430-unknown-unknown", machine=105,
                   size_t="i16", div32_undef="__mspabi_divli"),
    "cortex-m": dict(triple="thumbv7em-none-eabihf", machine=40,
                     size_t="i32", div32_undef=None),
}
TRIVIAL = (
    "function add(a:int,b:int):int{return a+b;}\n"
    "function sub16(a:short,b:short):short{return a-b;}\n"
    "function wide(a:long long,b:long long):long long{return a+b;}\n"
    "function ptrsize():size_t{return sizeof(size_t);}\n"
    "function longsize():size_t{return sizeof(long);}\n")
MINIMAL = "function f():int{return 42;}\n"
NM = shutil.which("llvm-nm") or shutil.which("llvm-nm-18") \
    or shutil.which("nm")

def undefs(obj):
    if not NM or not obj.exists():
        return None
    out = run([NM, "-u", str(obj)]).stdout
    return [line.split()[-1] for line in out.splitlines()
            if line.split()]

with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    src = d / "trivial.nx"
    src.write_text(TRIVIAL)
    minimal = d / "minimal.nx"
    minimal.write_text(MINIMAL)

    r = run([DRIVER, "--targets"])
    check("--targets lists tiny targets",
          r.returncode == 0 and r.stdout.split()[-3:] ==
          ["avr", "msp430", "cortex-m"], r.stdout[-200:])

    for target, cfg in TARGETS.items():
        r = run([DRIVER, "ir", str(src), "--freestanding",
                 "--target", target])
        check(f"{target} IR triple",
              f'target triple = "{cfg["triple"]}"' in r.stdout,
              r.stdout[:200] + r.stderr[-200:])
        check(f"{target} size_t width {cfg['size_t']}",
              f'define {cfg["size_t"]} @nx_ptrsize()' in r.stdout,
              r.stdout[-400:])
        if target == "cortex-m":
            check("cortex-m target-cpu attr",
                  '"target-cpu"="cortex-m4"' in r.stdout,
                  r.stdout[-400:])
        for opt in ("-O0", "-O2"):
            obj = d / f"trivial-{target}{opt}.o"
            r = run([DRIVER, "obj", str(src), "--freestanding",
                     "--target", target, opt, "-o", str(obj)])
            check(f"{target} obj {opt}", r.returncode == 0
                  and obj.exists(), r.stderr[-300:])
            if obj.exists():
                head = obj.read_bytes()[:20]
                machine = struct.unpack("<H", head[18:20])[0] \
                    if len(head) == 20 else -1
                check(f"{target} ELF machine {opt}",
                      head[:4] == b"\x7fELF"
                      and machine == cfg["machine"],
                      f"machine={machine}")
        asm = d / f"trivial-{target}.s"
        r = run([DRIVER, "asm", str(src), "--freestanding",
                 "--target", target, "-O2", "-o", str(asm)])
        check(f"{target} asm", r.returncode == 0 and asm.exists()
              and "nx_add" in asm.read_text(), r.stderr[-300:])
        # Minimal panic-free object: no undefined symbols.
        obj = d / f"minimal-{target}.o"
        r = run([DRIVER, "obj", str(minimal), "--freestanding",
                 "--target", target, "-O2", "-o", str(obj)])
        check(f"{target} minimal obj", r.returncode == 0
              and obj.exists(), r.stderr[-300:])
        undef = undefs(obj)
        if undef is None:
            skip(f"{target} minimal undef", "nm absent")
        else:
            check(f"{target} minimal no undef", undef == [],
                  str(undef))
        # 32-bit division: hardware on cortex-m, named libcall
        # on avr/msp430 (user runtime link must provide it).
        divsrc = d / f"div-{target}.nx"
        divsrc.write_text(
            "function f(a:int,b:int):int{return a/b;}\n")
        obj = d / f"div-{target}.o"
        r = run([DRIVER, "obj", str(divsrc), "--freestanding",
                 "--target", target, "-O2", "-o", str(obj)])
        check(f"{target} div32 obj", r.returncode == 0,
              r.stderr[-300:])
        undef = undefs(obj)
        if undef is None:
            skip(f"{target} div32 undef", "nm absent")
        elif cfg["div32_undef"]:
            check(f"{target} div32 libcall labelled",
                  cfg["div32_undef"] in undef, str(undef))
        else:
            check("cortex-m div32 no libcall",
                  not any("div" in u for u in undef), str(undef))

    # cortex-m hardware float + sdiv in asm.
    fsrc = d / "float.nx"
    fsrc.write_text(
        "function f(a:float,b:float):float{return a+b;}\n"
        "function g(a:int,b:int):int{return a/b;}\n")
    asm = d / "float.s"
    r = run([DRIVER, "asm", str(fsrc), "--freestanding",
             "--target", "cortex-m", "-O2", "-o", str(asm)])
    text = asm.read_text() if asm.exists() else ""
    check("cortex-m vadd.f32", "vadd.f32" in text, text[-300:])
    check("cortex-m sdiv", "sdiv" in text, text[-300:])
    check("cortex-m no soft-float libcall",
          "__addsf3" not in text and "__aeabi_fadd" not in text,
          text[-300:])

    # Located rejections: (source, targets, message substring)
    rejects = [
        ("function f(a:float):float{return a+1.0;}",
         ["avr", "msp430"], "float is not supported on avr/msp430"),
        ("function f(a:double):double{return a+1.0;}",
         list(TARGETS), "double is not supported"),
        ("function f():int{let x=1.5;let y=x+1.5;return 1;}",
         list(TARGETS), "floating point is not supported"),
        ("function f(a:long long,b:long long):long long"
         "{return a/b;}", list(TARGETS),
         "64-bit division/remainder is not supported"),
        ("function f(a:unsigned long long,"
         "b:unsigned long long):unsigned long long{return a%b;}",
         list(TARGETS), "64-bit division/remainder"),
        ("function f(a:long long,b:long long):long long"
         "{return wrapping_div(a,b);}", list(TARGETS),
         "64-bit division/remainder"),
        ("function f():int{let a:int[]=alloc(3);return a[0];}",
         list(TARGETS), "freestanding heap requires"),
        ("function f():void{print(1);}", list(TARGETS),
         "print requires hosted mode"),
        ("struct P{x:int;y:int;} function f():P{return P(1,2);}",
         ["avr", "msp430"], "aggregate result is not supported"),
        ("struct P{x:int;y:int;} function f(p:P):int"
         "{return p.x+p.y;}", ["avr", "msp430"],
         "aggregate parameter is not supported"),
        ("function f(a:uintptr_t):unsigned long long"
         "{unsafe{return mmio_read64(a);}}", ["avr", "msp430"],
         "64-bit MMIO is not supported"),
    ]
    for source, targets, message in rejects:
        p = d / "reject.nx"
        p.write_text(source + "\n")
        for target in targets:
            obj = d / "reject.o"
            if obj.exists():
                obj.unlink()
            r = run([DRIVER, "obj", str(p), "--freestanding",
                     "--target", target, "-O2", "-o", str(obj)])
            check(f"reject {target} {message[:28]}",
                  r.returncode != 0 and message in
                  (r.stdout + r.stderr)
                  and f"{p}:1:" in (r.stdout + r.stderr)
                  and not obj.exists(),
                  (r.stdout + r.stderr)[-300:])

    # cortex-m aggregate boundary stays AAPCS32.
    p = d / "record.nx"
    p.write_text("struct P{x:int;y:int;} "
                 "function f():P{return P(1,2);}\n")
    obj = d / "record.o"
    r = run([DRIVER, "obj", str(p), "--freestanding",
             "--target", "cortex-m", "-O2", "-o", str(obj)])
    check("cortex-m record result obj", r.returncode == 0
          and obj.exists(), r.stderr[-300:])

    # CLI-level rejections (no object produced).
    cli = [
        (["obj", str(minimal), "--target", "avr"],
         "freestanding-only"),
        (["check", str(minimal), "--target", "msp430"],
         "freestanding-only"),
        (["obj", str(minimal), "--target", "avr",
          "--freestanding", "--libc", "musl"], "--libc"),
        (["obj", str(minimal), "--target", "avr",
          "--freestanding", "--custom-allocator"],
         "heap/custom allocator is not supported"),
        (["obj", str(minimal), "--target", "avr",
          "--freestanding", "--race"], "--race"),
        (["obj", str(minimal), "--target", "avr",
          "--freestanding", "--separate"], "--separate"),
        (["obj", str(minimal), "--target", "avr",
          "--freestanding", "--cpu", "atmega328p"], "--cpu"),
        (["obj", str(minimal), "--target", "cortex-m",
          "--freestanding", "--cpu", "cortex-m0"], "--cpu"),
        (["obj", str(minimal), "--target", "bogus",
          "--freestanding"], "unknown target"),
    ]
    for args, message in cli:
        obj = d / "cli.o"
        if obj.exists():
            obj.unlink()
        full = args + (["-o", str(obj)]
                       if args[0] == "obj" else [])
        r = run([DRIVER] + full)
        check(f"cli reject {message}",
              r.returncode != 0
              and message in (r.stdout + r.stderr)
              and not obj.exists(),
              (r.stdout + r.stderr)[-300:])
    # build (executable link) never produces a tiny executable.
    exe = d / "tiny.elf"
    r = run([DRIVER, "build", str(minimal), "--target", "avr",
             "--freestanding", "-o", str(exe)])
    check("cli reject build avr", r.returncode != 0
          and not exe.exists(), (r.stdout + r.stderr)[-300:])
    # check/ir with --freestanding work; lib mode works.
    r = run([DRIVER, "check", str(minimal), "--target", "avr",
             "--freestanding"])
    check("check avr freestanding", r.returncode == 0,
          r.stderr[-300:])
    obj = d / "lib.o"
    r = run([DRIVER, "lib", str(minimal), "--target", "msp430",
             "--freestanding", "-o", str(obj)])
    check("lib msp430 freestanding", r.returncode == 0
          and obj.exists(), r.stderr[-300:])

    # Existing targets still emit their triples (byte-identity
    # of existing-target IR is in evidence/item19-A-backend.md).
    hello = d / "hello.nx"
    hello.write_text('print("hello");\n')
    r = run([DRIVER, "ir", str(hello), "--target", "x86_64"])
    check("x86_64 hello IR triple",
          'target triple = "x86_64-unknown-linux-gnu"'
          in r.stdout, r.stdout[:200])
    r = run([DRIVER, "ir", str(src), "--freestanding",
             "--target", "armv7"])
    check("armv7 freestanding IR triple",
          'target triple = "armv7-none-eabi"' in r.stdout,
          r.stdout[:200])

for s in skipped:
    print("SKIP", s)
for f in failures:
    print("FAIL", f)
print(f"item19_targets: {checks - len(failures)}/{checks} PASS, "
      f"{len(skipped)} skipped")
raise SystemExit(1 if failures else 0)
