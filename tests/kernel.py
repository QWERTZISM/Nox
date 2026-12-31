#!/usr/bin/env python3
"""Kernel tranche: asm/volatile/MMIO IR checks + qemu boot proof.

Boots projects/nix-kernel under qemu-system-aarch64 -machine virt,
drives the serial shell (help/echo/ticks/tasks/pages/exit) and
asserts the boot markers. Missing qemu/clang/ld.lld turns the boot
checks into explicit SKIP lines -- never counted as passes.
"""
import os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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

def run(args, timeout=60, env=None, inp=None):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=ROOT, env=env, input=inp)

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    src = d / "probe.nx"
    # IR: volatile MMIO widths + asm barriers + string_addr
    src.write_text(
        'function f(a:uintptr_t):uint64_t{unsafe{asm("dsb sy");'
        'mmio_write64(a,42);mmio_write8(a,7);'
        'let v=mmio_read64(a);let b=mmio_read8(a);'
        'asm("wfi");return v+(uint64_t)b;}}'
        'function g(s:string):uintptr_t{unsafe{return string_addr(s);}}')
    r = run(["./nxc-self", "ir", str(src), "--freestanding",
             "--target", "aarch64"])
    ir = r.stdout
    check("mmio64 volatile IR", "store volatile i64" in ir
          and "load volatile i64" in ir, ir[-200:])
    check("mmio8 volatile IR", "store volatile i8" in ir
          and "load volatile i8" in ir, ir[-200:])
    check("asm barrier IR", 'asm sideeffect "dsb sy"' in ir
          and 'asm sideeffect "wfi"' in ir, ir[-200:])
    check("string_addr IR", "ptrtoint" in ir, ir[-200:])
    # volatile not elided: two reads stay two loads at -O2 object level
    src.write_text(
        'function f(a:uintptr_t):uint32_t{unsafe{'
        'let x=mmio_read32(a);let y=mmio_read32(a);return x+y;}}')
    obj = d / "probe.o"
    r = run(["./nxc-self", "obj", str(src), "--freestanding",
             "--target", "aarch64", "-O2", "-o", str(obj)])
    dump = (shutil.which("llvm-objdump") or shutil.which("llvm-objdump-23")
            or shutil.which("llvm-objdump-20") or shutil.which("llvm-objdump-19")
            or shutil.which("llvm-objdump-18") or shutil.which("llvm-objdump-17")
            or "objdump")
    dis = run([dump, "-d", str(obj)]).stdout if obj.exists() else ""
    check("volatile reads not merged", dis.count("ldr") >= 2, dis[-200:])
    # unsafe forms rejected
    for text in ['function f(a:uintptr_t):uint64_t{return mmio_read64(a);}',
                 'function f():void{asm("wfi");}',
                 'function f():void{unsafe{asm("mov x0, x1");}}',
                 'function f(s:string):uintptr_t{return string_addr(s);}',
                 'function f(a:uintptr_t):void{unsafe scoped{mmio_write64(a,1);}}']:
        src.write_text(text)
        r = run(["./nxc-self", "check", str(src), "--freestanding",
                 "--target", "aarch64"])
        check(f"reject {text[:32]}", r.returncode != 0, r.stdout[-200:])
    # kernel build + boot
    clang = shutil.which("clang")
    lld = shutil.which("ld.lld")
    qemu = None
    for cand in [os.environ.get("NIX_QEMU_DIR"),
                 str(Path.home() / "workspace/qemu-local/usr/bin")]:
        if cand and (Path(cand) / "qemu-system-aarch64").exists():
            qemu = Path(cand) / "qemu-system-aarch64"
            break
    if qemu is None and shutil.which("qemu-system-aarch64"):
        qemu = Path(shutil.which("qemu-system-aarch64"))
    kobj = d / "kernel.o"
    r = run(["./nxc-self", "obj", "projects/nix-kernel/kernel.nx",
             "--freestanding", "--target", "aarch64", "-O2",
             "-o", str(kobj)])
    check("kernel object", r.returncode == 0, r.stdout[-300:])
    if not clang or not lld:
        skip("kernel link+boot", "clang/ld.lld absent")
    else:
        sobj = d / "start.o"
        r = run([clang, "--target=aarch64-linux-gnu", "-c",
                 "projects/nix-kernel/start.S", "-o", str(sobj)])
        elf = d / "kernel.elf"
        if r.returncode == 0:
            r = run([lld, "-T", "projects/nix-kernel/kernel.ld",
                     "-o", str(elf), str(sobj), str(kobj)])
        check("kernel link", r.returncode == 0 and elf.exists(),
              r.stderr[-300:])
        if qemu is None:
            skip("kernel boot", "qemu-system-aarch64 absent")
        elif elf.exists():
            env = dict(os.environ)
            root = qemu.parent.parent.parent
            libs = [str(root / "usr/lib/x86_64-linux-gnu"),
                    str(root / "lib/x86_64-linux-gnu")]
            libs = [l for l in libs if Path(l).is_dir()]
            if libs:
                env["LD_LIBRARY_PATH"] = ":".join(libs)
            args = [str(qemu)]
            share = qemu.parent.parent / "share/qemu"
            if share.is_dir():
                args += ["-L", str(share)]
            args += ["-machine", "virt", "-cpu", "cortex-a57",
                     "-kernel", str(elf), "-nographic", "-nic", "none",
                     "-semihosting", "-serial", "stdio",
                     "-monitor", "none"]
            try:
                r = run(args, timeout=30, env=env,
                        inp="help\necho hello-nix\nticks\ntasks\n"
                            "pages\nexit\n")
                out = r.stdout
                for marker in ["Nox kernel 0.122.0",
                               "paging: identity map on",
                               "heap: probe=42",
                               "gic+timer: 100Hz tick armed",
                               "task A: started", "task B: started",
                               "hello-nix", "ticks=", "A=", "pages_used=1",
                               "Nox-KERNEL-OK"]:
                    check(f"boot marker {marker}", marker in out,
                          out[-400:])
                check("kernel exit code", r.returncode == 0,
                      f"rc={r.returncode}")
            except subprocess.TimeoutExpired:
                check("kernel boot", False, "timeout")
            # panic shell command: hook prints to UART and halts
            # (wfi), so qemu times out with the panic line shown.
            try:
                r = run(args, timeout=15, env=env, inp="panic\n")
                check("kernel panic halts", False,
                      f"rc={r.returncode} out={r.stdout[-300:]}")
            except subprocess.TimeoutExpired as e:
                out = (e.stdout or b"").decode(errors="replace") \
                    if isinstance(e.stdout, bytes) else (e.stdout or "")
                check("kernel panic hook UART",
                      "panic: explicit panic: shell requested panic"
                      in out and "kernel halted" in out,
                      out[-400:])

for s in skipped:
    print("SKIP", s)
for f in failures:
    print("FAIL", f)
print(f"kernel: {checks - len(failures)}/{checks} PASS, "
      f"{len(skipped)} skipped")
raise SystemExit(1 if failures else 0)
