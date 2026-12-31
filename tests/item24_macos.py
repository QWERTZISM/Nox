#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 24 macOS compiler build readiness gate.

Source invariants (bundled abilist symbols, Darwin dlfcn
values, libLLVM candidates, host-default target, BUILDING.md
labels) plus, when clang + ld.lld are present, a real
cross-compile of the seed/bridge/backend/runtime seams for
x86_64 and arm64 Mach-O against the bundled headers and a
darwin-flavor link against the bundled abilists. Execution on
a real Mac is owed and is not claimed here; missing tools are
reported as skipped, never as pass.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
passed = failed = skipped = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"PASS {name}")
    else:
        failed += 1
        print(f"FAIL {name} {detail}")


def skip(name, why):
    global skipped
    skipped += 1
    print(f"SKIP {name} ({why})")


def read(rel):
    return (ROOT / rel).read_text(errors="replace")


# --- Bundled libSystem abilist carries the seed/driver symbols.
tbd = read("libc/abilists/macos/libSystem.tbd")
for sym in ("___bzero", "_bzero", "_isalnum", "_isalpha",
            "_isdigit", "_isspace", "_strtof", "_dlopen",
            "_dlsym", "__NSGetExecutablePath", "_realpath",
            "_mkstemp", "_fork", "_waitpid"):
    check(f"tbd symbol {sym}", f" {sym}," in tbd or f" {sym} ]" in tbd)

# --- Darwin dlfcn values, not glibc values.
dlfcn = read("libc/include/dlfcn.h")
check("dlfcn apple branch", "#if defined(__APPLE__)" in dlfcn)
for define in ("#define RTLD_LOCAL 0x4", "#define RTLD_GLOBAL 0x8",
               "#define RTLD_DEFAULT ((void *)-2)"):
    check(f"dlfcn {define}", define in dlfcn)

# --- Backend libLLVM candidates + Apple error text.
backend = read("src/backend.c")
for cand in ("@executable_path/libLLVM.dylib", "libLLVM-20.dylib",
             "/opt/homebrew/opt/llvm@19/lib/libLLVM.dylib",
             "/usr/local/opt/llvm@19/lib/libLLVM.dylib",
             "NIX_LLVM_LIB=/path/to/libLLVM.dylib"):
    check(f"backend candidate {cand}", cand in backend)

# --- Host-default target wiring.
commands = read("bootstrap/commands.nx")
check("commands host target extern",
      "extern function bridge_host_target():int;" in commands)
check("commands macos-arm64 default", 'target="macos-arm64"' in commands)
check("version line platform-neutral",
      "place libLLVM beside the driver" in commands
      and "libLLVM.dll beside" not in commands)
bridge = read("bootstrap/bridge.c")
check("bridge host target", "int bridge_host_target(void)" in bridge)
check("bridge darwin arch pin", '"-arch"' in bridge)
check("bridge apple no_pie", '"-no_pie"' in bridge)
seed = read("src/nix.c")
check("seed host target", 'host_target="macos-arm64"' in seed)
check("seed apple no_pie", '"-no_pie"' in seed)

# --- Build/packaging wiring.
makefile = read("Makefile")
check("makefile macos-driver", "macos-driver:" in makefile)
check("makefile brew llvm probe", "llvm@$$v" in makefile)
check("makefile nx-native crypto conditional",
      "$(HOST_CRYPTO_LIBS)" in makefile)
check("release excludes dist-macos",
      '"dist-macos"' in read("release.py"))
check("defcache linux-only",
      'sys.platform.startswith("linux")' in
      read("tools/tooling/defcache.py"))
check("nx separate link darwin crypto",
      'sys.platform == "darwin"' in read("nx"))

# --- BUILDING.md labels: owed execution, no signing claim,
# ENOSYS capability limits named.
building = read("BUILDING.md")
for phrase in ("macOS compiler build (item 24)",
               "Intel and Apple Silicon GitHub runners", "unsigned",
               "no notarization is claimed",
               "return ENOSYS (-38) on macOS",
               "make -o nxc-self macos-driver"):
    check(f"BUILDING label {phrase!r}", phrase in building)

# --- Cross-compile + link both architectures.
clang = shutil.which("clang")
lld = shutil.which("ld.lld")
sources = ["bootstrap/bridge.c", "bootstrap/libc_link.c",
           "src/backend.c", "src/nix.c", "std/threads.c",
           "std/audit.c", "std/host.c", "std/nx_host.c"]
tbds = [f"libc/abilists/macos/lib{name}.tbd"
        for name in ("System", "sqlite3", "z", "bz2")]
if not clang or not lld:
    skip("macos cross-compile", "clang/ld.lld not on PATH")
else:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "main.c").write_text(
            "int main(void){return 0;}\n")
        for arch, triple in (("x86_64", "x86_64-apple-darwin"),
                             ("arm64", "arm64-apple-darwin")):
            objects = []
            warnings = []
            ok = True
            for src in sources + [str(tmp / "main.c")]:
                obj = tmp / f"{arch}-{Path(src).stem}.o"
                objects.append(obj)
                result = subprocess.run(
                    [clang, f"--target={triple}",
                     "-mmacosx-version-min=13.0", "-nostdinc",
                     "-Ilibc/include", "-Istd", "-O2",
                     "-std=c17", "-Wall", "-Wextra", "-Wpedantic",
                     "-ffunction-sections", "-fdata-sections",
                     '-DNIX_LLVM_SONAME=""', "-c", src, "-o", obj],
                    cwd=ROOT, capture_output=True, text=True)
                if result.returncode != 0:
                    ok = False
                    print(result.stdout, result.stderr)
                warnings += [line for line in
                             result.stderr.splitlines()
                             if "warning:" in line]
            check(f"{arch} seam/seed compile", ok)
            check(f"{arch} compile warning-free", not warnings,
                  "; ".join(warnings[:3]))
            # Mach-O 64-bit magic, little-endian: cf fa ed fe.
            magic = objects[0].read_bytes()[:4] if ok else b""
            check(f"{arch} Mach-O object magic",
                  magic == bytes.fromhex("cffaedfe"), magic.hex())
            by_stem = {obj.name.split("-", 1)[1][:-2]: obj
                       for obj in objects}
            links = (
                ("driver", ["main", "bridge", "libc_link",
                            "backend", "threads", "audit",
                            "host", "nx_host"]),
                ("seed", ["nix", "backend"]),
            )
            for label, stems in links:
                exe = tmp / f"{arch}-{label}-probe"
                result = subprocess.run(
                    [lld, "-flavor", "darwin", "-arch", arch,
                     "-platform_version", "macos", "13.0", "13.0",
                     "-o", exe, *[by_stem[s] for s in stems],
                     *[ROOT / t for t in tbds]],
                    capture_output=True, text=True)
                check(f"{arch} darwin {label} link",
                      result.returncode == 0,
                      result.stderr.strip()[:300])

print(f"item24_macos: {passed} passed, {failed} failed, "
      f"{skipped} skipped")
sys.exit(1 if failed else 0)
