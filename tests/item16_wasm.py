#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 16 part B: WASM/browser differential tests.

Default mode: build each corpus program natively and for
--target wasm32, run the wasm under Node's built-in WASI
(preview1), and require exact stdout + exit code equality
(stderr exact too, except panic backtraces: native prints
frames, wasm prints the labelled "unavailable on this
target" line; the panic line itself must match exactly).
Compile-reject cases (must-use Result, use-after-move) must
reject on both targets with the same diagnostic needle.
Clock/random are shape checks (wasm seam externs), never
exact values. If node/clang/wasm-ld/nxc-self is absent the
suite skips cleanly, labelled, and exits 0.

Regression history: this suite found the 32-bit-pointer
`(long long)addr_of(x)` core bug (28 Dec 2026): the
frontend named the i32 ptrtoint result %q, so the checked
cast emitted `zext i64 %q to i128` and LLVM rejected the
module, blocking every std/string.nx importer (262 of 306
stdlib modules). Fixed in the frontend by naming the
ptrtoint result by its pointer-width kind (%u on armv7/
wasm32, %q native; same for string_addr); the addr_of_cast
and addr_of_cast_trap cases below pin the repro, the
sibling paths (string_addr, descriptor addr_of,
ptr_to_int, int_to_ptr via uintptr_t), and the checked-cast
trap, and string_ops/regex_unicode/sha256_vector are
ordinary differential cases again. json_yaml now gets
past the cast and fails at link instead: encoding_json/
yaml reach std/nx/common.nx, which is hosted-only and
needs the nx_py_* double format/parse host seam (plus
nx_byte), not provided by the WASI runtime; that case is
pinned as link_reject naming the seam symbol, which also
proves the cast signature is gone.

--matrix: probe every std/**/*.nx module (import-only
build+run, whole-module retained link via obj + wasm-ld
without --gc-sections, plus a representative sample
program for major modules) and write
evidence/wasm-stdlib-matrix.md. Import-only alone proves
little (unused module code is GC'd: std/host.nx imports
clean at 7,396 B), hence the retained-link probe.

--receipt: size/perf/wasmtime receipt printed as markdown
(hello/collections/sha256 sizes, fib/sort/sha256 medians
interleaved native vs Node WASI, wasmtime if present).

--matrix/--receipt are implemented in
tests/item16_wasm_matrix.py (split for the 1,200-line
structure cap) and delegated to below; the CLI above is
unchanged.
"""
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = str(ROOT / "nxc-self")
# Signature of the fixed addr_of cast bug; the matrix
# probe still labels it if it ever regresses.
CORE_BUG_SIGNATURE = "defined with type 'i32' but expected 'i64'"
WASI_IMPORTS = {"fd_write", "proc_exit", "clock_time_get",
                "random_get", "args_sizes_get", "args_get"}

RUNNER_JS = r"""
import { WASI } from 'node:wasi';
import { readFile } from 'node:fs/promises';
const file = process.argv[2];
const wasi = new WASI({ version: 'preview1',
  args: [file, ...process.argv.slice(3)], env: {} });
const bytes = await readFile(file);
const { instance } = await WebAssembly.instantiate(bytes,
  { wasi_snapshot_preview1: wasi.wasiImport });
process.exit(wasi.start(instance));
"""

INSPECT_JS = r"""
import { readFile } from 'node:fs/promises';
const bytes = await readFile(process.argv[2]);
const mod = await WebAssembly.compile(bytes);
console.log('imports', WebAssembly.Module.imports(mod)
  .map(i => i.module + '.' + i.name).sort().join(','));
console.log('exports', WebAssembly.Module.exports(mod)
  .map(e => e.name).sort().join(','));
console.log('valid', WebAssembly.validate(bytes));
"""

checks = 0
passed = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks, passed
    checks += 1
    if ok:
        passed += 1
    else:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def skip(name, detail):
    global checks
    checks += 1
    skips.append(f"{name}: {detail}")
    print(f"SKIP {name}: {detail}")


class Harness:
    """Sources live in ROOT (std imports resolve relative
    to the source file); binaries in a temp dir. Output
    paths are unique per build (native outputs refuse
    overwrite; a wasm rebuild replaces, checked in the
    surface section)."""

    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.n = 0
        self.runner = self.tmp / "run.mjs"
        self.runner.write_text(RUNNER_JS)
        self.inspect = self.tmp / "inspect.mjs"
        self.inspect.write_text(INSPECT_JS)
        self.node = shutil.which("node")

    def build(self, name, code, target=None, opt=None):
        self.n += 1
        src = ROOT / f".item16-{name}-{self.n}.nx"
        suffix = ".wasm" if target else ""
        out = self.tmp / f"{name}-{self.n}{suffix}"
        src.write_text(code, encoding="utf-8")
        cmd = [DRIVER, "build", str(src)]
        if target:
            cmd += ["--target", target]
        if opt:
            cmd.append(opt)
        cmd += ["-o", str(out)]
        try:
            built = subprocess.run(cmd, capture_output=True,
                                   text=True, timeout=300,
                                   cwd=ROOT)
        finally:
            src.unlink(missing_ok=True)
        return built, out

    def run_native(self, exe, args=()):
        return subprocess.run([str(exe), *args],
                              capture_output=True, timeout=60,
                              cwd=ROOT)

    def run_wasm(self, wasm, args=()):
        return subprocess.run(
            [self.node, "--no-warnings", str(self.runner),
             str(wasm), *args],
            capture_output=True, timeout=60, cwd=ROOT)


def tools_missing():
    missing = []
    if not Path(DRIVER).exists():
        missing.append("nxc-self")
    for tool in ("node", "clang", "wasm-ld"):
        if not shutil.which(tool):
            missing.append(tool)
    return missing


# ---------------------------------------------------------------- corpus
# kind: diff | panic | reject | shape_wasm | link_reject
CASES = [
    ("hello", "diff", "print(42);\n", ()),
    ("print_types", "diff", r"""
print(42,-7,9223372036854775807);
print(3.5,0.1+0.2,1.0/3.0);
print(true,false,"hi");
let u:unsigned long long=18446744073709551615;
print(u);
print(1,2,3);
let c:char='A';
print(c);
""", ()),
    ("floats", "diff", r"""
print(0.1+0.2);
print(1.0/3.0);
print(2.0/3.0);
print(1.0e300*10.0);
print(0.0/0.0);
print(-0.0);
print(1.5e-10);
print(123456789.123456789);
let f:float=0.1;
print(f);
print(1000000.0);
print(0.00001);
print(1.0e21);
""", ()),
    ("fstrings", "diff", r"""
let n=42;
let pi=3.14159265;
print(f"{n:05d} {n:x} {n:X} {n:b} {n:o}");
print(f"{pi:.3f} {pi:e} {pi:g} {0.25:%}");
let hi="hi";
print(f"{hi:>6}|{hi:<6}|{hi:^6}");
print(f"n={n} pi~{pi:.2f} neg={-7:+d}");
""", ()),
    ("persian_utf8", "diff", r"""
let s="سلام دنیا";
print(s);
print(len(s));
print(concat(s,"!"));
print(s=="سلام دنیا");
print(s[0]);
print(f"پیام: {s} ({len(s)} bytes)");
let t="aسلامb";
print(len(t),t=="aسلامb");
""", ()),
    ("overflow_panic", "panic", r"""
print("before");
let a:long long=9223372036854775807;
print(a+1);
print("after");
""", ()),
    ("bounds_panic", "panic", r"""
import "std/vector.nx";
let v=Vector<int>();
v.push(1);
print("before");
print(v.at(5));
""", ()),
    ("div_zero_panic", "panic", r"""
let a:long long=10;
let b:long long=0;
print(a/b);
""", ()),
    ("must_use_reject", "reject", r"""
import "std/outcome.nx";
function fallible():Result<long long,int> {
    return Result<long long,int>.err(7);
}
fallible();
""", ()),
    ("ownership_reject", "reject", r"""
class Ticket {
    public let id:int;
    public constructor(i:int) { self.id=i; }
}
let t=Ticket(7);
let job=closure once [move t:Ticket] ():int { return t.id; };
print(t.id);
""", ()),
    ("collections", "diff", r"""
import "std/hashmap.nx";
import "std/set.nx";
import "std/heap.nx";
import "std/btree.nx";
import "std/sort.nx";
let v=Vector<long long>();
for i in range(0,10) {v.push(i*i);}
print(v.length(),v.at(9));
let m=HashMap<string,long long>();
m.put("a",1); m.put("b",2); m.put("a",3);
let g=m.get("b");
let g2=m.get("a");
let missing=m.get("zz");
print(g.unwrap(),g2.unwrap(),missing.is_none(),m.length());
let s=Set<long long>();
print(s.insert(3),s.insert(3),s.insert(1),
      s.contains(1),s.length());
let h=BinaryHeap<long long>();
h.push(5); h.push(9); h.push(1);
let p=h.pop();
let p2=h.peek();
print(p.unwrap(),p2.unwrap(),h.length());
let mn=MinHeap<long long>();
mn.push(5); mn.push(2);
let q=mn.pop();
print(q.unwrap());
let bt=BTreeMap<long long,string>();
let o1=bt.insert(2,"b");
let o2=bt.insert(1,"a");
let o3=bt.insert(2,"B");
print(bt.length(),bt.get_or(2,"?"),bt.validate(),
      o3.unwrap());
let ks=bt.keys();
print(ks.at(0),ks.at(1));
let bs=BTreeSet<long long>();
let a1=bs.insert(7);
let a2=bs.insert(3);
print(bs.length(),bs.contains(7),bs.validate());
let unsorted=Vector<long long>();
unsorted.push(3); unsorted.push(1); unsorted.push(2);
unsorted.push(1);
let sorted=sort_stable<long long>(unsorted.clone());
print(sorted.at(0),sorted.at(1),sorted.at(2),
      sorted.at(3),is_sorted<long long>(sorted.clone()));
let sorted2=sort_unstable<long long>(unsorted.clone());
print(sorted2.at(0),sorted2.at(3),
      lower_bound<long long>(sorted.clone(),2));
""", ()),
    ("closures", "diff", r"""
closure Adder(x:int):int;
closure mut Counter():int;
closure once Job():void;
closure Fact(x:int):int;
class Ticket {
    public let id:int;
    public constructor(i:int) { self.id=i; }
    destructor() { print("drop ticket",self.id); }
}
let base:int=40;
let f:Adder=closure [copy base:int] (x:int):int {
    return x+base;
};
print(f(2));
print(invoke(f,1));
let n:int=0;
let inc:Counter=closure mut [copy n:int] ():int {
    n=n+1; return n;
};
print(inc());
print(inc());
let x:int=1;
let view=closure [borrow x:int] (y:int):int {
    return x+y;
};
print(view(10));
x=41;
print(view(1));
drop(view);
let ticket=Ticket(7);
let job:Job=closure once [move ticket:Ticket] ():void {
    print(ticket.id);
};
job();
let fact:Fact=closure [rec fact:Fact] (v:int):int {
    if v<=1 { return 1; }
    return v*fact(v-1);
};
print(fact(5));
""", ()),
    ("records_enums_patterns", "diff", r"""
enum Phase { Cold, Warm, Hot }
struct Inner { x:int; y:double; }
struct Outer { inner:Inner; name:string; big:long long; }
function describe(p:Phase):string {
    switch p {
        case Phase.Cold: { return "cold"; }
        case Phase.Warm, Phase.Hot: { return "active"; }
    }
}
function make():Outer {
    return Outer(Inner(3,2.5),"n",9000000000);
}
let o=make();
print(o.inner.x,o.inner.y,o.name,o.big);
print(describe(Phase.Warm),describe(Phase.Cold));
print(match(7, 0..5: 1, 5..10: 2, default: 3));
print(match(-3, -5..0: 1, default: 2));
print(match(2, 1|2: 10, default: 3));
print(match(255, 0xff: 1, default: 2));
print(match(Phase.Hot,
            Phase.Cold: 1, Phase.Warm: 2, Phase.Hot: 3));
print(match(true, true: 1, false: 2));
let v=9;
print(match(v, x if x>10: 1, x: x+1));
switch 7 {
    case 1: { print(1); }
    case x: { print(x); }
}
""", ()),
    ("recursion", "diff", r"""
function fib(n:long long):long long {
    if n<2 { return n; }
    return fib(n-1)+fib(n-2);
}
function deep(n:long long):long long {
    if n==0 { return 0; }
    return 1+deep(n-1);
}
print(fib(25));
print(deep(50000));
""", ()),
    ("defer_destructor", "diff", r"""
class T {
    public let id:int;
    public constructor(i:int) { self.id=i; }
    destructor() { print("drop",self.id); }
}
function f():void {
    let a=T(1);
    defer print("deferred");
    let b=T(2);
    print("body");
}
f();
print("after");
""", ()),
    ("builtin_strings", "diff", r"""
let s=concat(concat("hello"," "),"world");
print(s,len(s));
print(substr(s,0,5),substr(s,6,len(s)));
print(s=="hello world",s!="hello");
let big="";
for i in range(0,100) { big=concat(big,"abcdefghij"); }
print(len(big));
print(big[0],big[999]);
""", ()),
    ("addr_of_cast", "diff", r"""
let a:long long=5;
unsafe {
    print((long long)addr_of(a)!=0);
    print((unsigned long long)addr_of(a)!=0);
    print((long long)addr_of(a)-(long long)addr_of(a));
    let s="hi";
    print((long long)string_addr(s)!=0);
    let v:long long[]=alloc(3);
    v[0]=11;
    print((long long)addr_of(v)!=0);
    let p=&a;
    print((long long)ptr_to_int(p)!=0);
    print(ptr_is_null(p));
    let q:long long*=int_to_ptr(
        (uintptr_t)(long long)addr_of(a));
    print(*q);
    *q=7;
    print(a);
    print((long long)sizeof(long long));
    print((int)((long long)addr_of(a)
        -(long long)addr_of(a)+42));
}
""", ()),
    ("addr_of_cast_trap", "panic", r"""
let a:long long=5;
unsafe {
    print((unsigned char)((long long)addr_of(a)
        -(long long)addr_of(a)+300));
}
""", ()),
    ("string_ops", "diff", r"""
import "std/string_ops.nx";
print(ascii_upper("aBc"),ascii_lower("aBc"));
print(str_find("hello","ll"),str_count("aaa","a"));
print(str_startswith("hello","he"),
      str_endswith("hello","lo"));
print(str_replace("hello","l","L"));
print(str_strip("  hi  "));
let parts=str_split("a,b,c",",");
print(parts.length());
let p1=parts.remove(1);
print(p1.to_string());
""", ()),
    ("regex_unicode", "diff", r"""
import "std/regex_unicode.nx";
let c=ure_compile("(?P<w>[a-z]+)-([0-9]+)");
let rx=c.take();
let f=rx.search(String.from("abc-123"));
print(f.is_some());
let m=f.take();
let g=m.group_named("w");
print(g.is_some());
if g.is_some() {
    let v=g.take();
    print(v.to_string());
}
print(rx.is_match(String.from("سلام")));
let c2=ure_compile("\\p{Arabic}+");
let rx2=c2.take();
print(rx2.is_match(String.from("abc سلام")));
let c3=ure_compile("\\bسلام\\b");
let rx3=c3.take();
print(rx3.is_match(String.from("x سلام y")));
""", ()),
    ("json_yaml", "link_reject", r"""
import "std/encoding_json.nx";
import "std/yaml.nx";
let parsed=json_loads(
    "{\"a\": [1, 2.5, true, null], \"b\": \"سلام\"}");
print(parsed.is_ok());
let value=parsed.take();
let dumped=json_dumps(value.clone());
print(dumped.to_string());
let bad=json_loads("{nope");
print(bad.is_err());
let y=yaml_load("a: [1, 2]\nb: hello\n");
print(y.is_ok());
let yv=y.take();
let yd=yaml_dump(yv.clone());
print(yd.is_ok());
let yt=yd.take();
print(yt.to_string());
""", ()),
    ("sha256_vector", "diff", r"""
import "std/nx/hashlib.nx";
let h=hashlib_sha256_hex(String.from("abc"));
print(h.to_string());
let e=hashlib_sha256_hex(String.from(""));
print(e.to_string());
let p=hashlib_sha256_hex(String.from("سلام"));
print(p.to_string());
""", ()),
    ("clock_random_shape", "shape_wasm", r"""
extern function nix_wasm_now_ns():long long;
extern function nix_wasm_realtime_ns():long long;
extern function nix_wasm_random_u64():long long;
let t1:long long=0;
let t2:long long=0;
let wall:long long=0;
let r1:long long=0;
let r2:long long=0;
unsafe {
    t1=nix_wasm_now_ns();
    t2=nix_wasm_now_ns();
    wall=nix_wasm_realtime_ns();
    r1=nix_wasm_random_u64();
    r2=nix_wasm_random_u64();
}
print("mono_positive",t1>0);
print("mono_nondecreasing",t2>=t1);
print("realtime_sane",wall>1700000000000000000);
print("random_differs",r1!=r2);
""", ()),
    ("args_exit", "diff", r"""
print(argc());
print(arg(1));
print(arg(2));
set_exit_code(7);
""", ("hello", "سلام")),
    ("allocator_grow", "diff", r"""
import "std/vector.nx";
import "std/hashmap.nx";
let v=Vector<long long>();
for i in range(0,200000) { v.push(i); }
let sum:long long=0;
for i in range(0,v.length()) { sum=sum+v.at(i); }
print(v.length(),sum);
let m=HashMap<long long,long long>();
for i in range(0,5000) { m.put(i,i*2); }
let total:long long=0;
for i in range(0,5000) {
    let g=m.get(i);
    total=total+g.unwrap();
}
print(m.length(),total);
let arr:long long[]=alloc(100000);
for i in range(0,100000) { arr[i]=i; }
print(arr[0],arr[99999]);
let s="";
for i in range(0,1000) { s=concat(s,"abcdefghij"); }
print(len(s));
""", ()),
    ("opt_o0", "diff", "print(6*7,0.1+0.2);\n", ()),
]


REJECT_NEEDLES = {
    "must_use_reject": "Result must be used",
    "ownership_reject": "move",
}
# Native builds+runs; the wasm build must fail at link
# naming the unavailable host-seam symbol (not earlier:
# a frontend/IR failure here would be a regression).
LINK_REJECT_NEEDLES = {
    "json_yaml": "undefined symbol: nx_py_format_python",
}
EXPECTED_STDOUT = {
    "hello": b"42\n",
    "addr_of_cast": (b"true\ntrue\n0\ntrue\ntrue\n"
                     b"true\nfalse\n5\n7\n8\n42\n"),
    "sha256_vector": (
        b"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb"
        b"410ff61f20015ad\n"
        b"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca"
        b"495991b7852b855\n"),
}


def run_case(h, name, kind, code, args):
    opt = "-O0" if name == "opt_o0" else None
    if kind == "shape_wasm":
        built, wasm = h.build(name, code, target="wasm32")
        check(name + " wasm build", built.returncode == 0,
              (built.stdout + built.stderr)[:400])
        skip(name + " native",
             "nix_wasm_* seam symbols are wasm-only")
        if built.returncode != 0:
            return
        ran = h.run_wasm(wasm, args)
        check(name + " wasm exit", ran.returncode == 0,
              f"rc={ran.returncode} {ran.stderr[:200]!r}")
        lines = ran.stdout.decode("utf-8", "replace")
        for marker in ("mono_positive true",
                       "mono_nondecreasing true",
                       "realtime_sane true",
                       "random_differs true"):
            check(name + " " + marker.split()[0],
                  marker in lines, lines[:300])
        return

    native_built, native_exe = h.build(name, code, opt=opt)
    wasm_built, wasm = h.build(name, code, target="wasm32",
                               opt=opt)
    if kind == "reject":
        needle = REJECT_NEEDLES[name]
        check(name + " native rejects",
              native_built.returncode != 0
              and needle in (native_built.stdout
                             + native_built.stderr),
              f"rc={native_built.returncode} "
              f"{(native_built.stdout + native_built.stderr)[:300]!r}")
        check(name + " wasm rejects",
              wasm_built.returncode != 0
              and needle in (wasm_built.stdout
                             + wasm_built.stderr),
              f"rc={wasm_built.returncode} "
              f"{(wasm_built.stdout + wasm_built.stderr)[:300]!r}")
        return

    check(name + " native build",
          native_built.returncode == 0,
          (native_built.stdout + native_built.stderr)[:400])
    if kind == "link_reject":
        err = wasm_built.stdout + wasm_built.stderr
        check(name + " wasm link rejects host seam",
              wasm_built.returncode != 0
              and LINK_REJECT_NEEDLES[name] in err
              and CORE_BUG_SIGNATURE not in err,
              f"rc={wasm_built.returncode} {err[:400]!r}")
        if native_built.returncode == 0:
            native = h.run_native(native_exe, args)
            check(name + " native runs",
                  native.returncode == 0,
                  f"rc={native.returncode} "
                  f"out={native.stdout[:200]!r}")
        return
    if wasm_built.returncode != 0:
        err = wasm_built.stdout + wasm_built.stderr
        check(name + " wasm build", False, err[:400])
        return
    check(name + " wasm build", True)
    if native_built.returncode != 0:
        return
    native = h.run_native(native_exe, args)
    wasm_run = h.run_wasm(wasm, args)
    check(name + " stdout exact",
          native.stdout == wasm_run.stdout,
          f"native={native.stdout[:200]!r} "
          f"wasm={wasm_run.stdout[:200]!r}")
    check(name + " exit exact",
          native.returncode == wasm_run.returncode,
          f"native={native.returncode} "
          f"wasm={wasm_run.returncode}")
    if name in EXPECTED_STDOUT:
        check(name + " known stdout",
              wasm_run.stdout.startswith(
                  EXPECTED_STDOUT[name]),
              f"wasm={wasm_run.stdout[:200]!r}")
    if kind == "panic":
        check(name + " exit 101",
              native.returncode == 101
              and wasm_run.returncode == 101,
              f"native={native.returncode} "
              f"wasm={wasm_run.returncode}")
        native_first = native.stderr.split(b"\n")[0]
        wasm_first = wasm_run.stderr.split(b"\n")[0]
        check(name + " panic line exact",
              native_first == wasm_first
              and native_first.startswith(b"panic:"),
              f"native={native_first!r} wasm={wasm_first!r}")
        check(name + " wasm backtrace labelled",
              b"unavailable on this target"
              in wasm_run.stderr,
              wasm_run.stderr[:300].decode("utf-8", "replace"))
        check(name + " native backtrace present",
              b"stack backtrace:" in native.stderr,
              native.stderr[:300].decode("utf-8", "replace"))
    else:
        check(name + " stderr exact",
              native.stderr == wasm_run.stderr,
              f"native={native.stderr[:200]!r} "
              f"wasm={wasm_run.stderr[:200]!r}")


def run_suite():
    missing = tools_missing()
    if missing:
        for name, *_ in CASES:
            skip(name, "missing tool(s): "
                 + ", ".join(missing))
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        h = Harness(tmp)
        for name, kind, code, args in CASES:
            run_case(h, name, kind, code, args)
        # Import/export surface of hello.wasm.
        built, wasm = h.build("surface", "print(42);\n",
                              target="wasm32")
        check("surface build", built.returncode == 0,
              (built.stdout + built.stderr)[:300])
        if built.returncode == 0:
            ran = subprocess.run(
                [h.node, "--no-warnings", str(h.inspect),
                 str(wasm)], capture_output=True, text=True,
                timeout=60, cwd=ROOT)
            out = ran.stdout
            imports = set()
            for line in out.splitlines():
                if line.startswith("imports "):
                    imports = {part.split(".", 1)[1]
                               for part in
                               line[len("imports "):].split(",")
                               if "." in part}
            check("surface imports subset of six WASI",
                  imports <= WASI_IMPORTS and bool(imports),
                  out[:300])
            check("surface exports memory+_start",
                  "exports _start,memory" in out, out[:300])
            check("surface validates", "valid true" in out,
                  out[:300])
            # A wasm rebuild replaces the existing output
            # (bridge publish is an atomic rename for wasm
            # executables; native outputs keep no-clobber).
            src = ROOT / ".item16-surface-rebuild.nx"
            src.write_text("print(42);\n", encoding="utf-8")
            try:
                rebuilt = subprocess.run(
                    [DRIVER, "build", str(src), "--target",
                     "wasm32", "-o", str(wasm)],
                    capture_output=True, text=True,
                    timeout=300, cwd=ROOT)
            finally:
                src.unlink(missing_ok=True)
            check("surface wasm rebuild overwrites",
                  rebuilt.returncode == 0,
                  (rebuilt.stdout + rebuilt.stderr)[:300])
            if rebuilt.returncode == 0:
                reran = h.run_wasm(wasm)
                check("surface rebuilt wasm runs",
                      reran.returncode == 0
                      and reran.stdout == b"42\n",
                      f"rc={reran.returncode} "
                      f"out={reran.stdout[:80]!r}")
    return 1 if failures else 0


# ------------------------------------------------- matrix/receipt split
# Implemented in tests/item16_wasm_matrix.py; imported lazily
# because that module imports this module's Harness/constants
# (a top-level import here would cycle).
def _load_matrix():
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import item16_wasm_matrix
    return item16_wasm_matrix


def run_matrix():
    return _load_matrix().run_matrix()


def run_receipt():
    return _load_matrix().run_receipt()


if __name__ == "__main__":
    started = time.monotonic()
    if "--matrix" in sys.argv:
        sys.exit(run_matrix())
    if "--receipt" in sys.argv:
        sys.exit(run_receipt())
    rc = run_suite()
    print(f"item16_wasm: {checks} checks, {passed} passed, "
          f"{len(failures)} failed, "
          f"{len(skips)} skipped, "
          f"{time.monotonic() - started:.1f}s")
    sys.exit(rc)
