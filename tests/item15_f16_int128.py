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

def f32(v):
    try:
        return struct.unpack("<f", struct.pack("<f", v))[0]
    except OverflowError:
        return math.copysign(float("inf"), v)


def lit(v):
    if math.isnan(v):
        return "(0.0/0.0)"
    if math.isinf(v):
        return "(1.0/0.0)" if v > 0 else "(-1.0/0.0)"
    return repr(v)


def lit32(v):
    if math.isnan(v):
        return "(0.0f/0.0f)"
    if math.isinf(v):
        return "(1.0f/0.0f)" if v > 0 else "(-1.0f/0.0f)"
    return repr(f32(v)) + "f"


# ---------------------------------------------------------------- f16
def f16_oracle(v):
    """struct 'e' with IEEE overflow-to-infinity."""
    try:
        return struct.unpack("<H", struct.pack("<e", v))[0]
    except OverflowError:
        return (0x8000 if v < 0 else 0) | 0x7C00


def f16_is_nan(h):
    return (h & 0x7C00) == 0x7C00 and (h & 0x3FF) != 0


def test_f16(h):
    # Exhaustive roundtrip + classify census inside Nox.
    code = """
import "std/f16.nx";
let bad32:long long=0;
let bad64:long long=0;
let counts:long long[5]=[0,0,0,0,0];
for i in range(0,65536) {
    let u=(unsigned int)i;
    if f32_to_f16(f16_to_f32(u))!=u {bad32=bad32+1;}
    if f64_to_f16(f16_to_f64(u))!=u {bad64=bad64+1;}
    let c=f16_classify(u);
    counts[c]=counts[c]+1;
}
print(bad32);print(bad64);
for i in range(0,5) {print(counts[i]);}
"""
    want_counts = [0] * 5
    for i in range(65536):
        exp, frac = (i >> 10) & 31, i & 1023
        cls = 3 if exp == 31 and frac == 0 else \
            4 if exp == 31 else \
            0 if exp == 0 and frac == 0 else \
            1 if exp == 0 else 2
        want_counts[cls] += 1
    h.expect_lines("f16_exhaustive", code,
                   ["0", "0"] + [str(c) for c in want_counts])
    diff_cases["f16"] += 65536 * 2 + 5

    # Edge patterns, both narrowing widths, printed exactly.
    f32_patterns = [
        0x00000000, 0x80000000, 0x3F800000, 0xBF800000,
        0x7F800000, 0xFF800000, 0x7FC00000, 0xFFC12345,
        0x7F800001, 0x00000001, 0x007FFFFF, 0x00800000,
        0x477FE000, 0x477FF000, 0x47800000, 0xC77FF000,
        0x387FFFFF, 0x38800000, 0x33000000, 0x32FFFFFF,
        0x33800000, 0x34000000, 0x35555555, 0x3DCCCCCD,
        0x4EFFFFFF, 0x7F7FFFFF, 0xFF7FFFFF, 0x358637BD,
        0x3C001000, 0x3C002000, 0x3C003000, 0x3C004000,
    ]
    f64_values = [
        0.0, -0.0, 1.0, -1.5, 65504.0, 65519.0, 65520.0,
        -65520.0, 65536.0, 1e30, -1e30, 6.103515625e-05,
        6.097555160522461e-05, 5.960464477539063e-08,
        2.9802322387695312e-08, 2.980232238769531e-08,
        1.5e-08, 0.1, 1 / 3, math.pi, 2048.0, 2049.0,
        0.00006097555160522461, 5e-324, -5e-324, 1e-320,
        float("inf"), float("-inf"),
    ]
    lines = ['import "std/f16.nx";']
    expected = []
    for p in f32_patterns:
        lines.append(
            f"print(f32_bits_to_f16((unsigned int){p}));")
        v = struct.unpack("<f", struct.pack("<I", p))[0]
        if math.isnan(v):
            # Documented payload rule, exact.
            payload = (p & 0x7FFFFF) >> 13
            if payload == 0:
                payload = 0x200
            want = ((p >> 16) & 0x8000) | 0x7C00 | payload
            # struct agrees on class and sign.
            oracle = f16_oracle(v)
            check(f"f16 nan class/sign {p:#x}",
                  f16_is_nan(oracle)
                  and (oracle & 0x8000) == (want & 0x8000),
                  f"oracle {oracle:#x} want {want:#x}")
        else:
            want = f16_oracle(v)
        expected.append(str(want))
    for v in f64_values:
        lines.append(f"print(f64_to_f16({lit(v)}));")
        expected.append(str(f16_oracle(v)))
    # Widening spot values as scaled integers.
    for enc in (0, 0x8000, 1, 0x3FF, 0x400, 0x3C00, 0x7BFF,
                0xFBFF, 0x3555):
        lines.append(
            f"print((long long)(f16_to_f64({enc})"
            f"*1000000000.0));")
        v = struct.unpack("<e", struct.pack("<H", enc))[0]
        expected.append(str(int(v * 1e9)))
    h.expect_lines("f16_edges", "\n".join(lines) + "\n",
                   expected)
    diff_cases["f16"] += len(expected)

    # Seeded random bit patterns: Nox LCG + checksum, Python
    # replicates the LCG and the oracle per pattern.
    n_rand = 200000
    code = f"""
import "std/f16.nx";
let state:unsigned int=305419896;
let sum:unsigned long long=0;
for i in range(0,{n_rand}) {{
    state=wrapping_add(wrapping_mul(state,1664525),1013904223);
    let enc=f32_bits_to_f16(state);
    sum=wrapping_add(wrapping_mul(sum,31),
        (unsigned long long)enc);
}}
print(sum);
let state64:unsigned long long=88172645463325252;
let sum64:unsigned long long=0;
for i in range(0,{n_rand}) {{
    state64=wrapping_add(
        wrapping_mul(state64,6364136223846793005),
        1442695040888963407);
    let enc=f64_bits_to_f16(state64);
    sum64=wrapping_add(wrapping_mul(sum64,31),
        (unsigned long long)enc);
}}
print(sum64);
"""
    mask32, mask64 = (1 << 32) - 1, (1 << 64) - 1
    state, total = 305419896, 0
    for _ in range(n_rand):
        state = (state * 1664525 + 1013904223) & mask32
        v = struct.unpack("<f", struct.pack("<I", state))[0]
        if math.isnan(v):
            payload = (state & 0x7FFFFF) >> 13 or 0x200
            enc = ((state >> 16) & 0x8000) | 0x7C00 | payload
        else:
            enc = f16_oracle(v)
        total = (total * 31 + enc) & mask64
    state64, total64 = 88172645463325252, 0
    for _ in range(n_rand):
        state64 = (state64 * 6364136223846793005
                   + 1442695040888963407) & mask64
        v = struct.unpack("<d", struct.pack("<Q", state64))[0]
        if math.isnan(v):
            payload = (state64 & ((1 << 52) - 1)) >> 42 or 0x200
            enc = ((state64 >> 48) & 0x8000) | 0x7C00 | payload
        else:
            enc = f16_oracle(v)
        total64 = (total64 * 31 + enc) & mask64
    h.expect_lines("f16_random", code, [str(total),
                                        str(total64)])
    diff_cases["f16"] += 2 * n_rand

    # Arithmetic + comparisons on edge/random encodings.
    rng = random.Random(20261228)
    encs = [0, 0x8000, 1, 0x8001, 0x3FF, 0x400, 0x3C00,
            0xBC00, 0x4000, 0x7BFF, 0xFBFF, 0x7C00, 0xFC00,
            0x7E00, 0x3555, 0x2E66]
    encs += [rng.randrange(65536) for _ in range(48)]
    pairs = [(encs[i], encs[(i * 7 + 3) % len(encs)])
             for i in range(len(encs))]
    lines = ['import "std/f16.nx";']
    expected = []

    def enc_value(e):
        return struct.unpack("<e", struct.pack("<H", e))[0]

    def arith_want(op, a, b):
        x, y = enc_value(a), enc_value(b)
        try:
            if op == "add":
                r = x + y
            elif op == "sub":
                r = x - y
            elif op == "mul":
                r = x * y
            else:
                if y == 0:
                    if x == 0 or math.isnan(x):
                        r = float("nan")
                    else:
                        r = math.copysign(
                            float("inf"),
                            math.copysign(1, x)
                            * math.copysign(1, y))
                else:
                    r = x / y
        except OverflowError:
            r = float("inf")
        if math.isnan(r):
            return None  # compare class only, via marker
        return f16_oracle(r)

    for a, b in pairs:
        for op in ("add", "sub", "mul", "div"):
            lines.append(f"print(f16_{op}({a},{b}));")
            want = arith_want(op, a, b)
            expected.append(("nan",) if want is None
                            else str(want))
        lines.append(f"print(f16_compare({a},{b}));")
        x, y = enc_value(a), enc_value(b)
        if math.isnan(x) or math.isnan(y):
            expected.append("2")
        else:
            expected.append(str((x > y) - (x < y)))
        lines.append(f"print(f16_neg({a}));")
        expected.append(str(a ^ 0x8000))
        lines.append(f"print(f16_abs({a}));")
        expected.append(str(a & 0x7FFF))
    got = h.run("f16_arith", "\n".join(lines) + "\n")
    check("f16_arith trace length", len(got) == len(expected),
          f"got {len(got)} want {len(expected)}")
    bad = 0
    for g, w in zip(got, expected):
        if isinstance(w, tuple):
            if not f16_is_nan(int(g)):
                bad += 1
        elif g != w:
            bad += 1
    check("f16_arith values", bad == 0, f"{bad} mismatches")
    diff_cases["f16"] += len(expected)

    # Checked contract: out-of-range encoding panics.
    h.run("f16_trap",
          'import "std/f16.nx";\nprint(f16_to_f32(65536));\n',
          expect_rc=101)


# ---------------------------------------------------------------- int128
U128_MAX = (1 << 128) - 1
I128_MAX = (1 << 127) - 1
I128_MIN = -(1 << 127)

INT128_HEADER = """
import "std/int128.nx";
function u_of(text:string):U128 {
    let r=u128_from_string(text);
    return r.unwrap();
}
function i_of(text:string):I128 {
    let r=i128_from_string(text);
    return r.unwrap();
}
function e_u(r:Result<U128,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {let s=u128_to_string(r.unwrap());print(s.to_string());}
}
function e_i(r:Result<I128,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {let s=i128_to_string(r.unwrap());print(s.to_string());}
}
function e_ll(r:Result<long long,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {print(r.unwrap());}
}
function e_ull(r:Result<unsigned long long,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {print(r.unwrap());}
}
function p_u(v:U128):void {
    let s=u128_to_string(v);print(s.to_string());
}
function p_i(v:I128):void {
    let s=i128_to_string(v);print(s.to_string());
}
function p_uh(v:U128):void {
    let s=u128_to_hex_string(v);print(s.to_string());
}
function p_ih(v:I128):void {
    let s=i128_to_hex_string(v);print(s.to_string());
}
"""


def trunc_divmod(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q, a - q * b


def test_int128(h):
    rng = random.Random(20261228)
    u_edges = [0, 1, 2, 10, 2**32 - 1, 2**32, 2**64 - 1,
               2**64, 2**64 + 1, 2**127 - 1, 2**127,
               U128_MAX - 1, U128_MAX, 10**38, 3**80]
    i_edges = [0, 1, -1, 2, -2, 2**63 - 1, -(2**63),
               2**64, -(2**64), I128_MAX, I128_MIN,
               I128_MIN + 1, I128_MAX - 1, -(10**38)]
    lines = [INT128_HEADER]
    expected = []

    def emit(code, want_lines):
        lines.append(code)
        if isinstance(want_lines, list):
            expected.extend(want_lines)
        else:
            expected.append(want_lines)

    def want_u(value, lo=0, hi=U128_MAX):
        if lo <= value <= hi:
            return str(value)
        return ["err", "1"]

    def want_i(value):
        return want_u(value, I128_MIN, I128_MAX)

    # Pairwise edge arithmetic (selected pairs to bound size).
    u_pairs = [(u_edges[i], u_edges[(i * 5 + 3) % len(u_edges)])
               for i in range(len(u_edges))]
    u_pairs += [(rng.getrandbits(rng.choice([8, 32, 64, 96, 128])),
                 rng.getrandbits(rng.choice([8, 32, 64, 96, 128])))
                for _ in range(120)]
    for a, b in u_pairs:
        emit(f'e_u(u128_add_checked(u_of("{a}"),u_of("{b}")));',
             want_u(a + b))
        emit(f'e_u(u128_sub_checked(u_of("{a}"),u_of("{b}")));',
             want_u(a - b))
        emit(f'e_u(u128_mul_checked(u_of("{a}"),u_of("{b}")));',
             want_u(a * b))
        if b == 0:
            emit(f'e_u(u128_div_checked(u_of("{a}"),u_of("{b}")));',
                 ["err", "2"])
            emit(f'e_u(u128_rem_checked(u_of("{a}"),u_of("{b}")));',
                 ["err", "2"])
        else:
            emit(f'e_u(u128_div_checked(u_of("{a}"),u_of("{b}")));',
                 str(a // b))
            emit(f'e_u(u128_rem_checked(u_of("{a}"),u_of("{b}")));',
                 str(a % b))
        emit(f'print(u128_cmp(u_of("{a}"),u_of("{b}")));',
             str((a > b) - (a < b)))
        emit(f'p_u(u128_wrapping_add(u_of("{a}"),u_of("{b}")));',
             str((a + b) & U128_MAX))
        emit(f'p_u(u128_wrapping_mul(u_of("{a}"),u_of("{b}")));',
             str((a * b) & U128_MAX))
        emit(f'p_u(u128_and(u_of("{a}"),u_of("{b}")));',
             str(a & b))
        emit(f'p_u(u128_xor(u_of("{a}"),u_of("{b}")));',
             str(a ^ b))
    i_pairs = [(i_edges[i], i_edges[(i * 5 + 2) % len(i_edges)])
               for i in range(len(i_edges))]
    for _ in range(120):
        def rand_i():
            bits = rng.choice([8, 32, 64, 96, 127])
            v = rng.getrandbits(bits)
            return -v if rng.random() < 0.5 else v
        i_pairs.append((rand_i(), rand_i()))
    for a, b in i_pairs:
        emit(f'e_i(i128_add_checked(i_of("{a}"),i_of("{b}")));',
             want_i(a + b))
        emit(f'e_i(i128_sub_checked(i_of("{a}"),i_of("{b}")));',
             want_i(a - b))
        emit(f'e_i(i128_mul_checked(i_of("{a}"),i_of("{b}")));',
             want_i(a * b))
        if b == 0:
            emit(f'e_i(i128_div_checked(i_of("{a}"),i_of("{b}")));',
                 ["err", "2"])
            emit(f'e_i(i128_rem_checked(i_of("{a}"),i_of("{b}")));',
                 ["err", "2"])
        else:
            q, r = trunc_divmod(a, b)
            emit(f'e_i(i128_div_checked(i_of("{a}"),i_of("{b}")));',
                 want_i(q))
            emit(f'e_i(i128_rem_checked(i_of("{a}"),i_of("{b}")));',
                 want_i(r))
        emit(f'print(i128_cmp(i_of("{a}"),i_of("{b}")));',
             str((a > b) - (a < b)))
        emit(f'p_i(i128_wrapping_sub(i_of("{a}"),i_of("{b}")));',
             str(((a - b - I128_MIN) & U128_MAX) + I128_MIN))
    # Shifts, including count edges and discarded-bit overflow.
    for a in [0, 1, 3, 2**64, 2**127, U128_MAX, 0xDEADBEEF]:
        for n in [0, 1, 31, 63, 64, 65, 127, 128, -1]:
            if n < 0 or n > 127:
                want = ["err", "3"]
            elif a << n > U128_MAX:
                want = ["err", "1"]
            else:
                want = str(a << n)
            emit(f'e_u(u128_shl_checked(u_of("{a}"),{n}));', want)
            want_r = ["err", "3"] if n < 0 or n > 127 \
                else str(a >> n)
            emit(f'e_u(u128_shr_checked(u_of("{a}"),{n}));',
                 want_r)
            emit(f'p_u(u128_wrapping_shl(u_of("{a}"),{n}));',
                 str((a << (n & 127)) & U128_MAX))
    for a in [0, 1, -1, -8, I128_MIN, I128_MAX, -2**100]:
        for n in [0, 1, 63, 64, 127, 128]:
            if n > 127:
                want = ["err", "3"]
            elif not (I128_MIN <= (a << n) <= I128_MAX):
                want = ["err", "1"]
            else:
                want = str(a << n)
            emit(f'e_i(i128_shl_checked(i_of("{a}"),{n}));', want)
            want_r = ["err", "3"] if n > 127 else str(a >> n)
            emit(f'e_i(i128_shr_checked(i_of("{a}"),{n}));',
                 want_r)
    # Neg/abs, pow, gcd.
    for a in i_edges:
        emit(f'e_i(i128_neg_checked(i_of("{a}")));', want_i(-a))
        emit(f'e_i(i128_abs_checked(i_of("{a}")));',
             want_i(abs(a)))
    emit('e_u(u128_neg_checked(u_of("0")));', "0")
    emit('e_u(u128_neg_checked(u_of("1")));', ["err", "1"])
    for base, exp in [(0, 0), (0, 5), (1, 1000), (2, 127),
                      (2, 128), (10, 38), (10, 39), (3, 80),
                      (U128_MAX, 1), (U128_MAX, 2)]:
        emit(f'e_u(u128_pow_checked(u_of("{base}"),{exp}));',
             want_u(base ** exp))
    emit('e_u(u128_pow_checked(u_of("2"),-1));', ["err", "3"])
    for base, exp in [(-2, 127), (-2, 126), (2, 126), (-3, 81)]:
        emit(f'e_i(i128_pow_checked(i_of("{base}"),{exp}));',
             want_i(base ** exp))
    import math as _math
    for a, b in [(0, 0), (0, 5), (12, 18), (2**100, 2**64),
                 (U128_MAX, 3**40), (10**38, 999999937)]:
        emit(f'p_u(u128_gcd(u_of("{a}"),u_of("{b}")));',
             str(_math.gcd(a, b)))
    # Casts.
    for a in u_edges:
        emit(f'e_ull(u128_to_u64_checked(u_of("{a}")));',
             str(a) if a < 2**64 else ["err", "1"])
        emit(f'e_ll(u128_to_i64_checked(u_of("{a}")));',
             str(a) if a < 2**63 else ["err", "1"])
        emit(f'e_i(u128_to_i128_checked(u_of("{a}")));',
             want_i(a))
    for a in i_edges:
        emit(f'e_ll(i128_to_i64_checked(i_of("{a}")));',
             str(a) if -(2**63) <= a < 2**63 else ["err", "1"])
        emit(f'e_ull(i128_to_u64_checked(i_of("{a}")));',
             str(a) if 0 <= a < 2**64 else ["err", "1"])
        emit(f'e_u(i128_to_u128_checked(i_of("{a}")));',
             str(a) if a >= 0 else ["err", "1"])
    for v in [0, 1, -1, 2**63 - 1, -(2**63), -123456789]:
        emit(f"p_i(i128_from_i64({v}));", str(v))
    # Bit counts.
    for a in u_edges + [0x80000000000000000000000000000000]:
        emit(f'print(u128_popcount(u_of("{a}")));',
             str(bin(a).count("1")))
        emit(f'print(u128_leading_zeros(u_of("{a}")));',
             str(128 - a.bit_length()))
        tz = 128 if a == 0 else (a & -a).bit_length() - 1
        emit(f'print(u128_trailing_zeros(u_of("{a}")));',
             str(tz))
    # Hex roundtrip + parse.
    for a in u_edges:
        emit(f'p_uh(u_of("{a}"));', format(a, "x"))
        emit(f'e_u(u128_from_hex_string("{a:x}"));', str(a))
        emit(f'e_u(u128_from_hex_string("0X{a:X}"));', str(a))
    for a in i_edges:
        emit(f'p_ih(i_of("{a}"));',
             ("-" if a < 0 else "") + format(abs(a), "x"))
        emit(f'e_i(i128_from_hex_string("'
             f'{"-" if a < 0 else ""}{abs(a):x}"));', str(a))
    # Parse errors and overflow, exact codes.
    parse_cases = [
        ('e_u(u128_from_string(""));', ["err", "4"]),
        ('e_u(u128_from_string("+"));', ["err", "4"]),
        ('e_u(u128_from_string("-1"));', ["err", "4"]),
        ('e_u(u128_from_string(" 12"));', ["err", "4"]),
        ('e_u(u128_from_string("12 "));', ["err", "4"]),
        ('e_u(u128_from_string("1_000"));', ["err", "4"]),
        ('e_u(u128_from_string("12a"));', ["err", "4"]),
        ('e_u(u128_from_string("+42"));', "42"),
        ('e_u(u128_from_string("00042"));', "42"),
        (f'e_u(u128_from_string("{U128_MAX + 1}"));',
         ["err", "5"]),
        (f'e_u(u128_from_string("{U128_MAX}0"));', ["err", "5"]),
        ('e_i(i128_from_string("-"));', ["err", "4"]),
        ('e_i(i128_from_string("+-1"));', ["err", "4"]),
        (f'e_i(i128_from_string("{I128_MAX + 1}"));',
         ["err", "5"]),
        (f'e_i(i128_from_string("{I128_MIN - 1}"));',
         ["err", "5"]),
        ('e_u(u128_from_hex_string(""));', ["err", "4"]),
        ('e_u(u128_from_hex_string("0x"));', ["err", "4"]),
        ('e_u(u128_from_hex_string("0xzz"));', ["err", "4"]),
        ('e_u(u128_from_hex_string("-1"));', ["err", "4"]),
        ('e_u(u128_from_hex_string("'
         + "f" * 33 + '"));', ["err", "5"]),
        ('e_i(i128_from_hex_string("-80000000000000000000000000000000"));',
         str(I128_MIN)),
        ('e_i(i128_from_hex_string("80000000000000000000000000000000"));',
         ["err", "5"]),
    ]
    for code, want in parse_cases:
        emit(code, want)
    # Decimal string roundtrip on random values.
    for _ in range(60):
        a = rng.getrandbits(128)
        emit(f'p_u(u_of("{a}"));', str(a))
        b = rng.getrandbits(127)
        if rng.random() < 0.5:
            b = -b
        emit(f'p_i(i_of("{b}"));', str(b))
    h.expect_lines("int128_diff", "\n".join(lines) + "\n",
                   expected)
    diff_cases["int128"] += len(expected)


# ---------------------------------------------------------------- binfmt

if __name__ == "__main__":
    sys.exit(common.run_suite(
        "f16_int128",
        [("f16", test_f16), ("int128", test_int128)]))
