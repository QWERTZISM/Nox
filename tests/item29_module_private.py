#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 29: module-private visibility (plain modules).

`private` top-level declarations in a plain (non-namespace)
module are rewritten to nxpriv<module>_<name> in that file
only; importing modules cannot reference them, and the
mangled spelling cannot be forged (nxpriv<digit> reserved
in both compilers). Namespace-unit private keeps its
existing machinery. The C seed rejects module-private
explicitly (SEMANTICS S9) instead of treating it as public.

Also pins the std adoption: ctxi_* (context), async payload
helpers and cinterop_last_error are private; genuine
public flows still work. synci_* stays public because
sync_go/barrier use it across modules (labelled in
evidence/item29-closure-formal.md).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []
areas = {}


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


def build_run(tmp, files, entry="main.nx", driver=SELF):
    for name, src in files.items():
        (tmp / name).write_text(src)
    exe = tmp / "tbin"
    exe.unlink(missing_ok=True)
    r = subprocess.run([driver, "build", str(tmp / entry),
                        "-O2", "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=180, cwd=tmp)
    if r.returncode != 0:
        return r, None
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=30)
    return r, q


def expect(tmp, area, name, files, stdout, entry="main.nx"):
    r, q = build_run(tmp, files, entry)
    if q is None:
        check(area, name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    check(area, name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want {stdout!r}")


def expect_reject(tmp, area, name, files, needle="",
                  entry="main.nx", driver=SELF):
    for fname, src in files.items():
        (tmp / fname).write_text(src)
    r = subprocess.run([driver, "check", str(tmp / entry)],
                       capture_output=True, text=True,
                       timeout=180, cwd=tmp)
    out = r.stdout + r.stderr
    check(area, name,
          r.returncode != 0 and needle in out,
          f"rc={r.returncode} out={out[:300]!r} "
          f"want reject containing {needle!r}")


LIB = """
private function helper(x:int):int { return x*2; }
private static let secret:int=20;
private const bonus:int=1;
private function twice<T>(x:T):T { return x+x; }
function answer():int {
    return helper(secret)+bonus+twice<int>(0);
}
"""


def basic(tmp):
    expect(tmp, "basic", "private-function-storage-const",
           {"lib.nx": LIB,
            "main.nx": 'import "lib.nx";\nprint(answer());\n'},
           "41\n")
    for name, body in [
            ("function", "print(helper(1));"),
            ("static", "print(secret);"),
            ("const", "print(bonus);"),
            ("generic", "print(twice<int>(1));"),
            ("mangled-forge", "print(nxpriv2_helper(1));")]:
        expect_reject(tmp, "basic", f"external-{name}",
                      {"lib.nx": LIB,
                       "main.nx": 'import "lib.nx";\n' + body + "\n"})
    expect(tmp, "basic", "private-class-enum-struct",
           {"lib.nx": """
private class Box { public let v:int;
    public constructor(v:int){self.v=v;}
    public function get():int { return self.v; } }
private enum Color { Red, Green }
private struct Point { x:int; y:int; }
function make():int {
    let b=Box(40); let p=Point(1,1);
    if Color.Green==Color.Red { return 0; }
    return b.get()+p.x+p.y;
}
""",
            "main.nx": 'import "lib.nx";\nprint(make());\n'},
           "42\n")
    for name, body in [
            ("class", "let b=Box(1); print(b.v);"),
            ("enum", "print(Color.Green);"),
            ("struct", "let p=Point(1,2); print(p.x);")]:
        expect_reject(tmp, "basic", f"external-{name}",
                      {"lib.nx": """
private class Box { public let v:int;
    public constructor(v:int){self.v=v;} }
private enum Color { Red, Green }
private struct Point { x:int; y:int; }
function make():int { return 1; }
""",
                       "main.nx": 'import "lib.nx";\n' + body + "\n"})
    # Two modules, same private name, distinct values.
    expect(tmp, "basic", "same-private-name-two-modules",
           {"a.nx": "private function helper():int "
                    "{ return 10; }\n"
                    "function a_val():int "
                    "{ return helper(); }\n",
            "b.nx": "private function helper():int "
                    "{ return 32; }\n"
                    "function b_val():int "
                    "{ return helper(); }\n",
            "main.nx": 'import "a.nx";\nimport "b.nx";\n'
                       "print(a_val()+b_val());\n"},
           "42\n")
    # Private name shadows an imported public name locally;
    # other modules still see the public one.
    expect(tmp, "basic", "private-shadows-imported-public",
           {"a.nx": "function helper():int { return 1; }\n",
            "b.nx": 'import "a.nx";\n'
                    "private function helper():int "
                    "{ return 41; }\n"
                    "function b_val():int "
                    "{ return helper(); }\n",
            "main.nx": 'import "a.nx";\nimport "b.nx";\n'
                       "print(helper()+b_val());\n"},
           "42\n")
    # Member/field names are not renamed.
    expect(tmp, "basic", "member-field",
           {"lib.nx": """
private function helper(x:int):int { return x+1; }
class C { public let v:int; public constructor(){self.v=0;} public function helper():int { return 40; } }
struct S { helper:int; }
function make():int {
    let c=C(); let s=S(1);
    return c.helper()+s.helper+helper(0)-1;
}
""",
            "main.nx": 'import "lib.nx";\nprint(make());\n'},
           "41\n")
    # Private type in a public signature: caller can use
    # the value but cannot name the type.
    expect(tmp, "basic", "private-type-public-signature",
           {"lib.nx": """
private class Box { public let v:int;
    public constructor(v:int){self.v=v;} }
function make_box():Box { return Box(42); }
""",
            "main.nx": 'import "lib.nx";\n'
                       "let b=make_box(); print(b.v);\n"},
           "42\n")


def rejects(tmp):
    cases = [
        ("local-shadow", "local binding",
         {"main.nx": "private function helper():int "
                     "{ return 1; }\n"
                     "function f():int { let helper=2; "
                     "return helper; }\nprint(f());\n"}),
        ("param-shadow", "parameter",
         {"main.nx": "private function helper():int "
                     "{ return 1; }\n"
                     "function f(helper:int):int "
                     "{ return helper; }\nprint(f(2));\n"}),
        ("fstring", "f-string",
         {"main.nx": "private function helper():int "
                     "{ return 1; }\n"
                     'print(f"{helper()}");\n'}),
        ("duplicate-private-public", "duplicate",
         {"main.nx": "private function helper():int "
                     "{ return 1; }\n"
                     "function helper():int { return 2; }\n"
                     "print(helper());\n"}),
        ("private-extern", "private requires",
         {"main.nx": "private extern function sqrt"
                     "(x:double):double;\nprint(1);\n"}),
        ("private-let", "private requires",
         {"main.nx": "private let x:int=1;\nprint(x);\n"}),
        ("public-plain", "requires a namespace",
         {"main.nx": "public function x():int "
                     "{ return 1; }\nprint(x());\n"}),
        ("reserved-nxpriv", "reserved",
         {"main.nx": "function nxpriv3_helper():int "
                     "{ return 1; }\nprint(1);\n"}),
    ]
    for name, needle, files in cases:
        expect_reject(tmp, "rejects", name, files, needle)
    # Seed: explicit rejection, never silent public.
    expect_reject(tmp, "rejects", "seed-private",
                  {"lib.nx": LIB,
                   "main.nx": 'import "lib.nx";\n'
                              "print(answer());\n"},
                  "module-private visibility requires",
                  driver=SEED)
    expect_reject(tmp, "rejects", "seed-nxpriv",
                  {"main.nx": "function nxpriv3_helper():int "
                              "{ return 1; }\nprint(1);\n"},
                  "reserved", driver=SEED)
    # Namespace-unit private still works through alias.
    expect(tmp, "rejects", "namespace-private-still-works",
           {"lib.nx": "namespace nums;\n"
                      "private function helper(x:int):int "
                      "{ return x+1; }\n"
                      "public function step(x:int):int "
                      "{ return helper(x); }\n",
            "main.nx": 'import "lib.nx";\n'
                       "print(nums::step(41));\n"},
           "42\n")
    expect_reject(tmp, "rejects", "namespace-private-external",
                  {"lib.nx": "namespace nums;\n"
                             "private function helper"
                             "(x:int):int { return x+1; }\n"
                             "public function step(x:int)"
                             ":int { return helper(x); }\n",
                   "main.nx": 'import "lib.nx";\n'
                              "print(nums::helper(41));\n"},
                  "private export")


SRC = ROOT / "item29_tmp.nx"


def std_adoption(tmp):
    # Entry at tree root so std/ imports resolve.
    def root_expect(name, src, stdout):
        SRC.write_text(src)
        exe = tmp / "tbin"
        exe.unlink(missing_ok=True)
        r = subprocess.run([SELF, "build", str(SRC), "-O2",
                            "-o", str(exe)],
                           capture_output=True, text=True,
                           timeout=180, cwd=ROOT)
        if r.returncode != 0:
            check("std", name, False,
                  (r.stdout + r.stderr)[:400])
            return
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=30)
        check("std", name,
              q.returncode == 0 and q.stdout == stdout,
              f"rc={q.returncode} out={q.stdout!r} "
              f"err={q.stderr[:200]!r}")

    def root_reject(name, src):
        SRC.write_text(src)
        r = subprocess.run([SELF, "check", str(SRC)],
                           capture_output=True, text=True,
                           timeout=180, cwd=ROOT)
        check("std", name, r.returncode != 0,
              f"accepted private helper: {src[:80]!r}")

    try:
        root_reject("ctxi-private",
                    'import "std/context.nx";\n'
                    "print(ctxi_word(4096,0));\n")
        root_reject("async-payload-private",
                    'import "std/async.nx";\n'
                    "let v=async_payload_take<long long>"
                    "(4096);\nprint(v);\n")
        root_reject("async-chan-tag-private",
                    'import "std/async.nx";\n'
                    "print(async_chan_tag<String>());\n")
        root_reject("cinterop-error-private",
                    'import "std/cinterop.nx";\n'
                    "print(cinterop_last_error);\n")
        root_expect("context-genuine", """
import "std/context.nx";
let pair=context_with_cancel(context_background());
print(pair.ctx.is_done());
print(pair.cancel.cancel());
print(pair.ctx.is_done());
""", "false\ntrue\ntrue\n")
        root_expect("async-genuine", """
import "std/async.nx";
let ch=AsyncChannel<String>(1);
print(ch.try_send(String.from("hi")));
let got=ch.try_recv();
print(got.is_ok());
if got.is_ok() {let s=got.take(); print(s.to_string());}
""", "0\ntrue\nhi\n")
        root_expect("cinterop-genuine", """
import "std/cinterop.nx";
c_varargs_clear();
print(c_varargs_int(42));
let s=c_format("%lld");
print(s.to_string());
print(cinterop_error());
""", "1\n42\n0\n")
    finally:
        SRC.unlink(missing_ok=True)


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        basic(tmp)
        rejects(tmp)
        std_adoption(tmp)
    print()
    for area in sorted(areas):
        p, f = areas[area]
        print(f"{area}: pass={p} fail={f}")
    print(f"item29_module_private: "
          f"{checks - len(failures)}/{checks} checks, "
          f"{len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
