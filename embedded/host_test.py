#!/usr/bin/env python3
"""Item 19 (embedded) workstream B: host differential harness.

Builds embedded/demo_host.nx (demo_logic.nx on the mock-MMIO
host HAL) for host x86_64 with BOTH compilers and asserts the
exact GPIO/UART/timer write sequence against a golden:

  * ./nxc-self (frontend) with --audit-heap -O2: zero live
    heap blocks, exact trace.
  * ./nixc (C seed): exact same trace. The logic + host HAL
    are in the seed subset; the MMIO HAL and the interrupt
    form are frontend-only (SEMANTICS S5.4) and are checked
    as such below, not silently assumed portable.

Also compile-verifies the target side as freestanding
objects (armv7/aarch64/x86_64/riscv64, zero undefined
symbols), the x86_64 interrupt form, the expected rejections
(interrupt on armv7, MMIO under the seed, print/len/string
indexing/f-string under --freestanding), and a textual
subset lint over demo_logic.nx.

This proves logic + write sequence on the host and object
codegen for the targets. It does not prove anything on
physical hardware: no board, startup, vector table, linker
script or timing claim. See EMBEDDED-SUBSET.md.

Run from the work/ root:  python3 embedded/host_test.py
Exit 0 = all checks passed.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMB = ROOT / "embedded"
FRONTEND = ROOT / "nxc-self"
SEED = ROOT / "nixc"

# Golden trace for the fixed schedule in demo_host.nx:
# init, step(no tick), ISR+step(tick 1, pattern 0),
# ISR+ISR+step(tick 3, pattern 1; tick 2 coalesced),
# ISR+step(tick 4, pattern[0]=1), step(no tick), dump.
# UART lines are byte values: "Nox-EMB ready\n" (14 bytes),
# then "tick=1\n", "tick=3\n", "tick=4\n" (7 bytes each).
GOLDEN = """\
TIMER_START 1000
GPIO 5 0
UART 78
UART 111
UART 120
UART 45
UART 69
UART 77
UART 66
UART 32
UART 114
UART 101
UART 97
UART 100
UART 121
UART 10
STEP 0
ISR_TICK 1
TIMER_ACK 1
GPIO 5 0
UART 116
UART 105
UART 99
UART 107
UART 61
UART 49
UART 10
STEP 1
ISR_TICK 2
TIMER_ACK 2
ISR_TICK 3
TIMER_ACK 3
GPIO 5 1
UART 116
UART 105
UART 99
UART 107
UART 61
UART 51
UART 10
STEP 1
ISR_TICK 4
TIMER_ACK 4
GPIO 5 1
UART 116
UART 105
UART 99
UART 107
UART 61
UART 52
UART 10
STEP 1
STEP 0
MOCK gpio_out 32 gpio_writes 4 uart_bytes 35 timer_period 1000 timer_running 1 timer_acks 4 ticks 4
DONE
"""

GOLDEN_UART_TEXT = "Nox-EMB ready\ntick=1\ntick=3\ntick=4\n"

CHECKS = 0
FAILURES = []


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"PASS {name}")
    else:
        FAILURES.append(name)
        print(f"FAIL {name} {detail}")


def run(args, **kw):
    return subprocess.run(args, cwd=ROOT, capture_output=True,
                          text=True, timeout=120, **kw)


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1. Frontend host build, heap audit, exact golden.
        exe = tmp / "demo_host"
        r = run([str(FRONTEND), "build", "embedded/demo_host.nx",
                 "--audit-heap", "-O2", "-o", str(exe)])
        check("frontend host build", r.returncode == 0, r.stderr[:400])
        r = run([str(exe)])
        check("frontend host exit 0", r.returncode == 0, str(r.returncode))
        check("frontend trace == golden", r.stdout == GOLDEN,
              "first diff: " + next(
                  (f"{a!r} != {b!r}" for a, b in zip(
                      r.stdout.splitlines(), GOLDEN.splitlines())
                   if a != b), "length differs"))
        check("audit-heap zero live blocks",
              "live blocks" not in r.stderr
              or "0 live blocks, 0 live bytes" in r.stderr,
              r.stderr[:200])
        uart = bytes(int(line.split()[1]) for line in
                     r.stdout.splitlines() if line.startswith("UART "))
        check("UART byte stream reconstructs text",
              uart.decode("ascii") == GOLDEN_UART_TEXT, repr(uart))

        # 2. Seed host build: logic + host HAL are seed-clean,
        #    byte-identical trace.
        exe_seed = tmp / "demo_host_seed"
        r = run([str(SEED), "build", "embedded/demo_host.nx",
                 "-o", str(exe_seed)])
        check("seed host build", r.returncode == 0, r.stderr[:400])
        r = run([str(exe_seed)])
        check("seed trace == golden", r.stdout == GOLDEN,
              r.stdout[:200])

        # 3. Target freestanding objects: demo_logic + MMIO HAL.
        for target in ("armv7", "aarch64", "x86_64", "riscv64"):
            obj = tmp / f"target_{target}.o"
            r = run([str(FRONTEND), "obj", "embedded/demo_target.nx",
                     "--freestanding", "--target", target, "-O2",
                     "-o", str(obj)])
            check(f"target obj {target}", r.returncode == 0,
                  (r.stdout + r.stderr)[:400])
            if r.returncode != 0:
                continue
            nm = run(["nm", str(obj)])
            undefined = [ln for ln in nm.stdout.splitlines()
                         if re.search(r"\sU\s", ln)]
            check(f"target obj {target} zero undefined symbols",
                  undefined == [], str(undefined[:5]))
            for sym in ("nx_firmware_main", "nx_demo_timer_isr",
                        "nx_demo_step", "nix_panic_handler"):
                check(f"target obj {target} has {sym}",
                      sym in nm.stdout)
            size = run(["size", str(obj)])
            print(f"INFO {target} size: "
                  + size.stdout.strip().splitlines()[-1].strip())

        # 4. Interrupt form: x86_64 freestanding only.
        obj = tmp / "isr.o"
        r = run([str(FRONTEND), "obj", "embedded/demo_isr_x86.nx",
                 "--freestanding", "-O2", "-o", str(obj)])
        check("interrupt obj x86_64 freestanding",
              r.returncode == 0, (r.stdout + r.stderr)[:400])
        r = run([str(FRONTEND), "check", "embedded/demo_isr_x86.nx",
                 "--freestanding", "--target", "armv7"])
        check("interrupt rejected on armv7 (labelled gap)",
              r.returncode != 0
              and "interrupt requires freestanding x86_64"
              in (r.stdout + r.stderr),
              (r.stdout + r.stderr)[:200])

        # 5. MMIO HAL is frontend-only: seed must reject it.
        r = run([str(SEED), "check", "embedded/demo_target.nx"])
        check("seed rejects MMIO HAL (frontend-only, S5.4)",
              r.returncode != 0, (r.stdout + r.stderr)[:200])

        # 6. --freestanding rejects hosted facilities.
        probes = {
            "print": "function f(x:int):int { print(x); return x; }\n",
            "len": "function f(s:string):unsigned long long "
                   "{ return len(s); }\n",
            "string index": "function f(s:string):uint32_t "
                            "{ return (uint32_t)s[0]; }\n",
            "f-string": 'function f(x:int):string '
                        '{ return f"v={x}"; }\n',
        }
        for name, src in probes.items():
            p = tmp / f"probe_{name.replace(' ', '_')}.nx"
            p.write_text(src)
            r = run([str(FRONTEND), "obj", str(p), "--freestanding",
                     "--target", "armv7", "-o", str(tmp / "probe.o")])
            check(f"freestanding rejects {name}",
                  r.returncode != 0, (r.stdout + r.stderr)[:200])

        # 7. Subset lint over the logic file (textual; there is
        #    no --embedded compiler flag today, see subset doc).
        logic = (EMB / "demo_logic.nx").read_text()
        code = "\n".join(ln.split("//")[0] for ln in logic.splitlines())
        banned = ["alloc(", "Vector", "HashMap", "String", "closure",
                  "float", "double", "print(", "import", "extern",
                  "unsafe", "f\"", "concat(", "substr("]
        for token in banned:
            check(f"demo_logic has no {token!r}", token not in code)

    print(f"\n{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
    if FAILURES:
        print("FAILURES:", ", ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
