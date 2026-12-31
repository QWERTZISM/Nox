#!/usr/bin/env python3
"""Item 18: Nox-written Linux kernel module, QEMU guest proof.

projects/nix-driver/: device policy/state in driver.nx (zero
unsafe), thin C kernel glue in shim.c (miscdevice, copy_*_user,
mutex, proc, printk). Built against Ubuntu 6.8.0-163-generic
headers extracted user-locally, loaded in a QEMU guest
(initramfs + busybox), userspace test 40 checks x 2 load/unload
cycles. Missing headers/qemu/kernel -> explicit SKIP, never a
pass. No real-hardware claim; unsigned module taints the guest
kernel (MODULE_SIG not forced), labelled.
"""
import os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJ = ROOT / "projects" / "nix-driver"
TC = Path.home() / "workspace" / "toolchains" / "kernel-6.8"
KDIR = TC / "root/usr/src/linux-headers-6.8.0-163-generic"
KERNEL = TC / "root/boot/vmlinuz-6.8.0-163-generic"
QEMU = TC / "root/usr/bin/qemu-system-x86_64"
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

def run(args, timeout=120, cwd=ROOT, env=None):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd, env=env)

# --- source shape -------------------------------------------------
for rel in ["driver.nx", "shim.c", "nixdrv_uapi.h", "Makefile",
            "test/nixdrv_test.c", "test/init.sh", "test/run_qemu.sh",
            "README.md"]:
    check(f"exists {rel}", (PROJ / rel).exists())
drv = (PROJ / "driver.nx").read_text()
check("driver.nx zero unsafe", "unsafe" not in drv)
check("driver.nx zero extern", "extern function" not in drv)
shim = (PROJ / "shim.c").read_text()
check("shim miscdevice", "misc_register" in shim)
check("shim proc", "proc_create" in shim)
check("shim panic hook", "nix_panic_handler" in shim)

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    obj = d / "driver_nx.o"
    r = run(["./nxc-self", "obj", str(PROJ / "driver.nx"),
             "--freestanding", "--target", "x86_64", "-O2",
             "-o", str(obj)])
    check("driver.nx freestanding obj", r.returncode == 0,
          r.stdout[-300:] + r.stderr[-300:])
    nm = run(["nm", str(obj)]).stdout if obj.exists() else ""
    for sym in ["nx_nixdrv_reset", "nx_nixdrv_open", "nx_nixdrv_close",
                "nx_nixdrv_write_begin", "nx_nixdrv_write_byte",
                "nx_nixdrv_write_commit", "nx_nixdrv_read_byte",
                "nx_nixdrv_ioctl", "nx_nixdrv_stats"]:
        check(f"exports {sym}", f" T {sym}" in nm, nm[-200:])
    undef = [l.split()[-1] for l in nm.splitlines() if " U " in l]
    check("driver obj no undefined symbols", undef == [], str(undef))

    # --- module build + QEMU boot (SKIP if toolchain absent) -----
    if not (KDIR.exists() and KERNEL.exists() and QEMU.exists()):
        skip("module build + qemu boot",
             "kernel-6.8 toolchain not present user-locally")
    else:
        build = d / "modbuild"
        shutil.copytree(PROJ, build,
                        ignore=shutil.ignore_patterns(
                            "build", "*.ko", "*.o", "*.cmd", "*.mod*",
                            "Module.symvers", "modules.order"))
        r = run(["make", "-C", str(KDIR), f"M={build}",
                 f"NXC={ROOT}/nxc-self", "modules"], timeout=300)
        ko = build / "nixdrv.ko"
        check("module builds vs 6.8.0-163 headers",
              r.returncode == 0 and ko.exists(),
              (r.stdout + r.stderr)[-500:])
        if ko.exists():
            nmko = run(["nm", "-u", str(ko)]).stdout
            undef = [l.split()[-1] for l in nmko.splitlines()
                     if " U " in l]
            allowed = {"__check_object_size", "__copy_overflow",
                       "__fentry__", "__stack_chk_fail",
                       "__ubsan_handle_out_of_bounds",
                       "__x86_return_thunk", "_copy_from_user",
                       "_copy_to_user", "_printk", "misc_deregister",
                       "misc_register", "mutex_lock", "mutex_unlock",
                       "panic", "proc_create", "proc_remove",
                       "seq_lseek", "seq_printf", "seq_read",
                       "single_open", "single_release"}
            check("ko undefined = kernel symbols only",
                  set(undef) <= allowed, str(sorted(set(undef) - allowed)))
            env = dict(os.environ, TIMEOUT="240", KO=str(ko))
            r = run(["sh", str(PROJ / "test/run_qemu.sh")],
                    timeout=300, env=env)
            out = r.stdout + r.stderr
            check("qemu harness PASS", "NIXDRV-HARNESS PASS" in out,
                  out[-500:])
            log = PROJ / "build/qemu.log"
            text = log.read_text(errors="replace") if log.exists() else ""
            check("guest kernel 6.8.0-163",
                  "Linux version 6.8.0-163-generic" in text)
            check("40/40 checks x2 cycles",
                  text.count("NIXDRV-TEST PASS 40/40") == 2)
            check("no CHECK FAIL", "CHECK " not in text or
                  " FAIL" not in text)
            # serial log + init dmesg dump duplicate the lines
            check("load/unload x2 in dmesg",
                  text.count("nixdrv: loaded") >= 2 and
                  text.count("nixdrv: loaded") ==
                  text.count("nixdrv: unloaded"))
            check("unsigned taint labelled in log",
                  "tainting kernel" in text)

print(f"item18_driver: {checks - len(failures)}/{checks} checks pass"
      f", {len(skipped)} skipped")
for s in skipped:
    print(f"SKIP {s}")
for f in failures:
    print(f"FAIL {f}")
raise SystemExit(1 if failures else 0)
