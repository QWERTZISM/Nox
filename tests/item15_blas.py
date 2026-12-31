#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 15 matrix remainder rows suite (split for the
1,200-line structure cap; shared harness/oracle state in
tests/item15_rows_common.py)."""
import math
import random
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from item15_rows_common import *  # noqa: F401,F403
import item15_rows_common as common
check = common.check
diff_cases = common.diff_cases

BLAS_HEADER = """
import "std/blas.nx";
union BlasTestBits64 { uv:uint64_t; dv:double; }
union BlasTestBits32 { uv:uint32_t; fv:float; }
function e_sc(v:double):void {
    if v>=0.0 {print((long long)(v*1000000000.0+0.5));}
    else {print((long long)(v*1000000000.0-0.5));}
}
function e_bits64(v:double):void {
    let word=BlasTestBits64(0);
    let out:unsigned long long=0;
    unsafe {word.dv=v;out=word.uv;}
    print(out);
}
function e_bits32(v:float):void {
    let word=BlasTestBits32(0);
    let out:unsigned int=0;
    unsafe {word.fv=v;out=word.uv;}
    print(out);
}
function e_unwrap_d(r:Result<double,int>):double {
    return r.unwrap();
}
function e_err_d(r:Result<double,int>):long long {
    return (long long)r.unwrap_err();
}
function e_unwrap_f(r:Result<float,int>):float {
    return r.unwrap();
}
function e_err_f(r:Result<float,int>):long long {
    return (long long)r.unwrap_err();
}
function e_unwrap_ll(r:Result<long long,int>):long long {
    return r.unwrap();
}
function e_err_ll(r:Result<long long,int>):long long {
    return (long long)r.unwrap_err();
}
"""


class BlasProgram:
    def __init__(self):
        self.lines = [BLAS_HEADER]
        self.expect = []  # (tag, kind, want, tol)

    def emit(self, tag, kind, expr, want, tol=0.0):
        self.lines.append(f'print("{tag}");')
        if kind == "ll":
            self.lines.append(f"print({expr});")
        elif kind == "sc":
            self.lines.append(f"e_sc({expr});")
        elif kind == "bits64":
            self.lines.append(f"e_bits64({expr});")
        elif kind == "bits32":
            self.lines.append(f"e_bits32({expr});")
        self.expect.append((tag, kind, want, tol))

    def add(self, code):
        self.lines.append(code)

    def finish(self, h, name):
        got_lines = h.run(name, "\n".join(self.lines) + "\n")
        got = {}
        it = iter(got_lines)
        for tag in it:
            got[tag] = next(it, "<missing>")
        bad = []
        for tag, kind, want, tol in self.expect:
            raw = got.get(tag, "<missing>")
            if kind == "sc":
                try:
                    value = int(raw) / 1e9
                except ValueError:
                    bad.append((tag, raw, want))
                    continue
                if abs(value - want) > tol:
                    bad.append((tag, value, want))
            elif kind in ("bits64", "bits32"):
                if raw != str(want):
                    bad.append((tag, raw, want))
            else:
                if raw != str(want):
                    bad.append((tag, raw, want))
        check(f"{name} values ({len(self.expect)})",
              not bad, f"first mismatches {bad[:6]}")
        diff_cases["blas"] += len(self.expect)


def bits64(v):
    return struct.unpack("<Q", struct.pack("<d", v))[0]


def bits32(v):
    return struct.unpack("<I", struct.pack("<f", v))[0]


def test_blas(h):
    rng = random.Random(20261228)
    prog = BlasProgram()
    prog.add("let ba=BlasArena();")
    sizes = [0, 1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 64,
             100, 257]
    for idx, n in enumerate(sizes):
        x = [rng.uniform(-2, 2) for _ in range(n)]
        y = [rng.uniform(-2, 2) for _ in range(n)]
        # Offset views inside padded allocations (unaligned
        # element offsets 1 and 2).
        prog.add(f"let xa{idx}=ba.alloc({n + 3});")
        prog.add(f"let xv{idx}=ba.view(xa{idx}.lo+1,"
                 f"xa{idx}.lo+1+{n});")
        prog.add(f"let ya{idx}=ba.alloc({n + 4});")
        prog.add(f"let yv{idx}=ba.view(ya{idx}.lo+2,"
                 f"ya{idx}.lo+2+{n});")
        for i, v in enumerate(x):
            prog.add(f"ba.set(xv{idx},{i},{lit(v)});")
        for i, v in enumerate(y):
            prog.add(f"ba.set(yv{idx},{i},{lit(v)});")
        tol = 1e-9 * max(1, n)
        prog.emit(f"d{idx}_dot", "sc",
                  f"e_unwrap_d(ba.dot(xv{idx},yv{idx}))",
                  sum(a * b for a, b in zip(x, y)), tol)
        prog.emit(f"d{idx}_dot_fast", "sc",
                  f"e_unwrap_d(ba.dot_fast(xv{idx},yv{idx}))",
                  math.fsum(a * b for a, b in zip(x, y)), tol)
        prog.emit(f"d{idx}_nrm2_fast", "sc",
                  f"e_unwrap_d(ba.nrm2_fast(xv{idx}))",
                  math.sqrt(math.fsum(a * a for a in x)), tol)
        prog.emit(f"d{idx}_asum_fast", "sc",
                  f"e_unwrap_d(ba.asum_fast(yv{idx}))",
                  math.fsum(abs(a) for a in y), tol)
        if n:
            prog.emit(f"d{idx}_iamax_fast", "ll",
                      f"e_unwrap_ll(ba.iamax_fast(xv{idx}))",
                      max(range(n), key=lambda i: abs(x[i])))
        prog.emit(f"d{idx}_axpy_rc", "ll",
                  f"ba.axpy_fast(1.25,xv{idx},yv{idx})", 0)
        y2 = [1.25 * a + b for a, b in zip(x, y)]
        for i, v in enumerate(y2):
            prog.emit(f"d{idx}_axpy{i}", "bits64",
                      f"ba.get(yv{idx},{i})", bits64(v))
        prog.emit(f"d{idx}_scal_rc", "ll",
                  f"ba.scal_fast(-0.75,xv{idx})", 0)
        for i, v in enumerate(x):
            prog.emit(f"d{idx}_scal{i}", "bits64",
                      f"ba.get(xv{idx},{i})", bits64(-0.75 * v))
    # iamax ties: first index wins.
    prog.add("let tie=ba.alloc(6);")
    for i, v in enumerate([1.0, -3.0, 3.0, 0.5, -3.0, 2.0]):
        prog.add(f"ba.set(tie,{i},{lit(v)});")
    prog.emit("tie_iamax", "ll",
              "e_unwrap_ll(ba.iamax_fast(tie))", 1)
    prog.emit("tie_iamax_plain", "ll",
              "e_unwrap_ll(ba.iamax(tie))", 1)
    # Strided forms over interleaved storage.
    for idx, (n, incx, incy) in enumerate(
            [(5, 2, 3), (9, 1, 4), (16, 3, 1), (1, 7, 9),
             (0, 2, 2)]):
        x = [rng.uniform(-2, 2) for _ in range(n)]
        y = [rng.uniform(-2, 2) for _ in range(n)]
        xlen = (n - 1) * incx + 1 if n else 0
        ylen = (n - 1) * incy + 1 if n else 0
        prog.add(f"let sx{idx}=ba.alloc({xlen + 2});")
        prog.add(f"let sy{idx}=ba.alloc({ylen + 2});")
        prog.add(f"let sxv{idx}=ba.view(sx{idx}.lo+1,"
                 f"sx{idx}.lo+1+{xlen});")
        prog.add(f"let syv{idx}=ba.view(sy{idx}.lo+1,"
                 f"sy{idx}.lo+1+{ylen});")
        for i, v in enumerate(x):
            prog.add(f"ba.set(sxv{idx},{i * incx},{lit(v)});")
        for i, v in enumerate(y):
            prog.add(f"ba.set(syv{idx},{i * incy},{lit(v)});")
        prog.emit(f"s{idx}_dot", "sc",
                  f"e_unwrap_d(ba.dot_strided(sxv{idx},{incx},"
                  f"syv{idx},{incy},{n}))",
                  sum(a * b for a, b in zip(x, y)), 1e-9)
        prog.emit(f"s{idx}_axpy_rc", "ll",
                  f"ba.axpy_strided(2.0,sxv{idx},{incx},"
                  f"syv{idx},{incy},{n})", 0)
        for i in range(n):
            prog.emit(f"s{idx}_axpy{i}", "bits64",
                      f"ba.get(syv{idx},{i * incy})",
                      bits64(2.0 * x[i] + y[i]))
        prog.emit(f"s{idx}_scal_rc", "ll",
                  f"ba.scal_strided(0.5,sxv{idx},{incx},{n})", 0)
        for i in range(n):
            prog.emit(f"s{idx}_scal{i}", "bits64",
                      f"ba.get(sxv{idx},{i * incx})",
                      bits64(0.5 * x[i]))
    # gemv_fast / gemm_fast, padded leading dimensions.
    for idx, (rows, cols, lda) in enumerate(
            [(1, 1, 1), (3, 4, 6), (17, 9, 9), (40, 31, 40)]):
        a = [[rng.uniform(-2, 2) for _ in range(cols)]
             for _ in range(rows)]
        xv = [rng.uniform(-2, 2) for _ in range(cols)]
        yv = [rng.uniform(-2, 2) for _ in range(rows)]
        prog.add(f"let ga{idx}=ba.alloc({rows * lda});")
        for i in range(rows):
            for j in range(lda):
                v = a[i][j] if j < cols else 99.0
                prog.add(f"ba.set(ga{idx},{i * lda + j},"
                         f"{lit(v)});")
        prog.add(f"let gx{idx}=ba.alloc({cols});")
        prog.add(f"let gy{idx}=ba.alloc({rows});")
        for i, v in enumerate(xv):
            prog.add(f"ba.set(gx{idx},{i},{lit(v)});")
        for i, v in enumerate(yv):
            prog.add(f"ba.set(gy{idx},{i},{lit(v)});")
        prog.emit(f"gv{idx}_rc", "ll",
                  f"ba.gemv_fast(1.5,ga{idx},{rows},{cols},"
                  f"{lda},gx{idx},-2.0,gy{idx})", 0)
        for i in range(rows):
            want = 1.5 * math.fsum(a[i][j] * xv[j]
                                   for j in range(cols)) \
                - 2.0 * yv[i]
            prog.emit(f"gv{idx}_{i}", "sc",
                      f"ba.get(gy{idx},{i})", want, 1e-8)
    for idx, (m, n, k) in enumerate(
            [(1, 1, 1), (3, 4, 2), (9, 17, 5), (24, 18, 30)]):
        lda, ldb, ldc = k + 2, n + 1, n + 3
        a = [[rng.uniform(-2, 2) for _ in range(k)]
             for _ in range(m)]
        b = [[rng.uniform(-2, 2) for _ in range(n)]
             for _ in range(k)]
        c0 = [[rng.uniform(-2, 2) for _ in range(n)]
              for _ in range(m)]
        prog.add(f"let ma{idx}=ba.alloc({m * lda});")
        prog.add(f"let mb{idx}=ba.alloc({k * ldb});")
        prog.add(f"let mc{idx}=ba.alloc({m * ldc});")
        prog.add(f"let md{idx}=ba.alloc({m * ldc});")
        for name, mat, ld in (("ma", a, lda), ("mb", b, ldb),
                              ("mc", c0, ldc), ("md", c0, ldc)):
            rows_, cols_ = len(mat), len(mat[0])
            for i in range(rows_):
                for j in range(ld):
                    v = mat[i][j] if j < cols_ else 77.0
                    prog.add(f"ba.set({name}{idx},"
                             f"{i * ld + j},{lit(v)});")
        prog.emit(f"gm{idx}_rc", "ll",
                  f"ba.gemm_fast(2.0,ma{idx},mb{idx},0.5,"
                  f"mc{idx},{m},{n},{k},{lda},{ldb},{ldc})", 0)
        prog.emit(f"gm{idx}_plain_rc", "ll",
                  f"ba.gemm(2.0,ma{idx},mb{idx},0.5,md{idx},"
                  f"{m},{n},{k},{lda},{ldb},{ldc})", 0)
        for i in range(m):
            for j in range(n):
                want = 2.0 * math.fsum(a[i][t] * b[t][j]
                                       for t in range(k)) \
                    + 0.5 * c0[i][j]
                prog.emit(f"gm{idx}_{i}_{j}", "sc",
                          f"ba.get(mc{idx},{i * ldc + j})",
                          want, 1e-8)
                # Bitwise identical to plain gemm: compare in
                # Nox via a mismatch counter per matrix.
        prog.add(f"let gm_bad{idx}:long long=0;")
        prog.add(f"for i in range(0,{m * ldc}) {{"
                 f"let p=ba.get(mc{idx},i);"
                 f"let q=ba.get(md{idx},i);"
                 f"if p!=q {{gm_bad{idx}=gm_bad{idx}+1;}}}}")
        prog.emit(f"gm{idx}_bitwise_mismatch", "ll",
                  f"gm_bad{idx}", 0)
    # Scaled nrm2 extremes and NaN/inf propagation.
    prog.add("let big=ba.alloc(2);ba.set(big,0,1.0e200);"
             "ba.set(big,1,1.0e200);")
    prog.emit("nrm2_big", "sc",
              "e_unwrap_d(ba.nrm2_fast(big))/1.0e200",
              math.sqrt(2), 1e-9)
    prog.add("let nanv=ba.alloc(3);ba.set(nanv,0,1.0);"
             "ba.set(nanv,1,0.0/0.0);ba.set(nanv,2,2.0);")
    prog.add("let nan_r=ba.nrm2_fast(nanv);")
    prog.add("let nan_v=e_unwrap_d(move nan_r);")
    prog.emit("nrm2_nan", "ll",
              "(long long)(nan_v!=nan_v)", 1)
    prog.add("let infv=ba.alloc(2);ba.set(infv,0,1.0/0.0);"
             "ba.set(infv,1,1.0);")
    prog.add("let inf_r=ba.nrm2_fast(infv);")
    prog.add("let inf_v=e_unwrap_d(move inf_r);")
    prog.emit("nrm2_inf", "ll",
              "(long long)(inf_v>1.7976931348623157e308)", 1)
    # Error contract.
    prog.add("let e1=ba.alloc(3);let e2=ba.alloc(4);"
             "let e0=ba.alloc(0);"
             "let forged=BorrowedView(0,999999,0);")
    prog.emit("err_dot_mismatch", "ll",
              "e_err_d(ba.dot_fast(e1,e2))", 1)
    prog.emit("err_dot_forged", "ll",
              "e_err_d(ba.dot_fast(e1,forged))", 2)
    prog.emit("err_axpy_mismatch", "ll",
              "ba.axpy_fast(1.0,e1,e2)", 1)
    prog.emit("err_scal_forged", "ll",
              "ba.scal_fast(1.0,forged)", 2)
    prog.emit("err_iamax_empty", "ll",
              "e_err_ll(ba.iamax_fast(e0))", 1)
    prog.emit("err_strided_inc0", "ll",
              "ba.axpy_strided(1.0,e1,0,e1,1,3)", 1)
    prog.emit("err_strided_extent", "ll",
              "e_err_d(ba.dot_strided(e1,2,e2,1,3))", 1)
    prog.emit("err_strided_negative_n", "ll",
              "ba.scal_strided(1.0,e1,1,-1)", 1)
    prog.emit("err_gemv_shape", "ll",
              "ba.gemv_fast(1.0,e1,2,2,1,e1,0.0,e1)", 1)
    prog.emit("err_gemm_shape", "ll",
              "ba.gemm_fast(1.0,e1,e1,0.0,e1,2,2,2,1,2,2)", 1)
    prog.emit("err_gemm_forged", "ll",
              "ba.gemm_fast(1.0,forged,e1,0.0,e1,1,1,1,1,1,1)",
              2)
    # Large level-1 and gemm, formula values.
    n_large = 100000
    prog.add(f"let lx=ba.alloc({n_large});")
    prog.add(f"let ly=ba.alloc({n_large});")
    prog.add(f"for i in range(0,{n_large}) {{"
             "ba.set(lx,i,((double)(i%97)-48.0)/16.0);"
             "ba.set(ly,i,((double)(i%89)-44.0)/8.0);}")
    xs = [((i % 97) - 48) / 16 for i in range(n_large)]
    ys = [((i % 89) - 44) / 8 for i in range(n_large)]
    prog.emit("large_dot_fast", "sc",
              "e_unwrap_d(ba.dot_fast(lx,ly))/1000.0",
              math.fsum(a * b for a, b in zip(xs, ys)) / 1000,
              1e-9)
    prog.emit("large_axpy_rc", "ll",
              "ba.axpy_fast(0.5,lx,ly)", 0)
    prog.add("let ly_sum=0.0;")
    prog.add(f"for i in range(0,{n_large}) "
             "{ly_sum=ly_sum+ba.get(ly,i);}")
    prog.emit("large_axpy_sum", "sc", "ly_sum/1000.0",
              math.fsum(0.5 * a + b
                        for a, b in zip(xs, ys)) / 1000, 1e-9)
    m, n, k = 48, 40, 56
    prog.add(f"let la=ba.alloc({m * k});")
    prog.add(f"let lb=ba.alloc({k * n});")
    prog.add(f"let lc=ba.alloc({m * n});")
    prog.add(f"for i in range(0,{m * k}) "
             "{ba.set(la,i,((double)(i%13)-6.0)/8.0);}")
    prog.add(f"for i in range(0,{k * n}) "
             "{ba.set(lb,i,((double)(i%11)-5.0)/4.0);}")
    prog.emit("large_gemm_rc", "ll",
              f"ba.gemm_fast(1.0,la,lb,0.0,lc,{m},{n},{k},"
              f"{k},{n},{n})", 0)
    a = [[(((i * k + t) % 13) - 6) / 8 for t in range(k)]
         for i in range(m)]
    b = [[(((t * n + j) % 11) - 5) / 4 for j in range(n)]
         for t in range(k)]
    prog.add("let lc_sum=0.0;")
    prog.add(f"for i in range(0,{m * n}) "
             "{lc_sum=lc_sum+ba.get(lc,i);}")
    want_sum = math.fsum(a[i][t] * b[t][j]
                         for i in range(m) for j in range(n)
                         for t in range(k))
    prog.emit("large_gemm_sum", "sc", "lc_sum/100.0",
              want_sum / 100, 1e-9)
    for i, j in [(0, 0), (47, 39), (20, 13)]:
        want = math.fsum(a[i][t] * b[t][j] for t in range(k))
        prog.emit(f"large_gemm_{i}_{j}", "sc",
                  f"ba.get(lc,{i * n + j})", want, 1e-9)
    prog.finish(h, "blas_f64")
    test_blas32(h, rng)


def test_blas32(h, rng):
    prog = BlasProgram()
    prog.add("let ba=BlasArena32();")
    sizes = [0, 1, 2, 3, 4, 5, 7, 8, 9, 16, 17, 31, 64, 257]
    for idx, n in enumerate(sizes):
        x = [f32(rng.uniform(-2, 2)) for _ in range(n)]
        y = [f32(rng.uniform(-2, 2)) for _ in range(n)]
        prog.add(f"let xa{idx}=ba.alloc({n + 3});")
        prog.add(f"let xv{idx}=ba.view(xa{idx}.lo+1,"
                 f"xa{idx}.lo+1+{n});")
        prog.add(f"let ya{idx}=ba.alloc({n + 4});")
        prog.add(f"let yv{idx}=ba.view(ya{idx}.lo+2,"
                 f"ya{idx}.lo+2+{n});")
        for i, v in enumerate(x):
            prog.add(f"ba.set(xv{idx},{i},{lit32(v)});")
        for i, v in enumerate(y):
            prog.add(f"ba.set(yv{idx},{i},{lit32(v)});")
        tol = 1e-6 * max(1, n)
        prog.emit(f"f{idx}_dot", "sc",
                  f"(double)e_unwrap_f(ba.dot(xv{idx},yv{idx}))",
                  math.fsum(a * b for a, b in zip(x, y)), tol)
        # Sequential dot simulated exactly in f32.
        seq = f32(0)
        for a, b in zip(x, y):
            seq = f32(seq + f32(a * b))
        prog.emit(f"f{idx}_dot_seq", "bits32",
                  f"e_unwrap_f(ba.dot_sequential(xv{idx},"
                  f"yv{idx}))", bits32(seq))
        prog.emit(f"f{idx}_nrm2", "sc",
                  f"(double)e_unwrap_f(ba.nrm2(xv{idx}))",
                  math.sqrt(math.fsum(a * a for a in x)), tol)
        prog.emit(f"f{idx}_asum", "sc",
                  f"(double)e_unwrap_f(ba.asum(yv{idx}))",
                  math.fsum(abs(a) for a in y), tol)
        if n:
            prog.emit(f"f{idx}_iamax", "ll",
                      f"e_unwrap_ll(ba.iamax(xv{idx}))",
                      max(range(n), key=lambda i: abs(x[i])))
        prog.emit(f"f{idx}_axpy_rc", "ll",
                  f"ba.axpy(1.25f,xv{idx},yv{idx})", 0)
        for i in range(n):
            want = f32(f32(1.25 * x[i]) + y[i])
            prog.emit(f"f{idx}_axpy{i}", "bits32",
                      f"ba.get(yv{idx},{i})", bits32(want))
        prog.emit(f"f{idx}_scal_rc", "ll",
                  f"ba.scal(-0.75f,xv{idx})", 0)
        for i in range(n):
            prog.emit(f"f{idx}_scal{i}", "bits32",
                      f"ba.get(xv{idx},{i})",
                      bits32(f32(-0.75 * x[i])))
    # Copy preserves -0.0 bits; swap; overlap axpy sequential.
    prog.add("let cz=ba.alloc(2);ba.set(cz,0,-0.0f);"
             "ba.set(cz,1,1.5f);let cw=ba.alloc(2);")
    prog.emit("copy_rc", "ll", "ba.copy(cz,cw)", 0)
    prog.emit("copy_negzero", "bits32", "ba.get(cw,0)",
              bits32(-0.0))
    prog.emit("swap_rc", "ll", "ba.swap(cz,cw)", 0)
    prog.emit("swap0", "bits32", "ba.get(cz,0)", bits32(-0.0))
    prog.add("let ov=ba.alloc(10);")
    values = [f32(i + 1) for i in range(10)]
    for i, v in enumerate(values):
        prog.add(f"ba.set(ov,{i},{lit32(v)});")
    prog.add("let ovx=ba.view(ov.lo,ov.lo+8);")
    prog.add("let ovy=ba.view(ov.lo+1,ov.lo+9);")
    prog.emit("overlap_axpy_rc", "ll",
              "ba.axpy(2.0f,ovx,ovy)", 0)
    sim = list(values)
    for i in range(8):
        sim[i + 1] = f32(f32(2.0 * sim[i]) + sim[i + 1])
    for i in range(10):
        prog.emit(f"overlap{i}", "bits32", f"ba.get(ov,{i})",
                  bits32(sim[i]))
    # Strided.
    n, incx, incy = 9, 2, 3
    x = [f32(rng.uniform(-2, 2)) for _ in range(n)]
    y = [f32(rng.uniform(-2, 2)) for _ in range(n)]
    prog.add(f"let sx=ba.alloc({(n - 1) * incx + 1});")
    prog.add(f"let sy=ba.alloc({(n - 1) * incy + 1});")
    for i, v in enumerate(x):
        prog.add(f"ba.set(sx,{i * incx},{lit32(v)});")
    for i, v in enumerate(y):
        prog.add(f"ba.set(sy,{i * incy},{lit32(v)});")
    prog.emit("strided_dot", "sc",
              f"(double)e_unwrap_f(ba.dot_strided(sx,{incx},"
              f"sy,{incy},{n}))",
              math.fsum(a * b for a, b in zip(x, y)), 1e-6)
    prog.emit("strided_axpy_rc", "ll",
              f"ba.axpy_strided(2.0f,sx,{incx},sy,{incy},{n})",
              0)
    for i in range(n):
        prog.emit(f"strided_axpy{i}", "bits32",
                  f"ba.get(sy,{i * incy})",
                  bits32(f32(f32(2.0 * x[i]) + y[i])))
    prog.emit("strided_scal_rc", "ll",
              f"ba.scal_strided(0.5f,sx,{incx},{n})", 0)
    for i in range(n):
        prog.emit(f"strided_scal{i}", "bits32",
                  f"ba.get(sx,{i * incx})",
                  bits32(f32(0.5 * x[i])))
    # gemv / gemm with padded leading dimensions; gemm is
    # simulated exactly in f32 (k-order, two roundings).
    for idx, (rows, cols, lda) in enumerate(
            [(3, 4, 6), (17, 9, 9), (40, 31, 40)]):
        a = [[f32(rng.uniform(-2, 2)) for _ in range(cols)]
             for _ in range(rows)]
        xv = [f32(rng.uniform(-2, 2)) for _ in range(cols)]
        yv = [f32(rng.uniform(-2, 2)) for _ in range(rows)]
        prog.add(f"let ga{idx}=ba.alloc({rows * lda});")
        for i in range(rows):
            for j in range(lda):
                v = a[i][j] if j < cols else f32(99)
                prog.add(f"ba.set(ga{idx},{i * lda + j},"
                         f"{lit32(v)});")
        prog.add(f"let gx{idx}=ba.alloc({cols});")
        prog.add(f"let gy{idx}=ba.alloc({rows});")
        for i, v in enumerate(xv):
            prog.add(f"ba.set(gx{idx},{i},{lit32(v)});")
        for i, v in enumerate(yv):
            prog.add(f"ba.set(gy{idx},{i},{lit32(v)});")
        prog.emit(f"gv{idx}_rc", "ll",
                  f"ba.gemv(1.5f,ga{idx},{rows},{cols},{lda},"
                  f"gx{idx},-2.0f,gy{idx})", 0)
        for i in range(rows):
            want = 1.5 * math.fsum(a[i][j] * xv[j]
                                   for j in range(cols)) \
                - 2.0 * yv[i]
            prog.emit(f"gv{idx}_{i}", "sc",
                      f"(double)ba.get(gy{idx},{i})", want,
                      1e-5)
    for idx, (m, n, k) in enumerate(
            [(1, 1, 1), (3, 4, 2), (9, 17, 5), (24, 18, 30)]):
        lda, ldb, ldc = k + 2, n + 1, n + 3
        a = [[f32(rng.uniform(-2, 2)) for _ in range(k)]
             for _ in range(m)]
        b = [[f32(rng.uniform(-2, 2)) for _ in range(n)]
             for _ in range(k)]
        c0 = [[f32(rng.uniform(-2, 2)) for _ in range(n)]
              for _ in range(m)]
        prog.add(f"let ma{idx}=ba.alloc({m * lda});")
        prog.add(f"let mb{idx}=ba.alloc({k * ldb});")
        prog.add(f"let mc{idx}=ba.alloc({m * ldc});")
        for name, mat, ld in (("ma", a, lda), ("mb", b, ldb),
                              ("mc", c0, ldc)):
            for i in range(len(mat)):
                for j in range(ld):
                    v = mat[i][j] if j < len(mat[0]) else f32(77)
                    prog.add(f"ba.set({name}{idx},"
                             f"{i * ld + j},{lit32(v)});")
        prog.emit(f"gm{idx}_rc", "ll",
                  f"ba.gemm(2.0f,ma{idx},mb{idx},0.5f,mc{idx},"
                  f"{m},{n},{k},{lda},{ldb},{ldc})", 0)
        for i in range(m):
            for j in range(n):
                acc = f32(0)
                for t in range(k):
                    aik = f32(2.0 * a[i][t])
                    acc = f32(acc + f32(aik * b[t][j]))
                acc = f32(acc + f32(0.5 * c0[i][j]))
                prog.emit(f"gm{idx}_{i}_{j}", "bits32",
                          f"ba.get(mc{idx},{i * ldc + j})",
                          bits32(acc))
    # Scaled nrm2 extremes.
    prog.add("let big=ba.alloc(2);ba.set(big,0,1.0e30f);"
             "ba.set(big,1,1.0e30f);")
    prog.emit("nrm2_big", "sc",
              "(double)(e_unwrap_f(ba.nrm2(big))/1.0e30f)",
              math.sqrt(2), 1e-6)
    # Errors.
    prog.add("let e1=ba.alloc(3);let e2=ba.alloc(4);"
             "let e0=ba.alloc(0);"
             "let forged=BorrowedView(0,999999,0);")
    prog.emit("err_dot_mismatch", "ll",
              "e_err_f(ba.dot(e1,e2))", 1)
    prog.emit("err_dot_forged", "ll",
              "e_err_f(ba.dot(e1,forged))", 2)
    prog.emit("err_axpy_mismatch", "ll",
              "ba.axpy(1.0f,e1,e2)", 1)
    prog.emit("err_iamax_empty", "ll",
              "e_err_ll(ba.iamax(e0))", 1)
    prog.emit("err_strided_inc0", "ll",
              "ba.scal_strided(1.0f,e1,0,3)", 1)
    prog.emit("err_gemm_shape", "ll",
              "ba.gemm(1.0f,e1,e1,0.0f,e1,2,2,2,1,2,2)", 1)
    # Large dot + gemm, formula values.
    n_large = 100000
    prog.add(f"let lx=ba.alloc({n_large});")
    prog.add(f"let ly=ba.alloc({n_large});")
    prog.add(f"for i in range(0,{n_large}) {{"
             "ba.set(lx,i,(float)(((double)(i%97)-48.0)/16.0));"
             "ba.set(ly,i,(float)(((double)(i%89)-44.0)/8.0));}")
    xs = [f32(((i % 97) - 48) / 16) for i in range(n_large)]
    ys = [f32(((i % 89) - 44) / 8) for i in range(n_large)]
    prog.emit("large_dot", "sc",
              "(double)e_unwrap_f(ba.dot(lx,ly))/1000.0",
              math.fsum(a * b for a, b in zip(xs, ys)) / 1000,
              1e-6)
    m = n = k = 32
    prog.add(f"let la=ba.alloc({m * k});")
    prog.add(f"let lb=ba.alloc({k * n});")
    prog.add(f"let lc=ba.alloc({m * n});")
    prog.add(f"for i in range(0,{m * k}) "
             "{ba.set(la,i,(float)(((double)(i%13)-6.0)/8.0));}")
    prog.add(f"for i in range(0,{k * n}) "
             "{ba.set(lb,i,(float)(((double)(i%11)-5.0)/4.0));}")
    prog.emit("large_gemm_rc", "ll",
              f"ba.gemm(1.0f,la,lb,0.0f,lc,{m},{n},{k},"
              f"{k},{n},{n})", 0)
    a = [[f32((((i * k + t) % 13) - 6) / 8) for t in range(k)]
         for i in range(m)]
    b = [[f32((((t * n + j) % 11) - 5) / 4) for j in range(n)]
         for t in range(k)]
    for i, j in [(0, 0), (31, 31), (7, 19)]:
        acc = f32(0)
        for t in range(k):
            acc = f32(acc + f32(f32(1.0 * a[i][t]) * b[t][j]))
        acc = f32(acc + f32(0.0 * f32(0)))
        prog.emit(f"large_gemm_{i}_{j}", "bits32",
                  f"ba.get(lc,{i * n + j})", bits32(acc))
    prog.finish(h, "blas_f32")


def test_blas_bench(h):
    """Labelled microbenchmark: whole-process wall time,
    median of 3, fill + startup included. Checksums are
    asserted; timings are reported, never gated."""
    n = 65536
    reps = 200
    xs = [((i % 97) - 48) / 16 for i in range(n)]
    ys = [((i % 89) - 44) / 8 for i in range(n)]
    dot_once = math.fsum(a * b for a, b in zip(xs, ys))
    fill64 = f"""
let ba=BlasArena();
let x=ba.alloc({n});
let y=ba.alloc({n});
for i in range(0,{n}) {{
    ba.set(x,i,((double)(i%97)-48.0)/16.0);
    ba.set(y,i,((double)(i%89)-44.0)/8.0);
}}
"""
    fill32 = f"""
let ba=BlasArena32();
let x=ba.alloc({n});
let y=ba.alloc({n});
for i in range(0,{n}) {{
    ba.set(x,i,(float)(((double)(i%97)-48.0)/16.0));
    ba.set(y,i,(float)(((double)(i%89)-44.0)/8.0));
}}
"""
    gemm_n = 96
    gemm_reps = 30
    fill_gemm = f"""
let ba=BlasArena();
let a=ba.alloc({gemm_n * gemm_n});
let b=ba.alloc({gemm_n * gemm_n});
let c=ba.alloc({gemm_n * gemm_n});
for i in range(0,{gemm_n * gemm_n}) {{
    ba.set(a,i,((double)(i%13)-6.0)/8.0);
    ba.set(b,i,((double)(i%11)-5.0)/4.0);
}}
"""
    programs = [
        ("dot64_sequential", fill64 + f"""
let total=0.0;
for r in range(0,{reps}) {{
    let d=ba.dot(x,y);
    total=total+d.unwrap();
}}
e_sc(total/1000.0);
""", dot_once * reps / 1000),
        ("dot64_fast", fill64 + f"""
let total=0.0;
for r in range(0,{reps}) {{
    let d=ba.dot_fast(x,y);
    total=total+d.unwrap();
}}
e_sc(total/1000.0);
""", dot_once * reps / 1000),
        ("dot32_sequential", fill32 + f"""
let total:float=0.0f;
for r in range(0,{reps}) {{
    let d=ba.dot_sequential(x,y);
    total=total+d.unwrap();
}}
e_sc((double)total/1000.0);
""", dot_once * reps / 1000),
        ("dot32_chunked", fill32 + f"""
let total:float=0.0f;
for r in range(0,{reps}) {{
    let d=ba.dot(x,y);
    total=total+d.unwrap();
}}
e_sc((double)total/1000.0);
""", dot_once * reps / 1000),
        ("gemm64_plain", fill_gemm + f"""
for r in range(0,{gemm_reps}) {{
    let rc=ba.gemm(1.0,a,b,0.0,c,{gemm_n},{gemm_n},
        {gemm_n},{gemm_n},{gemm_n},{gemm_n});
    if rc!=0 {{print("rc");}}
}}
let total=0.0;
for i in range(0,{gemm_n * gemm_n}) {{
    total=total+ba.get(c,i);
}}
e_sc(total/100.0);
""", None),
        ("gemm64_fast", fill_gemm + f"""
for r in range(0,{gemm_reps}) {{
    let rc=ba.gemm_fast(1.0,a,b,0.0,c,{gemm_n},{gemm_n},
        {gemm_n},{gemm_n},{gemm_n},{gemm_n});
    if rc!=0 {{print("rc");}}
}}
let total=0.0;
for i in range(0,{gemm_n * gemm_n}) {{
    total=total+ba.get(c,i);
}}
e_sc(total/100.0);
""", None),
    ]
    # gemm checksum oracle (exact fractions via fsum).
    a = [[(((i * gemm_n + t) % 13) - 6) / 8
          for t in range(gemm_n)] for i in range(gemm_n)]
    b = [[(((t * gemm_n + j) % 11) - 5) / 4
          for j in range(gemm_n)] for t in range(gemm_n)]
    gemm_sum = math.fsum(a[i][t] * b[t][j]
                         for i in range(gemm_n)
                         for j in range(gemm_n)
                         for t in range(gemm_n)) / 100
    programs[4] = (programs[4][0], programs[4][1], gemm_sum)
    programs[5] = (programs[5][0], programs[5][1], gemm_sum)
    print("blas microbenchmark (median of 3 whole-process "
          "runs, fill+startup included, not a gate):")
    for name, code, want in programs:
        exe = h.build(f"bench_{name}", BLAS_HEADER + code)
        if exe is None:
            continue
        times = []
        for _ in range(3):
            start = time.perf_counter()
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=600,
                               cwd=h.tmp, env=build_env())
            times.append(time.perf_counter() - start)
            lines = q.stdout.splitlines()
            ok = q.returncode == 0 and len(lines) == 1 \
                and abs(int(lines[0]) / 1e9 - want) \
                <= max(1e-6, abs(want) * 1e-9)
            check(f"bench {name} checksum", ok,
                  f"rc={q.returncode} out={lines} want {want}")
        times.sort()
        print(f"  {name}: {times[1] * 1000:.1f} ms median "
              f"({times[0] * 1000:.1f}..{times[2] * 1000:.1f})")



def _blas_all(h):
    test_blas(h)
    test_blas_bench(h)


if __name__ == "__main__":
    sys.exit(common.run_suite(
        "blas", [("blas", _blas_all)]))
