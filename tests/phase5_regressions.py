#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phase 5 regressions: LLVM 17 memmove intrinsic declaration.

emit_extend_from emits @llvm.memmove but only @llvm.memcpy was
declared; LLVM 19.1 auto-declared it, LLVM 17 rejects the module
(use of undefined value). The IR must declare every intrinsic it
calls, on every backend.
"""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = '''import "std/string.nx";
let src=String.from("hello world hello");
let dst=String.from(">>");
dst.append_from(src,6,11);
print(dst.to_string());
let selfapp=String.from("abcd");
selfapp.append_from(selfapp,0,4);
print(selfapp.to_string());
'''
def run(argv, env=None):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=120, env=env)
def main():
    passed = failed = skipped = 0
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        (Path(td)/"std").symlink_to(ROOT/"std")
        src = Path(td) / "main.nx"; src.write_text(SRC)
        ir = run(["./nxc-self", "ir", str(src)])
        if ir.returncode == 0 and "declare void @llvm.memmove.p0.p0.i64" in ir.stdout \
           and "call void @llvm.memmove.p0.p0.i64" in ir.stdout:
            passed += 1; print("PASS memmove declared in IR")
        else:
            failed += 1; print("FAIL memmove declaration missing", ir.returncode, ir.stderr[:200])
        exe = Path(td) / "app"
        b = run(["./nxc-self", "build", str(src), "-O0", "--audit-heap", "-o", str(exe)])
        out = run([str(exe)]) if b.returncode == 0 else None
        if out and out.returncode == 0 and out.stdout == ">>world\nabcdabcd\n":
            passed += 1; print("PASS append_from build+run (default LLVM)")
        else:
            failed += 1; print("FAIL append_from build+run", b.returncode, b.stderr[:300])
        # LLVM 17 backend via runtime soname override if present
        env = dict(os.environ); env["NIX_LLVM_LIB"] = "libLLVM-17.so.1"
        exe17 = Path(td) / "app17"
        b17 = run(["./nxc-self", "build", str(src), "-O0", "--audit-heap", "-o", str(exe17)], env=env)
        if b17.returncode != 0 and ("cannot" in b17.stderr.lower() or "dlopen" in b17.stderr.lower() or "no such" in b17.stderr.lower()):
            skipped += 1; print("SKIP LLVM17 soname unavailable:", b17.stderr.strip()[:160])
        else:
            out17 = run([str(exe17)]) if b17.returncode == 0 else None
            if out17 and out17.returncode == 0 and out17.stdout == ">>world\nabcdabcd\n":
                passed += 1; print("PASS append_from build+run (LLVM 17)")
            else:
                failed += 1; print("FAIL append_from LLVM17", b17.returncode, b17.stderr[:300])
    print(f"phase5_regressions: {passed} passed, {failed} failed, {skipped} skipped")
    return 1 if failed else 0
if __name__ == "__main__":
    sys.exit(main())
