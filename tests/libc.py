#!/usr/bin/env python3
"""0.88: bundled libc headers/stub libraries (Zig-inspired).

Cross-builds hello/backend/Nui fixtures for every target with zero
SDK/sysroot setup: the driver generates stub libraries from the
bundled abilists/.def/.tbd files into a cache (here a fresh temp
cache, proving generation from scratch) and cross-compiles the
runtime seams against the bundled headers. glibc stubs carry the
oldest symbol versions, so binaries reference e.g. GLIBC_2.2.5 on
x86_64 and run on older glibc than the build host.

Evidence labels: qemu/Wine execution where an emulator exists,
macOS and musl are link-labelled only (no musl loader / no macOS
host here), native Windows/macOS execution is never claimed.
Missing clang/ld.lld/qemu/Wine turns dependent checks into
explicit SKIP lines -- never counted as passes.
"""
import os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NXC = str(ROOT / "nxc")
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

def run(args, cwd=None, timeout=180, env=None):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd or ROOT, env=env)

HELLO_OUT = "hello-nix\n81\n3.14286\n"
BACKEND_OUT = '200\n{"status": "ok"}\n'
NUI_OUT = "true\ntrue\nnui-ok\n"

CLANG = os.environ.get("NIX_CLANG") or shutil.which("clang")
LLD = os.environ.get("NIX_LLD") or shutil.which("ld.lld")

def find_qemu(arch):
    names = {"aarch64": "qemu-aarch64-static", "armv7": "qemu-arm-static",
             "riscv64": "qemu-riscv64-static"}
    env_dir = os.environ.get("NIX_QEMU_DIR")
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir) / names[arch])
    found = shutil.which(names[arch]) or shutil.which(
        names[arch].replace("-static", ""))
    if found:
        candidates.append(Path(found))
    candidates.append(Path.home() / "workspace/qemu-local/usr/bin"
                      / names[arch])
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None

def sysroot(arch):
    triples = {"aarch64": "aarch64-linux-gnu",
               "armv7": "arm-linux-gnueabihf",
               "riscv64": "riscv64-linux-gnu"}
    base = os.environ.get("NIX_CROSS_SYSROOT")
    roots = [Path(base)] if base else []
    roots.append(Path.home() / "workspace/cross-sysroot")
    for root in roots:
        cand = root / "usr" / triples[arch]
        if cand.is_dir():
            return str(cand)
    return None

def find_wine():
    env = os.environ.get("NIX_WINE")
    if env:
        return env if os.access(env, os.X_OK) else None
    found = shutil.which("wine64") or shutil.which("wine")
    if found:
        return found
    cand = (Path.home()
            / "workspace/wine-local/root/usr/lib/wine/wine64")
    return str(cand) if cand.is_file() else None

WINE = find_wine()

def wine_run(exe, prefix, timeout=180):
    env = dict(os.environ)
    wine_root = Path(WINE).resolve().parents[3]
    unix = wine_root / "usr/lib/x86_64-linux-gnu/wine/x86_64-unix"
    dlls = wine_root / "usr/lib/x86_64-linux-gnu/wine"
    mingw_dlls = wine_root / "usr/x86_64-w64-mingw32/lib"
    if unix.is_dir():
        env["LD_LIBRARY_PATH"] = str(unix)
        env["WINEDLLPATH"] = f"{dlls}:{mingw_dlls}"
    env["WINEPREFIX"] = str(prefix)
    env["WINEDEBUG"] = "-all"
    env.pop("TMPDIR", None)  # item28-B: Wine 9.0 wineserver aborts (free(): invalid pointer) with any TMPDIR set
    env["WINEDLLOVERRIDES"] = "mscoree,mshtml="
    args = [WINE, str(exe)]
    if shutil.which("xvfb-run"):
        args = ["xvfb-run", "-a"] + args
    last = None
    for attempt in range(2):
        try:
            r = run(args, cwd=Path(exe).parent, timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            class R:
                returncode = -1
                stdout = ""
                stderr = "wine timeout"
            last = R()
            continue
        last = r
        blob = (r.stdout + r.stderr).lower()
        infra = any(s in blob for s in (
            "wineboot", "could not open display", "x connection",
            "no protocol specified", "cannot open display"))
        if r.returncode == 0 or not infra or attempt == 1:
            return r
    return last

def magic_ok(path, target):
    data = Path(path).read_bytes()[:64]
    if target in ("macos", "macos-arm64"):
        return data[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe")
    if target == "windows":
        return data[:2] == b"MZ"
    if data[:4] != b"\x7fELF":
        return False
    machine = struct.unpack("<H", data[18:20])[0]
    want = {"x86_64": 62, "aarch64": 183, "armv7": 40,
            "riscv64": 243}[target]
    return machine == want

def glibc_ceiling(path):
    r = run(["readelf", "--dyn-syms", str(path)], timeout=30)
    versions = set(re.findall(r"GLIBC_(\d+)\.(\d+)(?:\.(\d+))?",
                              r.stdout))
    if not versions:
        return None
    return max(tuple(int(x or 0) for x in v) for v in versions)

def main():
    env = dict(os.environ)
    for var in ("NIX_WINDOWS_CC", "NIX_MACOS_CC"):
        env.pop(var, None)
    # Wine prefixes overflow small tmpfs /tmp mounts; use the
    # project filesystem for the scratch tree.
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        cache = Path(d, "libc-cache")
        env["NIX_LIBC_CACHE"] = str(cache)
        # Imports resolve relative to the entry file.
        os.symlink(ROOT / "std", Path(d, "std"))
        sources = {}
        for name in ("hello", "backend", "nui_app"):
            src = Path(d, f"{name}.nx")
            shutil.copy(ROOT / f"tests/fixtures/libc/{name}.nx", src)
            sources[name] = src

        def build(name, target, extra=()):
            out = Path(d, f"{name}-{target}{'-'.join(extra)}.bin")
            args = [NXC, "build", str(sources[name]), "--target",
                    target, *extra, "-o", str(out)]
            r = run(args, env=env)
            return out, r

        if not CLANG or not LLD:
            for target in ("x86_64", "aarch64", "armv7", "riscv64",
                           "windows", "macos", "macos-arm64"):
                skip(f"bundled hello {target}",
                     "clang/ld.lld absent")
            skip("bundled backend/nui/musl", "clang/ld.lld absent")
        else:
            # Hello: every target, zero SDK/sysroot setup.
            hello_bins = {}
            for target in ("x86_64", "aarch64", "armv7", "riscv64",
                           "windows", "macos", "macos-arm64"):
                extra = ("--libc", "glibc") if target == "x86_64" else ()
                out, r = build("hello", target, extra)
                ok = (r.returncode == 0 and out.is_file()
                      and magic_ok(out, target))
                check(f"bundled hello build {target}", ok,
                      r.stdout[:200] + r.stderr[:300])
                if ok:
                    hello_bins[target] = out
            # glibc version ceilings: oldest-version stubs.
            if "x86_64" in hello_bins and shutil.which("readelf"):
                check("hello x86_64 glibc ceiling 2.2.5",
                      glibc_ceiling(hello_bins["x86_64"]) == (2, 2, 5),
                      str(glibc_ceiling(hello_bins["x86_64"])))
            if "aarch64" in hello_bins and shutil.which("readelf"):
                check("hello aarch64 glibc ceiling 2.17",
                      glibc_ceiling(hello_bins["aarch64"]) == (2, 17, 0),
                      str(glibc_ceiling(hello_bins["aarch64"])))
            # Execution: native x86_64, qemu cross, Wine windows.
            if "x86_64" in hello_bins:
                r = run([str(hello_bins["x86_64"])], timeout=30)
                check("bundled hello run x86_64 native",
                      r.returncode == 0 and r.stdout == HELLO_OUT,
                      f"rc={r.returncode} out={r.stdout!r}")
            for target in ("aarch64", "armv7", "riscv64"):
                if target not in hello_bins:
                    continue
                qemu, root = find_qemu(target), sysroot(target)
                if not qemu or not root:
                    skip(f"bundled hello run {target}",
                         "qemu/sysroot absent")
                    continue
                r = run([qemu, "-L", root, str(hello_bins[target])],
                        timeout=60)
                check(f"bundled hello run {target} qemu",
                      r.returncode == 0 and r.stdout == HELLO_OUT,
                      f"rc={r.returncode} out={r.stdout!r} "
                      f"err={r.stderr[:200]!r}")
            prefix = Path(d, "wine-prefix")
            if "windows" in hello_bins:
                if not WINE:
                    skip("bundled hello run windows", "wine absent")
                else:
                    exe = Path(d, "hello-windows.exe")
                    shutil.copy(hello_bins["windows"], exe)
                    r = wine_run(exe, prefix)
                    check("bundled hello run windows wine",
                          r.returncode == 0
                          and HELLO_OUT.strip() in r.stdout,
                          f"rc={r.returncode} out={r.stdout!r} "
                          f"err={r.stderr[:200]!r}")
            # macOS: link-labelled only, libSystem referenced.
            for target in ("macos", "macos-arm64"):
                if target in hello_bins:
                    blob = hello_bins[target].read_bytes()
                    check(f"bundled hello {target} libSystem link",
                          b"libSystem" in blob, "no libSystem load")
            # musl: link-labelled, interp + SONAME per arch.
            for target, interp in (
                    ("x86_64", b"ld-musl-x86_64"),
                    ("aarch64", b"ld-musl-aarch64"),
                    ("armv7", b"ld-musl-armhf"),
                    ("riscv64", b"ld-musl-riscv64")):
                out, r = build("hello", target, ("--libc", "musl"))
                blob = out.read_bytes() if out.is_file() else b""
                check(f"bundled musl hello link {target}",
                      r.returncode == 0 and interp in blob
                      and b"libc.musl-" in blob,
                      r.stdout[:200] + r.stderr[:300])
            # Backend: seams cross-compiled, qemu + Wine execute,
            # macos-arm64 link-labelled.
            out, r = build("backend", "aarch64")
            check("bundled backend build aarch64",
                  r.returncode == 0 and magic_ok(out, "aarch64"),
                  r.stdout[:200] + r.stderr[:300])
            if r.returncode == 0:
                qemu, root = find_qemu("aarch64"), sysroot("aarch64")
                if not qemu or not root:
                    skip("bundled backend run aarch64",
                         "qemu/sysroot absent")
                else:
                    runtime = cache / "glibc-aarch64" / "runtime"
                    r = run([qemu, "-L", root, "-E",
                             f"LD_LIBRARY_PATH={runtime}", str(out)],
                            timeout=60)
                    check("bundled backend run aarch64 qemu",
                          r.returncode == 0
                          and r.stdout == BACKEND_OUT,
                          f"rc={r.returncode} out={r.stdout!r} "
                          f"err={r.stderr[:200]!r}")
            out, r = build("backend", "windows")
            check("bundled backend build windows",
                  r.returncode == 0 and magic_ok(out, "windows"),
                  r.stdout[:200] + r.stderr[:300])
            if r.returncode == 0:
                if not WINE:
                    skip("bundled backend run windows", "wine absent")
                else:
                    exe = Path(d, "backend-windows.exe")
                    shutil.copy(out, exe)
                    r = wine_run(exe, prefix)
                    check("bundled backend run windows wine",
                          r.returncode == 0
                          and '{"status": "ok"}' in r.stdout,
                          f"rc={r.returncode} out={r.stdout!r} "
                          f"err={r.stderr[:200]!r}")
            out, r = build("backend", "macos-arm64")
            check("bundled backend link macos-arm64",
                  r.returncode == 0 and magic_ok(out, "macos-arm64"),
                  r.stdout[:200] + r.stderr[:300])
            # Nui canvas app: qemu execute, macos link-labelled.
            for target in ("armv7", "riscv64"):
                out, r = build("nui_app", target)
                check(f"bundled nui build {target}",
                      r.returncode == 0 and magic_ok(out, target),
                      r.stdout[:200] + r.stderr[:300])
                if r.returncode != 0:
                    continue
                qemu, root = find_qemu(target), sysroot(target)
                if not qemu or not root:
                    skip(f"bundled nui run {target}",
                         "qemu/sysroot absent")
                    continue
                runtime = cache / f"glibc-{target}" / "runtime"
                r = run([qemu, "-L", root, "-E",
                         f"LD_LIBRARY_PATH={runtime}", str(out)],
                        timeout=60)
                check(f"bundled nui run {target} qemu",
                      r.returncode == 0 and r.stdout == NUI_OUT,
                      f"rc={r.returncode} out={r.stdout!r} "
                      f"err={r.stderr[:200]!r}")
            out, r = build("nui_app", "macos")
            check("bundled nui link macos",
                  r.returncode == 0 and magic_ok(out, "macos"),
                  r.stdout[:200] + r.stderr[:300])
            # Bundled C headers compile standalone per family.
            c_src = Path(d, "cheader.c")
            c_src.write_text(
                "#include <stdio.h>\n#include <stdlib.h>\n"
                "#include <string.h>\n#include <pthread.h>\n"
                "int main(void){char b[32];"
                "snprintf(b,sizeof b,\"%zu\",strlen(\"Nox\"));"
                "return atoi(b)!=3;}\n")
            for triple in ("aarch64-linux-gnu",
                           "x86_64-pc-windows-msvc",
                           "arm64-apple-darwin"):
                out = Path(d, f"cheader-{triple}.o")
                r = run([CLANG, "-target", triple, "-nostdinc",
                         "-Wno-unused-command-line-argument",
                         f"-I{ROOT}/libc/include", "-std=c17",
                         "-mmacosx-version-min=13.0",
                         "-c", str(c_src), "-o", str(out)],
                        timeout=60)
                check(f"bundled headers compile {triple}",
                      r.returncode == 0 and out.is_file(),
                      r.stderr[:300])
        # Labelled errors, always-on.
        r = run([NXC, "build", str(sources["hello"]), "--target",
                 "macos", "--libc", "system", "-o",
                 str(Path(d, "sys-mac"))], env=env)
        check("macos --libc system needs NIX_MACOS_CC",
              r.returncode != 0 and "NIX_MACOS_CC" in r.stderr,
              r.stdout[:200] + r.stderr[:200])
        r = run([NXC, "build", str(sources["hello"]), "--target",
                 "windows", "--libc", "musl", "-o",
                 str(Path(d, "bad-flavor"))], env=env)
        check("--libc musl rejected for windows",
              r.returncode != 0 and "does not apply" in r.stderr,
              r.stdout[:200] + r.stderr[:200])
    for s in skipped:
        print("SKIP", s)
    for f in failures:
        print("FAIL", f)
    if failures:
        print(f"libc: {len(failures)} failures of {checks} checks "
              f"({len(skipped)} skipped)")
        return 1
    print(f"libc: {checks} checks passed ({len(skipped)} skipped)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
