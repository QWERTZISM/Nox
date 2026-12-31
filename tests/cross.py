#!/usr/bin/env python3
"""P1 item 3: cross-link, cross-execution and freestanding boot tests.

For ARMv7, AArch64 and RISC-V64: Nox objects are cross-linked into
hosted static executables against a target glibc sysroot and executed
under qemu-user, outputs compared with the x86-64 golden run (widths
compared with the per-target table). Freestanding boot images for the
qemu `virt` machines are booted under qemu-system and must print the
Nox-BOOT-OK serial marker and exit cleanly.

Tooling discovery: clang/ld.lld from PATH; qemu from $NIX_QEMU_DIR,
PATH, or ~/workspace/qemu-local/usr/bin; sysroots from
$NIX_CROSS_SYSROOT (a directory containing usr/<triple>), or
~/workspace/cross-sysroot. Anything missing turns the dependent
checks into explicit SKIP lines -- never counted as passes. Object
emission checks always run.
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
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

def run(args, cwd=None, timeout=60, env=None):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd or ROOT, env=env)

CORPUS = {
    "arith": """
let a:long long=1000000007;
let b:long long=97;
print(a/b); print(a%b); print((0-a)/b); print((0-a)%b);
let u:unsigned long long=18446744073709551615;
print(u/3); print(u%3);
let x:int=1;
print(x<<30); print((0-256)>>4); print((unsigned int)4294967295>>8);
let d:double=22.0/7.0;
print(d);
let f:float=1.5;
print(f*f);
print(7/2); print((0-7)%2);
""",
    "collections": """
import "std/vector.nx";
struct Point { x:int; y:int; }
function dist2(p:Point):int { return p.x*p.x+p.y*p.y; }
let pt=Point(3,4);
print(dist2(pt));
let v=Vector<int>();
let i:int=0;
while i<100 { v.push(i*i); i=i+1; }
let cursor=v.indices();
let total:int=0;
while cursor.has_next() { total=total+v.at(cursor.next()); }
print(total);
let m=hashmap(20);
let j=0;
while j<20 { map_put(m,j,j*j); j=j+1; }
print(map_get(m,12,-1));
print(map_has(m,20));
let s:string=concat("Nox","-cross");
print(s); print(len(s)); print(substr(s,4,9));
""",
    "cleanup": """
function log_value(v:int):void { print(v); }
function classify(n:int):int {
    defer log_value(n);
    if n==2 { defer print("two"); return 20; }
    return 30;
}
print(classify(2));
print(classify(5));
let data:int[]=alloc(3);
borrow_mut data as edit { edit[0]=10; edit[1]=20; edit[2]=12; }
borrow data as view { print(view[0]+view[1]+view[2]); }
let state:uint32_t=0;
unsafe {
    let p=&state;
    atomic_store(p,40,release);
    print(atomic_fetch_add(p,2,acq_rel));
    print(atomic_load(p,acquire));
    print(atomic_compare_exchange(p,42,7,seq_cst));
    print(atomic_exchange(p,0,relaxed));
    atomic_fence(seq_cst);
}
""",
    "widths": """
print(sizeof(long));
print(sizeof(size_t));
print(sizeof(string));
print(sizeof(int));
""",
    "trap": """
let a:int=2147483647;
let b:int=1;
print(a+b);
print(999);
""",
}
WIDTHS = {"aarch64": "8\n8\n8\n4\n", "riscv64": "8\n8\n8\n4\n",
          "armv7": "4\n4\n4\n4\n"}

TARGETS = {
    "aarch64": dict(triple="aarch64-linux-gnu", qemu_user="qemu-aarch64-static",
                    qemu_sys="qemu-system-aarch64", boot_src="boot-virt.nx",
                    boot_start="start-aarch64.S", boot_ld="image-virt.ld",
                    start_target="aarch64-none-elf", start_flags=[],
                    sys_args=["-machine", "virt", "-cpu", "cortex-a57"]),
    "armv7": dict(triple="arm-linux-gnueabihf", qemu_user="qemu-arm-static",
                  qemu_sys="qemu-system-arm", boot_src="boot-virt.nx",
                  boot_start="start-armv7.S", boot_ld="image-virt.ld",
                  start_target="armv7-none-eabi",
                  start_flags=["-mfpu=vfpv3-d16", "-mfloat-abi=hard"],
                  sys_args=["-machine", "virt", "-cpu", "cortex-a15"]),
    "riscv64": dict(triple="riscv64-linux-gnu", qemu_user="qemu-riscv64-static",
                    qemu_sys="qemu-system-riscv64", boot_src="boot-riscv64.nx",
                    boot_start="start-riscv64.S", boot_ld="image-riscv64.ld",
                    start_target="riscv64-unknown-elf",
                    start_flags=["-march=rv64gc", "-mabi=lp64d"],
                    sys_args=["-machine", "virt", "-bios", "none"]),
}

def find_qemu(name):
    env_dir = os.environ.get("NIX_QEMU_DIR")
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir) / name)
    found = shutil.which(name)
    if found:
        candidates.append(Path(found))
    candidates.append(Path.home() / "workspace/qemu-local/usr/bin" / name)
    for c in candidates:
        if c.exists() and os.access(c, os.X_OK):
            return c
    return None

def qemu_env(qemu_path):
    env = dict(os.environ)
    if qemu_path is not None:
        root = qemu_path.parent.parent.parent  # .../usr/bin -> extract root
        libs = [str(root / "usr/lib/x86_64-linux-gnu"),
                str(root / "lib/x86_64-linux-gnu")]
        libs = [l for l in libs if Path(l).is_dir()]
        if libs:
            env["LD_LIBRARY_PATH"] = ":".join(
                libs + ([env["LD_LIBRARY_PATH"]] if env.get("LD_LIBRARY_PATH") else []))
    return env

def find_sysroot(triple):
    roots = []
    if os.environ.get("NIX_CROSS_SYSROOT"):
        roots.append(Path(os.environ["NIX_CROSS_SYSROOT"]))
    roots.append(Path.home() / "workspace/cross-sysroot")
    for r in roots:
        sr = r / "usr" / triple
        gcc = r / "usr/lib/gcc-cross" / triple / "13"
        if (sr / "lib/libc.a").exists() and gcc.is_dir():
            return sr, gcc
    return None, None

def main():
    clang = shutil.which("clang")
    lld = shutil.which("ld.lld")
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".cross-") as td:
        d = Path(td)
        (d / "std").symlink_to(ROOT / "std")
        golden = {}
        for name, src in CORPUS.items():
            (d / f"{name}.nx").write_text(src)
            exe = d / f"{name}-x86"
            r = run([FRONTEND, "build", str(d / f"{name}.nx"), "-O2",
                     "-o", str(exe)])
            check(f"x86 build {name}", r.returncode == 0, r.stderr[-300:])
            if r.returncode != 0:
                continue
            r = run([str(exe)])
            golden[name] = (r.returncode, r.stdout)
            if name == "trap":
                check("x86 trap dies", r.returncode != 0 and "999" not in r.stdout,
                      f"rc={r.returncode} out={r.stdout!r}")
            else:
                check(f"x86 run {name}", r.returncode == 0, f"rc={r.returncode}")

        for target, cfg in TARGETS.items():
            sr, gcc = find_sysroot(cfg["triple"])
            qemu_user = find_qemu(cfg["qemu_user"])
            for name in CORPUS:
                obj = d / f"{name}-{target}.o"
                r = run([FRONTEND, "obj", str(d / f"{name}.nx"),
                         "--target", target, "-O2", "-o", str(obj)])
                check(f"{target} object {name}", r.returncode == 0 and obj.exists(),
                      r.stderr[-300:])
                if r.returncode != 0:
                    continue
                if not clang or sr is None:
                    skip(f"{target} link+exec {name}",
                         "clang or cross sysroot absent")
                    continue
                exe = d / f"{name}-{target}"
                r = run([clang, f"--target={cfg['triple']}",
                         f"--sysroot={sr}", f"-B{gcc}", f"-L{gcc}",
                         "-fuse-ld=lld", "-static", str(obj), "-o", str(exe)])
                check(f"{target} link {name}", r.returncode == 0,
                      r.stderr[-300:])
                if r.returncode != 0:
                    continue
                if qemu_user is None:
                    skip(f"{target} exec {name}", "qemu-user absent")
                    continue
                r = run([str(qemu_user), str(exe)], timeout=30,
                        env=qemu_env(qemu_user))
                if name == "trap":
                    check(f"{target} exec trap dies",
                          r.returncode != 0 and "999" not in r.stdout,
                          f"rc={r.returncode} out={r.stdout!r}")
                elif name == "widths":
                    check(f"{target} exec widths",
                          r.returncode == 0 and r.stdout == WIDTHS[target],
                          f"rc={r.returncode} out={r.stdout!r}")
                else:
                    want = golden.get(name, (0, ""))[1]
                    check(f"{target} exec {name}",
                          r.returncode == 0 and r.stdout == want,
                          f"rc={r.returncode} out={r.stdout!r} want={want!r}")
            # seed-compiled object, linked and executed
            obj = d / f"seed-{target}.o"
            r = run([SEED, "obj", str(d / "arith.nx"), "--target", target,
                     "-O2", "-o", str(obj)])
            check(f"{target} seed object", r.returncode == 0, r.stderr[-300:])
            if r.returncode == 0 and clang and sr is not None and qemu_user:
                exe = d / f"seed-{target}"
                r = run([clang, f"--target={cfg['triple']}", f"--sysroot={sr}",
                         f"-B{gcc}", f"-L{gcc}", "-fuse-ld=lld", "-static",
                         str(obj), "-o", str(exe)])
                check(f"{target} seed link", r.returncode == 0, r.stderr[-300:])
                if r.returncode == 0:
                    r = run([str(qemu_user), str(exe)], timeout=30,
                            env=qemu_env(qemu_user))
                    want = golden.get("arith", (0, ""))[1]
                    check(f"{target} seed exec",
                          r.returncode == 0 and r.stdout == want,
                          f"rc={r.returncode} out={r.stdout!r}")
            else:
                skip(f"{target} seed link+exec", "clang/sysroot/qemu absent")
            # freestanding boot image
            qemu_sys = find_qemu(cfg["qemu_sys"])
            boot_obj = d / f"boot-{target}.o"
            r = run([FRONTEND, "obj", str(ROOT / "baremetal" / cfg["boot_src"]),
                     "--freestanding", "--target", target, "-O2",
                     "-o", str(boot_obj)])
            check(f"{target} boot object", r.returncode == 0, r.stderr[-300:])
            if r.returncode != 0 or not clang or not lld:
                skip(f"{target} boot link+run", "clang/ld.lld absent")
                continue
            start_obj = d / f"start-{target}.o"
            r = run([clang, f"--target={cfg['start_target']}"] +
                    cfg["start_flags"] +
                    ["-c", str(ROOT / "baremetal" / cfg["boot_start"]),
                     "-o", str(start_obj)])
            elf = d / f"boot-{target}.elf"
            if r.returncode == 0:
                r = run([lld, "-T", str(ROOT / "baremetal" / cfg["boot_ld"]),
                         "-o", str(elf), str(start_obj), str(boot_obj)])
            check(f"{target} boot link", r.returncode == 0 and elf.exists(),
                  r.stderr[-300:])
            if r.returncode != 0:
                continue
            if qemu_sys is None:
                skip(f"{target} boot run", "qemu-system absent")
                continue
            share = qemu_sys.parent.parent / "share/qemu"
            args = [str(qemu_sys)]
            if share.is_dir():
                args += ["-L", str(share)]
            args += cfg["sys_args"] + ["-kernel", str(elf), "-nographic",
                                        "-nic", "none", "-semihosting"]
            try:
                r = run(args, timeout=30, env=qemu_env(qemu_sys))
                check(f"{target} boot marker+exit",
                      r.returncode == 0 and "Nox-BOOT-OK" in r.stdout,
                      f"rc={r.returncode} out={r.stdout!r} err={r.stderr[-200:]!r}")
            except subprocess.TimeoutExpired:
                check(f"{target} boot marker+exit", False, "timeout")
    for s in skipped:
        print("SKIP", s)
    for f in failures:
        print("FAIL", f)
    if failures:
        print(f"cross: {len(failures)} failures of {checks} checks "
              f"({len(skipped)} skipped)")
        return 1
    print(f"cross: {checks} checks passed ({len(skipped)} skipped)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
