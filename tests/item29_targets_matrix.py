#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 29: S8.1 verified target matrix, scoped.

The claim is exactly the matrix in SEMANTICS S8.1:
x86-64 Linux executed natively; aarch64/armv7/riscv64
executed under qemu-user; Windows object/link/Wine;
macOS (x86_64 + arm64) object/link only; wasm32 under
Node WASI. Native Windows and native macOS execution
are external evidence still owed: they are SKIP-labelled
here, never passes. No physical hardware has run Nox
code. tests/abi.py, tests/cross.py and tests/platforms.py
carry the deeper ABI/boot/DLL matrices.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []
skips = []
areas = {}

SRC = """
function fib(n:int):int {
    if n<2 { return n; }
    return fib(n-1)+fib(n-2); }
print(fib(15));
print(42);
"""
WANT = "610\n42\n"

# target -> (IR triple fragment, object/exe magic prefix)
TARGETS = {
    "x86_64": ("x86_64-unknown-linux-gnu", b"\x7fELF"),
    "aarch64": ("aarch64-unknown-linux-gnu", b"\x7fELF"),
    "armv7": ("armv7-unknown-linux-gnueabihf", b"\x7fELF"),
    "riscv64": ("riscv64-unknown-linux-gnu", b"\x7fELF"),
    "windows": ("x86_64-pc-windows-gnu", b"MZ"),
    "macos": ("x86_64-apple-darwin", b"\xcf\xfa\xed\xfe"),
    "macos-arm64": ("arm64-apple-darwin",
                    b"\xcf\xfa\xed\xfe"),
    "wasm32": ("wasm32", b"\x00asm"),
}
QEMU = {"aarch64": "qemu-aarch64-static",
        "armv7": "qemu-arm-static",
        "riscv64": "qemu-riscv64-static"}


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


def skip(area, name, why):
    skips.append(f"{area}/{name}")
    print(f"SKIP {area}/{name} ({why})")


def run(cmd, timeout=120, env=None):
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, cwd=ROOT, env=env)


def find_tool(name, env_var, extra):
    candidates = []
    if os.environ.get(env_var):
        candidates.append(Path(os.environ[env_var]))
    found = shutil.which(name)
    if found:
        candidates.append(Path(found))
    candidates.extend(extra)
    for c in candidates:
        if c.exists() and os.access(c, os.X_OK):
            return c
    return None


def qemu_env(qemu):
    env = dict(os.environ)
    root = qemu.parent.parent.parent
    libs = [str(root / "usr/lib/x86_64-linux-gnu"),
            str(root / "lib/x86_64-linux-gnu")]
    libs = [l for l in libs if Path(l).is_dir()]
    if libs:
        env["LD_LIBRARY_PATH"] = ":".join(
            libs + ([env["LD_LIBRARY_PATH"]]
                    if env.get("LD_LIBRARY_PATH") else []))
    return env


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        entry = tmp / "hello.nx"
        entry.write_text(SRC)
        built = {}
        for target, (triple, magic) in TARGETS.items():
            r = run([SELF, "ir", str(entry),
                     "--target", target])
            check("matrix", f"{target}-ir-triple",
                  r.returncode == 0 and triple in r.stdout,
                  (r.stdout + r.stderr)[:300])
            exe = tmp / f"hello-{target}"
            r = run([SELF, "build", str(entry), "-O2",
                     "--target", target, "-o", str(exe)])
            ok = r.returncode == 0 and exe.exists()
            check("matrix", f"{target}-build", ok,
                  (r.stdout + r.stderr)[:300])
            if ok:
                built[target] = exe
                data = exe.read_bytes()
                check("matrix", f"{target}-magic",
                      data.startswith(magic),
                      f"magic={data[:4]!r}")
        # Seed object emission for its subset.
        # Seed subset: no wasm32/avr/msp430/cortex-m.
        for target in ("x86_64", "aarch64", "windows",
                       "macos"):
            obj = tmp / f"seed-{target}.o"
            r = run([SEED, "obj", str(entry),
                     "--target", target, "-o", str(obj)])
            check("matrix", f"seed-{target}-obj",
                  r.returncode == 0 and obj.exists()
                  and obj.stat().st_size > 0,
                  (r.stdout + r.stderr)[:300])

        # Native execution: x86-64 Linux only.
        if "x86_64" in built:
            r = run([str(built["x86_64"])], timeout=30)
            check("exec", "x86_64-native",
                  r.returncode == 0 and r.stdout == WANT,
                  f"rc={r.returncode} out={r.stdout!r}")
        for target, qname in QEMU.items():
            qemu = find_tool(
                qname, "NIX_QEMU_DIR",
                [Path.home() / "workspace/qemu-local/usr/bin"
                 / qname])
            if qemu is None or target not in built:
                skip("exec", f"{target}-qemu",
                     "qemu-user absent")
                continue
            triple = {"aarch64": "aarch64-linux-gnu",
                      "armv7": "arm-linux-gnueabihf",
                      "riscv64": "riscv64-linux-gnu"}[target]
            sysroot = (Path.home() / "workspace"
                       / "cross-sysroot/usr" / triple)
            cmd = [str(qemu)]
            if sysroot.is_dir():
                cmd += ["-L", str(sysroot)]
            cmd.append(str(built[target]))
            r = run(cmd, timeout=60, env=qemu_env(qemu))
            check("exec", f"{target}-qemu",
                  r.returncode == 0 and r.stdout == WANT,
                  f"rc={r.returncode} out={r.stdout!r} "
                  f"err={r.stderr[:200]!r}")
        # Windows under Wine; native Windows owed.
        wine = find_tool(
            "wine64", "NIX_WINE",
            [Path.home() / "workspace/wine-local/root"
             "/usr/lib/wine/wine64"])
        if wine is None or "windows" not in built:
            skip("exec", "windows-wine", "wine absent")
        else:
            # Wine env per tests/platforms.py (item 28-B:
            # TMPDIR must be unset; WINEDLLPATH points at
            # the extracted Wine tree).
            env = dict(os.environ)
            wine_root = wine.resolve().parents[3]
            dlls = (wine_root
                    / "usr/lib/x86_64-linux-gnu/wine")
            mingw_dlls = (wine_root
                          / "usr/x86_64-w64-mingw32/lib")
            if dlls.is_dir():
                env["WINEDLLPATH"] = f"{dlls}:{mingw_dlls}"
            # Prefix outside /tmp: tmpfs is too small for
            # the Wine registry (tests/platforms.py).
            prefix = Path(tempfile.mkdtemp(
                prefix=".item29-wine-", dir=ROOT))
            env["WINEPREFIX"] = str(prefix)
            env["WINEDEBUG"] = "-all"
            env.pop("TMPDIR", None)
            env["WINEDLLOVERRIDES"] = "mscoree,mshtml="
            r = run([str(wine), str(built["windows"])],
                    timeout=180, env=env)
            if WANT.strip() not in r.stdout:
                # First-run wineboot races: one retry.
                r = run([str(wine), str(built["windows"])],
                        timeout=180, env=env)
            shutil.rmtree(prefix, ignore_errors=True)
            check("exec", "windows-wine",
                  WANT.strip() in r.stdout,
                  f"rc={r.returncode} out={r.stdout!r} "
                  f"err={r.stderr[:200]!r}")
        skip("exec", "windows-native",
             "external evidence owed: no native Windows "
             "has run Nox code")
        skip("exec", "macos-native",
             "external evidence owed: object/link only, "
             "no native macOS has run Nox code")
        skip("exec", "macos-arm64-native",
             "external evidence owed: object/link only")
        # wasm32 under Node WASI.
        node = shutil.which("node")
        if node is None or "wasm32" not in built:
            skip("exec", "wasm32-node-wasi", "node absent")
        else:
            runner = tmp / "run.mjs"
            runner.write_text(
                "import { WASI } from 'node:wasi';\n"
                "import { readFile } from 'node:fs/promises';\n"
                "const wasi = new WASI({ version: 'preview1',"
                " args: ['hello'] });\n"
                "const bytes = await readFile(process.argv[2]);\n"
                "const { instance } = await "
                "WebAssembly.instantiate(bytes,\n"
                "  { wasi_snapshot_preview1: "
                "wasi.wasiImport });\n"
                "process.exit(wasi.start(instance));\n")
            r = run([node, "--no-warnings", str(runner),
                     str(built["wasm32"])], timeout=60)
            check("exec", "wasm32-node-wasi",
                  r.returncode == 0 and r.stdout == WANT,
                  f"rc={r.returncode} out={r.stdout!r} "
                  f"err={r.stderr[:200]!r}")

    # Docs scope must match the matrix claim.
    semantics = (ROOT / "SEMANTICS.md").read_text()
    for phrase in ["native smoke not verified",
                   "execution and native smoke not verified",
                   "no physical hardware",
                   "native Windows, or native macOS has run"]:
        check("docs", f"s81-scope-{phrase[:24]}",
              phrase in semantics, f"missing {phrase!r}")
    print()
    for area in sorted(areas):
        p, f = areas[area]
        print(f"{area}: pass={p} fail={f}")
    print(f"item29_targets_matrix: "
          f"{checks - len(failures)}/{checks} checks, "
          f"{len(failures)} failures, {len(skips)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
