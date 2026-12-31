#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
P6 tranche G numerics differential tests. Covers std/fft.nx (radix-2 iterative complex FFT),
std/blas.nx (dot/axpy/scal/copy/swap/nrm2/asum/iamax/gemv/gemm over borrowed views), std/simd.nx
(I32x4/F32x4/I64x2/F64x2 safe scalar-fallback lane types, checked vs wrapping labelled), the
Vector<i32> helpers in std/numeric.nx, and the strconv surface in std/parse.nx (shortest round-
trip format_f64 vs Python repr exactly, format_f32 round-trip + digit minimality, strict integer
parse/format edges). Oracles are independent of the Nox code: numpy.fft / numpy matmul when numpy
is available, otherwise a pure-Python DFT and matmul; Python repr/float for strconv; Python
integers for wrapping arithmetic. Doubles cross the boundary as integers scaled by 1e9 (print is
%g), compared with a tolerance of a few scaled units. Programs run --audit-heap.
"""
import cmath, math, os, random, struct, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
try:
    import numpy as np
except ImportError:  # pure-Python oracle fallback
    np = None
checks = 0
failures = []
def check(name, ok, detail=""):
    global checks; checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
def build_env():
    env = dict(os.environ); llvm = Path.home() / "workspace/llvm-local/root/usr/lib" \
        / "x86_64-linux-gnu"
    if llvm.is_dir():
        env["LD_LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LD_LIBRARY_PATH", "")
        env["LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LIBRARY_PATH", "")
    return env
def build_and_run(name, src, expect_rc=0):
    p = ROOT / f".p6_{name}.nx"; p.write_text(src); tmp = Path(tempfile.mkdtemp(prefix="p6-numeric-"))
    exe = tmp / name
    try:
        r = subprocess.run( [FRONTEND, "build", str(p), "--audit-heap", "-O2", "-o", str(exe)],
            capture_output=True, text=True, timeout=900, cwd=ROOT, env=build_env())
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0, (r.stdout + r.stderr)[:1200])
    if r.returncode != 0:
        return []
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600, env=build_env())
    if expect_rc == 0:
        check(f"{name} heap-audit", q.returncode == 0 and "0 live blocks, 0 live bytes" in q.stderr,
              f"rc={q.returncode} err={q.stderr[:300]!r} " f"out={q.stdout[:300]!r}")
    else:
        check(f"{name} rc", q.returncode == expect_rc, f"rc={q.returncode} err={q.stderr[:300]!r}")
    return q.stdout.splitlines()
# ---- oracle helpers ----
def oracle_fft(xs, inverse=False):
    if np is not None:
        a = np.array(xs, dtype=complex); out = np.fft.ifft(a) if inverse else np.fft.fft(a)
        return [complex(v) for v in out]
    n = len(xs); sign = 1 if inverse else -1; out = []
    for k in range(n):
        s = sum(xs[t] * cmath.exp(sign * 2j * math.pi * k * t / n) for t in range(n))
        out.append(s / n if inverse else s)
    return out
def oracle_matmul(a, b):
    if np is not None:
        return [[float(v) for v in row] for row in np.array(a) @ np.array(b)]
    return [[sum(a[i][k] * b[k][j] for k in range(len(b)))
             for j in range(len(b[0]))] for i in range(len(a))]
def f32(v):
    try:
        return struct.unpack("<f", struct.pack("<f", v))[0]
    except OverflowError:
        return math.copysign(float("inf"), v)
# ---- generated program: emit tag/value line pairs ----
SRC = []
EXPECT = []  # (tag, kind, expected) kind: ll, sc, str
def emit(tag, kind, nix_expr, expected):
    SRC.append(f'print("{tag}");')
    if kind == "ll":
        SRC.append(f"print({nix_expr});")
    elif kind == "sc":
        SRC.append(f"e_sc({nix_expr});")
    else:
        SRC.append(f"e_str({nix_expr});")
    EXPECT.append((tag, kind, expected))
def lit(v):
    if isinstance(v, float):
        if math.isnan(v):
            return "(0.0/0.0)"
        if math.isinf(v):
            return "(1.0/0.0)" if v > 0 else "(-1.0/0.0)"
        return repr(v)
    return str(v)
def lit32(v):
    if math.isnan(v):
        return "(0.0f/0.0f)"
    if math.isinf(v):
        return "(1.0f/0.0f)" if v > 0 else "(-1.0f/0.0f)"
    return repr(f32(v)) + "f"
def gen_fft(rng):
    SRC.append("let ca=ComplexArena();")
    for n in (1, 2, 4, 8, 16, 64, 256):
        xs = [complex(rng.uniform(-2, 2), rng.uniform(-2, 2)) for _ in range(n)]
        SRC.append(f"let fv{n}=ca.alloc({n});")
        for i, z in enumerate(xs):
            SRC.append(f"ca.set(fv{n},{i},{lit(z.real)}," f"{lit(z.imag)});")
        emit(f"fft{n}_rc", "ll", f"ca.fft_forward(fv{n})", 0); want = oracle_fft(xs)
        for i, z in enumerate(want):
            emit(f"fft{n}_re{i}", "sc", f"ca.get_re(fv{n},{i})", z.real)
            emit(f"fft{n}_im{i}", "sc", f"ca.get_im(fv{n},{i})", z.imag)
        emit(f"ifft{n}_rc", "ll", f"ca.ifft(fv{n})", 0)
        for i, z in enumerate(xs):
            emit(f"ifft{n}_re{i}", "sc", f"ca.get_re(fv{n},{i})", z.real)
            emit(f"ifft{n}_im{i}", "sc", f"ca.get_im(fv{n},{i})", z.imag)
    # Impulse -> flat spectrum; magnitude/power; error paths.
    SRC.append("let imp=ca.alloc(8);ca.set(imp,0,1.0,0.0);"); emit("imp_rc", "ll", "ca.fft_forward(imp)", 0)
    for i in range(8):
        emit(f"imp_re{i}", "sc", f"ca.get_re(imp,{i})", 1.0)
        emit(f"imp_mag{i}", "sc", f"ca.magnitude(imp,{i})", 1.0)
    SRC.append("let bad=ca.alloc(3);ca.set(bad,1,7.0,-1.0);"); emit("bad_rc", "ll", "ca.fft_forward(bad)", 1)
    emit("bad_untouched", "sc", "ca.get_re(bad,1)", 7.0); SRC.append("let zero=ca.alloc(0);")
    emit("zero_rc", "ll", "ca.fft_forward(zero)", 1); SRC.append("let forged=BorrowedView(0,999999,0);")
    emit("forged_rc", "ll", "ca.fft_forward(forged)", 2)
def gen_blas(rng):
    SRC.append("let ba=BlasArena();")
    def alloc(name, vals):
        SRC.append(f"let {name}=ba.alloc({len(vals)});")
        for i, v in enumerate(vals):
            SRC.append(f"ba.set({name},{i},{lit(v)});")
    x = [rng.uniform(-3, 3) for _ in range(9)]; y = [rng.uniform(-3, 3) for _ in range(9)]; alloc("bx", x)
    alloc("by", y); emit("dot", "sc", "e_unwrap_d(ba.dot(bx,by))", sum(a * b for a, b in zip(x, y)))
    emit("nrm2", "sc", "e_unwrap_d(ba.nrm2(bx))", math.sqrt(sum(a * a for a in x)))
    emit("asum", "sc", "e_unwrap_d(ba.asum(by))", sum(abs(a) for a in y))
    emit("iamax", "ll", "e_unwrap_ll(ba.iamax(bx))", max(range(9), key=lambda i: abs(x[i])))
    emit("axpy_rc", "ll", "ba.axpy(2.5,bx,by)", 0); y2 = [2.5 * a + b for a, b in zip(x, y)]
    for i, v in enumerate(y2):
        emit(f"axpy{i}", "sc", f"ba.get(by,{i})", v)
    emit("scal_rc", "ll", "ba.scal(-0.5,bx)", 0)
    emit("scal0", "sc", "ba.get(bx,0)", -0.5 * x[0]); alloc("bc", [0.0] * 9)
    emit("copy_rc", "ll", "ba.copy(by,bc)", 0); emit("copy8", "sc", "ba.get(bc,8)", y2[8])
    emit("swap_rc", "ll", "ba.swap(bx,bc)", 0); emit("swap0", "sc", "ba.get(bx,0)", y2[0])
    emit("swapc0", "sc", "ba.get(bc,0)", -0.5 * x[0])
    # Error paths: mismatch, empty iamax, forged view.
    alloc("bshort", [1.0, 2.0])
    emit("dot_err", "ll", "e_err_d(ba.dot(bx,bshort))", 1); emit("axpy_err", "ll", "ba.axpy(1.0,bx,bshort)", 1)
    SRC.append("let bempty=ba.alloc(0);"); emit("iamax_empty", "ll", "e_err_ll(ba.iamax(bempty))", 1)
    emit("dot_empty", "sc", "e_unwrap_d(ba.dot(bempty,bempty))", 0.0)
    # gemv plain + padded leading dimension (submatrix).
    a = [[rng.uniform(-2, 2) for _ in range(4)] for _ in range(3)]; xv = [rng.uniform(-2, 2) for _ in range(4)]
    yv = [rng.uniform(-2, 2) for _ in range(3)]; alloc("ga", [v for row in a for v in row]); alloc("gx", xv)
    alloc("gy", yv); emit("gemv_rc", "ll", "ba.gemv(1.5,ga,3,4,4,gx,-2.0,gy)", 0)
    want = [1.5 * sum(a[i][j] * xv[j] for j in range(4)) - 2.0 * yv[i] for i in range(3)]
    for i, v in enumerate(want):
        emit(f"gemv{i}", "sc", f"ba.get(gy,{i})", v)
    pad = []
    for row in a:
        pad += row + [99.0, 99.0]
    alloc("gp", pad); alloc("gy2", yv); emit("gemv_pad_rc", "ll", "ba.gemv(1.5,gp,3,4,6,gx,-2.0,gy2)", 0)
    for i, v in enumerate(want):
        emit(f"gemv_pad{i}", "sc", f"ba.get(gy2,{i})", v)
    emit("gemv_shape_err", "ll", "ba.gemv(1.0,ga,3,4,3,gx,0.0,gy)", 1)
    # gemm 3x2 * 2x4, alpha/beta, then padded, then alias C=A.
    ma = [[rng.uniform(-2, 2) for _ in range(2)] for _ in range(3)]
    mb = [[rng.uniform(-2, 2) for _ in range(4)] for _ in range(2)]
    mc = [[rng.uniform(-2, 2) for _ in range(4)] for _ in range(3)]; alloc("ma", [v for row in ma for v in row])
    alloc("mb", [v for row in mb for v in row]); alloc("mc", [v for row in mc for v in row])
    emit("gemm_rc", "ll", "ba.gemm(2.0,ma,mb,0.5,mc,3,4,2,2,4,4)", 0); prod = oracle_matmul(ma, mb)
    for i in range(3):
        for j in range(4):
            emit(f"gemm{i}_{j}", "sc", f"ba.get(mc,{i * 4 + j})", 2.0 * prod[i][j] + 0.5 * mc[i][j])
    sq = [[1.5, -2.0], [0.25, 3.0]]; alloc("sq", [v for row in sq for v in row])
    emit("gemm_alias_rc", "ll", "ba.gemm(1.0,sq,sq,0.0,sq,2,2,2,2,2,2)", 0); prod = oracle_matmul(sq, sq)
    for i in range(2):
        for j in range(2):
            emit(f"gemm_alias{i}_{j}", "sc", f"ba.get(sq,{i * 2 + j})", prod[i][j])
    emit("gemm_shape_err", "ll", "ba.gemm(1.0,ma,mb,0.0,mc,3,4,2,1,4,4)", 1)
def wrap32(v):
    return ((v + 2**31) % 2**32) - 2**31
def wrap64(v):
    return ((v + 2**63) % 2**64) - 2**63
def gen_simd():
    a = (2147483647, -2147483648, 65536, -7); b = (1, -1, 65536, 7)
    SRC.append(f"let sa=I32x4({','.join(map(str, a))});"); SRC.append(f"let sb=I32x4({','.join(map(str, b))});")
    for name, expr, want in [ ("addw", "i32x4_add_wrapping(sa,sb)",
             [wrap32(u + v) for u, v in zip(a, b)]), ("subw", "i32x4_sub_wrapping(sa,sb)",
             [wrap32(u - v) for u, v in zip(a, b)]), ("mulw", "i32x4_mul_wrapping(sa,sb)",
             [wrap32(u * v) for u, v in zip(a, b)]), ("negw", "i32x4_neg_wrapping(sa)",
             [wrap32(-u) for u in a]), ("min", "i32x4_min(sa,sb)", [min(u, v) for u, v in zip(a, b)]),
            ("max", "i32x4_max(sa,sb)", [max(u, v) for u, v in zip(a, b)]), ("and", "i32x4_and(sa,sb)",
             [wrap32(u & v) for u, v in zip(a, b)]), ("xor", "i32x4_xor(sa,sb)",
             [wrap32(u ^ v) for u, v in zip(a, b)]), ("shuffle", "i32x4_shuffle(sa,3,2,1,0)",
             [a[3], a[2], a[1], a[0]]), ("select", "i32x4_select(true,false,true,false,sa,sb)",
             [a[0], b[1], a[2], b[3]])]:
        SRC.append(f"let s_{name}={expr};")
        for i, lane in enumerate("abcd"):
            emit(f"simd_{name}{i}", "ll", f"(long long)s_{name}.{lane}", want[i])
    SRC.append("let sc1=I32x4(10,-20,30,-40);"); SRC.append("let sc2=I32x4(1,2,3,4);")
    for name, expr, want in [ ("addc", "i32x4_add_checked(sc1,sc2)", [11, -18, 33, -36]),
            ("subc", "i32x4_sub_checked(sc1,sc2)", [9, -22, 27, -44]),
            ("mulc", "i32x4_mul_checked(sc1,sc2)", [10, -40, 90, -160]),
            ("negc", "i32x4_neg_checked(sc1)", [-10, 20, -30, 40])]:
        SRC.append(f"let s_{name}={expr};")
        for i, lane in enumerate("abcd"):
            emit(f"simd_{name}{i}", "ll", f"(long long)s_{name}.{lane}", want[i])
    emit("simd_sumc", "ll", "(long long)i32x4_sum_checked(sc1)", -20)
    emit("simd_sumw", "ll", "(long long)i32x4_sum_wrapping(sa)", wrap32(sum(a)))
    emit("simd_dot64", "ll", "i32x4_dot_i64(sa,sb)", sum(u * v for u, v in zip(a, b)))
    SRC.append("let s_splat=i32x4_splat(9);"); SRC.append("let s_with=i32x4_with_lane(sa,1,42);")
    SRC.append("let s_lo=i32x4_to_i64x2_lo(sa);"); SRC.append("let s_hi=i32x4_to_i64x2_hi(sa);")
    emit("simd_splat", "ll", "(long long)s_splat.c", 9)
    emit("simd_lane", "ll", "(long long)i32x4_lane(sa,2)", a[2])
    emit("simd_with_lane", "ll", "(long long)s_with.b", 42); emit("simd_to_i64lo", "ll", "s_lo.b", a[1])
    emit("simd_to_i64hi", "ll", "s_hi.a", a[2])
    # I64x2.
    SRC.append("let la=I64x2(9223372036854775807,-5);"); SRC.append("let lb=I64x2(1,9223372036854775807);")
    for name, expr, want in [ ("i64addw", "i64x2_add_wrapping(la,lb)",
             [wrap64(2**63), wrap64(2**63 - 6)]), ("i64mulw", "i64x2_mul_wrapping(la,lb)",
             [wrap64(2**63 - 1), wrap64(-5 * (2**63 - 1))]), ("i64min", "i64x2_min(la,lb)", [1, -5]),
            ("i64max", "i64x2_max(la,lb)", [2**63 - 1, 2**63 - 1])]:
        SRC.append(f"let s_{name}={expr};"); emit(f"simd_{name}0", "ll", f"s_{name}.a", want[0])
        emit(f"simd_{name}1", "ll", f"s_{name}.b", want[1])
    emit("simd_i64sumw", "ll", "i64x2_sum_wrapping(la)", wrap64(2**63 - 6))
    # F32x4 / F64x2 (scaled compare).
    fa = (1.5, -2.25, 0.1, 100.0)
    fb = (0.5, 4.0, 0.2, -3.0); SRC.append("let fa=F32x4(%s);" % ",".join(lit32(v) for v in fa))
    SRC.append("let fb=F32x4(%s);" % ",".join(lit32(v) for v in fb))
    for name, expr, fn in [ ("fadd", "f32x4_add(fa,fb)", lambda u, v: u + v),
            ("fsub", "f32x4_sub(fa,fb)", lambda u, v: u - v),
            ("fmul", "f32x4_mul(fa,fb)", lambda u, v: u * v),
            ("fdiv", "f32x4_div(fa,fb)", lambda u, v: u / v), ("fmin", "f32x4_min(fa,fb)", min),
            ("fmax", "f32x4_max(fa,fb)", max)]:
        SRC.append(f"let s_{name}={expr};")
        for i, lane in enumerate("abcd"):
            emit(f"simd_{name}{i}", "sc", f"(double)s_{name}.{lane}", f32(fn(f32(fa[i]), f32(fb[i]))))
    emit("simd_fsum", "sc", "(double)f32x4_sum(fa)", f32(f32(f32(fa[0] + fa[1]) + fa[2]) + fa[3]))
    emit("simd_fdot", "sc", "(double)f32x4_dot(fa,fb)",
         f32(sum(f32(f32(u) * f32(v)) for u, v in zip(fa, fb)) - f32(f32(fa[3]) * f32(fb[3]))
             + f32(f32(fa[3]) * f32(fb[3]))))
    SRC.append("let fnan=F32x4((0.0f/0.0f),1.0f,2.0f,3.0f);"); SRC.append("let s_fminnan=f32x4_min(fnan,fa);")
    emit("simd_fmin_nan", "ll", "e_isnan32(s_fminnan.a)", 1)
    SRC.append("let s_ftoi=f32x4_to_i32x4_checked(fa);"); SRC.append("let s_ftof=f32x4_to_f64x2_hi(fa);")
    emit("simd_f_to_i32", "ll", "(long long)s_ftoi.d", 100); emit("simd_f_to_f64", "sc", "s_ftof.b", f32(100.0))
    SRC.append("let da=F64x2(1.5,-0.25);let db=F64x2(2.0,8.0);")
    for name, expr, want in [ ("dadd", "f64x2_add(da,db)", [3.5, 7.75]),
            ("dmul", "f64x2_mul(da,db)", [3.0, -2.0]), ("ddiv", "f64x2_div(da,db)", [0.75, -0.03125]),
            ("dmin", "f64x2_min(da,db)", [1.5, -0.25]), ("dmax", "f64x2_max(da,db)", [2.0, 8.0]),
            ("dshuffle", "f64x2_shuffle(da,1,0)", [-0.25, 1.5])]:
        SRC.append(f"let s_{name}={expr};"); emit(f"simd_{name}0", "sc", f"s_{name}.a", want[0])
        emit(f"simd_{name}1", "sc", f"s_{name}.b", want[1]); emit("simd_ddot", "sc", "f64x2_dot(da,db)", 1.0)
    SRC.append("let s_dfma=f64x2_fma_scalar(da,db,da);"); emit("simd_dfma", "sc", "s_dfma.a", 4.5)
    SRC.append("let s_dtoi=f64x2_to_i64x2_checked(db);"); SRC.append("let s_dtof=f64x2_to_f32x4_pair(da,db);")
    SRC.append("let s_itof=i32x4_to_f32x4(sc1);"); SRC.append("let s_ltof=i64x2_to_f64x2(I64x2(7,-9));")
    emit("simd_d_to_i64", "ll", "s_dtoi.b", 8); emit("simd_d_to_f32", "sc", "(double)s_dtof.c", 2.0)
    emit("simd_i32_to_f32", "sc", "(double)s_itof.c", 30.0); emit("simd_i64_to_f64", "sc", "s_ltof.b", -9.0)
def gen_i32vec():
    SRC.append("let iv:Vector<int>=[3,1,2,1];"); emit("iv_len", "ll", "iv.length()", 4)
    SRC.append("iv.sort();"); emit("iv_sorted0", "ll", "(long long)iv.at(0)", 1)
    emit("iv_sorted3", "ll", "(long long)iv.at(3)", 3); emit("iv_index", "ll", "iv.index(2)", 2)
    emit("iv_count", "ll", "iv.count(1)", 2); SRC.append("let iview=iv.view(1,3);")
    emit("iv_view_at", "ll", "(long long)iv.at(iview,1)", 2)
    emit("iv_sum_checked", "ll", "(long long)i32vec_sum_checked(iv.clone())", 7)
    emit("iv_retained", "ll", "iv.length()", 4); SRC.append("let big:Vector<int>=[2147483647,2147483647,-5];")
    emit("iv_sum_i64", "ll", "i32vec_sum_i64(big.clone())", 2 * 2147483647 - 5)
    emit("iv_dot_i64", "ll", "e_unwrap_ll(i32vec_dot_i64(big.clone(),big.clone()))",
         2 * 2147483647**2 + 25)
    emit("iv_dot_err", "ll", "e_err_ll(i32vec_dot_i64(big.clone()," "i32vec_range(2)))", 1)
    emit("iv_min", "ll", "e_unwrap_i(i32vec_min(big.clone()))", -5)
    emit("iv_max", "ll", "e_unwrap_i(i32vec_max(big.clone()))", 2147483647)
    SRC.append("let empty_iv:Vector<int>=[];")
    emit("iv_min_empty", "ll", "e_err_i(i32vec_min(empty_iv.clone()))", 1)
    SRC.append("let filled=i32vec_filled(3,-7);"); emit("iv_filled", "ll", "(long long)filled.at(2)", -7)
    SRC.append("let ranged=i32vec_range(5);"); emit("iv_range", "ll", "(long long)ranged.at(4)", 4)
    SRC.append("let widened=i32vec_to_i64(big.clone());"); emit("iv_widened", "ll", "widened.at(0)", 2147483647)
    SRC.append("let narrowed=i32vec_from_i64(widened.clone());")
    emit("iv_narrowed_ok", "ll", "e_bool(narrowed.is_ok())", 1)
    SRC.append("let oor:Vector<long long>=[2147483648];")
    SRC.append("let narrow_oor=i32vec_from_i64(move oor);")
    emit("iv_narrow_oor", "ll", "(long long)narrow_oor.unwrap_err()", 1)
    SRC.append("let bumped=i32vec_add_scalar_checked(" "iv.clone(),10);")
    emit("iv_bumped", "ll", "(long long)bumped.at(0)", 11)
def gen_strconv(rng):
    vals = [0.1, 1 / 3, 2 / 3, 0.3, 1e16, 1e15, 1234567890123456.0, 12345678901234567.0, 5e-324,
            1e-323, 2.2250738585072014e-308, 1.7976931348623157e308, 1e-4, 1e-5, 0.000123456,
            123456.789, 2.5, 100.0, 1e22, 123.456e-10,
            math.pi, math.e, 1.5e300, 9007199254740992.0, 1e7, 1e-7, 123456789.123456789, -0.0, 0.0,
            float("inf"), float("-inf"), float("nan"), -12345678901234567.0, 9999999999999998.0]
    for _ in range(80):
        v = struct.unpack( "<d", struct.pack("<Q", rng.getrandbits(64)))[0]
        if math.isfinite(v):
            vals.append(v)
    for _ in range(40):
        vals.append(rng.uniform(-1e6, 1e6) * 10 ** rng.randint(-12, 12))
    for i, v in enumerate(vals):
        emit(f"fmt64_{i}", "str", f"format_f64({lit(v)})", repr(v))
        if math.isfinite(v):
            emit(f"parse64_{i}", "ll", f'e_parse_eq("{repr(v)}",{lit(v)})', 1)
    # f32: round-trip + digit minimality checked in Python.
    fvals = [0.1, 1 / 3, 100.0, 1234567.0, 1e16, 1e-5, 3.4028235e38, 1.17549435e-38, 1.4e-45, -0.0, 0.0,
             float("inf"), float("nan")]
    for _ in range(60):
        v = struct.unpack( "<f", struct.pack("<I", rng.getrandbits(32)))[0]
        if math.isfinite(v):
            fvals.append(v)
    for i, v in enumerate(fvals):
        emit(f"fmt32_{i}", "str", f"format_f32({lit32(v)})", ("f32", f32(v)))
    for text, want in [("0.1", f32(0.1)), ("1.5e3", 1500.0), ("-2.5", -2.5)]:
        emit(f"parse32_{text}", "sc", f'(double)e_unwrap_f(parse_f32("{text}"))', want)
    emit("parse32_err", "ll", 'e_err_f(parse_f32("x"))', 1)
    # Integer strconv edges.
    for i, (text, ok, want) in enumerate([ ("0", 1, 0), ("-9223372036854775808", 1, -2**63),
            ("9223372036854775807", 1, 2**63 - 1), ("9223372036854775808", 0, 2), ("+42", 1, 42),
            ("", 0, 1), ("-", 0, 1), ("12a", 0, 1), (" 12", 0, 1), ("1_000", 0, 1)]):
        emit(f"pi64_{i}", "ll", f'e_pi64("{text}")', want if ok else 1000 + want)
    for i, (text, ok, want) in enumerate([ ("18446744073709551615", 1, 2**64 - 1),
            ("18446744073709551616", 0, 2), ("+7", 1, 7), ("-1", 0, 1), ("", 0, 1)]):
        emit(f"pu64_{i}", "str", f'e_pu64("{text}")', str(want) if ok else f"err{want}")
    for i, (fn, text, ok, want) in enumerate([ ("parse_i32", "2147483647", 1, 2147483647),
            ("parse_i32", "2147483648", 0, 2), ("parse_i32", "-2147483648", 1, -2147483648),
            ("parse_u32", "4294967295", 1, 4294967295), ("parse_u32", "4294967296", 0, 2)]):
        emit(f"psized_{i}", "str", f'e_psized_{fn}("{text}")', str(want) if ok else f"err{want}")
    emit("fmt_i64_min", "str", "format_i64(-9223372036854775807-1)", "-9223372036854775808")
    emit("fmt_u64_max", "str", "format_u64(18446744073709551615)", "18446744073709551615")
    emit("fmt_i32", "str", "format_i32(-2147483647-1)", "-2147483648")
    emit("fmt_u32", "str", "format_u32(4294967295)", "4294967295")
    for i, (text, want) in enumerate([ ("1_000.5", 1000.5), (" 2.5 ", 2.5),
            ("1e3", 1000.0), (".5", 0.5)]):
        emit(f"pf64_{i}", "sc", f'e_unwrap_d(parse_f64("{text}"))', want)
    emit("pf64_inf", "ll", 'e_classify(e_unwrap_d(parse_f64("inf")))', 2)
    emit("pf64_nan", "ll", 'e_classify(e_unwrap_d(parse_f64("nan")))', 3)
    emit("pf64_hex_err", "ll", 'e_err_d(parse_f64("0x10"))', 1)
    emit("pf64_err", "ll", 'e_err_d(parse_f64("1.2.3"))', 1)
HEADER = """
import "std/fft.nx";import "std/blas.nx";import "std/simd.nx";import "std/numeric.nx";import "std/parse.nx";
function e_sc(v:double):void { if v>=0.0 {print((long long)(v*1000000000.0+0.5));}
    else {print((long long)(v*1000000000.0-0.5));} }
function e_str(s:String):void {print(s.to_string());}
function e_bool(b:bool):long long {if b {return 1;} return 0;}
function e_isnan32(v:float):long long { if v!=v {return 1;} return 0; }
function e_parse_eq(text:string,v:double):long long { let r=parse_f64(text);
    if r.is_ok() && r.unwrap()==v {return 1;} return 0; }
function e_pi64(text:string):long long { let r=parse_i64(text); if r.ok {return r.value;}
    return 1000+(long long)r.error; }
function e_pu64(text:string):String { let r=parse_u64(text);
    if r.is_ok() {return format_u64(r.unwrap());} let out=String.from("err");
    out.append_i64((long long)r.unwrap_err()); return move out; }
function e_psized_parse_i32(text:string):String { let r=parse_i32(text);
    if r.is_ok() {return format_i32(r.unwrap());} let out=String.from("err");
    out.append_i64((long long)r.unwrap_err()); return move out; }
function e_psized_parse_u32(text:string):String { let r=parse_u32(text);
    if r.is_ok() {return format_u32(r.unwrap());} let out=String.from("err");
    out.append_i64((long long)r.unwrap_err()); return move out; }
function e_unwrap_d(r:Result<double,int>):double { return r.unwrap(); }
function e_err_d(r:Result<double,int>):long long { return (long long)r.unwrap_err(); }
function e_unwrap_ll(r:Result<long long,int>):long long { return r.unwrap(); }
function e_err_ll(r:Result<long long,int>):long long { return (long long)r.unwrap_err(); }
function e_unwrap_i(r:Result<int,int>):long long { return (long long)r.unwrap(); }
function e_err_i(r:Result<int,int>):long long { return (long long)r.unwrap_err(); }
function e_unwrap_f(r:Result<float,int>):float { return r.unwrap(); }
function e_err_f(r:Result<float,int>):long long { return (long long)r.unwrap_err(); }
function e_classify(v:double):long long { if v!=v {return 3;} if v>1.7976931348623157e308 {return 2;}
    if v<-1.7976931348623157e308 {return -2;} return 1; }
"""
def main():
    rng = random.Random(20261225); gen_fft(rng); gen_blas(rng); gen_simd(); gen_i32vec(); gen_strconv(rng)
    lines = build_and_run("main", HEADER + "\n".join(SRC) + "\n"); got = {}; it = iter(lines)
    for tag in it:
        got[tag] = next(it, "<missing>")
    for tag, kind, want in EXPECT:
        raw = got.get(tag, "<missing>")
        if kind == "ll":
            check(tag, raw == str(want), f"got {raw} want {want}")
        elif kind == "sc":
            try:
                scaled = int(raw)
            except ValueError:
                check(tag, False, f"got {raw!r} want {want}"); continue
            check(tag, abs(scaled - want * 1e9) <= max(4, abs(want) * 1000),
                  f"got {scaled / 1e9} want {want}")
        elif isinstance(want, tuple):  # f32 shortest check
            v = want[1]
            if math.isnan(v):
                check(tag, raw == "nan", f"got {raw}")
            elif math.isinf(v):
                check(tag, raw == ("inf" if v > 0 else "-inf"), f"got {raw}")
            else:
                try:
                    back = f32(float(raw))
                except ValueError:
                    back = None
                digits = raw.lower().split("e")[0].replace("-", "") \
                    .replace(".", "").lstrip("0").rstrip("0")
                minimal = True
                for p in range(1, len(digits)):
                    cand = format(v, f".{p}g")
                    if f32(float(cand)) == v:
                        minimal = False
                check(tag, back == v and minimal, f"got {raw} want shortest for {v!r}")
        else:
            check(tag, raw == want, f"got {raw!r} want {want!r}")
    # Checked arithmetic must panic (exit 101), not wrap.
    build_and_run("panic_simd", 'import "std/simd.nx";'
        "let v=i32x4_add_checked(I32x4(2147483647,0,0,0),I32x4(1,0,0,0));print(v.a);", expect_rc=101)
    build_and_run("panic_sum", 'import "std/numeric.nx";'
        "let v:Vector<int>=[2147483647,1];print(i32vec_sum_checked(move v));", expect_rc=101)
    build_and_run("panic_lane", 'import "std/simd.nx";'
        "print(i32x4_lane(I32x4(1,2,3,4),4));", expect_rc=101)
    print(f"p6_numeric: {checks} checks, {len(failures)} failures "
          f"(numpy={'yes' if np is not None else 'no'})")
    for f in failures[:40]:
        print("FAIL", f)
    return 1 if failures else 0
if __name__ == "__main__":
    sys.exit(main())
