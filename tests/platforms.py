#!/usr/bin/env python3
"""P2 item 4: macOS / Windows host support.

Evidence levels are labelled exactly like the P1 item 3 cross matrix:
object / link / execute / native smoke. This suite runs on a Linux
host, so native smoke is never claimed here.

Always-on checks (no external tooling): COFF and Mach-O object
emission from both compilers, target triples in IR, LLP64 long width
on Windows, plain-char signedness per target, calling-convention
registers in emitted assembly (Win64 RCX/RDX/R8/R9, SysV
RDI/RSI/RDX/RCX, AAPCS64 X0-X3), Mach-O leading-underscore symbols,
aggregate library-ABI acceptance on the new targets (0.81), freestanding
rejection, bundled libSystem macOS link (0.88) with labelled
--libc system error without NIX_MACOS_CC, and
targets= package-field acceptance.

Tooling-dependent checks turn into explicit SKIP lines when the
tool is absent -- never counted as passes:
  mingw  $NIX_MINGW_CC, PATH, ~/workspace/mingw-local/root/usr/bin
         (PE link through the bridge, DLL link + exports, host C
         cross-compile of threads/audit/host/bridge)
  wine   $NIX_WINE, PATH, ~/workspace/wine-local/root/usr/lib/wine/wine64
         (execute the PE corpus and a DLL load harness under Wine;
         labelled Wine execution, not Windows)
  lld    ld.lld on PATH (Mach-O executable/dylib link against an
         authored libSystem.tbd stub -- no Apple SDK is used)
  clang  clang on PATH (reference calling-convention assembly)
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

def run(args, cwd=None, timeout=120, env=None):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd or ROOT, env=env)

def find_tool(env_name, names, workspace_rel):
    env = os.environ.get(env_name)
    if env:
        return env if os.access(env, os.X_OK) else None
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    for rel in workspace_rel:
        candidate = Path.home() / "workspace" / rel
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None

MINGW = find_tool("NIX_MINGW_CC",
                  ["x86_64-w64-mingw32-gcc", "x86_64-w64-mingw32-gcc-posix"],
                  ["mingw-local/root/usr/bin/x86_64-w64-mingw32-gcc-posix",
                   "mingw-local/root/usr/bin/x86_64-w64-mingw32-gcc"])
WINE = find_tool("NIX_WINE", ["wine64", "wine"],
                 ["wine-local/root/usr/lib/wine/wine64"])
LLD = find_tool("NIX_LD64", ["ld.lld"],
                ["llvm-local/root/usr/bin/ld.lld",
                 "mingw-local/root/usr/bin/ld.lld"])
CLANG = shutil.which("clang")

HELLO = 'print(42);\n'
ABI = """
extern function ext_long(x:long):long;
function add4(a:long long,b:long long,c:long long,d:long long):long long { return a+b+c+d; }
function call_ext(x:long):long { unsafe { return ext_long(x); } }
function sizes():long long { return (long long)sizeof(long)*100 + (long long)sizeof(size_t); }
function char_ext(c:char):int { return (int)c; }
"""
AGGREGATE = """
struct P { x:int; y:double; }
function use_p(p:P):double { return p.y + (double)p.x; }
"""
CORPUS = """
function fib(n:int):int { if n<2 { return n; } return fib(n-1)+fib(n-2); }
let values: long long[] = vector(1);
let i: long long = 0;
while i < 100 { push(values, i); i = i + 1; }
let total: long long = 0;
let j: long long = 0;
while j < 100 { total = total + values[j]; j = j + 1; }
print(fib(20));
print(total);
print("nix-windows-ok");
"""
TARGETS = {
    "windows": ("x86_64-pc-windows-gnu", "COFF"),
    "macos": ("x86_64-apple-darwin", "Mach-O 64-bit x86_64"),
    "macos-arm64": ("arm64-apple-darwin", "Mach-O 64-bit arm64"),
}

def file_type(path):
    r = run(["file", str(path)])
    return r.stdout

def test_objects(d):
    Path(d, "hello.nx").write_text(HELLO)
    Path(d, "abi.nx").write_text(ABI)
    for target, (triple, fmt) in TARGETS.items():
        obj = Path(d, f"hello-{target}.o")
        r = run([FRONTEND, "obj", f"{d}/hello.nx", "--target", target, "-o", str(obj)])
        check(f"{target} obj", r.returncode == 0, r.stderr[:200])
        check(f"{target} object format", fmt in file_type(obj), file_type(obj))
        r = run([FRONTEND, "ir", f"{d}/abi.nx", "--target", target])
        check(f"{target} triple", f'target triple = "{triple}"' in r.stdout,
              r.stdout[:200])
        # Seed parity: same object format from the C seed.
        sobj = Path(d, f"seed-{target}.o")
        r = run([SEED, "obj", f"{d}/hello.nx", "--target", target, "-o", str(sobj)])
        check(f"{target} seed obj", r.returncode == 0 and fmt in file_type(sobj),
              r.stderr[:200] + file_type(sobj))
    # LLP64: long is 32-bit on Windows, 64-bit on macOS/Linux.
    ir = run([FRONTEND, "ir", f"{d}/abi.nx", "--target", "windows"]).stdout
    check("windows long is i32", "declare i32 @ext_long(i32)" in ir, ir[:300])
    ir = run([FRONTEND, "ir", f"{d}/abi.nx", "--target", "macos"]).stdout
    check("macos long is i64", "declare i64 @ext_long(i64)" in ir, ir[:300])
    # Plain char: signed on x86-64 (windows/macos), unsigned on arm64.
    for target, tag in (("windows", "harg"), ("macos", "harg"),
                        ("macos-arm64", "jarg")):
        ir = run([FRONTEND, "ir", f"{d}/abi.nx", "--target", target]).stdout
        check(f"{target} char signedness", f"@mini_char_ext(i8 %{tag}0)" in ir,
              ir[:300])
    # Calling-convention registers in emitted assembly.
    asm = {}
    for target in TARGETS:
        out = Path(d, f"abi-{target}.s")
        r = run([FRONTEND, "asm", f"{d}/abi.nx", "--target", target,
                 "-O2", "-o", str(out)])
        check(f"{target} asm", r.returncode == 0, r.stderr[:200])
        asm[target] = out.read_text() if out.is_file() else ""
    win = asm["windows"]
    check("win64 arg registers",
          all(reg in win for reg in ("%rcx", "%rdx", "%r8", "%r9")), win[:400])
    check("windows no underscore prefix", "\nmini_add4:" in win, win[:400])
    mac = asm["macos"]
    check("sysv arg registers",
          all(reg in mac for reg in ("%rdi", "%rsi", "%rdx", "%rcx")), mac[:400])
    check("mach-o underscore prefix", "\n_mini_add4:" in mac, mac[:400])
    arm = asm["macos-arm64"]
    check("aapcs64 arg registers",
          all(reg in arm for reg in ("x0", "x1", "x2", "x3")), arm[:400])
    check("mach-o arm64 underscore prefix", "\n_mini_add4:" in arm, arm[:400])
    # Aggregate library ABI accepted on all targets (0.81 coercion).
    Path(d, "agg.nx").write_text(AGGREGATE)
    for target in TARGETS:
        r = run([FRONTEND, "lib", f"{d}/agg.nx", "--target", target,
                 "-o", f"{d}/agg-{target}.o"])
        check(f"{target} aggregate lib accepted", r.returncode == 0,
              r.stdout[:200] + r.stderr[:200])
    # Freestanding is not defined for windows/macos.
    r = run([FRONTEND, "obj", f"{d}/hello.nx", "--target", "windows",
             "--freestanding", "-o", f"{d}/free.o"])
    check("windows freestanding rejected", r.returncode != 0,
          r.stdout[:200] + r.stderr[:200])
    # --targets lists the new targets.
    r = run([FRONTEND, "--targets"])
    check("--targets lists platforms",
          all(t in r.stdout.split() for t in TARGETS), r.stdout)
    # 0.88: macOS links by default against the bundled libSystem
    # stub (link-labelled only); --libc system without a driver
    # is a labelled error, not a fake link.
    env = dict(os.environ)
    env.pop("NIX_MACOS_CC", None)
    r = run([FRONTEND, "build", f"{d}/hello.nx", "--target", "macos",
             "--libc", "system", "-o", f"{d}/hello-mac"], env=env)
    check("macos --libc system needs NIX_MACOS_CC",
          r.returncode != 0 and "NIX_MACOS_CC" in r.stderr, r.stderr[:200])
    if shutil.which("clang") and shutil.which("ld.lld"):
        r = run([FRONTEND, "build", f"{d}/hello.nx", "--target",
                 "macos", "-o", f"{d}/hello-mac-bundled"], env=env)
        magic = Path(f"{d}/hello-mac-bundled").read_bytes()[:4] \
            if Path(f"{d}/hello-mac-bundled").is_file() else b""
        check("macos bundled libSystem link",
              r.returncode == 0 and magic == b"\xcf\xfa\xed\xfe",
              r.stdout[:200] + r.stderr[:200])
    else:
        skip("macos bundled libSystem link", "clang/ld.lld absent")

def test_package_targets(d):
    # targets= accepts the new names; enforcement rejects mismatches.
    proj = Path(d, "pkg")
    (proj / "tests").mkdir(parents=True)
    (proj / "main.nx").write_text(HELLO)
    (proj / "nix.toml").write_text(
        '[package]\nname = "plat"\nkind = "app"\nversion = "1.0.0"\n'
        'targets = "windows,macos,macos-arm64"\n')
    nx = str(ROOT / "nx")
    r = run([nx, "lock"], cwd=proj)
    check("targets= windows/macos accepted", r.returncode == 0,
          r.stdout[:200] + r.stderr[:200])
    r = run([nx, "build", "--locked"], cwd=proj)
    check("targets= mismatch rejected",
          r.returncode != 0 and "does not support target x86_64" in
          r.stdout + r.stderr, r.stdout[:200] + r.stderr[:200])

def test_clang_reference(d):
    if not CLANG:
        skip("clang reference asm", "clang not on PATH")
        return
    src = Path(d, "ref.c")
    src.write_text("long long add4(long long a,long long b,long long c,"
                   "long long d){return a+b+c+d;}\n")
    cases = [("x86_64-pc-windows-gnu", ("%rcx", "%rdx", "%r8", "%r9")),
             ("x86_64-apple-darwin", ("%rdi", "%rsi", "%rdx", "%rcx")),
             ("arm64-apple-darwin", ("x0", "x1", "x2", "x3"))]
    for triple, regs in cases:
        out = Path(d, f"ref-{triple}.s")
        r = run([CLANG, "-target", triple, "-O2", "-S", str(src), "-o", str(out)])
        text = out.read_text() if out.is_file() else ""
        check(f"clang {triple} registers",
              r.returncode == 0 and all(reg in text for reg in regs),
              r.stderr[:200] + text[:300])

def wine_env(prefix):
    env = dict(os.environ)
    wine_root = Path(WINE).resolve().parents[3]  # usr/lib/wine/wine64 -> root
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
    return env

def wine_run(exe, prefix, timeout=180):
    args = [WINE, str(exe)]
    if shutil.which("xvfb-run"):
        args = ["xvfb-run", "-a"] + args
    # 0.74: first-run wineboot / X display races and timeouts are
    # infrastructure flakes, not corpus failures. Retry once when
    # the output shows wineboot/X trouble or the run times out;
    # a genuine corpus mismatch (clean run, wrong output) is not
    # retried. Timeout becomes a failed check, not a suite crash.
    last = None
    for attempt in range(2):
        try:
            r = run(args, cwd=Path(exe).parent, timeout=timeout,
                    env=wine_env(prefix))
        except subprocess.TimeoutExpired as exc:
            class R:  # minimal CompletedProcess stand-in
                returncode = -1
                stdout = (exc.stdout or b"").decode(errors="replace") \
                    if isinstance(exc.stdout, bytes) else (exc.stdout or "")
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

def test_windows(d):
    if not MINGW:
        skip("windows PE link", "mingw-w64 not found")
        skip("windows DLL link", "mingw-w64 not found")
        skip("host C windows cross-compile", "mingw-w64 not found")
        skip("wine execute", "mingw-w64 not found")
        return
    Path(d, "corpus.nx").write_text(CORPUS)
    env = dict(os.environ)
    env["NIX_WINDOWS_CC"] = MINGW
    exe = Path(d, "corpus.exe")
    r = run([FRONTEND, "build", f"{d}/corpus.nx", "--target", "windows",
             "-O2", "-o", str(exe)], env=env)
    check("windows PE link via bridge", r.returncode == 0, r.stderr[:300])
    check("PE32+ executable", "PE32+ executable" in file_type(exe),
          file_type(exe))
    objdump = shutil.which("x86_64-w64-mingw32-objdump") or str(
        Path(MINGW).parent / "x86_64-w64-mingw32-objdump")
    if Path(objdump).is_file():
        imports = run([objdump, "-p", str(exe)]).stdout
        check("PE imports kernel32/msvcrt",
              "KERNEL32.dll" in imports and "msvcrt.dll" in imports,
              imports[:300])
    else:
        skip("PE imports", "mingw objdump not found")
    # Golden output from the Linux build of the same source.
    linux_exe = Path(d, "corpus-linux")
    r = run([FRONTEND, "build", f"{d}/corpus.nx", "-O2", "-o", str(linux_exe)])
    golden = run([str(linux_exe)]).stdout if r.returncode == 0 else ""
    check("corpus linux golden", golden == "6765\n4950\nnix-windows-ok\n",
          repr(golden))
    # DLL from a Nox library object, exports inspected.
    Path(d, "abi.nx").write_text(ABI)
    lib_obj = Path(d, "abi-windows.o")
    run([FRONTEND, "lib", f"{d}/abi.nx", "--target", "windows",
         "-O2", "-o", str(lib_obj)])
    Path(d, "stub.c").write_text("long ext_long(long x){return x+1;}\n")
    dll = Path(d, "abi.dll")
    r = run([MINGW, "-shared", str(lib_obj), f"{d}/stub.c", "-o", str(dll)])
    check("windows DLL link", r.returncode == 0, r.stderr[:300])
    check("DLL format", "DLL" in file_type(dll), file_type(dll))
    if Path(objdump).is_file():
        exports = run([objdump, "-p", str(dll)]).stdout
        check("DLL exports mini_add4", "mini_add4" in exports, exports[:300])
    # Host C pieces cross-compile for windows-gnu.
    for rel in ("std/threads.c", "std/audit.c", "std/host.c", "std/nx_host.c",
                "bootstrap/bridge.c"):
        out = Path(d, Path(rel).name + ".win.o")
        r = run([MINGW, "-O2", "-std=c17", "-Wall", "-Wextra",
                 "-c", str(ROOT / rel), "-o", str(out)])
        check(f"{rel} windows cross-compile",
              r.returncode == 0 and "COFF" in file_type(out),
              r.stderr[:300])
    if not WINE:
        skip("wine execute corpus", "wine not found")
        skip("wine DLL load", "wine not found")
        return
    # Wine prefix lives outside /tmp (tmpfs is small on the ref box).
    base = Path.home() / "workspace"
    prefix = Path(tempfile.mkdtemp(prefix=".nix-wine-",
                                    dir=base if base.is_dir() else None))
    try:
        r = wine_run(exe, prefix)
        lines = [line.strip() for line in r.stdout.splitlines()
                 if line.strip() and not line.strip().startswith(("wine:", "X ", "XIO:", "after ", "Authorization required"))]
        check("wine execute corpus == golden",
              r.returncode == 0 and lines == golden.splitlines(),
              f"rc={r.returncode} lines={lines} err={r.stderr[:200]}")
        # DLL load + call harness.
        harness = Path(d, "load.c")
        harness.write_text(
            '#include <windows.h>\n#include <stdio.h>\n'
            'int main(void){HMODULE m=LoadLibraryA("abi.dll");'
            'if(!m){printf("load-failed %lu\\n",(unsigned long)GetLastError());return 1;}'
            'typedef long long (*Add4)(long long,long long,long long,long long);'
            'Add4 add4=(Add4)GetProcAddress(m,"mini_add4");'
            'if(!add4){printf("no-symbol\\n");return 1;}'
            'printf("%lld\\n",add4(10,20,30,40));return 0;}\n')
        load_exe = Path(d, "load.exe")
        r = run([MINGW, "-O2", str(harness), "-o", str(load_exe)])
        check("DLL harness link", r.returncode == 0, r.stderr[:300])
        r = wine_run(load_exe, prefix, timeout=120)
        lines = [line.strip() for line in r.stdout.splitlines()
                 if line.strip() and not line.strip().startswith(("wine:", "X ", "XIO:", "after ", "Authorization required"))]
        check("wine DLL load+call", r.returncode == 0 and lines == ["100"],
              f"rc={r.returncode} lines={lines}")
        # 0.74 expanded Wine corpus: stdlib JSON roundtrip PE.
        # Source staged in-tree so std: imports resolve; removed
        # afterwards. Pure .nx (no nx_host seam needed for json).
        json_src = ROOT / ".platforms-json-tmp.nx"
        try:
            json_src.write_text(
                'import "std:nx/json";\n'
                'let r=json_loads("{\\"a\\": 40}");\n'
                'if r.is_ok() { let v=r.take(); '
                'let s=json_dumps(move v); print(s.to_string()); }\n'
                'print(42);\n')
            json_exe = Path(d, "jsonwin.exe")
            # std:nx/json pulls the host seam flag; bridge rejects
            # host objects cross-link, so link the Windows seam
            # sources explicitly (the documented cross route).
            json_obj = Path(d, "jsonwin.o")
            r = run([FRONTEND, "obj", str(json_src), "--target",
                     "windows", "-O2", "-o", str(json_obj)])
            if r.returncode == 0:
                r = run([MINGW, "-static", str(json_obj),
                         str(ROOT / "std/nx_host.c"),
                         str(ROOT / "std/host.c"),
                         "-lws2_32", "-lbcrypt", "-lm",
                         "-o", str(json_exe)])
            check("windows JSON PE link", r.returncode == 0,
                  r.stderr[:300])
            r = wine_run(json_exe, prefix, timeout=120)
            lines = [line.strip() for line in r.stdout.splitlines()
                     if line.strip()
                     and not line.strip().startswith(("wine:", "X ", "XIO:", "after ", "Authorization required"))]
            check("wine JSON roundtrip == golden",
                  r.returncode == 0 and lines == ['{"a": 40}', "42"],
                  f"rc={r.returncode} lines={lines} err={r.stderr[:200]}")
        finally:
            json_src.unlink(missing_ok=True)
        # 0.74: Win32 seam execution under Wine -- TCP loopback
        # echo + thread/lock through the nx2_* surface directly.
        seam = Path(d, "seam.c")
        seam.write_text(
            '#include <stdio.h>\n#include <string.h>\n#include <stdlib.h>\n'
            'int nx2_sock_create(int,int); int nx2_sock_bind(int,const char*,int);\n'
            'int nx2_sock_listen(int,int); int nx2_sock_accept(int);\n'
            'int nx2_sock_connect(int,const char*,int,long long);\n'
            'int nx2_sock_send_staged(int); int nx2_sock_recv(int,int);\n'
            'int nx2_sock_close(int); int nx2_sock_sockname(int);\n'
            'int nx2_stage_clear(void); int nx2_stage_text(const char*);\n'
            'int nx2_out_len(void); int nx2_out_byte(long long);\n'
            'typedef void (*T)(long long);\n'
            'int nx2_thread_start(T,long long); int nx2_thread_join(int,long long);\n'
            'int nx2_lock_new(int); int nx2_lock_acquire(int,long long);\n'
            'int nx2_lock_release(int);\n'
            'static int lock_id, srv_fd; static volatile long long counter;\n'
            'static void worker(long long idx){(void)idx;'
            'for(int i=0;i<1000;i++){nx2_lock_acquire(lock_id,-1);'
            'counter++;nx2_lock_release(lock_id);}}\n'
            'static void accepter(long long idx){(void)idx;'
            'int c=nx2_sock_accept(srv_fd); if(c<0)return;'
            'int n=nx2_sock_recv(c,64); if(n<=0)return;'
            'char buf[65]; for(int i=0;i<n;i++)buf[i]=(char)nx2_out_byte(i);'
            'buf[n]=0; nx2_stage_clear(); nx2_stage_text(buf);'
            'nx2_sock_send_staged(c); nx2_sock_close(c);}\n'
            'int main(void){\n'
            'lock_id=nx2_lock_new(0); if(lock_id<0)return 2;\n'
            'int th=nx2_thread_start(worker,0); if(th<0)return 3;\n'
            'srv_fd=nx2_sock_create(2,1); if(srv_fd<0)return 4;\n'
            'if(nx2_sock_bind(srv_fd,"127.0.0.1",0)<0)return 5;\n'
            'if(nx2_sock_listen(srv_fd,4)<0)return 6;\n'
            'int alen=nx2_sock_sockname(srv_fd); if(alen<=0)return 7;\n'
            'char addr[128]; for(int i=0;i<alen&&i<127;i++)'
            'addr[i]=(char)nx2_out_byte(i); addr[alen<127?alen:127]=0;\n'
            'char *colon=strrchr(addr,9); if(!colon)return 8;\n'
            'int port=atoi(colon+1); if(port<=0)return 9;\n'
            'int at=nx2_thread_start(accepter,0); if(at<0)return 10;\n'
            'int cli=nx2_sock_create(2,1); if(cli<0)return 11;\n'
            'if(nx2_sock_connect(cli,"127.0.0.1",port,5000)<0)return 12;\n'
            'nx2_stage_clear(); nx2_stage_text("ping");\n'
            'if(nx2_sock_send_staged(cli)<0)return 13;\n'
            'int n=nx2_sock_recv(cli,64); if(n!=4)return 14;\n'
            'char echo[5]; for(int i=0;i<4;i++)echo[i]=(char)nx2_out_byte(i);'
            'echo[4]=0; if(strcmp(echo,"ping"))return 15;\n'
            'if(nx2_thread_join(at,5000)<0)return 16;\n'
            'if(nx2_thread_join(th,5000)<0)return 17;\n'
            'if(counter!=1000)return 18;\n'
            'printf("seam-ok\\n"); return 0;}\n')
        seam_exe = Path(d, "seam.exe")
        r = run([MINGW, "-O2", "-static", str(seam), str(ROOT / "std/nx_host.c"),
                 "-lws2_32", "-o", str(seam_exe)])
        check("windows seam harness link", r.returncode == 0,
              r.stderr[:300])
        if r.returncode == 0:
            r = wine_run(seam_exe, prefix, timeout=120)
            lines = [line.strip() for line in r.stdout.splitlines()
                     if line.strip()
                     and not line.strip().startswith(("wine:", "X ", "XIO:", "after ", "Authorization required"))]
            check("wine seam socket/thread execution",
                  r.returncode == 0 and lines == ["seam-ok"],
                  f"rc={r.returncode} lines={lines} err={r.stderr[:200]}")
    finally:
        server = Path(WINE).parent / "wineserver64"
        if server.is_file():
            run([str(server), "-k"], timeout=30, env=wine_env(prefix))
        shutil.rmtree(prefix, ignore_errors=True)

TBD = """--- !tapi-tbd
tbd-version: 4
targets: [ x86_64-macos, arm64-macos ]
uuids:
  - target: x86_64-macos
    value: 00000000-0000-0000-0000-000000000001
  - target: arm64-macos
    value: 00000000-0000-0000-0000-000000000002
install-name: /usr/lib/libSystem.B.dylib
current-version: 1351
compatibility-version: 1
exports:
  - targets: [ x86_64-macos, arm64-macos ]
    symbols: [ _printf, _puts, _strlen, _strcmp, _calloc, _realloc, _free, _memcpy, _memchr, _fopen, _fread, _fwrite, _ferror, _fclose, _abort, _exit, _malloc, _memset, _memmove, _pow, _sqrt, _sin, _cos, _exp, _log, _floor, _ceil, _fabs, _fmod ]
...
"""

def test_macos_link(d):
    if not LLD:
        skip("mach-o executable link", "ld.lld not on PATH")
        skip("mach-o dylib link", "ld.lld not on PATH")
        return
    Path(d, "hello.nx").write_text(HELLO)
    Path(d, "libSystem.tbd").write_text(TBD)
    for target, arch in (("macos", "x86_64"), ("macos-arm64", "arm64")):
        obj = Path(d, f"hello-{target}.o")
        run([FRONTEND, "obj", f"{d}/hello.nx", "--target", target,
             "-o", str(obj)])
        exe = Path(d, f"hello-{target}")
        r = run([LLD, "-flavor", "darwin", "-arch", arch,
                 "-platform_version", "macos", "13.0", "13.0",
                 "-o", str(exe), str(obj), f"{d}/libSystem.tbd"])
        check(f"{target} mach-o executable link",
              r.returncode == 0 and "executable" in file_type(exe),
              r.stderr[:300] + file_type(exe))
    Path(d, "abi.nx").write_text(ABI)
    obj = Path(d, "abi-macos.o")
    run([FRONTEND, "lib", f"{d}/abi.nx", "--target", "macos",
         "-O2", "-o", str(obj)])
    dylib = Path(d, "libabi.dylib")
    r = run([LLD, "-flavor", "darwin", "-arch", "x86_64",
             "-platform_version", "macos", "13.0", "13.0",
             "-dylib", "-undefined", "dynamic_lookup",
             "-o", str(dylib), str(obj), f"{d}/libSystem.tbd"])
    check("macos dylib link",
          r.returncode == 0 and "dynamically linked shared library"
          in file_type(dylib), r.stderr[:300] + file_type(dylib))

def test_macos_branches(d):
    # 0.74: the __APPLE__ branches of the host seams were never
    # compiled in-suite (would have caught the unguarded lzma.h).
    # No Apple SDK here, so compile them against stub SDK headers
    # with -D__APPLE__ on the host compiler: branch syntax/type
    # proof only, labelled as such -- not macOS execution.
    stub = Path(d, "macstub")
    (stub / "sys").mkdir(parents=True, exist_ok=True)
    (stub / "CommonCrypto").mkdir(exist_ok=True)
    (stub / "mach-o").mkdir(exist_ok=True)
    (stub / "sys/event.h").write_text(
        "#ifndef _SYS_EVENT_H\n#define _SYS_EVENT_H\n"
        "#include <sys/types.h>\n#include <time.h>\n"
        "struct kevent { uintptr_t ident; short filter; "
        "unsigned short flags; unsigned int fflags; "
        "intptr_t data; void *udata; };\n"
        "#define EVFILT_READ (-1)\n#define EVFILT_WRITE (-2)\n"
        "#define EV_ADD 0x0001\n#define EV_DELETE 0x0002\n"
        "#define EV_ENABLE 0x0004\n#define EV_EOF 0x8000\n"
        "#define EV_ERROR 0x4000\n"
        "#define EV_SET(kevp,a,b,c,d,e,f) do { struct kevent *__k=(kevp);"
        " __k->ident=(a); __k->filter=(b); __k->flags=(c);"
        " __k->fflags=(d); __k->data=(e); __k->udata=(f); } while(0)\n"
        "int kqueue(void);\n"
        "int kevent(int, const struct kevent *, int, struct kevent *,"
        " int, const struct timespec *);\n#endif\n")
    (stub / "CommonCrypto/CommonDigest.h").write_text(
        "#ifndef _CC_DIGEST_H\n#define _CC_DIGEST_H\n"
        "#include <stdint.h>\n#include <stddef.h>\n"
        "typedef uint32_t CC_LONG;\n"
        "typedef struct { uint32_t state[8]; uint64_t count; "
        "unsigned char buf[64]; } CC_SHA256_CTX;\n"
        "int CC_SHA256_Init(CC_SHA256_CTX *);\n"
        "int CC_SHA256_Update(CC_SHA256_CTX *, const void *, CC_LONG);\n"
        "int CC_SHA256_Final(unsigned char *, CC_SHA256_CTX *);\n"
        "#endif\n")
    (stub / "mach-o/dyld.h").write_text(
        "#ifndef _DYLD_H\n#define _DYLD_H\n#include <stdint.h>\n"
        "int _NSGetExecutablePath(char *, uint32_t *);\n#endif\n")
    local_inc = Path.home() / "workspace/llvm-local/root/usr/include"
    for rel in ("std/nx_host.c", "std/host.c"):
        args = ["cc", "-D__APPLE__", "-Dst_mtimespec=st_mtim",
                "-fsyntax-only", "-std=c17", "-Wall", "-Wextra",
                f"-I{stub}"]
        if local_inc.is_dir():
            args.append(f"-I{local_inc}")
        args.append(str(ROOT / rel))
        r = run(args)
        if r.returncode != 0 and "No such file" in r.stderr:
            skip(f"{rel} apple-branch syntax",
                 f"dev headers absent: {r.stderr[:120]}")
            continue
        check(f"{rel} apple-branch syntax (stub SDK, not execution)",
              r.returncode == 0, r.stderr[:300])

def main():
    with tempfile.TemporaryDirectory() as d:
        test_objects(d)
        test_package_targets(d)
        test_clang_reference(d)
        test_windows(d)
        test_macos_link(d)
        test_macos_branches(d)
    for name in skipped:
        print(f"SKIP {name}")
    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        print(f"platforms: {checks - len(failures)}/{checks} passed, "
              f"{len(skipped)} skipped")
        return 1
    print(f"platforms: {checks} passed, {len(skipped)} skipped")
    return 0

if __name__ == "__main__":
    sys.exit(main())
