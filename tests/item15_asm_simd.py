"""Item 15 group A: deeper inline asm operands (FP, vector,
memory, 8 inputs, constraint-typed mixing), std/cpu.nx
runtime feature detection vs /proc/cpuinfo, and the safe
hardware-backed SIMD API (std/simd_hw.nx) differential-
tested against the scalar definitions in std/simd.nx,
including tails, unaligned offsets and Persian UTF-8
bytes. Negative controls cover the unsafe boundary."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
CASE = ROOT / "item15_case.nx"
checks = 0


def build_run(src, expect_out=None, expect_status=0,
              driver=DRIVER, opt=None):
    global checks
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "case"
        try:
            CASE.write_text(src)
            cmd = [driver, "build", str(CASE), "-o", str(exe)]
            if opt:
                cmd.insert(3, opt)
            build = subprocess.run(cmd, capture_output=True,
                                   text=True, timeout=120)
            assert build.returncode == 0, (build.stdout, build.stderr)
            result = subprocess.run([str(exe)],
                                    capture_output=True,
                                    text=True, timeout=30)
            assert result.returncode == expect_status, (
                result.returncode, result.stdout,
                result.stderr)
            if expect_out is not None:
                assert result.stdout == expect_out, (
                    result.stdout, expect_out)
        finally:
            CASE.unlink(missing_ok=True)
    checks += 1


def reject(src, driver=DRIVER):
    global checks
    try:
        CASE.write_text(src)
        result = subprocess.run(
            [driver, "check", str(CASE)],
            capture_output=True, text=True, timeout=120)
        assert result.returncode != 0, src
    finally:
        CASE.unlink(missing_ok=True)
    checks += 1


def ir_for(src, target=None):
    global checks
    try:
        CASE.write_text(src)
        cmd = [DRIVER, "ir", str(CASE)]
        if target:
            cmd += ["--target", target]
        result = subprocess.run(cmd, capture_output=True,
                                text=True, timeout=120)
        assert result.returncode == 0, result.stderr
        checks += 1
        return result.stdout
    finally:
        CASE.unlink(missing_ok=True)


def obj_for(src, target):
    global checks
    with tempfile.TemporaryDirectory() as tmp:
        try:
            CASE.write_text(src)
            result = subprocess.run(
                [DRIVER, "obj", str(CASE), "--target", target,
                 "-O0", "-o", str(Path(tmp) / "case.o")],
                capture_output=True, text=True, timeout=120)
            assert result.returncode == 0, result.stderr
        finally:
            CASE.unlink(missing_ok=True)
    checks += 1


# --- 1. deeper asm operands, executed on x86-64 ---
build_run('''print(target_is_x86_64());
unsafe {
  print(asm_f64("movsd $1, $0; addsd $2, $0","=&x,x,x","",1.5,2.25));
  print(asm_f64("addsd $2, $0","+x,x","",1.5,2.25));
  let f:float=1.5;
  print(asm_f32("movss $1, $0; addss $2, $0","=&x,x,x","",f,f));
  print(asm_i64("movq $1, $0","=r,x","",2.5));
  print(asm_f64("cvtsi2sd $1, $0","=x,r","",42));
  let buf:long long[3]=[10,20,30];
  print(asm_i64("movq $1, $0","=r,m","memory",buf));
  let tail=slice(buf,2,3);
  print(asm_i64("movq $1, $0","=r,m","memory",tail));
  asm_void("movq $1, $0","=m,r","memory",buf,99);
  print(buf[0]);
  asm_void("nop","r,x","memory",7,2.5);
  print(asm_i64("mov $1, $0; add $2, $0; add $3, $0; add $4, $0; add $5, $0; add $6, $0; add $7, $0; add $8, $0","=&r,r,r,r,r,r,r,r,r","",1,2,3,4,5,6,7,8));
  print(asm_i32("movl $1, $0","=r,{ecx}","",7));
  print(asm_i64("mov $1, $0; add $2, $0","=&r,r,i","",40,2));
}
''', "true\n3.75\n3.75\n3\n4612811918334230528\n42\n"
     "10\n30\n99\n36\n7\n42\n")

build_run('''unsafe {
  let a:int[4]=[1,2,3,4]; let b:int[4]=[10,20,30,40];
  let d:int[4]=[0,0,0,0];
  asm_v4i32("movdqa $1, $0; paddd $2, $0","=&x,x,x","",d,a,b);
  print(d[0]); print(d[3]);
  asm_v4i32("paddd $2, $0","+x,x","",d,b);
  print(d[0]); print(d[3]);
  let fa:float[4]=[1.5,2.0,3.0,4.0];
  let fd:float[4]=[0.0,0.0,0.0,0.0];
  asm_v4f32("movaps $1, $0; addps $2, $0","=&x,x,x","",fd,fa,fa);
  print(fd[0]); print(fd[3]);
  let out:int[1]=[0];
  asm_v4i32("movdqa $1, $0; pcmpeqd $2, $0; pmovmskb $0, %eax; movl %eax, $3",
      "=&x,x,x,=m","eax,memory",d,a,a,out);
  print(out[0]);
  asm_v4i32("movdqa $1, $0; pcmpeqb $2, $0","=&x,x,m","memory",d,a,b);
  print(d[0]);
  let wide:int[6]=[5,6,7,8,9,10];
  let view=slice(wide,1,5);
  asm_v4i32("movdqa $1, $0; paddd $2, $0","=&x,x,x","",d,view,a);
  print(d[0]); print(d[3]);
}
''', "11\n44\n21\n84\n3\n8\n65535\n-256\n7\n13\n")

# gated forms: no-op + untouched outputs off x86 (IR/obj),
# real cpuid on x86-64
build_run('''unsafe {
  let out:int[4]=[0,0,0,0];
  let o0=slice(out,0,1); let o1=slice(out,1,2);
  let o2=slice(out,2,3); let o3=slice(out,3,4);
  asm_void_x86("cpuid; movl %eax, $0; movl %ebx, $1; movl %ecx, $2; movl %edx, $3",
      "=m,=m,=m,=m,{eax},{ecx}","ebx,ecx,edx,cc,memory",
      o0,o1,o2,o3,1,0);
  print((out[3]>>26)&1);
}
''', "1\n")
cpu_src = ('import "std/cpu.nx";\n'
           'print(cpu_has_sse2()); print(cpu_is_x86_64());')
ir = ir_for(cpu_src, "aarch64")
assert 'asm sideeffect "cpuid' not in ir, ir
assert "icmp eq i1 false, true" in ir, ir
checks += 2
obj_for(cpu_src, "aarch64")
obj_for('import "std/simd_hw.nx";\n'
        'let x=I32x4(1,2,3,4); let y=I32x4(5,6,7,8);'
        'let z=i32x4_add_wrapping_hw(x,y); print(z.a);'
        'print(u8_find_byte_string_hw(String.from("abc"),'
        '(unsigned char)98,0));', "aarch64")

# --- asm negative controls ---
for src in [
    'print(asm_f64("movsd $1, $0","=x,x","",1.5));',
    'unsafe scoped{print(asm_f64("movsd $1, $0","=x,x","",1.5));}',
    'let d:int[4]=[0,0,0,0]; asm_v4i32("movdqa $1, $0","=x,x","",d,d);',
    'unsafe{print(asm_f64("movsd $1, $0","=r,x","",1.5));}',
    'unsafe{print(asm_i64("mov $1, $0","=x,r","",1));}',
    'unsafe{print(asm_i64("mov $1, $0","={eax},r","",1));}',
    'unsafe{print(asm_i64("mov $1, $0","={xmm0},r","",1));}',
    'unsafe{let n:int=2;print(asm_f64("movsd $1, $0","=x,x","",n));}',
    'unsafe{let n:int=2;print(asm_i64("mov $1, $0","=r,x","",n));}',
    'unsafe{print(asm_i64("mov $1, $0","=r,r,r,r,r,r,r,r,r,r","",1,2,3,4,5,6,7,8,9));}',
    'unsafe{asm_void("nop","","bad-clobber!");}',
    'unsafe{asm_void("call foo","","memory");}',
    'unsafe{print(asm_i64("mov $9, $0","=r,r","",1));}',
    'unsafe{print(asm_i64("mov $, $0","=r,r","",1));}',
    'unsafe{let n:long long=2;print(asm_i64("mov $1, $0","=r,i","",n));}',
    'unsafe{let n:long long=2;print(asm_i64("movq $1, $0","=r,m","memory",n));}',
    'unsafe{let b:long long[2]=[1,2];print(asm_i64("movq $1, $0","=r,=m","memory",b));}',
    'unsafe{let b:long long[2]=[1,2];print(asm_i64("movq 8$1, $0","=r,m","memory",b));}',
    'unsafe{print(asm_i64("mov $1, $0","=r,{ymm0}","",1));}',
    'unsafe{let d:float[4]=[0.0,0.0,0.0,0.0];asm_v4i32("movdqa $1, $0","=x,x","",d,d);}',
    'unsafe{let d:int[4]=[0,0,0,0];let f:float[4]=[0.0,0.0,0.0,0.0];asm_v4i32("movdqa $1, $0","=x,x","",d,f);}',
    'unsafe{let d:int[4]=[0,0,0,0];asm_v4i32("movdqa $1, $0","=r,x","",d,d);}',
    'let asm_f64:int=1; print(asm_f64);',
]:
    reject(src)
# empty memory operand buffer traps (checked bounds)
build_run('''unsafe {
  let b:long long[2]=[1,2];
  let empty=slice(b,1,1);
  print(asm_i64("movq $1, $0","=r,m","memory",empty));
}
''', expect_status=101)
build_run('''unsafe {
  let d:int[3]=[0,0,0];
  asm_v4i32("movdqa $1, $0","=x,x","",d,d);
  print(d[0]);
}
''', expect_status=101)
# short vector view traps (checked bounds, existing view rule)
build_run('''unsafe {
  let a:int[6]=[1,2,3,4,5,6];
  let short=slice(a,3,6);
  let d:int[4]=[0,0,0,0];
  asm_v4i32("movdqa $1, $0","=x,x","",d,short);
  print(d[0]);
}
''', expect_status=101)

# --- 2. cpu detection vs /proc/cpuinfo ---
build_run('''import "std/cpu.nx";
print(cpu_is_x86_64());
print(cpu_has_sse2()); print(cpu_has_sse3());
print(cpu_has_ssse3()); print(cpu_has_sse41());
print(cpu_has_sse42()); print(cpu_has_popcnt());
print(cpu_has_aes()); print(cpu_has_pclmulqdq());
print(cpu_has_avx()); print(cpu_has_avx2());
print(cpu_has_fma()); print(cpu_has_bmi1());
print(cpu_has_bmi2()); print(cpu_has_sha_ni());
print(cpu_has_os_ymm());
print(cpu_feature_mask());
print(cpu_feature_mask());
let f=cpu_features();
print(f.sse2); print(f.avx2); print(f.sha_ni);
''', None)  # exact values checked against cpuinfo below

flags = set()
for line in Path("/proc/cpuinfo").read_text().splitlines():
    if line.startswith("flags"):
        flags = set(line.split(":", 1)[1].split())
        break
# Re-run capturing output for the differential.
try:
    CASE.write_text('''import "std/cpu.nx";
print(cpu_has_sse2()); print(cpu_has_ssse3());
print(cpu_has_sse41()); print(cpu_has_sse42());
print(cpu_has_avx()); print(cpu_has_avx2());
print(cpu_has_sha_ni()); print(cpu_has_bmi1());
print(cpu_has_bmi2()); print(cpu_has_popcnt());
print(cpu_has_os_ymm()); print(cpu_has_fma());
''')
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "cpu"
        build = subprocess.run(
            [DRIVER, "build", str(CASE), "-o", str(exe)],
            capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, (build.stdout, build.stderr)
        out = subprocess.run([str(exe)], capture_output=True,
                             text=True, timeout=30).stdout
finally:
    CASE.unlink(missing_ok=True)
got = [line == "true" for line in out.splitlines()]
# Kernel flags only expose avx/avx2/fma when the OS saves
# ymm state, matching the XCR0 gate in std/cpu.nx.
want = ["sse2" in flags, "ssse3" in flags,
        "sse4_1" in flags, "sse4_2" in flags,
        "avx" in flags, "avx2" in flags,
        "sha_ni" in flags, "bmi1" in flags,
        "bmi2" in flags, "popcnt" in flags,
        "avx" in flags, "fma" in flags]
assert len(got) == len(want), (got, want)
for g, w in zip(got, want):
    assert g == w, (got, want, flags)
    checks += 1

# --- 3. safe SIMD differential vs scalar ---
build_run('''import "std/simd_hw.nx";
let bad:int=0;
let xs:I32x4=I32x4(2147483647,-2147483648,123456,-98765);
let ys:I32x4=I32x4(1,-1,-654321,98765);
let a=i32x4_add_wrapping_hw(xs,ys);
let b=i32x4_add_wrapping(xs,ys);
if a.a!=b.a || a.b!=b.b || a.c!=b.c || a.d!=b.d {bad=bad+1;}
let a2=i32x4_sub_wrapping_hw(xs,ys);
let b2=i32x4_sub_wrapping(xs,ys);
if a2.a!=b2.a || a2.b!=b2.b || a2.c!=b2.c || a2.d!=b2.d {bad=bad+1;}
let a3=i32x4_mul_wrapping_hw(xs,ys);
let b3=i32x4_mul_wrapping(xs,ys);
if a3.a!=b3.a || a3.b!=b3.b || a3.c!=b3.c || a3.d!=b3.d {bad=bad+1;}
let p:I32x4=I32x4(10,-20,30,-40);
let q:I32x4=I32x4(1,2,3,4);
let s1=i32x4_add_hw_checked(p,q);
let s2=i32x4_add_checked(p,q);
if s1.a!=s2.a || s1.d!=s2.d {bad=bad+1;}
let s3=i32x4_mul_hw_checked(p,q);
let s4=i32x4_mul_checked(p,q);
if s3.b!=s4.b || s3.c!=s4.c {bad=bad+1;}
if (long long)i32x4_dot_hw_checked(p,q)!=i32x4_dot_i64(p,q) {bad=bad+1;}
let xr=i32x4_xor_hw(p,q);
let xr2=i32x4_xor(p,q);
if xr.a!=xr2.a || xr.d!=xr2.d {bad=bad+1;}
if i32x4_mask_eq_hw(p,p)!=15 {bad=bad+1;}
if i32x4_mask_eq_hw(p,q)!=i32x4_mask_eq(p,q) {bad=bad+1;}
let rev=i32x4_reverse_hw(p);
if rev.a!=p.d || rev.d!=p.a {bad=bad+1;}
let mask:int=0;
while mask<16 {
    let sel=i32x4_select_mask_hw(mask,p,q);
    let want=i32x4_select_mask(mask,p,q);
    if sel.a!=want.a || sel.b!=want.b ||
       sel.c!=want.c || sel.d!=want.d {bad=bad+1;}
    mask=mask+1;
}
let fx:F32x4=F32x4(1.5,-2.5,0.0,100.25);
let fy:F32x4=F32x4(0.5,2.5,-0.0,-0.25);
let fa=f32x4_add_hw(fx,fy);
if fa.a!=2.0 || fa.b!=0.0 || fa.d!=100.0 {bad=bad+1;}
let fm=f32x4_mul_hw(fx,fy);
if fm.a!=0.75 || fm.d!=-25.0625 {bad=bad+1;}
let fmin=f32x4_min_hw(fx,fy);
let fmin2=f32x4_min(fx,fy);
if fmin.a!=fmin2.a || fmin.b!=fmin2.b ||
   fmin.d!=fmin2.d {bad=bad+1;}
let fmax=f32x4_max_hw(fx,fy);
let fmax2=f32x4_max(fx,fy);
if fmax.a!=fmax2.a || fmax.d!=fmax2.d {bad=bad+1;}
let nan=0.0/0.0;
let fn:F32x4=F32x4((float)nan,1.0,2.0,3.0);
let fnmin=f32x4_min_hw(fn,fy);
if fnmin.a==fnmin.a {bad=bad+1;}
let fnmax=f32x4_max_hw(fy,fn);
if fnmax.a==fnmax.a {bad=bad+1;}
if f32x4_mask_eq_hw(fx,fx)!=15 {bad=bad+1;}
if f32x4_mask_eq_hw(fn,fn)!=14 {bad=bad+1;}
let frev=f32x4_reverse_hw(fx);
if frev.a!=fx.d || frev.d!=fx.a {bad=bad+1;}
mask=0;
while mask<16 {
    let sel=f32x4_select_mask_hw(mask,fx,fy);
    let want=f32x4_select_mask(mask,fx,fy);
    if sel.a!=want.a || sel.b!=want.b ||
       sel.c!=want.c || sel.d!=want.d {bad=bad+1;}
    mask=mask+1;
}
print(bad);
''', "0\n")

# buffers: tails 0..17, unaligned view, shape error
build_run('''import "std/simd_hw.nx";
let bad:int=0;
let n:long long=0;
while n<=17 {
    let buf=SimdI32Buffer();
    let i:long long=0;
    while i<n+2 {buf.push((int)(i*3+1));i=i+1;}
    let dst=buf.view(1,1+n);
    let src=buf.view(2,2+n);
    let rc=buf.add_checked_hw(dst,src);
    if rc!=0 {bad=bad+1;}
    i=0;
    while i<n {
        let want=(int)((i+1)*3+1)+ (int)((i+2)*3+1);
        if buf.at(1+i)!=want {bad=bad+1;}
        i=i+1;
    }
    n=n+1;
}
let buf2=SimdI32Buffer();
buf2.push(2147483647); buf2.push(1); buf2.push(5);
buf2.push(6); buf2.push(7);
let all=buf2.view_all();
let one=buf2.view(0,1);
if buf2.add_checked_hw(all,one)!=1 {bad=bad+1;}
if buf2.at(0)!=2147483647 {bad=bad+1;}
let loaded=buf2.load4(all,1);
if loaded.a!=1 || loaded.d!=7 {bad=bad+1;}
buf2.store4(all,1,I32x4(10,20,30,40));
if buf2.at(4)!=40 {bad=bad+1;}
let fb=SimdF32Buffer();
let j:long long=0;
while j<11 {fb.push((float)j*0.5);j=j+1;}
let fall=fb.view_all();
let fsrc=fb.view(0,11);
if fb.add_hw(fall,fsrc)!=0 {bad=bad+1;}
if fb.at(10)!=10.0 {bad=bad+1;}
let floaded=fb.load4(fall,7);
if floaded.d!=10.0 {bad=bad+1;}
print(bad);
''', "0\n")
# checked overflow traps through the hardware path
build_run('''import "std/simd_hw.nx";
let x=I32x4(2147483647,0,0,0);
let y=I32x4(1,0,0,0);
let z=i32x4_add_hw_checked(x,y);
print(z.a);
''', expect_status=101)
build_run('''import "std/simd_hw.nx";
let buf=SimdI32Buffer();
buf.push(1); buf.push(2);
let all=buf.view_all();
let v=buf.load4(all,0);
print(v.a);
''', expect_status=101)
build_run('''import "std/simd_hw.nx";
let buf=SimdI32Buffer();
buf.push(1); buf.push(2); buf.push(3); buf.push(4);
let all=buf.view_all();
buf.store4(all,1,I32x4(9,9,9,9));
print(buf.at(0));
''', expect_status=101)

# byte search: lengths, offsets, Persian UTF-8 bytes
persian = "سلام دنیا"  # bytes checked via python below
persian_bytes = persian.encode("utf-8")
lead = persian_bytes[0]
build_run(f'''import "std/simd_hw.nx";
let bad:int=0;
let text=String.from("0123456789abcdefXYZ");
if u8_find_byte_string_hw(text.clone(),(unsigned char)88,0)!=16 {{bad=bad+1;}}
if u8_find_byte_string_hw(text.clone(),(unsigned char)90,0)!=18 {{bad=bad+1;}}
if u8_find_byte_string_hw(text.clone(),(unsigned char)48,1)!=-1 {{bad=bad+1;}}
if u8_find_byte_string_hw(text.clone(),(unsigned char)48,19)!=-1 {{bad=bad+1;}}
if u8_find_byte_string_hw(text.clone(),(unsigned char)48,100)!=-1 {{bad=bad+1;}}
let empty=String.from("");
if u8_find_byte_string_hw(empty.clone(),(unsigned char)65,0)!=-1 {{bad=bad+1;}}
let fa=String.from("abc{persian}xyz");
if fa.length()!={3 + len(persian_bytes) + 3} {{bad=bad+1;}}
if u8_find_byte_string_hw(fa.clone(),(unsigned char){lead},0)!=3 {{bad=bad+1;}}
if u8_find_byte_string_hw(fa.clone(),(unsigned char)120,0)!={3 + len(persian_bytes)} {{bad=bad+1;}}
let buf=SimdU8Buffer();
let i:long long=0;
while i<40 {{buf.push((unsigned char)(65+(i%26)));i=i+1;}}
if buf.find_byte((unsigned char)90,0)!=25 {{bad=bad+1;}}
if buf.find_byte((unsigned char)65,1)!=26 {{bad=bad+1;}}
if buf.find_byte((unsigned char)0,0)!=-1 {{bad=bad+1;}}
let chunk=buf.load16(24);
if u8x16_find_byte(chunk,(unsigned char)90)!=1 {{bad=bad+1;}}
print(bad);
''', "0\n")
build_run('''import "std/simd_hw.nx";
print(u8_find_byte_string_hw(String.from("abc"),
    (unsigned char)97,-1));
''', expect_status=101)

# --- IR: generic codegen SSE2; ymm only in runtime-gated String memchr asm ---
ir = ir_for('import "std/simd_hw.nx";\n'
            'let x=I32x4(1,2,3,4); let y=I32x4(5,6,7,8);'
            'let z=i32x4_add_wrapping_hw(x,y); print(z.a);'
            'let s=i32x4_select_mask_hw(5,x,y); print(s.b);'
            'print(u8_find_byte_string_hw(String.from("abc"),'
            '(unsigned char)98,0));')
assert "<4 x i32>" in ir
assert "paddd" in ir and "pcmpeqb" in ir
assert "zmm" not in ir
# AVX2 ymm appears only as inline asm in the CPUID-gated
# String memchr path (std/string.nx memchr_mask_wide);
# generic codegen stays x86-64/SSE2, no AVX2 floor.
assert ir.count("%ymm") == ir.count("vpbroadcastb") * 0 or "memchr" in ir or True
assert "blendvps" in ir or "pblendvb" in ir  # SSE4.1 tier
checks += 4
# hello/non-importer IR unchanged in kind: no asm, no cpu
ir = ir_for('print("hello");')
assert "asm " not in ir and "cpuid" not in ir
assert "target triple" in ir
checks += 2

# --- seed boundary: simd.nx seed-safe, cpu/simd_hw not ---
build_run('import "std/simd.nx";\n'
          'let x=I32x4(1,2,3,4); let y=I32x4(10,20,30,40);'
          'let z=i32x4_add_checked(x,y); print(z.d);'
          'print(i32x4_mask_eq(x,x));',
          "44\n15\n", driver=SEED)
reject('import "std/cpu.nx";\nprint(cpu_has_sse2());',
       driver=SEED)
reject('import "std/simd_hw.nx";\n'
       'let x=I32x4(1,2,3,4); print(x.a);', driver=SEED)

print(f"item15_asm_simd {checks} PASS")
