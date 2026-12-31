// SPDX-License-Identifier: MIT
// Bundled armv7 compiler-rt helpers (0.88), original software
// implementations of the AEABI runtime routines clang emits for
// 64-bit division and double conversions on armv7 hard-float.
// No division or conversion operators are used, so nothing here
// recurses into itself.
typedef unsigned int u32;
typedef int i32;
typedef unsigned long long u64;
typedef long long i64;

static u64 udivmod64(u64 n, u64 d, u64 *rem) {
    u64 q = 0, r = 0;
    if (d == 0) { *rem = n; return ~0ULL; }
    for (int i = 63; i >= 0; i--) {
        r = (r << 1) | ((n >> i) & 1ULL);
        if (r >= d) { r -= d; q |= 1ULL << i; }
    }
    *rem = r;
    return q;
}
typedef struct { u64 quot, rem; } udivmod_result;
typedef struct { i64 quot, rem; } idivmod_result;
udivmod_result __aeabi_uldivmod(u64 n, u64 d) {
    udivmod_result out;
    out.quot = udivmod64(n, d, &out.rem);
    return out;
}
idivmod_result __aeabi_ldivmod(i64 n, i64 d) {
    idivmod_result out;
    u64 un = n < 0 ? (u64)(-n) : (u64)n;
    u64 ud = d < 0 ? (u64)(-d) : (u64)d;
    u64 r;
    u64 q = udivmod64(un, ud, &r);
    out.quot = (n < 0) != (d < 0) ? -(i64)q : (i64)q;
    out.rem = n < 0 ? -(i64)r : (i64)r;
    return out;
}
typedef struct { u32 quot, rem; } uidivmod_result;
typedef struct { i32 quot, rem; } idivmod32_result;
uidivmod_result __aeabi_uidivmod(u32 n, u32 d) {
    uidivmod_result out;
    u64 r;
    out.quot = (u32)udivmod64(n, d, &r);
    out.rem = (u32)r;
    return out;
}
idivmod32_result __aeabi_idivmod(i32 n, i32 d) {
    idivmod32_result out;
    u64 r;
    u32 un = n < 0 ? (u32)(-n) : (u32)n;
    u32 ud = d < 0 ? (u32)(-d) : (u32)d;
    u32 q = (u32)udivmod64(un, ud, &r);
    out.quot = (n < 0) != (d < 0) ? -(i32)q : (i32)q;
    out.rem = n < 0 ? -(i32)r : (i32)r;
    return out;
}
u32 __aeabi_uidiv(u32 n, u32 d) { return __aeabi_uidivmod(n, d).quot; }
i32 __aeabi_idiv(i32 n, i32 d) { return __aeabi_idivmod(n, d).quot; }

// double <-> 64-bit integer, IEEE-754 binary64 bit manipulation.
typedef union { double d; u64 u; } dbits;
double __aeabi_ul2d(u64 v) {
    if (v == 0) return 0.0;
    int shift = 0;
    u64 t = v;
    while (t > 1) { t >>= 1; shift++; }
    // value = mantissa * 2^(shift-52), mantissa 53 bits
    u64 mant;
    if (shift > 52) {
        u64 rem_mask = (1ULL << (shift - 52)) - 1;
        u64 rem = v & rem_mask;
        mant = v >> (shift - 52);
        u64 half = 1ULL << (shift - 53);
        if (rem > half || (rem == half && (mant & 1))) {
            mant++;
            if (mant >> 53) { mant >>= 1; shift++; }
        }
    } else {
        mant = v << (52 - shift);
    }
    dbits out;
    out.u = ((u64)(shift + 1023) << 52) | (mant & ((1ULL << 52) - 1));
    return out.d;
}
double __aeabi_l2d(i64 v) {
    if (v < 0) {
        dbits out;
        out.d = __aeabi_ul2d((u64)(-v));
        out.u |= 1ULL << 63;
        return out.d;
    }
    return __aeabi_ul2d((u64)v);
}
u64 __aeabi_d2ulz(double v) {
    dbits in;
    in.d = v;
    int exp = (int)((in.u >> 52) & 0x7ff) - 1023;
    if (exp < 0 || (in.u >> 63)) return 0;
    if (exp >= 64) return ~0ULL;
    u64 mant = (in.u & ((1ULL << 52) - 1)) | (1ULL << 52);
    if (exp > 52) return mant << (exp - 52);
    return mant >> (52 - exp);
}
i64 __aeabi_d2lz(double v) {
    dbits in;
    in.d = v;
    if (in.u >> 63) {
        dbits pos;
        pos.u = in.u & ~(1ULL << 63);
        u64 mag = __aeabi_d2ulz(pos.d);
        if (mag >= (1ULL << 63)) return (-9223372036854775807LL - 1);
        return -(i64)mag;
    }
    u64 mag = __aeabi_d2ulz(v);
    if (mag > 9223372036854775807ULL) return 9223372036854775807LL;
    return (i64)mag;
}
float __aeabi_ul2f(u64 v) {
    // via double (exact enough for float rounding in practice:
    // double has 53 bits, float needs 24; double rounding is
    // possible in rare halfway cases, labelled in libc/README).
    return (float)__aeabi_ul2d(v);
}
float __aeabi_l2f(i64 v) { return (float)__aeabi_l2d(v); }
u64 __aeabi_f2ulz(float v) { return __aeabi_d2ulz((double)v); }
i64 __aeabi_f2lz(float v) { return __aeabi_d2lz((double)v); }

// Unwind personality stubs: Nox programs do not throw; these
// exist so .ARM.exidx references link. Returning _URC_FAILURE
// (9) is the documented "cannot unwind" result.
int __aeabi_unwind_cpp_pr0(void) { return 9; }
int __aeabi_unwind_cpp_pr1(void) { return 9; }
int __aeabi_unwind_cpp_pr2(void) { return 9; }
