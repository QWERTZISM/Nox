#!/usr/bin/env python3
"""C<->Nox ABI fixtures (P1 item 2; aggregate by value 0.81).

x86-64 is executed in both directions against the host C compiler,
including struct-by-value aggregates. AArch64/RISC-V/ARMv7 aggregate
fixtures are executed under qemu-user and Win64 under Wine when the
cross sysroot/qemu/mingw/wine tooling is present (skipped and
reported otherwise, never silently counted); macOS targets are
compile-only. Layout constants extracted from cross objects are
compared with clang -target constants, ELF float-ABI flags and
attributes are checked, and float argument registers are verified
in disassembly; if llvm-objdump is absent those checks are skipped
and reported.
"""
import argparse
import os, re, shutil, subprocess, sys, tempfile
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

def run(args, cwd=None, timeout=120, env=None):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd or ROOT, env=env)

# ---------------------------------------------------------------- layout
SCALARS = [  # (Nox type, C type)
    ("char", "char"), ("signed char", "signed char"),
    ("unsigned char", "unsigned char"), ("short", "short"),
    ("unsigned short", "unsigned short"), ("int", "int"),
    ("unsigned int", "unsigned int"), ("long", "long"),
    ("unsigned long", "unsigned long"), ("long long", "long long"),
    ("unsigned long long", "unsigned long long"),
    ("float", "float"), ("double", "double"), ("bool", "_Bool"),
    ("size_t", "size_t"), ("intptr_t", "intptr_t"),
    ("uintptr_t", "uintptr_t"), ("string", "char *"), ("E", "enum E"),
]
# (name, Nox fields, C fields, packed)
STRUCTS = [
    ("A", [("c", "char"), ("i", "int")], False),
    ("B", [("i", "int"), ("c", "char")], False),
    ("C", [("c", "char"), ("d", "double")], False),
    ("D", [("d", "double"), ("f", "float"), ("i", "int")], False),
    ("E2", [("s", "short"), ("c", "char"), ("l", "long")], False),
    ("F", [("f", "float"), ("d", "double")], False),
    ("H", [("b", "B"), ("c", "char")], False),
    ("P", [("c", "char"), ("i", "int")], True),
    ("Big", [("a", "long long"), ("b", "long long"),
             ("c", "long long")], False),
    ("Mix", [("d", "double"), ("l", "long"), ("f", "float"),
             ("i", "int")], False),
    ("Str", [("s", "string"), ("i", "int")], False),
    ("Bo", [("b", "bool"), ("i", "int")], False),
    ("En", [("e", "E"), ("c", "char")], False),
    ("Sh", [("a", "short"), ("b", "short"), ("c", "char")], False),
]
C_TYPE = {"string": "char *", "bool": "_Bool", "E": "enum E"}

def c_type(t):
    if t in C_TYPE:
        return C_TYPE[t]
    return "struct " + t if t[:1].isupper() else t

def layout_sources():
    Nox = ["enum E { EA, EB, EC }"]
    c = ["#include <stddef.h>\n#include <stdint.h>\n#include <stdio.h>",
         "enum E { EA, EB, EC };"]
    for name, fields, packed in STRUCTS:
        nf = "; ".join(f"{f}:{t}" for f, t in fields)
        Nox.append(f"{'packed ' if packed else ''}struct {name} {{ {nf}; }}")
        cf = "; ".join(f"{c_type(t)} {f}" for f, t in fields)
        attr = "__attribute__((packed)) " if packed else ""
        c.append(f"struct {attr}{name} {{ {cf}; }};")
    Nox.append("union U { i:int; d:double; }")
    c.append("union U { int i; double d; };")
    labels = []
    for nt, ct in SCALARS:
        labels.append(f"sizeof {nt}")
        Nox.append(f"print(sizeof({nt}));")
        c.append(f'printf("%zu\\n", sizeof({ct}));')
        labels.append(f"alignof {nt}")
        Nox.append(f"print(alignof({nt}));")
        c.append(f'printf("%zu\\n", _Alignof({ct}));')
    for name, fields, packed in STRUCTS:
        labels.append(f"sizeof {name}")
        Nox.append(f"print(sizeof({name}));")
        c.append(f'printf("%zu\\n", sizeof(struct {name}));')
        labels.append(f"alignof {name}")
        Nox.append(f"print(alignof({name}));")
        c.append(f'printf("%zu\\n", _Alignof(struct {name}));')
        for f, t in fields:
            labels.append(f"offsetof {name}.{f}")
            Nox.append(f"print(offsetof({name},{f}));")
            c.append(f'printf("%zu\\n", offsetof(struct {name}, {f}));')
    labels.append("sizeof U")
    Nox.append("print(sizeof(U));")
    c.append('printf("%zu\\n", sizeof(union U));')
    labels.append("alignof U")
    Nox.append("print(alignof(U));")
    c.append('printf("%zu\\n", _Alignof(union U));')
    labels.append("char signed")
    Nox.append("print((int)(char)-1);")
    c.append('printf("%d\\n", (int)(char)-1);')
    return "\n".join(Nox) + "\n", "\n".join(c) + "\n", labels

def test_layout_x86(d):
    nix_src, c_src, labels = layout_sources()
    Path(d, "lay.nx").write_text(nix_src)
    Path(d, "lay.c").write_text("int main(void){\n" +
        "\n".join(c_src.splitlines()[3:]) + "\nreturn 0;}\n")
    # rebuild C with headers intact
    head = "\n".join(c_src.splitlines()[:3])
    body = "\n".join(c_src.splitlines()[3:])
    Path(d, "lay.c").write_text(head + "\nint main(void){\n" + body +
                                "\nreturn 0;}\n")
    r = run([FRONTEND, "build", f"{d}/lay.nx", "-O2", "-o", f"{d}/lay_nix"])
    check("layout Nox build", r.returncode == 0, r.stderr[:200])
    r = run(["cc", "-O2", f"{d}/lay.c", "-o", f"{d}/lay_c"])
    check("layout C build", r.returncode == 0, r.stderr[:200])
    if failures:
        return
    a = run([f"{d}/lay_nix"]).stdout.splitlines()
    b = run([f"{d}/lay_c"]).stdout.splitlines()
    check("layout line count", len(a) == len(labels) == len(b),
          f"Nox={len(a)} c={len(b)} want={len(labels)}")
    for i, label in enumerate(labels):
        if i < len(a) and i < len(b):
            check(f"x86-64 layout {label}", a[i] == b[i],
                  f"Nox={a[i]} c={b[i]}")

# ------------------------------------------------------- executed x86 ABI
NIX_LIB = """
enum E { EA, EB, EC }
struct P { x:int; y:double; }
struct Big { a:long long; b:long long; c:long long; }
struct Mix { d:double; l:long; f:float; i:int; }
callback Unary(x:int):int;
callback Dbl(x:double):double;
function id_char(x:char):char { return x; }
function id_short(x:short):short { return x; }
function id_bool(x:bool):bool { return x; }
function id_enum(x:E):E { return x; }
function id_float(x:float):float { return x; }
function id_double(x:double):double { return x; }
function id_ll(x:long long):long long { return x; }
function id_ull(x:unsigned long long):unsigned long long { return x; }
function sum10(a:int,b:int,c:int,d:int,e:int,f:int,g:int,h:int,i:int,j:int):int {
    return a+b+c+d+e+f+g+h+i+j;
}
function mixed(a:int,b:double,c:int,d:double,e:int,f:double,g:int,h:double,i:int):double {
    return b+d+f+h+(double)(a+c+e+g+i);
}
function use_p(p:P):double { return p.y + (double)p.x; }
function mk_p(x:int,y:double):P { return P(x,y); }
function str_score(s:string):int { return (int)len(s); }
function apply(cb:Unary,x:int):int { return invoke(cb,x); }
function apply_d(cb:Dbl,x:double):double { return invoke(cb,x); }
extern function c_add_d(a:double,b:double):double;
extern function c_add_f(a:float,b:float):float;
extern function c_add_ll(a:long long,b:long long):long long;
extern function c_sum10(a:int,b:int,c:int,d:int,e:int,f:int,g:int,h:int,i:int,j:int):int;
extern function c_twice(cb:Unary,x:int):int;
extern function c_twice_d(cb:Dbl,x:double):double;
function plus_one(x:int):int { return x+1; }
function sq(x:double):double { return x*x; }
function call_c():double {
    unsafe {
        let a = c_add_d(1.5, 2.25);
        let b = (double)c_add_f(1.5f, 2.0f);
        let c = (double)c_add_ll(40, 2);
        let e = (double)c_sum10(1,2,3,4,5,6,7,8,9,10);
        let f = (double)c_twice(Unary(plus_one), 20);
        let g = c_twice_d(Dbl(sq), 3.0);
        return a + b + c + e + f + g;
    }
}
"""
C_MAIN = r"""
#include <stdio.h>
#include <string.h>
enum E { EA, EB, EC };
struct P { int x; double y; };
struct Big { long long a,b,c; };
struct Mix { double d; long l; float f; int i; };
extern char mini_id_char(char); extern short mini_id_short(short);
extern _Bool mini_id_bool(_Bool); extern enum E mini_id_enum(enum E);
extern float mini_id_float(float); extern double mini_id_double(double);
extern long long mini_id_ll(long long);
extern unsigned long long mini_id_ull(unsigned long long);
extern int mini_sum10(int,int,int,int,int,int,int,int,int,int);
extern double mini_mixed(int,double,int,double,int,double,int,double,int);
extern double mini_use_p(struct P); extern struct P mini_mk_p(int,double);
extern int mini_str_score(const char *);
extern int mini_apply(int (*)(int), int);
extern double mini_apply_d(double (*)(double), double);
extern double mini_call_c(void);
double c_add_d(double a,double b){return a+b;}
float c_add_f(float a,float b){return a+b;}
long long c_add_ll(long long a,long long b){return a+b;}
int c_sum10(int a,int b,int c,int d,int e,int f,int g,int h,int i,int j){
    return a+b+c+d+e+f+g+h+i+j;}
int c_twice(int (*cb)(int),int x){return cb(cb(x));}
double c_twice_d(double (*cb)(double),double x){return cb(cb(x));}
static int inc(int x){return x+1;}
static double sq(double x){return x*x;}
int main(void){
    printf("%d\n", mini_id_char(-5));
    printf("%d\n", mini_id_short(-300));
    printf("%d\n", mini_id_bool(1));
    printf("%d\n", mini_id_bool(0));
    printf("%d\n", mini_id_enum(EB));
    printf("%.1f\n", mini_id_float(2.5f));
    printf("%.2f\n", mini_id_double(-1.25));
    printf("%lld\n", mini_id_ll(-5000000000LL));
    printf("%llu\n", mini_id_ull(18000000000000000000ULL));
    printf("%d\n", mini_sum10(1,2,3,4,5,6,7,8,9,10));
    printf("%.1f\n", mini_mixed(1,0.5,2,1.5,3,2.5,4,3.5,5));
    struct P p = {7, 2.5};
    printf("%.1f\n", mini_use_p(p));
    struct P q = mini_mk_p(9, 4.5);
    printf("%d %.1f\n", q.x, q.y);
    printf("%d\n", mini_str_score("hello"));
    printf("%d\n", mini_apply(inc, 41));
    printf("%.1f\n", mini_apply_d(sq, 3.0));
    printf("%.2f\n", mini_call_c());
    return 0;
}
"""
EXPECTED = ["-5","-300","1","0","1","2.5","-1.25","-5000000000",
            "18000000000000000000","55","23.0","9.5","9 4.5",
            "5","42","9.0","207.25"]

def test_executed(d):
    Path(d, "lib.nx").write_text(NIX_LIB)
    Path(d, "main.c").write_text(C_MAIN)
    for opt in ("-O0", "-O2"):
        obj = f"{d}/lib{opt}.o"
        r = run([FRONTEND, "lib", f"{d}/lib.nx", opt, "-o", obj])
        check(f"Nox lib {opt}", r.returncode == 0, r.stderr[:200])
        r = run(["cc", "-O2", f"{d}/main.c", obj, "-o", f"{d}/prog{opt}", "-lm"])
        check(f"C link {opt}", r.returncode == 0, r.stderr[:200])
        if r.returncode:
            continue
        out = run([f"{d}/prog{opt}"]).stdout.splitlines()
        check(f"executed count {opt}", len(out) == len(EXPECTED),
              f"{len(out)} vs {len(EXPECTED)}: {out}")
        for i, want in enumerate(EXPECTED):
            if i < len(out):
                check(f"executed[{i}] {opt}", out[i] == want,
                      f"got {out[i]} want {want}")

SEED_LIB = """
struct P { x:int; y:double; }
callback Dbl(x:double):double;
extern function c_add_d(a:double,b:double):double;
function update(p:P*, out:int*):void {
    unsafe { let v = *p; v.x = v.x + 1; v.y = v.y * 2.0; *p = v; *out = v.x; }
}
function sq(x:double):double { return x*x; }
function call_c():double { unsafe { return c_add_d(1.5, 2.5); } }
function apply_d(cb:Dbl,x:double):double { return invoke(cb,x); }
"""
SEED_MAIN = r"""
#include <stdio.h>
struct P { int x; double y; };
extern void nx_update(struct P *, int *);
extern double nx_call_c(void);
extern double nx_apply_d(double (*)(double), double);
double c_add_d(double a,double b){return a+b;}
static double sq(double x){return x*x;}
int main(void){
    struct P p = {9, 2.5}; int out = 0;
    nx_update(&p, &out);
    printf("%d %.1f %d\n", p.x, p.y, out);
    printf("%.1f\n", nx_call_c());
    printf("%.1f\n", nx_apply_d(sq, 4.0));
    return 0;
}
"""

def test_seed_executed(d):
    Path(d, "seed.nx").write_text(SEED_LIB)
    Path(d, "seedmain.c").write_text(SEED_MAIN)
    r = run([SEED, "obj", f"{d}/seed.nx", "--lib", "-O2", "-o", f"{d}/seed.o"])
    check("seed lib", r.returncode == 0, r.stderr[:200])
    r = run(["cc", "-O2", f"{d}/seedmain.c", f"{d}/seed.o", "-o",
             f"{d}/seedprog", "-lm"])
    check("seed C link", r.returncode == 0, r.stderr[:200])
    if r.returncode:
        return
    out = run([f"{d}/seedprog"]).stdout.splitlines()
    for i, want in enumerate(["10 5.0 10", "4.0", "16.0"]):
        check(f"seed executed[{i}]", i < len(out) and out[i] == want,
              f"got {out}")

# ------------------------------------------------- aggregate by value
# 0.81: struct-by-value at the extern/library boundary, coerced per
# target C ABI (SysV eightbytes, AAPCS64 HFA/indirect, Win64 size
# classes, RISC-V FP pairs, AAPCS32 HFA/words). Executed both
# directions: C calls Nox library functions and Nox calls extern C
# functions, including {int,int}, {double,double}, {int,double},
# {char,char,char} (the {char[3]} layout; Nox structs have no array
# fields), a 24-byte struct, nested, mixed float/int, packed, HFA
# D3/F4, indirect F5, union/bool/enum/string/callback fields, and
# many-argument register/stack pressure.
AGG_NIX_CORE = """
struct II { a:int; b:int; }
struct DD { a:double; b:double; }
struct ID { a:int; b:double; }
struct C3 { a:char; b:char; c:char; }
struct Big { a:long long; b:long long; c:long long; }
struct In { x:int; }
struct Nest { inner:In; d:double; }
struct Mix { f:float; i:int; }
struct FF { a:float; b:float; }
packed struct PK { c:char; i:int; }
extern function c_ii(v:II):II;
extern function c_big(v:Big):Big;
extern function c_dd(v:DD):DD;
function use_ii(v:II):int { return v.a*100+v.b; }
function mk_ii(a:int,b:int):II { return II(a,b); }
function use_dd(v:DD):double { return v.a+v.b; }
function mk_dd(a:double,b:double):DD { return DD(a,b); }
function use_id(v:ID):double { return (double)v.a+v.b; }
function mk_id(a:int,b:double):ID { return ID(a,b); }
function use_c3(v:C3):int { return (int)v.a*10000+(int)v.b*100+(int)v.c; }
function mk_c3(a:char,b:char,c:char):C3 { return C3(a,b,c); }
function use_big(v:Big):long long { return v.a+v.b+v.c; }
function mk_big(a:long long,b:long long,c:long long):Big { return Big(a,b,c); }
function use_nest(v:Nest):double { let inner=v.inner; return (double)inner.x+v.d; }
function mk_nest(x:int,d:double):Nest { return Nest(In(x),d); }
function use_mix(v:Mix):double { return (double)v.f+(double)v.i; }
function mk_mix(f:float,i:int):Mix { return Mix(f,i); }
function use_ff(v:FF):float { return v.a+v.b; }
function use_pk(v:PK):int { return (int)v.c*1000+v.i; }
function mk_pk(c:char,i:int):PK { return PK(c,i); }
function call_c_ii(a:int,b:int):int { unsafe { let r=c_ii(II(a,b)); return r.a*100+r.b; } }
function call_c_big(a:long long,b:long long,c:long long):long long { unsafe { let r=c_big(Big(a,b,c)); return r.a+r.b+r.c; } }
function call_c_dd(a:double,b:double):double { unsafe { let r=c_dd(DD(a,b)); return r.a+r.b; } }
function via_internal(v:II):int { return use_ii(v)+1; }
"""
AGG_NIX_EXTRA = """
struct D3 { a:double; b:double; c:double; }
struct F4 { a:float; b:float; c:float; d:float; }
struct F5 { a:float; b:float; c:float; d:float; e:float; }
union UD { d:double; l:long long; }
struct Bo { b:bool; i:int; }
enum E { EA, EB }
struct En { e:E; c:char; }
struct St { s:string; i:int; }
callback Unary(x:int):int;
struct Cb { cb:Unary; i:int; }
extern function c_many(a:int,b:int,c:int,d:int,e:int,f:int,g:int,h:int,v:II,w:DD,big:Big):long long;
function many(a:int,b:int,c:int,d:int,e:int,f:int,g:int,h:int,v:II,w:DD,big:Big):long long {
    return (long long)(a+b+c+d+e+f+g+h+v.a+v.b) + (long long)(w.a+w.b) + big.a+big.b+big.c;
}
function call_many():long long { unsafe { return c_many(1,2,3,4,5,6,7,8,II(9,10),DD(1.5,2.5),Big(100,200,300)); } }
function use_d3(v:D3):double { return v.a+v.b+v.c; }
function mk_d3(a:double,b:double,c:double):D3 { return D3(a,b,c); }
function use_f4(v:F4):float { return v.a+v.b+v.c+v.d; }
function mk_f4(a:float,b:float,c:float,d:float):F4 { return F4(a,b,c,d); }
function use_f5(v:F5):float { return v.a+v.b+v.c+v.d+v.e; }
function mk_f5(a:float,b:float,c:float,d:float,e:float):F5 { return F5(a,b,c,d,e); }
function use_ud(v:UD):long long { unsafe { return v.l; } }
function mk_ud(d:double):UD { return UD(d); }
function use_bo(v:Bo):int { if v.b { return v.i+1; } return v.i; }
function mk_bo(b:bool,i:int):Bo { return Bo(b,i); }
function use_en(v:En):int { if v.e==E.EB { return 100+(int)v.c; } return (int)v.c; }
function use_st(v:St):int { return (int)len(v.s)+v.i; }
function use_cb(v:Cb,x:int):int { return invoke(v.cb,x)+v.i; }
function sink(v:Big):void { print(v.a); }
function defer_sink():void { defer sink(Big(77,0,0)); print(1); }
function discard_it():int { mk_d3(1.0,2.0,3.0); return 42; }
"""
AGG_C_CORE = r"""
#include <stdio.h>
struct II{int a,b;}; struct DD{double a,b;}; struct ID{int a;double b;};
struct C3{char a,b,c;}; struct Big{long long a,b,c;};
struct In{int x;}; struct Nest{struct In inner;double d;};
struct Mix{float f;int i;}; struct FF{float a,b;};
struct __attribute__((packed)) PK{char c;int i;};
extern int mini_use_ii(struct II); extern struct II mini_mk_ii(int,int);
extern double mini_use_dd(struct DD); extern struct DD mini_mk_dd(double,double);
extern double mini_use_id(struct ID); extern struct ID mini_mk_id(int,double);
extern int mini_use_c3(struct C3); extern struct C3 mini_mk_c3(char,char,char);
extern long long mini_use_big(struct Big); extern struct Big mini_mk_big(long long,long long,long long);
extern double mini_use_nest(struct Nest); extern struct Nest mini_mk_nest(int,double);
extern double mini_use_mix(struct Mix); extern struct Mix mini_mk_mix(float,int);
extern float mini_use_ff(struct FF);
extern int mini_use_pk(struct PK); extern struct PK mini_mk_pk(char,int);
extern int mini_call_c_ii(int,int); extern long long mini_call_c_big(long long,long long,long long);
extern double mini_call_c_dd(double,double); extern int mini_via_internal(struct II);
struct II c_ii(struct II v){ struct II r={v.b+1,v.a+2}; return r; }
struct Big c_big(struct Big v){ struct Big r={v.c+1,v.a+2,v.b+3}; return r; }
struct DD c_dd(struct DD v){ struct DD r={v.b+0.5,v.a+1.5}; return r; }
"""
AGG_C_BODY_CORE = r"""
    printf("%d\n",mini_use_ii((struct II){3,4}));
    struct II ii=mini_mk_ii(5,6); printf("%d %d\n",ii.a,ii.b);
    printf("%.1f\n",mini_use_dd((struct DD){1.5,2.5}));
    struct DD dd=mini_mk_dd(3.5,4.5); printf("%.1f %.1f\n",dd.a,dd.b);
    printf("%.1f\n",mini_use_id((struct ID){7,2.5}));
    struct ID id=mini_mk_id(8,3.5); printf("%d %.1f\n",id.a,id.b);
    printf("%d\n",mini_use_c3((struct C3){1,2,3}));
    struct C3 c3=mini_mk_c3(4,5,6); printf("%d %d %d\n",c3.a,c3.b,c3.c);
    printf("%lld\n",mini_use_big((struct Big){10,20,30}));
    struct Big big=mini_mk_big(1,2,3); printf("%lld %lld %lld\n",big.a,big.b,big.c);
    printf("%.1f\n",mini_use_nest((struct Nest){{9},0.5}));
    struct Nest n=mini_mk_nest(11,1.5); printf("%d %.1f\n",n.inner.x,n.d);
    printf("%.1f\n",mini_use_mix((struct Mix){1.5f,7}));
    struct Mix m=mini_mk_mix(2.5f,8); printf("%.1f %d\n",m.f,m.i);
    printf("%.1f\n",mini_use_ff((struct FF){1.5f,2.5f}));
    printf("%d\n",mini_use_pk((struct PK){2,345}));
    struct PK pk=mini_mk_pk(3,456); printf("%d %d\n",pk.c,pk.i);
    printf("%d\n",mini_call_c_ii(10,20));
    printf("%lld\n",mini_call_c_big(1,2,3));
    printf("%.1f\n",mini_call_c_dd(1.0,2.0));
    printf("%d\n",mini_via_internal((struct II){1,2}));
"""
AGG_EXPECTED_CORE = ["304","5 6","4.0","3.5 4.5","9.5","8 3.5","10203",
    "4 5 6","60","1 2 3","9.5","11 1.5","8.5","2.5 8","4.0","2345",
    "3 456","2112","12","5.0","103"]
AGG_C_EXTRA = r"""
struct D3{double a,b,c;}; struct F4{float a,b,c,d;}; struct F5{float a,b,c,d,e;};
union UD{double d;long long l;}; struct Bo{_Bool b;int i;};
enum E{EA,EB}; struct En{enum E e;char c;}; struct St{const char*s;int i;};
struct Cb{int(*cb)(int);int i;};
extern long long mini_many(int,int,int,int,int,int,int,int,struct II,struct DD,struct Big);
extern long long mini_call_many(void);
extern double mini_use_d3(struct D3); extern struct D3 mini_mk_d3(double,double,double);
extern float mini_use_f4(struct F4); extern struct F4 mini_mk_f4(float,float,float,float);
extern float mini_use_f5(struct F5); extern struct F5 mini_mk_f5(float,float,float,float,float);
extern long long mini_use_ud(union UD); extern union UD mini_mk_ud(double);
extern int mini_use_bo(struct Bo); extern struct Bo mini_mk_bo(_Bool,int);
extern int mini_use_en(struct En); extern int mini_use_st(struct St);
extern int mini_use_cb(struct Cb,int); extern void mini_defer_sink(void);
extern int mini_discard_it(void);
long long c_many(int a,int b,int c,int d,int e,int f,int g,int h,struct II v,struct DD w,struct Big big){
 return a+b+c+d+e+f+g+h+v.a+v.b+(long long)(w.a+w.b)+big.a+big.b+big.c+1000; }
static int inc(int x){return x+1;}
"""
AGG_C_BODY_EXTRA = r"""
    printf("%lld\n",mini_many(1,2,3,4,5,6,7,8,(struct II){9,10},(struct DD){1.5,2.5},(struct Big){100,200,300}));
    printf("%lld\n",mini_call_many());
    printf("%.1f\n",mini_use_d3((struct D3){1.5,2.5,3.0}));
    struct D3 d3=mini_mk_d3(4.5,5.5,6.0); printf("%.1f %.1f %.1f\n",d3.a,d3.b,d3.c);
    printf("%.1f\n",mini_use_f4((struct F4){1.5f,2.5f,3.0f,4.0f}));
    struct F4 f4=mini_mk_f4(1.0f,2.0f,3.0f,4.0f); printf("%.1f %.1f %.1f %.1f\n",f4.a,f4.b,f4.c,f4.d);
    printf("%.1f\n",mini_use_f5((struct F5){1.0f,2.0f,3.0f,4.0f,5.0f}));
    struct F5 f5=mini_mk_f5(5.0f,4.0f,3.0f,2.0f,1.0f); printf("%.1f %.1f %.1f %.1f %.1f\n",f5.a,f5.b,f5.c,f5.d,f5.e);
    union UD ud; ud.l=1234567890123LL; printf("%lld\n",mini_use_ud(ud));
    union UD ud2=mini_mk_ud(2.5); printf("%.1f\n",ud2.d);
    printf("%d\n",mini_use_bo((struct Bo){1,10}));
    printf("%d\n",mini_use_bo((struct Bo){0,10}));
    struct Bo bo=mini_mk_bo(1,20); printf("%d %d\n",bo.b,bo.i);
    printf("%d\n",mini_use_en((struct En){EB,7}));
    printf("%d\n",mini_use_st((struct St){"hello",5}));
    printf("%d\n",mini_use_cb((struct Cb){inc,100},41));
    mini_defer_sink();
    printf("%d\n",mini_discard_it());
"""
AGG_EXPECTED_EXTRA = ["659","1659","7.0","4.5 5.5 6.0","11.0",
    "1.0 2.0 3.0 4.0","15.0","5.0 4.0 3.0 2.0 1.0","1234567890123",
    "2.5","11","10","1 20","107","10","142","1","77","42"]
AGG_EXPECTED = AGG_EXPECTED_CORE + AGG_EXPECTED_EXTRA

def agg_c_main(extra=True):
    defs = AGG_C_CORE + (AGG_C_EXTRA if extra else "")
    body = AGG_C_BODY_CORE + (AGG_C_BODY_EXTRA if extra else "")
    return defs + "\nint main(void){\n" + body + "    return 0;\n}\n"

def check_output(label, out, expected):
    lines = out.splitlines()
    check(f"{label} count", len(lines) == len(expected),
          f"{len(lines)} vs {len(expected)}: {lines}")
    for i, want in enumerate(expected):
        if i < len(lines):
            check(f"{label}[{i}]", lines[i] == want,
                  f"got {lines[i]} want {want}")

def test_aggregate_executed(d):
    Path(d, "agg.nx").write_text(AGG_NIX_CORE + AGG_NIX_EXTRA)
    Path(d, "aggmain.c").write_text(agg_c_main())
    for opt in ("-O0", "-O2"):
        obj = f"{d}/agg{opt}.o"
        r = run([FRONTEND, "lib", f"{d}/agg.nx", opt, "-o", obj])
        check(f"aggregate Nox lib {opt}", r.returncode == 0, r.stderr[:200])
        r = run(["cc", "-O2", f"{d}/aggmain.c", obj, "-o",
                 f"{d}/aggprog{opt}", "-lm"])
        check(f"aggregate C link {opt}", r.returncode == 0, r.stderr[:200])
        if r.returncode:
            continue
        check_output(f"aggregate executed {opt}",
                     run([f"{d}/aggprog{opt}"]).stdout, AGG_EXPECTED)


def test_seed_aggregate(d):
    # Seed frontend parity on the core shapes (nx_ prefix).
    Path(d, "aggseed.nx").write_text(AGG_NIX_CORE)
    Path(d, "aggseedmain.c").write_text(
        agg_c_main(extra=False).replace("mini_", "nx_"))
    r = run([SEED, "obj", f"{d}/aggseed.nx", "--lib", "-O2", "-o",
             f"{d}/aggseed.o"])
    check("aggregate seed lib", r.returncode == 0, r.stderr[:200])
    r = run(["cc", "-O2", f"{d}/aggseedmain.c", f"{d}/aggseed.o", "-o",
             f"{d}/aggseedprog", "-lm"])
    check("aggregate seed C link", r.returncode == 0, r.stderr[:200])
    if not r.returncode:
        check_output("aggregate seed executed",
                     run([f"{d}/aggseedprog"]).stdout, AGG_EXPECTED_CORE)


def test_extern_aggregate(d):
    # Extern aggregate from an executable-mode program object.
    Path(d, "aggprog.nx").write_text(
        "struct II { a:int; b:int; }\n"
        "struct Big { a:long long; b:long long; c:long long; }\n"
        "extern function c_ii(v:II):II;\n"
        "extern function c_big(v:Big):Big;\n"
        "unsafe { let r=c_ii(II(3,4)); print(r.a*100+r.b);"
        " let g=c_big(Big(1,2,3)); print(g.a+g.b+g.c); }\n")
    Path(d, "agghelper.c").write_text(
        "struct II{int a,b;}; struct Big{long long a,b,c;};\n"
        "struct II c_ii(struct II v){struct II r={v.b+1,v.a+2};return r;}\n"
        "struct Big c_big(struct Big v){struct Big r={v.c+1,v.a+2,v.b+3};"
        "return r;}\n")
    r = run([FRONTEND, "obj", f"{d}/aggprog.nx", "-O2", "-o",
             f"{d}/aggprog.o"])
    check("aggregate executable obj", r.returncode == 0, r.stderr[:200])
    r = run(["cc", "-O2", f"{d}/aggprog.o", f"{d}/agghelper.c", "-o",
             f"{d}/aggprogexe", "-lm"])
    check("aggregate executable link", r.returncode == 0, r.stderr[:200])
    if not r.returncode:
        check_output("aggregate executable",
                     run([f"{d}/aggprogexe"]).stdout, ["505", "12"])

def find_workspace_tool(rel, names=()):
    for name in names:
        p = shutil.which(name)
        if p:
            return p
    p = Path.home() / "workspace" / rel
    return str(p) if p.is_file() and os.access(p, os.X_OK) else None

def test_aggregate_cross(d):
    # Executed under qemu-user when the cross sysroot is present;
    # otherwise skipped and reported, never silently counted.
    clang = shutil.which("clang")
    sysroot = Path.home() / "workspace" / "cross-sysroot"
    targets = [  # (Nox target, clang triple, sysroot dir, qemu name)
        ("aarch64", "aarch64-unknown-linux-gnu", "aarch64-linux-gnu",
         "qemu-aarch64-static"),
        ("riscv64", "riscv64-unknown-linux-gnu", "riscv64-linux-gnu",
         "qemu-riscv64-static"),
        ("armv7", "armv7-unknown-linux-gnueabihf", "arm-linux-gnueabihf",
         "qemu-arm-static"),
    ]
    Path(d, "agg.nx").write_text(AGG_NIX_CORE + AGG_NIX_EXTRA)
    Path(d, "aggmain.c").write_text(agg_c_main())
    for target, triple, srdir, qemu_name in targets:
        obj = f"{d}/agg-{target}.o"
        r = run([FRONTEND, "lib", f"{d}/agg.nx", "--target", target,
                 "-O2", "-o", obj])
        check(f"aggregate cross obj {target}", r.returncode == 0,
              r.stderr[:200])
        qemu = find_workspace_tool(f"qemu-local/usr/bin/{qemu_name}",
                                   (qemu_name,))
        gcc_dir = None
        cand = sysroot / "usr/lib/gcc-cross" / srdir
        if cand.is_dir():
            for sub in sorted(cand.iterdir()):
                if (sub / "crtbeginT.o").is_file():
                    gcc_dir = sub
        if not clang or not qemu or gcc_dir is None:
            skipped.append(f"aggregate {target} executed: no clang/qemu/"
                           "cross sysroot")
            continue
        exe = f"{d}/aggprog-{target}"
        r = run([clang, "-target", triple,
                 f"--sysroot={sysroot}/usr/{srdir}",
                 f"-B{gcc_dir}", f"-L{gcc_dir}", "-static",
                 "-fuse-ld=lld", "-O2", f"{d}/aggmain.c", obj, "-o", exe])
        check(f"aggregate cross link {target}", r.returncode == 0,
              r.stderr[:300])
        if r.returncode:
            continue
        r = run([qemu, exe], timeout=60)
        check(f"aggregate {target} qemu exit", r.returncode == 0,
              r.stderr[:200])
        check_output(f"aggregate {target} executed", r.stdout,
                     AGG_EXPECTED)
    # Win64 executed under Wine when mingw+wine are present.
    mingw = find_workspace_tool(
        "mingw-local/root/usr/bin/x86_64-w64-mingw32-gcc-posix",
        ("x86_64-w64-mingw32-gcc", "x86_64-w64-mingw32-gcc-posix"))
    wine = find_workspace_tool("wine-local/root/usr/lib/wine/wine64",
                                ("wine64", "wine"))
    obj = f"{d}/agg-windows.o"
    r = run([FRONTEND, "lib", f"{d}/agg.nx", "--target", "windows",
             "-O2", "-o", obj])
    check("aggregate cross obj windows", r.returncode == 0, r.stderr[:200])
    if not mingw or not wine:
        skipped.append("aggregate windows executed: no mingw/wine")
    else:
        exe = f"{d}/aggprog.exe"
        r = run([mingw, "-O2", f"{d}/aggmain.c", obj, "-o", exe, "-lm"])
        check("aggregate windows link", r.returncode == 0, r.stderr[:300])
        if not r.returncode:
            env = dict(os.environ)
            wine_root = Path(wine).resolve().parents[3]
            unix = wine_root / "usr/lib/x86_64-linux-gnu/wine/x86_64-unix"
            dlls = wine_root / "usr/lib/x86_64-linux-gnu/wine"
            mingw_dlls = wine_root / "usr/x86_64-w64-mingw32/lib"
            if unix.is_dir():
                env["LD_LIBRARY_PATH"] = str(unix)
                env["WINEDLLPATH"] = f"{dlls}:{mingw_dlls}"
            # Wine prefixes exceed the small tmpfs behind the test
            # temp dir; keep it on the workspace filesystem.
            prefix = tempfile.mkdtemp(prefix=".abi-wine-", dir=str(ROOT))
            env["WINEPREFIX"] = prefix
            env["WINEDEBUG"] = "-all"
            env.pop("TMPDIR", None)  # item28-B: Wine 9.0 wineserver aborts (free(): invalid pointer) with any TMPDIR set
            env["WINEDLLOVERRIDES"] = "mscoree,mshtml="
            args = [wine, exe]
            if shutil.which("xvfb-run"):
                args = ["xvfb-run", "-a"] + args
            try:
                r = run(args, timeout=180, env=env)
                check("aggregate windows wine exit", r.returncode == 0,
                      r.stderr[:200])
                noise = ("wine:", "X connection")
                clean = "\n".join(
                    line for line in r.stdout.splitlines()
                    if not line.startswith(noise))
                check_output("aggregate windows executed", clean,
                             AGG_EXPECTED)
            except subprocess.TimeoutExpired:
                check("aggregate windows wine exit", False, "timeout")
            finally:
                shutil.rmtree(prefix, ignore_errors=True)
    # macOS targets: compile-only (no macOS execution available);
    # object emission plus Mach-O symbol presence is checked, and
    # the aggregate lowering is the SysV/AAPCS64 code executed above.
    for target, symbol in (("macos", "_mini_mk_big"),
                           ("macos-arm64", "_mini_mk_d3")):
        obj = f"{d}/agg-{target}.o"
        r = run([FRONTEND, "lib", f"{d}/agg.nx", "--target", target,
                 "-O2", "-o", obj])
        check(f"aggregate compile-only obj {target}", r.returncode == 0,
              r.stderr[:200])
        if r.returncode == 0:
            data = Path(obj).read_bytes()
            check(f"aggregate compile-only symbol {target}",
                  symbol.encode() in data, symbol)

# ------------------------------------------------------------ negative FFI
NEGATIVE = [
    ("bool", "extern function g(b:bool):bool;"),
    ("char", "extern function g(b:char):char;"),
    ("short", "extern function g(b:short):short;"),
    ("enum", "enum E{A,B}extern function g(e:E):E;"),
    ("class", "class K{private let v:int;public constructor(v:int)"
              "{self.v=v;}}extern function g(k:K):int;"),
    ("string result", "extern function g(s:string):string;"),
    ("variadic", "extern function g(x:int,...):int;"),
]
NEGATIVE_FE_ONLY = [
    ("pointer", "extern function g(p:int*):int;"),
    ("slice", "extern function g(v:int[]):int;"),
    ("vector", "extern function g(v:Vector<int>):int;"),
]

AGGREGATE_NEGATIVE = [
    ("aggregate class param",
     "class K{private let v:int;public constructor(v:int)"
     "{self.v=v;}}function f(k:K):int { return 0; }", []),
    ("aggregate class result",
     "class K{private let v:int;public constructor(v:int)"
     "{self.v=v;}}function f(v:int):K { return K(v); }", []),
    ("aggregate nested class",
     "class K{private let v:int;public constructor(v:int)"
     "{self.v=v;}}struct S{k:K;i:int;}"
     "function f(s:S):int { return s.i; }", []),
]

def test_negative(d, include_seed=True):
    for name, src, extra in AGGREGATE_NEGATIVE:
        Path(d, "neg.nx").write_text(src + "\n")
        out = f"{d}/neg-agg.o"
        if os.path.exists(out):
            os.remove(out)
        r = run([FRONTEND, "lib", f"{d}/neg.nx"] + extra + ["-o", out])
        # Class syntax is frontend-only (the seed subset has no
        # classes), so these rejections are frontend checks.
        check(f"negative {name} [frontend]", r.returncode != 0, "accepted")
    for name, src in NEGATIVE:
        Path(d, "neg.nx").write_text(src + "\n")
        for comp, args in (("frontend", [FRONTEND, "lib"]),
                           ("seed", [SEED, "obj"])):
            if comp == "seed" and not include_seed:
                continue
            out = f"{d}/neg-{comp}.o"
            if os.path.exists(out):
                os.remove(out)
            a = args + [f"{d}/neg.nx"] + (["--lib"] if comp == "seed"
                                          else []) + ["-o", out]
            r = run(a)
            check(f"negative extern {name} [{comp}]", r.returncode != 0,
                  "accepted")
    for name, src in NEGATIVE_FE_ONLY:
        Path(d, "neg.nx").write_text(src + "\n")
        out = f"{d}/neg-fe.o"
        if os.path.exists(out):
            os.remove(out)
        r = run([FRONTEND, "lib", f"{d}/neg.nx", "-o", out])
        check(f"negative extern {name} [frontend]", r.returncode != 0,
              "accepted")

# ------------------------------------------------------------- cross target
TARGETS = {
    "x86_64": "x86_64-unknown-linux-gnu",
    "aarch64": "aarch64-unknown-linux-gnu",
    "armv7": "armv7-unknown-linux-gnueabihf",
    "riscv64": "riscv64-unknown-linux-gnu",
}
CROSS_ITEMS = [  # (label, Nox expr, C expr)
    ("sizeof long", "sizeof(long)", "sizeof(long)"),
    ("sizeof size_t", "sizeof(size_t)", "sizeof(size_t)"),
    ("sizeof char", "sizeof(char)", "sizeof(char)"),
    ("sizeof double", "sizeof(double)", "sizeof(double)"),
    ("sizeof C", "sizeof(C)", "sizeof(struct C)"),
    ("offsetof C.d", "offsetof(C,d)", "offsetof(struct C,d)"),
    ("alignof C", "alignof(C)", "_Alignof(struct C)"),
    ("sizeof Mix", "sizeof(Mix)", "sizeof(struct Mix)"),
    ("offsetof Mix.f", "offsetof(Mix,f)", "offsetof(struct Mix,f)"),
    ("sizeof Big", "sizeof(Big)", "sizeof(struct Big)"),
    ("sizeof P packed", "sizeof(P)", "sizeof(struct P)"),
    ("offsetof P.i", "offsetof(P,i)", "offsetof(struct P,i)"),
]
CROSS_DEFS_NIX = """
struct C { c:char; d:double; }
struct Mix { d:double; l:long; f:float; i:int; }
struct Big { a:long long; b:long long; c:long long; }
packed struct P { c:char; i:int; }
function addd(a:double,b:double):double { return a+b; }
function addf(a:float,b:float):float { return a+b; }
"""
CROSS_DEFS_C = """
#include <stddef.h>
struct C { char c; double d; };
struct Mix { double d; long l; float f; int i; };
struct Big { long long a,b,c; };
struct __attribute__((packed)) P { char c; int i; };
"""

def find_objdump():
    for name in ("llvm-objdump", "llvm-objdump-23", "llvm-objdump-20",
                 "llvm-objdump-19", "llvm-objdump-17"):
        p = shutil.which(name)
        if p:
            return p
    return None

def disasm_constants(objdump, obj, prefix):
    r = run([objdump, "-d", obj])
    consts = {}
    cur = None
    pats = [r"movl\s+\$(-?0x[0-9a-f]+), %eax",
            r"mov\s+w0, #(-?0x[0-9a-f]+)",
            r"mov\s+r0, #(-?\d+)",
            r"li\s+a0, (-?0x[0-9a-f]+)"]
    for line in r.stdout.splitlines():
        m = re.match(r"^[0-9a-f]+ <(\w+)>:", line)
        if m:
            cur = m.group(1)
            continue
        if cur and cur not in consts:
            for pat in pats:
                m = re.search(pat, line)
                if m:
                    consts[cur] = int(m.group(1), 0)
                    break
            else:
                if re.search(r"xorl\s+%eax, %eax", line):
                    consts[cur] = 0
    return consts

def test_cross(d):
    objdump = find_objdump()
    clang = shutil.which("clang")
    if not clang:
        skipped.append("cross: no clang")
        return
    nix_src = CROSS_DEFS_NIX + "\n".join(
        f"function f{i}():size_t {{ return {expr}; }}"
        for i, (_, expr, _) in enumerate(CROSS_ITEMS)) + "\n"
    Path(d, "cross.nx").write_text(nix_src)
    c_src = CROSS_DEFS_C + "\n".join(
        f"size_t f{i}(void) {{ return {expr}; }}"
        for i, (_, _, expr) in enumerate(CROSS_ITEMS)) + "\n"
    Path(d, "cross.c").write_text(c_src)
    for target, triple in TARGETS.items():
        obj = f"{d}/cross-{target}.o"
        r = run([FRONTEND, "obj", f"{d}/cross.nx", "--lib", "--target",
                 target, "-O2", "-o", obj])
        check(f"cross obj {target}", r.returncode == 0, r.stderr[:200])
        if r.returncode:
            continue
        # ELF float ABI evidence
        hdr = run(["readelf", "-h", obj]).stdout
        attrs = run(["readelf", "-A", obj]).stdout
        nm = run(["nm", obj]).stdout
        check(f"cross no soft-float calls {target}",
              "__adddf3" not in nm and "__addsf3" not in nm, nm[:200])
        if target == "riscv64":
            check("riscv64 double-float ABI flag",
                  "double-float ABI" in hdr, hdr)
            check("riscv64 arch has f/d", "_f" in attrs and "_d" in attrs,
                  attrs[:200])
        if target == "armv7":
            check("armv7 VFP args", "Tag_ABI_VFP_args: VFP registers"
                  in attrs, attrs[:300])
        # float argument registers in disassembly
        if objdump:
            dis = run([objdump, "-d", obj]).stdout
            want = {"x86_64": "addsd", "aarch64": "fadd",
                    "armv7": "vadd.f64", "riscv64": "fadd.d"}[target]
            check(f"cross float regs {target}", want in dis,
                  f"no {want}")
            # char signedness: sign-extension iff x86-64 (matches the
            # target C ABI: signed on x86-64, unsigned on ARM/RISC-V)
            Path(d, "cs.nx").write_text(
                "function f(x:char):int { return (int)x; }\n")
            csobj = f"{d}/cs-{target}.o"
            r = run([FRONTEND, "obj", f"{d}/cs.nx", "--lib", "--target",
                     target, "-O2", "-o", csobj])
            check(f"cross char obj {target}", r.returncode == 0,
                  r.stderr[:200])
            if r.returncode == 0:
                csdis = run([objdump, "-d", csobj]).stdout
                sign_ext = any(m in csdis for m in
                               ("movsbl", "sxtb", "sext.b"))
                check(f"cross char signedness {target}",
                      sign_ext == (target == "x86_64"), csdis[-200:])
            # layout constants vs clang
            ir = run([clang, "-target", triple, "-O1", "-S",
                      "-emit-llvm", f"{d}/cross.c", "-o", "-"]).stdout
            c_consts = {}
            for m in re.finditer(
                    r"define[^@]*@(f\d+)\(\)[^}]*?ret i\d+ (-?\d+)",
                    ir, re.S):
                c_consts[m.group(1)] = int(m.group(2))
            n_consts = disasm_constants(objdump, obj, "mini_")
            for i, (label, _, _) in enumerate(CROSS_ITEMS):
                got = n_consts.get(f"mini_f{i}")
                want_c = c_consts.get(f"f{i}")
                if got is None or want_c is None:
                    skipped.append(f"cross {target} {label} unparsed "
                                   f"Nox={got} c={want_c}")
                    continue
                # char-signed item: clang IR may keep -1 where the
                # object holds the size_t bit pattern
                ok = got == want_c or got == (want_c & 0xFFFFFFFF) or \
                    got == (want_c & 0xFFFFFFFFFFFFFFFF)
                check(f"cross {target} {label}", ok,
                      f"Nox={got} c={want_c}")
        else:
            skipped.append(f"cross {target}: no llvm-objdump")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-hosted", action="store_true",
                        help="run the ABI contract without the external C seed")
    include_seed = not parser.parse_args().self_hosted
    with tempfile.TemporaryDirectory() as d:
        test_layout_x86(d)
        test_executed(d)
        if include_seed:
            test_seed_executed(d)
            test_seed_aggregate(d)
        test_aggregate_executed(d)
        test_extern_aggregate(d)
        test_aggregate_cross(d)
        test_negative(d, include_seed)
        test_cross(d)
    for s in skipped:
        print("SKIP", s)
    for f in failures:
        print("FAIL", f)
    if failures:
        print(f"abi: {len(failures)} failures of {checks} checks")
        return 1
    print(f"abi: {checks} checks passed ({len(skipped)} skipped)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
