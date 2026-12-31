"""P1 tranche 1: normative semantics tests (SEMANTICS.md).

Each case asserts one numbered rule: exact stdout, a panic (exit 101, no
output), or a compile-time reject. Cases run on the frontend (nxc-self);
cases marked seed=True also run on the C seed (nixc), which must agree
on the shared subset (SEMANTICS.md S9). A behavior change must update
SEMANTICS.md and this file together.
"""
import os, signal, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")

# (rule, source, expected, seed)  expected: ("out", "line1\nline2") |
# ("trap",) | ("reject",)
CASES = [
    # S1 types and literals
    ("S1.1", "print(sizeof(int));print(sizeof(long));print(sizeof(short));"
             "print(sizeof(char));print(sizeof(bool));print(sizeof(double));"
             "print(sizeof(string));print(sizeof(size_t));",
     ("out", "4\n8\n2\n1\n1\n8\n8\n8"), True),
    ("S1.1", "let c:char=-1;print(c);", ("out", "-1"), True),
    ("S1.2", "print(0x10);print(0b10);print('A');print(1.5f);",
     ("out", "16\n2\n65\n1.5"), True),
    ("S1.2", "print(5L);", ("reject",), True),
    ("S1.2", "print(1_000);", ("reject",), True),
    ("S1.3", "let x:int=2147483648;print(x);", ("reject",), True),
    ("S1.3", "let x:int=-2147483648;print(x);", ("out", "-2147483648"), True),
    ("S1.3", "let c:char=200;print(c);", ("reject",), True),
    ("S1.4", "enum E{A,B,C}print(sizeof(E));print(E.B==E.B);print(E.A!=E.B);",
     ("out", "4\ntrue\ntrue"), True),
    ("S1.4", "enum E{A,B=5}print(1);", ("reject",), True),
    ("S1.4", "enum E{A,B}print(E.A<E.B);", ("reject",), True),
    # S2 conversions
    ("S2.1", "let a:short=5;let b:int=a;print(b);", ("reject",), True),
    ("S2.2", "let a:int=-1;let b:unsigned int=1;print(a<b);", ("reject",), True),
    ("S2.2", "print(true+true);", ("reject",), True),
    ("S2.3", "let a:short=-5;print((int)a);print((long long)a);",
     ("out", "-5\n-5"), True),
    ("S2.4", "print((unsigned char)255);print((short)-32768);",
     ("out", "255\n-32768"), True),
    ("S2.4", "let a:int=300;print((unsigned char)a);", ("trap",), True),
    ("S2.4", "let a:int=-1;print((unsigned int)a);", ("trap",), True),
    ("S2.4", "let a:short=-5;print((unsigned int)a);", ("trap",), True),
    ("S2.5", "print((int)3.99);print((int)-3.99);", ("out", "3\n-3"), True),
    ("S2.5", "print((int)1e30);", ("trap",), True),
    ("S2.5", "let f:double=0.0/0.0;print((int)f);", ("trap",), True),
    ("S2.5", "let f:double=1e40;print((float)f);", ("out", "inf"), True),
    ("S2.6", "print((bool)0);print((bool)2);print((int)true);print((bool)0.5);",
     ("out", "false\ntrue\n1\ntrue"), True),
    ("S2.7", "enum E{A,B,C}print((int)E.B);", ("out", "1"), True),
    ("S2.7", "enum E{A,B}let e=(E)1;print(1);", ("reject",), True),
    ("S2.8", "let s:string=\"x\";print((int)s);", ("reject",), True),
    # S3 integer arithmetic
    ("S3.1", "let a:int=2147483647;print(a+1);", ("trap",), True),
    ("S3.1", "let a:unsigned int=4294967295;print(a+1);", ("trap",), True),
    ("S3.1", "let a:unsigned char=250;let b:unsigned char=10;print(a+b);",
     ("trap",), True),
    ("S3.1", "let a:int=100000;print(a*a);", ("trap",), True),
    ("S3.2", "let a:int=-2147483647-1;print(-a);", ("trap",), True),
    ("S3.2", "let a:unsigned int=5;print(-a);", ("reject",), True),
    ("S3.3", "print(-7/2);print(7/-2);print(-7%2);print(7%-2);",
     ("out", "-3\n-3\n-1\n1"), True),
    ("S3.3", "let a:int=1;let b:int=0;print(a/b);", ("trap",), True),
    ("S3.3", "let a:int=1;let b:int=0;print(a%b);", ("trap",), True),
    ("S3.3", "let a:int=-2147483647-1;let b:int=-1;print(a/b);",
     ("trap",), True),
    ("S3.5", "let a:int=1;print(a<<30);print(a<<31);",
     ("out", "1073741824\n-2147483648"), True),
    ("S3.5", "let a:int=-16;print(a>>2);"
             "let b:unsigned int=4294967295;print(b>>4);",
     ("out", "-4\n268435455"), True),
    ("S3.5", "let a:int=1;print(a<<32);", ("trap",), True),
    ("S3.5", "let a:int=1;let n:int=-1;print(a<<n);", ("trap",), True),
    ("S3.5", "let a:unsigned char=1;print(a<<8);", ("trap",), True),
    ("S3.5", "let a:int=1;let n:long long=2;print(a<<n);", ("reject",), True),
    ("S3.6", "print(6&3);print(6|3);print(6^3);print(~0);print(1<<2+1);",
     ("out", "2\n7\n5\n-1\n8"), True),
    ("S3.6", "let x:int=5;x+=3;print(x);", ("reject",), True),
    # S3.7 explicit wrapping arithmetic (0.121): operators still panic
    # (S3.1 above); wrapping_* wraps at the operand width, both compilers.
    ("S3.7", "let a:int=2147483647;print(wrapping_add(a,1));"
             "print(wrapping_add(1,a));print(wrapping_sub(a,-1));",
     ("out", "-2147483648\n-2147483648\n-2147483648"), True),
    ("S3.7", "let b:unsigned char=250;let c:unsigned char=10;"
             "print(wrapping_add(b,c));print(wrapping_sub(c,b));"
             "print(wrapping_mul(b,c));print(wrapping_neg(c));",
     ("out", "4\n16\n196\n246"), True),
    ("S3.7", "let m:int=-2147483647-1;print(wrapping_neg(m));"
             "print(wrapping_div(m,-1));print(wrapping_rem(m,-1));"
             "print(wrapping_div(-7,2));print(wrapping_rem(-7,2));",
     ("out", "-2147483648\n-2147483648\n0\n-3\n-1"), True),
    ("S3.7", "let a:int=2147483647;print(wrapping_shl(a,32));"
             "let m:int=-2147483647-1;print(wrapping_shr(m,33));"
             "let u:unsigned int=4294967295;print(wrapping_shr(u,32));",
     ("out", "2147483647\n-1073741824\n4294967295"), True),
    ("S3.7", "let h:long long=9223372036854775807;"
             "print(wrapping_add(h,1));"
             "let q:unsigned long long=18446744073709551615;"
             "print(wrapping_add(q,1));",
     ("out", "-9223372036854775808\n0"), True),
    ("S3.7", "let a:int=1;let z:int=0;print(wrapping_div(a,z));",
     ("trap",), True),
    ("S3.7", "let a:int=1;let z:int=0;print(wrapping_rem(a,z));",
     ("trap",), True),
    ("S3.7", "print(wrapping_add(true,1));", ("reject",), True),
    ("S3.7", "print(wrapping_add(1.5,1.5));", ("reject",), True),
    ("S3.7", "let a:int=1;let b:long long=2;print(wrapping_add(a,b));",
     ("reject",), True),
    ("S3.7", "print(wrapping_add(1));", ("reject",), True),
    ("S3.7", "function wrapping_add(a:int,b:int):int{return a;}print(1);",
     ("reject",), True),
    # S4 floating point
    ("S4.1", "print(1.0/0.0);print(-1.0/0.0);print(0.0/0.0);",
     ("out", "inf\n-inf\nnan"), True),
    ("S4.1", "let f:double=0.0/0.0;print(f==f);print(f!=f);print(f<1.0);",
     ("out", "false\ntrue\nfalse"), True),
    ("S4.1", "print(-0.0==0.0);print(1.0/-0.0);", ("out", "true\n-inf"), True),
    ("S4.2", "print(0.1);print(1.0/3.0);print(100000000.0);",
     ("out", "0.1\n0.333333\n1e+08"), True),
    # S5 pointers
    ("S5.1", "function f():int*{let x:int=5;return &x;}print(1);",
     ("reject",), True),
    ("S5.2", "let a:int[]=alloc(2);unsafe{let p:int*=&a[0];"
             "let q:int*=&a[1];print(p<q);}", ("reject",), True),
    ("S5.3", "let a:int[]=alloc(4);a[1]=20;unsafe{let p:int*=&a[0];"
             "let q=ptr_offset(p,1);print(*q);print(ptr_diff(q,p));}",
     ("out", "20\n1"), False),
    ("S5.3", "let a:int[]=alloc(2);unsafe{let p:int*=&a[0];"
             "let q=ptr_offset(p,100);print(*q);}", ("trap",), False),
    # S6 layout / init / cleanup
    ("S6.1", "struct N{tag:unsigned char;value:unsigned int;}"
             "print(sizeof(N));print(alignof(N));print(offsetof(N,value));",
     ("out", "8\n4\n4"), False),
    ("S6.1", "packed struct W{tag:unsigned char;value:unsigned int;}"
             "print(sizeof(W));print(alignof(W));print(offsetof(W,value));",
     ("out", "5\n1\n1"), False),
    ("S6.1", "struct M{a:char;b:double;c:char;}print(sizeof(M));"
             "print(offsetof(M,b));print(offsetof(M,c));",
     ("out", "24\n8\n16"), False),
    ("S6.2", "let x:int;print(x);", ("reject",), True),
    ("S6.2", "let a:int[]=alloc(3);print(a[0]);print(a[2]);",
     ("out", "0\n0"), True),
    ("S6.2", "let a:int[]=alloc(0);print(len(a));", ("trap",), True),
    ("S6.2", "let b:int=a+1;let a:int=1;print(b);", ("reject",), True),
    ("S6.2", "function f():int{static let n:int=0;n=n+1;return n;}"
             "print(f());print(f());", ("out", "1\n2"), True),
    ("S6.3", "let a:int[]=alloc(2);print(a[5]);", ("trap",), True),
    ("S6.3", "let a:int[]=alloc(2);print(a[-1]);", ("trap",), True),
    ("S6.3", "struct P{x:int;y:int;}let a=P(1,2);let b=a;b.x=9;"
             "print(a.x);print(b.x);", ("out", "1\n9"), True),
    ("S6.4", "let s=concat(\"ab\",\"cd\");print(s);print(len(s));"
             "print(s==\"abcd\");print(substr(s,1,3));",
     ("out", "abcd\n4\ntrue\nbc"), True),
    ("S6.4", "print(substr(\"hi\",0,5));", ("trap",), True),
    ("S6.4", "print(\"a\"<\"b\");print(\"b\">\"a\");", ("out", "true\ntrue"), True),
    ("S6.5", "function f():void{defer print(1);defer print(2);print(0);}f();",
     ("out", "0\n2\n1"), True),
    ("S6.5", "function f():void{let y:int=1;defer print(y);y=2;print(y);}f();",
     ("out", "2\n1"), True),
    ("S6.5", "class T{public property n:int;"
             "public constructor(n:int){self.n=n;}destructor(){print(self.n);}}"
             "function f():void{let a=T(1);let b=T(2);defer print(9);}f();",
     ("out", "9\n2\n1"), False),
    ("S6.5", "let x:int=1;switch x{case 1:{print(1);}case 2:{print(2);}"
             "default:{print(9);}}", ("out", "1"), True),
    ("S6.6", "function s(n:int):int{print(n);return n;}print(s(1)+s(2));",
     ("out", "1\n2\n3"), True),
    ("S6.6", "function t():bool{print(1);return true;}"
             "print(false&&t());print(true||t());",
     ("out", "false\ntrue"), True),
    # S7 FFI and threads
    ("S7.1", "extern function puts(m:string):int;unsafe{print(puts(\"via c\"));}",
     ("out", "via c\n6"), True),
    ("S7.1", "extern function puts(m:string):int;print(puts(\"x\"));",
     ("reject",), True),
    ("S7.1", "callback Unary(value:int):int;"
             "function inc(x:int):int{return x+1;}"
             "let f=Unary(inc);print(invoke(f,41));", ("out", "42"), True),
    ("S7.2", "static let total:uint32_t=0;unsafe{let p=&total;"
             "atomic_store(p,5,release);print(atomic_load(p,acquire));"
             "print(atomic_fetch_add(p,1,acq_rel));"
             "print(atomic_load(p,seq_cst));}",
     ("out", "5\n5\n6"), False),
    ("S7.2", "static let total:uint32_t=0;unsafe{let p=&total;"
             "atomic_store(p,5,acquire);}", ("reject",), False),
    # Item 28C: unary -/~ over a literal takes the expected
    # kind; accumulator/f-string segments reject trailing junk.
    ("S3.2", "let x:int=--1;print(x);let y:int=~1;print(y);"
             "let z:unsigned int=~1;print(z);",
     ("out", "1\n-2\n4294967294"), True),
    ("S3.2", "function f(n:int):int{if n<2{return n;}"
             "return 9zz(n-1)+f(n-2);}print(f(3));",
     ("reject",), True),
    ("S3.2", "function f(n:int):int{if n<2{return n;}"
             "return 1+f(9zz);}print(f(3));",
     ("reject",), True),
    ("S3.2", "print(f\"{9zz}\");", ("reject",), False),
    # Item 29 fuzz (seed 20261230 idx 113185): field/index access
    # on an enum value or literal was silently dropped by the
    # frontend; the seed rejects it. S1.4: enums support
    # ==/!=, switch and match only.
    ("S1.4", "enum E{A,B,C}let e=E.B.B;print(e);", ("reject",), True),
    ("S1.4", "enum E{A,B,C}let e=E.B;print(e.x);", ("reject",), True),
    ("S1.4", "enum E{A,B,C}let e=E.B;print(e[0]);", ("reject",), True),
    ("S1.4", "enum E{A,B,C}print(E.B[0]);", ("reject",), True),
]

def run_case(compiler, src, expected):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.nx")
        Path(p).write_text(src)
        exe = os.path.join(d, "t")
        r = subprocess.run([compiler, "build", p, "-O2", "-o", exe],
                           capture_output=True, text=True, timeout=60, cwd=ROOT)
        if expected[0] == "reject":
            return r.returncode != 0, f"build rc={r.returncode}"
        if r.returncode != 0:
            return False, f"build rejected: {(r.stdout + r.stderr)[:200]}"
        r2 = subprocess.run([exe], capture_output=True, text=True, timeout=30)
        if expected[0] == "trap":
            ok = (r2.returncode == 101 and r2.stdout == ""
                  and r2.stderr.startswith("panic: "))
            return ok, f"rc={r2.returncode} out={r2.stdout!r}"
        ok = r2.returncode == 0 and r2.stdout == expected[1] + "\n"
        return ok, f"rc={r2.returncode} out={r2.stdout!r} want={expected[1]!r}"

def main():
    checks = 0
    failures = []
    for rule, src, expected, seed in CASES:
        for name, compiler in (("frontend", FRONTEND), ("seed", SEED)):
            if name == "seed" and not seed:
                continue
            checks += 1
            ok, detail = run_case(compiler, src, expected)
            if not ok:
                failures.append(f"{rule} [{name}] {src[:80]}: {detail}")
    for f in failures:
        print("FAIL", f)
    if failures:
        print(f"semantics: {len(failures)} failures of {checks} checks")
        return 1
    print(f"semantics: {checks} checks passed")
    return 0

if __name__ == "__main__":
    sys.exit(main())
