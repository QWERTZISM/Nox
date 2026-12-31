#!/usr/bin/env python3
"""Item 19 embedded, workstream D: firmware-in-emulator harness.

Proves, in order:
  1. the rebuilt tree driver lists avr/msp430/cortex-m;
  2. the host differential (embedded/host_test.py, 52/52)
     and the native hello guardrail (6,120 B) still hold;
  3. the board firmware (embedded/firmware_*.nx: unchanged
     demo_logic.nx + datasheet HAL + firmware_seq.nx)
     compiles to freestanding objects with exactly the
     labelled undefined symbols;
  4. when the user-local toolchains are present at
     ~/workspace/toolchains/item19-embedded (item19-C), the
     AVR firmware links with avr-gcc/avr-libc + the trusted
     shim and RUNS in simavr (ATmega328P), and the Cortex-M
     firmware links with the trusted startup/linker script
     and RUNS in QEMU (lm3s6965evb), both producing the
     exact host golden UART trace
         Nox-EMB ready\\ntick=1\\ntick=3\\ntick=4\\n
     with the tick counter incremented by the real timer
     interrupt (Timer1 CTC / SysTick) through the labelled
     asm/C vector trampolines;
  5. the equivalent C firmware (embedded/cmp/, avr-gcc -Os /
     clang -Os) produces the same trace in the same
     emulators, and both sizes are printed for comparison;
  6. MSP430 is object/link-proof only: the link attempt
     fails on exactly the three __mspabi_* libcalls with no
     provider. No MSP430 run is claimed.

Emulator-only evidence: no physical-board claim anywhere.
Missing toolchains turn the affected checks into labelled
SKIPs, never passes. Run from the work/ root:
    python3 tests/item19_embedded.py
"""
import os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMB = ROOT / "embedded"
DRIVER = os.environ.get("NIX_ITEM19_DRIVER", str(ROOT / "nxc-self"))
TC = Path(os.environ.get(
    "NIX_ITEM19_TOOLCHAINS",
    str(Path.home() / "workspace/toolchains/item19-embedded"))) / "bin"
GOLDEN = "Nox-EMB ready\ntick=1\ntick=3\ntick=4\n"
checks = 0
failures = []
skipped = []
sizes = {}


def check(name, ok, detail=""):
    global checks
    checks += 1
    print(("PASS " if ok else "FAIL ") + name +
          ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


def skip(name, why):
    skipped.append(name)
    print(f"SKIP {name}  [{why}]")


def run(args, timeout=60):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=ROOT)


def tool(name):
    p = TC / name
    return str(p) if p.exists() else None


def elf_machine(path):
    data = Path(path).read_bytes()
    return struct.unpack_from("<H", data, 18)[0]


def undefs(obj):
    nm = shutil.which("llvm-nm") or shutil.which("nm")
    if not nm:
        return None
    r = run([nm, "-u", str(obj)])
    return set(re.findall(r"\b(__\w+|abort)\b", r.stdout))


def size_of(size_tool, elf):
    r = run([size_tool, str(elf)])
    nums = re.findall(r"\d+", r.stdout.splitlines()[-1])
    return tuple(int(x) for x in nums[:3])  # text, data, bss


def simavr_uart(elf):
    """Run simavr; firmware halts after tick=4, so the run
    ends by timeout. simavr renders '\\n' as '.' and wraps
    UART output in ANSI colour; normalise to the golden."""
    simavr = tool("simavr")
    try:
        r = subprocess.run(
            [simavr, "-m", "atmega328p", "-f", "16000000", str(elf)],
            capture_output=True, text=True, timeout=4, cwd=ROOT)
        out, rc = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode(errors="replace") + \
              (e.stderr or b"").decode(errors="replace")
        rc = 124
    out = re.sub(r"\x1b\[[0-9;]*m", "", out)
    lines = re.findall(r"(Nox-EMB ready|tick=\d+|PANIC \w+)\.", out)
    return rc, "".join(ln + "\n" for ln in lines)


def qemu_uart(elf):
    r = run([tool("qemu-system-arm"), "-M", "lm3s6965evb",
             "-nographic", "-semihosting", "-kernel", str(elf)],
            timeout=15)
    lines = [ln for ln in r.stdout.splitlines()
             if ln and not ln.startswith("Timer with period zero")]
    return r.returncode, "".join(ln + "\n" for ln in lines)


TARGETS = {
    "avr": dict(src="firmware_avr.nx", machine=83,
                undef={"__mulsi3", "__udivmodsi4",
                       "__do_copy_data", "__do_clear_bss"}),
    "cortex-m": dict(src="firmware_cortexm.nx", machine=40,
                     undef=set()),
    "msp430": dict(src="firmware_msp430.nx", machine=105,
                   undef={"__mspabi_slll", "__mspabi_divul",
                          "__mspabi_mpyl"}),
}


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1. Driver targets.
        r = run([DRIVER, "--targets"])
        for t in TARGETS:
            check(f"driver lists {t}", t in r.stdout.split(),
                  r.stdout.replace("\n", ","))

        # 2. Host differential + hello guardrail.
        r = run([sys.executable, str(EMB / "host_test.py")],
                timeout=300)
        check("host differential rc=0", r.returncode == 0,
              r.stdout[-300:])
        check("host differential 52/52",
              "52/52 checks passed" in r.stdout, r.stdout[-200:])
        (tmp / "app.nx").write_text('print("hello from Nox");\n')
        r = run([DRIVER, "build", str(tmp / "app.nx"),
                 "-o", str(tmp / "app")])
        ok = r.returncode == 0 and (tmp / "app").exists()
        check("hello builds+runs 6120B",
              ok and (tmp / "app").stat().st_size == 6120 and
              run([str(tmp / "app")]).stdout == "hello from Nox\n",
              r.stderr[:200])

        # 3. Firmware objects + exact undefined symbols.
        objs = {}
        for t, spec in TARGETS.items():
            obj = tmp / f"fw-{t}.o"
            r = run([DRIVER, "obj", str(EMB / spec["src"]),
                     "-o", str(obj), "--freestanding",
                     "--target", t, "-O2"])
            check(f"{t} firmware object compiles",
                  r.returncode == 0, r.stderr[:300])
            if r.returncode != 0:
                continue
            objs[t] = obj
            check(f"{t} ELF machine {spec['machine']}",
                  elf_machine(obj) == spec["machine"])
            u = undefs(obj)
            if u is None:
                skip(f"{t} undefined-symbol set", "no nm")
            else:
                check(f"{t} undefined symbols exact",
                      u == spec["undef"], f"{sorted(u)}")

        # 4. AVR: link + simavr, Nox then C.
        avr_gcc, avr_size = tool("avr-gcc"), tool("avr-size")
        if avr_gcc and tool("simavr") and "avr" in objs:
            elf = tmp / "fw-avr.elf"
            r = run([avr_gcc, "-mmcu=atmega328p", "-Os",
                     "-ffunction-sections", "-Wl,--gc-sections",
                     str(EMB / "avr/shim.c"), str(objs["avr"]),
                     "-o", str(elf)])
            check("avr Nox firmware links (avr-libc+shim)",
                  r.returncode == 0, r.stderr[:300])
            if r.returncode == 0:
                sizes["avr-nix"] = size_of(avr_size, elf)
                rc, uart = simavr_uart(elf)
                check("avr Nox simavr UART == golden",
                      uart == GOLDEN, repr(uart))
                check("avr Nox simavr ends by timeout (halt loop)",
                      rc == 124, str(rc))
            celf = tmp / "c-avr.elf"
            r = run([avr_gcc, "-mmcu=atmega328p", "-Os",
                     "-ffunction-sections", "-Wl,--gc-sections",
                     str(EMB / "cmp/avr_firmware.c"),
                     "-o", str(celf)])
            check("avr C firmware links", r.returncode == 0,
                  r.stderr[:300])
            if r.returncode == 0:
                sizes["avr-c"] = size_of(avr_size, celf)
                rc, uart = simavr_uart(celf)
                check("avr C simavr UART == golden",
                      uart == GOLDEN, repr(uart))
        else:
            for n in ["avr Nox firmware links",
                      "avr Nox simavr UART == golden",
                      "avr C simavr UART == golden"]:
                skip(n, f"toolchain absent at {TC}")

        # 5. Cortex-M: startup+ld + QEMU, Nox then C.
        as_, ld = tool("arm-none-eabi-as"), tool("arm-none-eabi-ld")
        arm_size = tool("arm-none-eabi-size")
        clang = shutil.which("clang")
        if as_ and ld and tool("qemu-system-arm") and clang \
                and "cortex-m" in objs:
            startup, shim = tmp / "startup.o", tmp / "cm-shim.o"
            r1 = run([as_, "-mcpu=cortex-m4", "-mthumb",
                      str(EMB / "cortexm/startup.S"),
                      "-o", str(startup)])
            r2 = run([clang, "--target=arm-none-eabi",
                      "-mcpu=cortex-m4", "-mthumb", "-Os",
                      "-ffreestanding", "-nostdlib", "-c",
                      str(EMB / "cortexm/shim.c"), "-o", str(shim)])
            check("cortex-m startup+shim build",
                  r1.returncode == 0 and r2.returncode == 0,
                  (r1.stderr + r2.stderr)[:300])
            elf = tmp / "fw-cortex-m.elf"
            r = run([ld, "--gc-sections", "-T",
                     str(EMB / "cortexm/lm3s6965.ld"),
                     str(startup), str(objs["cortex-m"]),
                     str(shim), "-o", str(elf)])
            check("cortex-m Nox firmware links",
                  r.returncode == 0, r.stderr[:300])
            if r.returncode == 0:
                sizes["cm-nix"] = size_of(arm_size, elf)
                rc, uart = qemu_uart(elf)
                check("cortex-m Nox QEMU UART == golden",
                      uart == GOLDEN, repr(uart))
                check("cortex-m Nox QEMU semihosting exit 0",
                      rc == 0, str(rc))
            cobj, celf = tmp / "c-cm.o", tmp / "c-cm.elf"
            r = run([clang, "--target=arm-none-eabi",
                     "-mcpu=cortex-m4", "-mthumb", "-Os",
                     "-ffreestanding", "-nostdlib",
                     "-ffunction-sections", "-c",
                     str(EMB / "cmp/cortexm_firmware.c"),
                     "-o", str(cobj)])
            if r.returncode == 0:
                r = run([ld, "--gc-sections", "-T",
                         str(EMB / "cortexm/lm3s6965.ld"),
                         str(startup), str(cobj), str(shim),
                         "-o", str(celf)])
            check("cortex-m C firmware links",
                  r.returncode == 0, r.stderr[:300])
            if r.returncode == 0:
                sizes["cm-c"] = size_of(arm_size, celf)
                rc, uart = qemu_uart(celf)
                check("cortex-m C QEMU UART == golden",
                      uart == GOLDEN, repr(uart))
        else:
            for n in ["cortex-m Nox firmware links",
                      "cortex-m Nox QEMU UART == golden",
                      "cortex-m C QEMU UART == golden"]:
                skip(n, f"toolchain/clang absent at {TC}")

        # 6. MSP430: link attempt must fail on exactly the
        #    labelled libcalls. No run claim.
        msp_as, msp_ld = tool("msp430-as"), tool("msp430-ld")
        if msp_as and msp_ld and "msp430" in objs:
            sobj = tmp / "msp-startup.o"
            r = run([msp_as, "-mcpu=msp430",
                     str(EMB / "msp430/startup.S"), "-o", str(sobj)])
            check("msp430 startup assembles", r.returncode == 0,
                  r.stderr[:200])
            r = run([msp_ld, "-T",
                     str(EMB / "msp430/msp430g2553.ld"),
                     str(sobj), str(objs["msp430"]),
                     "-o", str(tmp / "fw-msp430.elf")])
            check("msp430 link fails (no libcall provider)",
                  r.returncode != 0, "link unexpectedly succeeded")
            for sym in sorted(TARGETS["msp430"]["undef"]):
                check(f"msp430 link names {sym}",
                      sym in r.stderr, r.stderr[:300])
            other = set(re.findall(r"undefined reference to `(\w+)'",
                                   r.stderr)) - \
                TARGETS["msp430"]["undef"]
            check("msp430 link has no other undefined symbols",
                  not other, str(sorted(other)))
        else:
            skip("msp430 link-failure proof",
                 f"binutils-msp430 absent at {TC}")

    if sizes:
        print("\nsizes (text/data/bss bytes, linked firmware):")
        for k in ["avr-nix", "avr-c", "cm-nix", "cm-c"]:
            if k in sizes:
                t, d, b = sizes[k]
                print(f"  {k:8s} text={t} data={d} bss={b}")
    print(f"\n{checks - len(failures)}/{checks} checks passed, "
          f"{len(skipped)} skipped")
    if failures:
        print("FAILURES:", ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
