"""Remaining-C tranche (0.101): inline asm depth, checked raw
pointer arithmetic/casts, goto/label, select_type, atomics
depth, varargs both directions, checkpoint, signals,
bitfields, cheader. Adversarial unsafe-boundary cases are
first-class: every new unsafe surface has reject/trap cases.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = str(ROOT / "nxc-self")
checks = 0


def run_src(src, expect_out=None, expect_status=0, args=()):
    global checks
    with tempfile.TemporaryDirectory() as tmp:
        src_path = Path(tmp) / "case.nx"
        # Imports of std/... resolve relative to the tree root
        # only from inside it; write there instead.
        src_path = ROOT / "cinterop_case.nx"
        exe = Path(tmp) / "case"
        try:
            src_path.write_text(src)
            build = subprocess.run(
                [DRIVER, "build", str(src_path), "-o", str(exe)],
                capture_output=True, text=True, timeout=60)
            assert build.returncode == 0, build.stderr
            result = subprocess.run(
                [str(exe), *args], capture_output=True,
                text=True, timeout=30)
            assert result.returncode == expect_status, (
                result.returncode, result.stdout, result.stderr)
            if expect_out is not None:
                assert result.stdout == expect_out, (
                    result.stdout, expect_out)
        finally:
            src_path.unlink(missing_ok=True)
    checks += 1


def reject(src):
    global checks
    src_path = ROOT / "cinterop_case.nx"
    try:
        src_path.write_text(src)
        result = subprocess.run(
            [DRIVER, "check", str(src_path)],
            capture_output=True, text=True, timeout=60)
        assert result.returncode != 0, src
    finally:
        src_path.unlink(missing_ok=True)
    checks += 1


def ir_for(src, target):
    global checks
    src_path = ROOT / "cinterop_case.nx"
    try:
        src_path.write_text(src)
        result = subprocess.run(
            [DRIVER, "ir", str(src_path), "--target", target],
            capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        checks += 1
        return result.stdout
    finally:
        src_path.unlink(missing_ok=True)


# --- inline asm: arbitrary template/constraints/clobbers ---
run_src('unsafe{print(asm_i64("mov $1, $0; add $2, $0",'
        '"=r,r,i","",40,2));}', "42\n")
run_src('unsafe{print(asm_i32("mov $1, $0","=r,r","cc",7));'
        'asm_void("nop","","memory");print(1);}', "7\n1\n")
run_src('unsafe{let x:long long=5;'
        'print(asm_i64("add $2, $0","+r,r","",x,37));}', "42\n")
for target in ("aarch64", "riscv64", "armv7"):
    ir = ir_for(
        'function f(x:long long,y:long long):long long{'
        'unsafe{return asm_i64("add $0, $1, $2",'
        '"=r,r,r","",x,y);}}print(f(1,2));', target)
    assert 'asm "add $0, $1, $2", "=r,r,r"' in ir, (target, ir)
reject('print(asm_i64("mov $1, $0","=r,r","",1));')
reject('unsafe scoped{print(asm_i64("mov $1, $0","=r,r","",1));}')
reject('unsafe{asm_void("call foo","","memory");}')
reject('unsafe{asm_void("ret","","memory");}')
reject('unsafe{asm_void("jmp 1f; 1: nop","","memory");}')
reject('unsafe{asm_void("je 1f","","memory");}')
reject('unsafe{print(asm_i64("mov $1, $0","r,r","",1));}')
reject('unsafe{print(asm_i64("mov $1, $0","=x,r","",1));}')
reject('unsafe{asm_void("nop","","bad-clobber!");}')
reject('unsafe{print(asm_i64("mov $1, $0",'
       '"=r,r,r,r,r,r,r,r,r,r","",1,2,3,4,5,6,7,8,9));}')
reject('unsafe{asm_void("nop; \\"evil\\"","","memory");}')

# --- raw pointers: checked arithmetic and casts ---
run_src("""unsafe {
    let x:int[4]=[10,20,30,40];
    let p=&x[0];
    let q=ptr_byte_offset(p,4);
    print(*q);
    print(ptr_to_int(q)-ptr_to_int(p));
    print(ptr_is_null(p));
    let r:int*=int_to_ptr(ptr_to_int(p));
    print(*r);
    *r=99;
    print(x[0]);
}
""", "20\n4\nfalse\n10\n99\n")
reject("let x:int=1;let p=&x;print(ptr_to_int(p));")
reject("unsafe{let p=int_to_ptr(4096);print(*p);}")
run_src("unsafe{let p:int*=int_to_ptr(0);print(*p);}",
        expect_status=101)
run_src("unsafe{let p:int*=int_to_ptr(4098);print(*p);}",
        expect_status=101)
run_src("""unsafe{let x:int[2]=[1,2];let p=&x[0];
let q=ptr_byte_offset(p,8);print(*q);}""",
        expect_status=101)
run_src("""unsafe{let x:int[2]=[1,2];let p=&x[0];
let q=ptr_byte_offset(p,2);print(*q);}""",
        expect_status=101)
run_src("""unsafe{let x:int[2]=[1,2];let p=&x[0];
let q=ptr_byte_offset(p,-4);print(*q);}""",
        expect_status=101)
reject("""unsafe{let p:int*=int_to_ptr(4096);
let q=ptr_offset(p,1);print(*q);}""")

# --- goto/label: backward-only, cleanup-checked ---
run_src("""let i:int=0;let total:int=0;
label retry;
i=i+1;total=total+i;
if i<4 {goto retry;}
print(total);
""", "10\n")
reject("goto done;label done;print(1);")
reject("""let i:int=0;
label top;
let x:int=i+1;
i=x;
if i<3 {goto top;}
print(i);""")
reject("""if true {label inside;}
goto inside;""")
reject("label a;label a;print(1);")
reject("label a;goto missing;")

# --- select_type (_Generic-like) ---
run_src('print(select_type(1,int:10,double:20,default:30));'
        'print(select_type(1.5,int:10,double:20,default:30));'
        'print(select_type("s",int:10,default:30));'
        'print(select_type(1,int:10,double:undefined_name));',
        "10\n20\n30\n10\n")
reject('print(select_type(1,double:20));')
reject('print(select_type(1,default:30,int:10));')
reject('print(select_type(1,widget:10,default:30));')

# --- atomics/volatile depth ---
run_src("""let a:uint8_t=240;
unsafe{let p=&a;
print(atomic_fetch_or(p,(uint8_t)15,seq_cst));
print(atomic_load(p,acquire));
print(atomic_fetch_and(p,(uint8_t)60,acq_rel));
print(atomic_fetch_xor(p,(uint8_t)255,relaxed));
volatile_store(p,(uint8_t)9);
print(volatile_load(p));}
""", "240\n255\n255\n60\n9\n")
run_src("""let a:uint16_t=1;
unsafe{let p=&a;print(atomic_fetch_add(p,(uint16_t)41,relaxed));
print(atomic_load(p,seq_cst));}
""", "1\n42\n")
reject("""let a:int=0;unsafe{let p=&a;
atomic_store(p,1,acquire);}""")

# --- unions + bitfields (existing + signed helpers) ---
run_src('import "std/bit.nx";\n'
        "let w=bitfield_set(0,4,8,200);"
        "print(bitfield_get(w,4,8));"
        "let w2=bitfield_set_signed(0,0,8,-5);"
        "print(bitfield_get_signed(w2,0,8));"
        "print(bitfield_get_signed(w2,0,64));",
        "200\n-5\n251\n")
run_src('import "std/bit.nx";\nprint(bitfield_get(0,60,8));',
        expect_status=101)
run_src('import "std/bit.nx";\nprint(bitfield_set(0,0,4,16));',
        expect_status=101)
reject("struct S{a:uint32_t:3;}let s=S(1);print(s.a);")

# --- varargs / checkpoint / signals via std/cinterop.nx ---
run_src(Path(ROOT / "examples" / "cinterop.nx").read_text(),
        "42 1.5 Nox\n4\n42\n1.5\nNox\n7\n99\n7\n-22\n10\n1\n"
        "200\n-5\n")

# Item 5 unsafe audit: format/argument mismatch is
# -EINVAL, never printf UB; documented conversions pass.
run_src('''
import "std/cinterop.nx";
c_varargs_clear();
let s=c_format("%s %s %s");
print(s.length());
print(cinterop_error());
c_varargs_clear();
let a=c_varargs_int(7);
let bad=c_format("%d");
print(bad.length());
print(cinterop_error());
c_varargs_clear();
let b=c_varargs_string("x");
let bad2=c_format("%n");
print(bad2.length());
print(cinterop_error());
c_varargs_clear();
let c=c_varargs_int(42);
let d=c_varargs_double(1.5);
let e=c_varargs_string("Nox");
let ok=c_format("%lld %.1f %s %%");
print(ok.to_string());
print(cinterop_error());
''', "0\n-22\n0\n-22\n0\n-22\n42 1.5 Nox %\n0\n")

# --- cheader ---
header = """#ifndef DEMO_H
#define DEMO_H
#define ANSWER 42
typedef struct Point { int x; int y; } Point;
typedef struct Flags { unsigned int a:3; } Flags;
int add(int a, int b);
double scale(double v, const char *label);
int logf(const char *fmt, ...);
#endif
"""
with tempfile.TemporaryDirectory() as tmp:
    hpath = Path(tmp) / "demo.h"
    hpath.write_text(header)
    result = subprocess.run(
        [str(ROOT / "nx"), "cheader", str(hpath)],
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "global const ANSWER:long long=42;" in result.stdout
    assert "struct Point {x:int;y:int;}" in result.stdout
    assert "extern function add(a:int,b:int):int;" in \
        result.stdout
    assert "extern function scale(v:double,label:string)" \
        ":double;" in result.stdout
    assert "bitfield" in result.stderr
    assert "variadic" in result.stderr
    checks += 6
    generated = result.stdout + \
        "print(ANSWER);let p=Point(1,2);print(p.x+p.y);"
run_src(generated, "42\n3\n")

print(f"cinterop {checks} PASS")
