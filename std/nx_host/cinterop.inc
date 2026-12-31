// SPDX-License-Identifier: MIT
/* Remaining-C seam (0.101): C varargs both directions,
   checkpoint (setjmp/longjmp equivalent), POSIX signals.
   Included after common.inc on every platform; signal group
   is POSIX-only and returns -ENOSYS on Windows (labelled in
   STDLIB.md/CINTEROP.md). All entry points validate counts,
   kinds and signal numbers; stale/invalid use returns a
   negative errno, never UB. */
#include <setjmp.h>
#include <stdarg.h>
#include <stdio.h>
#ifndef _WIN32
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <unistd.h>
#endif

/* ---- varargs: Nox -> C (printf family) ----
   Arguments are staged with kinds i=long long, d=double,
   s=const char*. The dispatch below makes a real C variadic
   call for every kind pattern up to 4 arguments; more than
   4 returns -E2BIG (documented limit, no libffi dependency).
   The format string is validated against the staged
   argument kinds before the call (va_format_ok below):
   a mismatch returns -EINVAL instead of printf UB.
   Only the documented conversions are accepted, which
   is the labelled restriction (see CINTEROP.md).
   nx2_cformat writes the result to the out buffer. */
enum { VA_MAX = 16 };
typedef struct { long long i; double d; const char *s; } VaArg;
static _Thread_local VaArg va_stage[VA_MAX];
static _Thread_local char va_kinds[VA_MAX + 1];
static _Thread_local int va_count;
int nx2_va_clear(void) { va_count = 0; va_kinds[0] = 0; return 0; }
static int va_push(char kind, VaArg value) {
    if (va_count >= VA_MAX) return -E2BIG;
    va_stage[va_count] = value;
    va_kinds[va_count] = kind;
    va_count++;
    va_kinds[va_count] = 0;
    return va_count;
}
int nx2_va_push_int(long long v) {
    VaArg a; a.i = v; a.d = 0; a.s = NULL; return va_push('i', a);
}
int nx2_va_push_double(double v) {
    VaArg a; a.i = 0; a.d = v; a.s = NULL; return va_push('d', a);
}
int nx2_va_push_string(const char *v) {
    VaArg a; a.i = 0; a.d = 0; a.s = v ? v : "(null)";
    return va_push('s', a);
}
/* Format validation (item 5 unsafe audit): the staged
   kinds are known, so a conversion that does not match
   the next staged argument is rejected with -EINVAL
   instead of invoking printf UB from safe Nox code.
   Accepted: %% and, per staged argument in order,
   %lld-family integer conversions (ll length required;
   staged ints are long long), %f/%e/%g/%a-family double
   conversions (optional l), and %s. Flags and numeric
   width/precision are allowed; '*' width, positional
   arguments, %n, %c, %p and every other conversion are
   rejected. Extra staged arguments are allowed (C
   ignores them); missing arguments are not. */
static int va_format_ok(const char *fmt) {
    int arg = 0;
    for (const char *p = fmt; *p; p++) {
        if (*p != '%') continue;
        p++;
        if (*p == '%') continue;
        if (!*p) return 0;
        while (*p && strchr("-+ #0'", *p)) p++;
        while (*p >= '0' && *p <= '9') p++;
        if (*p == '.') {
            p++;
            while (*p >= '0' && *p <= '9') p++;
        }
        int longs = 0;
        while (*p == 'l') { longs++; p++; }
        char want;
        switch (*p) {
        case 'd': case 'i': case 'u': case 'x': case 'X':
        case 'o':
            if (longs != 2) return 0;
            want = 'i'; break;
        case 'f': case 'F': case 'e': case 'E': case 'g':
        case 'G': case 'a': case 'A':
            if (longs > 1) return 0;
            want = 'd'; break;
        case 's':
            if (longs != 0) return 0;
            want = 's'; break;
        default:
            return 0;
        }
        if (arg >= va_count || va_kinds[arg] != want)
            return 0;
        arg++;
    }
    return 1;
}
static int va_key(void) {
    int key = 0, place = 1;
    for (int j = 0; j < va_count; j++) {
        int digit = va_kinds[j] == 'i' ? 1 :
                    va_kinds[j] == 'd' ? 2 : 3;
        key += digit * place; place *= 4;
    }
    return key;
}
int nx2_cformat(const char *fmt) {
    if (!fmt) return -EINVAL;
    if (va_count > 4) return -E2BIG;
    if (!va_format_ok(fmt)) return -EINVAL;
    VaArg *a = va_stage;
    char buf[8192];
    int n;
    switch (va_key()) {
    case 0: n = snprintf(buf, sizeof(buf), fmt, (void*)0); break;
    case 1: n = snprintf(buf, sizeof(buf), fmt, a[0].i); break;
    case 2: n = snprintf(buf, sizeof(buf), fmt, a[0].d); break;
    case 3: n = snprintf(buf, sizeof(buf), fmt, a[0].s); break;
    case 5: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i); break;
    case 9: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d); break;
    case 13: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s); break;
    case 6: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i); break;
    case 10: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d); break;
    case 14: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s); break;
    case 7: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i); break;
    case 11: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d); break;
    case 15: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s); break;
    case 21: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].i); break;
    case 37: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].d); break;
    case 53: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].s); break;
    case 25: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].i); break;
    case 41: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].d); break;
    case 57: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].s); break;
    case 29: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].i); break;
    case 45: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].d); break;
    case 61: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].s); break;
    case 22: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].i); break;
    case 38: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].d); break;
    case 54: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].s); break;
    case 26: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].i); break;
    case 42: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].d); break;
    case 58: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].s); break;
    case 30: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].i); break;
    case 46: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].d); break;
    case 62: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].s); break;
    case 23: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].i); break;
    case 39: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].d); break;
    case 55: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].s); break;
    case 27: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].i); break;
    case 43: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].d); break;
    case 59: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].s); break;
    case 31: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].i); break;
    case 47: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].d); break;
    case 63: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].s); break;
    case 85: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].i, a[3].i); break;
    case 149: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].i, a[3].d); break;
    case 213: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].i, a[3].s); break;
    case 101: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].d, a[3].i); break;
    case 165: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].d, a[3].d); break;
    case 229: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].d, a[3].s); break;
    case 117: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].s, a[3].i); break;
    case 181: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].s, a[3].d); break;
    case 245: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].i, a[2].s, a[3].s); break;
    case 89: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].i, a[3].i); break;
    case 153: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].i, a[3].d); break;
    case 217: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].i, a[3].s); break;
    case 105: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].d, a[3].i); break;
    case 169: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].d, a[3].d); break;
    case 233: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].d, a[3].s); break;
    case 121: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].s, a[3].i); break;
    case 185: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].s, a[3].d); break;
    case 249: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].d, a[2].s, a[3].s); break;
    case 93: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].i, a[3].i); break;
    case 157: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].i, a[3].d); break;
    case 221: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].i, a[3].s); break;
    case 109: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].d, a[3].i); break;
    case 173: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].d, a[3].d); break;
    case 237: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].d, a[3].s); break;
    case 125: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].s, a[3].i); break;
    case 189: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].s, a[3].d); break;
    case 253: n = snprintf(buf, sizeof(buf), fmt, a[0].i, a[1].s, a[2].s, a[3].s); break;
    case 86: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].i, a[3].i); break;
    case 150: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].i, a[3].d); break;
    case 214: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].i, a[3].s); break;
    case 102: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].d, a[3].i); break;
    case 166: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].d, a[3].d); break;
    case 230: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].d, a[3].s); break;
    case 118: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].s, a[3].i); break;
    case 182: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].s, a[3].d); break;
    case 246: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].i, a[2].s, a[3].s); break;
    case 90: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].i, a[3].i); break;
    case 154: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].i, a[3].d); break;
    case 218: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].i, a[3].s); break;
    case 106: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].d, a[3].i); break;
    case 170: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].d, a[3].d); break;
    case 234: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].d, a[3].s); break;
    case 122: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].s, a[3].i); break;
    case 186: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].s, a[3].d); break;
    case 250: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].d, a[2].s, a[3].s); break;
    case 94: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].i, a[3].i); break;
    case 158: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].i, a[3].d); break;
    case 222: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].i, a[3].s); break;
    case 110: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].d, a[3].i); break;
    case 174: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].d, a[3].d); break;
    case 238: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].d, a[3].s); break;
    case 126: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].s, a[3].i); break;
    case 190: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].s, a[3].d); break;
    case 254: n = snprintf(buf, sizeof(buf), fmt, a[0].d, a[1].s, a[2].s, a[3].s); break;
    case 87: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].i, a[3].i); break;
    case 151: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].i, a[3].d); break;
    case 215: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].i, a[3].s); break;
    case 103: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].d, a[3].i); break;
    case 167: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].d, a[3].d); break;
    case 231: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].d, a[3].s); break;
    case 119: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].s, a[3].i); break;
    case 183: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].s, a[3].d); break;
    case 247: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].i, a[2].s, a[3].s); break;
    case 91: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].i, a[3].i); break;
    case 155: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].i, a[3].d); break;
    case 219: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].i, a[3].s); break;
    case 107: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].d, a[3].i); break;
    case 171: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].d, a[3].d); break;
    case 235: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].d, a[3].s); break;
    case 123: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].s, a[3].i); break;
    case 187: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].s, a[3].d); break;
    case 251: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].d, a[2].s, a[3].s); break;
    case 95: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].i, a[3].i); break;
    case 159: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].i, a[3].d); break;
    case 223: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].i, a[3].s); break;
    case 111: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].d, a[3].i); break;
    case 175: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].d, a[3].d); break;
    case 239: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].d, a[3].s); break;
    case 127: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].s, a[3].i); break;
    case 191: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].s, a[3].d); break;
    case 255: n = snprintf(buf, sizeof(buf), fmt, a[0].s, a[1].s, a[2].s, a[3].s); break;
    default: return -EINVAL;
    }
    if (n < 0) return -EIO;
    if (n >= (int)sizeof(buf)) return -E2BIG;
    return set_out(buf, (size_t)n);
}
int nx2_cprintf(const char *fmt) {
    if (!fmt) return -EINVAL;
    if (va_count > 4) return -E2BIG;
    if (!va_format_ok(fmt)) return -EINVAL;
    VaArg *a = va_stage;
    switch (va_key()) {
    case 0: return printf(fmt, (void*)0); break;
    case 1: return printf(fmt, a[0].i); break;
    case 2: return printf(fmt, a[0].d); break;
    case 3: return printf(fmt, a[0].s); break;
    case 5: return printf(fmt, a[0].i, a[1].i); break;
    case 9: return printf(fmt, a[0].i, a[1].d); break;
    case 13: return printf(fmt, a[0].i, a[1].s); break;
    case 6: return printf(fmt, a[0].d, a[1].i); break;
    case 10: return printf(fmt, a[0].d, a[1].d); break;
    case 14: return printf(fmt, a[0].d, a[1].s); break;
    case 7: return printf(fmt, a[0].s, a[1].i); break;
    case 11: return printf(fmt, a[0].s, a[1].d); break;
    case 15: return printf(fmt, a[0].s, a[1].s); break;
    case 21: return printf(fmt, a[0].i, a[1].i, a[2].i); break;
    case 37: return printf(fmt, a[0].i, a[1].i, a[2].d); break;
    case 53: return printf(fmt, a[0].i, a[1].i, a[2].s); break;
    case 25: return printf(fmt, a[0].i, a[1].d, a[2].i); break;
    case 41: return printf(fmt, a[0].i, a[1].d, a[2].d); break;
    case 57: return printf(fmt, a[0].i, a[1].d, a[2].s); break;
    case 29: return printf(fmt, a[0].i, a[1].s, a[2].i); break;
    case 45: return printf(fmt, a[0].i, a[1].s, a[2].d); break;
    case 61: return printf(fmt, a[0].i, a[1].s, a[2].s); break;
    case 22: return printf(fmt, a[0].d, a[1].i, a[2].i); break;
    case 38: return printf(fmt, a[0].d, a[1].i, a[2].d); break;
    case 54: return printf(fmt, a[0].d, a[1].i, a[2].s); break;
    case 26: return printf(fmt, a[0].d, a[1].d, a[2].i); break;
    case 42: return printf(fmt, a[0].d, a[1].d, a[2].d); break;
    case 58: return printf(fmt, a[0].d, a[1].d, a[2].s); break;
    case 30: return printf(fmt, a[0].d, a[1].s, a[2].i); break;
    case 46: return printf(fmt, a[0].d, a[1].s, a[2].d); break;
    case 62: return printf(fmt, a[0].d, a[1].s, a[2].s); break;
    case 23: return printf(fmt, a[0].s, a[1].i, a[2].i); break;
    case 39: return printf(fmt, a[0].s, a[1].i, a[2].d); break;
    case 55: return printf(fmt, a[0].s, a[1].i, a[2].s); break;
    case 27: return printf(fmt, a[0].s, a[1].d, a[2].i); break;
    case 43: return printf(fmt, a[0].s, a[1].d, a[2].d); break;
    case 59: return printf(fmt, a[0].s, a[1].d, a[2].s); break;
    case 31: return printf(fmt, a[0].s, a[1].s, a[2].i); break;
    case 47: return printf(fmt, a[0].s, a[1].s, a[2].d); break;
    case 63: return printf(fmt, a[0].s, a[1].s, a[2].s); break;
    case 85: return printf(fmt, a[0].i, a[1].i, a[2].i, a[3].i); break;
    case 149: return printf(fmt, a[0].i, a[1].i, a[2].i, a[3].d); break;
    case 213: return printf(fmt, a[0].i, a[1].i, a[2].i, a[3].s); break;
    case 101: return printf(fmt, a[0].i, a[1].i, a[2].d, a[3].i); break;
    case 165: return printf(fmt, a[0].i, a[1].i, a[2].d, a[3].d); break;
    case 229: return printf(fmt, a[0].i, a[1].i, a[2].d, a[3].s); break;
    case 117: return printf(fmt, a[0].i, a[1].i, a[2].s, a[3].i); break;
    case 181: return printf(fmt, a[0].i, a[1].i, a[2].s, a[3].d); break;
    case 245: return printf(fmt, a[0].i, a[1].i, a[2].s, a[3].s); break;
    case 89: return printf(fmt, a[0].i, a[1].d, a[2].i, a[3].i); break;
    case 153: return printf(fmt, a[0].i, a[1].d, a[2].i, a[3].d); break;
    case 217: return printf(fmt, a[0].i, a[1].d, a[2].i, a[3].s); break;
    case 105: return printf(fmt, a[0].i, a[1].d, a[2].d, a[3].i); break;
    case 169: return printf(fmt, a[0].i, a[1].d, a[2].d, a[3].d); break;
    case 233: return printf(fmt, a[0].i, a[1].d, a[2].d, a[3].s); break;
    case 121: return printf(fmt, a[0].i, a[1].d, a[2].s, a[3].i); break;
    case 185: return printf(fmt, a[0].i, a[1].d, a[2].s, a[3].d); break;
    case 249: return printf(fmt, a[0].i, a[1].d, a[2].s, a[3].s); break;
    case 93: return printf(fmt, a[0].i, a[1].s, a[2].i, a[3].i); break;
    case 157: return printf(fmt, a[0].i, a[1].s, a[2].i, a[3].d); break;
    case 221: return printf(fmt, a[0].i, a[1].s, a[2].i, a[3].s); break;
    case 109: return printf(fmt, a[0].i, a[1].s, a[2].d, a[3].i); break;
    case 173: return printf(fmt, a[0].i, a[1].s, a[2].d, a[3].d); break;
    case 237: return printf(fmt, a[0].i, a[1].s, a[2].d, a[3].s); break;
    case 125: return printf(fmt, a[0].i, a[1].s, a[2].s, a[3].i); break;
    case 189: return printf(fmt, a[0].i, a[1].s, a[2].s, a[3].d); break;
    case 253: return printf(fmt, a[0].i, a[1].s, a[2].s, a[3].s); break;
    case 86: return printf(fmt, a[0].d, a[1].i, a[2].i, a[3].i); break;
    case 150: return printf(fmt, a[0].d, a[1].i, a[2].i, a[3].d); break;
    case 214: return printf(fmt, a[0].d, a[1].i, a[2].i, a[3].s); break;
    case 102: return printf(fmt, a[0].d, a[1].i, a[2].d, a[3].i); break;
    case 166: return printf(fmt, a[0].d, a[1].i, a[2].d, a[3].d); break;
    case 230: return printf(fmt, a[0].d, a[1].i, a[2].d, a[3].s); break;
    case 118: return printf(fmt, a[0].d, a[1].i, a[2].s, a[3].i); break;
    case 182: return printf(fmt, a[0].d, a[1].i, a[2].s, a[3].d); break;
    case 246: return printf(fmt, a[0].d, a[1].i, a[2].s, a[3].s); break;
    case 90: return printf(fmt, a[0].d, a[1].d, a[2].i, a[3].i); break;
    case 154: return printf(fmt, a[0].d, a[1].d, a[2].i, a[3].d); break;
    case 218: return printf(fmt, a[0].d, a[1].d, a[2].i, a[3].s); break;
    case 106: return printf(fmt, a[0].d, a[1].d, a[2].d, a[3].i); break;
    case 170: return printf(fmt, a[0].d, a[1].d, a[2].d, a[3].d); break;
    case 234: return printf(fmt, a[0].d, a[1].d, a[2].d, a[3].s); break;
    case 122: return printf(fmt, a[0].d, a[1].d, a[2].s, a[3].i); break;
    case 186: return printf(fmt, a[0].d, a[1].d, a[2].s, a[3].d); break;
    case 250: return printf(fmt, a[0].d, a[1].d, a[2].s, a[3].s); break;
    case 94: return printf(fmt, a[0].d, a[1].s, a[2].i, a[3].i); break;
    case 158: return printf(fmt, a[0].d, a[1].s, a[2].i, a[3].d); break;
    case 222: return printf(fmt, a[0].d, a[1].s, a[2].i, a[3].s); break;
    case 110: return printf(fmt, a[0].d, a[1].s, a[2].d, a[3].i); break;
    case 174: return printf(fmt, a[0].d, a[1].s, a[2].d, a[3].d); break;
    case 238: return printf(fmt, a[0].d, a[1].s, a[2].d, a[3].s); break;
    case 126: return printf(fmt, a[0].d, a[1].s, a[2].s, a[3].i); break;
    case 190: return printf(fmt, a[0].d, a[1].s, a[2].s, a[3].d); break;
    case 254: return printf(fmt, a[0].d, a[1].s, a[2].s, a[3].s); break;
    case 87: return printf(fmt, a[0].s, a[1].i, a[2].i, a[3].i); break;
    case 151: return printf(fmt, a[0].s, a[1].i, a[2].i, a[3].d); break;
    case 215: return printf(fmt, a[0].s, a[1].i, a[2].i, a[3].s); break;
    case 103: return printf(fmt, a[0].s, a[1].i, a[2].d, a[3].i); break;
    case 167: return printf(fmt, a[0].s, a[1].i, a[2].d, a[3].d); break;
    case 231: return printf(fmt, a[0].s, a[1].i, a[2].d, a[3].s); break;
    case 119: return printf(fmt, a[0].s, a[1].i, a[2].s, a[3].i); break;
    case 183: return printf(fmt, a[0].s, a[1].i, a[2].s, a[3].d); break;
    case 247: return printf(fmt, a[0].s, a[1].i, a[2].s, a[3].s); break;
    case 91: return printf(fmt, a[0].s, a[1].d, a[2].i, a[3].i); break;
    case 155: return printf(fmt, a[0].s, a[1].d, a[2].i, a[3].d); break;
    case 219: return printf(fmt, a[0].s, a[1].d, a[2].i, a[3].s); break;
    case 107: return printf(fmt, a[0].s, a[1].d, a[2].d, a[3].i); break;
    case 171: return printf(fmt, a[0].s, a[1].d, a[2].d, a[3].d); break;
    case 235: return printf(fmt, a[0].s, a[1].d, a[2].d, a[3].s); break;
    case 123: return printf(fmt, a[0].s, a[1].d, a[2].s, a[3].i); break;
    case 187: return printf(fmt, a[0].s, a[1].d, a[2].s, a[3].d); break;
    case 251: return printf(fmt, a[0].s, a[1].d, a[2].s, a[3].s); break;
    case 95: return printf(fmt, a[0].s, a[1].s, a[2].i, a[3].i); break;
    case 159: return printf(fmt, a[0].s, a[1].s, a[2].i, a[3].d); break;
    case 223: return printf(fmt, a[0].s, a[1].s, a[2].i, a[3].s); break;
    case 111: return printf(fmt, a[0].s, a[1].s, a[2].d, a[3].i); break;
    case 175: return printf(fmt, a[0].s, a[1].s, a[2].d, a[3].d); break;
    case 239: return printf(fmt, a[0].s, a[1].s, a[2].d, a[3].s); break;
    case 127: return printf(fmt, a[0].s, a[1].s, a[2].s, a[3].i); break;
    case 191: return printf(fmt, a[0].s, a[1].s, a[2].s, a[3].d); break;
    case 255: return printf(fmt, a[0].s, a[1].s, a[2].s, a[3].s); break;
    default: return -EINVAL;
    }
}

/* ---- varargs: C -> Nox ----
   nx2_c_variadic is a real C variadic function. It parses
   the format conversions (%d/%i/%u/%x/%o/%c -> int,
   %ld/%lld and unsigned forms -> long long, %f/%e/%g ->
   double, %s -> string, %% literal; width/precision/flags
   skipped, %n and unknown conversions return -EINVAL
   before any callback), extracts up to VA_MAX values, then
   invokes the registered Nox callback with the count.
   Getters are valid only during the callback. */
typedef int (*VaCallback)(int count);
static _Thread_local VaCallback va_callback;
static _Thread_local VaArg va_in[VA_MAX];
static _Thread_local char va_in_kinds[VA_MAX + 1];
static _Thread_local int va_in_count;
static _Thread_local int va_in_active;
int nx2_va_register(VaCallback cb) {
    va_callback = cb; return cb ? 0 : -EINVAL;
}
long long nx2_va_get_int(int at) {
    return va_in_active && at >= 0 && at < va_in_count &&
           va_in_kinds[at] == 'i' ? va_in[at].i : 0;
}
double nx2_va_get_double(int at) {
    return va_in_active && at >= 0 && at < va_in_count &&
           va_in_kinds[at] == 'd' ? va_in[at].d : 0.0;
}
int nx2_va_get_string(int at) {
    if (!va_in_active || at < 0 || at >= va_in_count ||
        va_in_kinds[at] != 's') return -EINVAL;
    return set_out_text(va_in[at].s ? va_in[at].s : "(null)");
}
int nx2_va_kind(int at) {
    return va_in_active && at >= 0 && at < va_in_count
               ? va_in_kinds[at] : 0;
}
int nx2_c_variadic(const char *fmt, ...) {
    if (!fmt || !va_callback) return -EINVAL;
    va_list ap; va_start(ap, fmt);
    int count = 0; int bad = 0;
    for (const char *p = fmt; *p && !bad; p++) {
        if (*p != '%') continue;
        p++;
        if (*p == '%') continue;
        while (*p && strchr("-+ #0", *p)) p++;
        if (*p == '*') { (void)va_arg(ap, int); p++; }
        else while (*p >= '0' && *p <= '9') p++;
        if (*p == '.') {
            p++;
            if (*p == '*') { (void)va_arg(ap, int); p++; }
            else while (*p >= '0' && *p <= '9') p++;
        }
        int longs = 0;
        while (*p == 'l') { longs++; p++; }
        if (*p == 'h' || *p == 'z' || *p == 't' || *p == 'j')
            p++;
        if (count >= VA_MAX) { bad = 1; break; }
        switch (*p) {
        case 'd': case 'i':
            va_in[count].i = longs ? va_arg(ap, long long)
                                   : va_arg(ap, int);
            va_in_kinds[count++] = 'i'; break;
        case 'u': case 'x': case 'X': case 'o':
            va_in[count].i = (long long)(longs
                ? va_arg(ap, unsigned long long)
                : va_arg(ap, unsigned int));
            va_in_kinds[count++] = 'i'; break;
        case 'c':
            va_in[count].i = va_arg(ap, int);
            va_in_kinds[count++] = 'i'; break;
        case 'f': case 'e': case 'E': case 'g': case 'G':
            va_in[count].d = va_arg(ap, double);
            va_in_kinds[count++] = 'd'; break;
        case 's':
            va_in[count].s = va_arg(ap, const char *);
            va_in_kinds[count++] = 's'; break;
        case 'p':
            va_in[count].i =
                (long long)(uintptr_t)va_arg(ap, void *);
            va_in_kinds[count++] = 'i'; break;
        default: bad = 1; break;
        }
        if (!*p) bad = 1;
    }
    va_end(ap);
    if (bad) return -EINVAL;
    va_in_count = count; va_in_kinds[count] = 0;
    va_in_active = 1;
    int result = va_callback(count);
    va_in_active = 0; va_in_count = 0;
    return result;
}
/* Self-test entry: a genuine C variadic call into the
   registered Nox callback (used by tests/cinterop.py). */
int nx2_va_selftest(void) {
    return nx2_c_variadic("%lld %.1f %s %d", 42LL, 1.5,
                          "Nox", 7);
}

/* ---- checkpoint: setjmp/longjmp equivalent ----
   nx2_checkpoint(body) runs body(0); nx2_checkpoint_jump(c)
   with c != 0 unwinds to the innermost active checkpoint
   of the SAME owner, which returns c.  Owner containment
   (item 28-F, closing the cross-fiber half of the class-c
   checkpoint sites): checkpoint state is per owner, keyed
   by the current async task id inside a task and by OS
   thread outside one, instead of one _Thread_local stack
   shared by every fiber on a worker.  A jump from another
   fiber, another thread, or the same fiber after it
   migrated to another worker thread (glibc jmp_buf pointer
   mangling is per-thread, so that longjmp was UB) returns
   -EINVAL instead of jumping into a foreign stack; jumping
   with no active checkpoint or code 0 also returns
   -EINVAL.  Interleaved checkpoints of different fibers on
   one worker no longer share depth slots.  Cleanup
   (defer/destructors) inside the body does NOT run on a
   jump, and jumping over frames holding locks/resources
   on the same stack remains the caller's documented
   setjmp contract: that part cannot be detected by the
   seam and Result/goto are preferred. */
typedef int (*CheckpointBody)(int code);
long long nx2_async_current(void); /* async seam, below */
enum { CHECKPOINT_MAX = 8, CHECKPOINT_CTX_MAX = 128 };
typedef struct {
    int used;
    long long task;          /* >=0 in a task, else -1 */
    uintptr_t thread;        /* owner thread token, task<0 */
    int depth;
    uintptr_t slot_thread[CHECKPOINT_MAX];
    jmp_buf env[CHECKPOINT_MAX];
} CheckpointCtx;
static CheckpointCtx checkpoint_ctx[CHECKPOINT_CTX_MAX];
static int checkpoint_lock; /* __atomic builtins; the
   seam defines its own atomic_* macros later, so no
   <stdatomic.h> here (redefinition warnings) */
static _Thread_local char checkpoint_thread_token;
static void checkpoint_lock_acquire(void) {
    while (__atomic_exchange_n(&checkpoint_lock, 1,
                               __ATOMIC_ACQUIRE)) {
    }
}
static void checkpoint_lock_release(void) {
    __atomic_store_n(&checkpoint_lock, 0, __ATOMIC_RELEASE);
}
static uintptr_t checkpoint_thread_id(void) {
    return (uintptr_t)&checkpoint_thread_token;
}
static long long checkpoint_task_id(void) {
    long long task = nx2_async_current();
    return task >= 0 ? task : -1;
}
/* Caller holds checkpoint_lock.  alloc=1 claims a free
   context for this owner when none exists. */
static CheckpointCtx *checkpoint_find(int alloc) {
    long long task = checkpoint_task_id();
    uintptr_t thread = checkpoint_thread_id();
    CheckpointCtx *free_ctx = NULL;
    for (int i = 0; i < CHECKPOINT_CTX_MAX; i++) {
        CheckpointCtx *ctx = &checkpoint_ctx[i];
        if (!ctx->used) {
            if (!free_ctx) free_ctx = ctx;
            continue;
        }
        if (task >= 0 ? ctx->task == task
                      : (ctx->task < 0 &&
                         ctx->thread == thread))
            return ctx;
    }
    if (!alloc || !free_ctx) return NULL;
    free_ctx->used = 1;
    free_ctx->task = task;
    free_ctx->thread = thread;
    free_ctx->depth = 0;
    return free_ctx;
}
static void checkpoint_release_ctx(CheckpointCtx *ctx,
                                   int slot) {
    checkpoint_lock_acquire();
    ctx->depth = slot;
    if (slot == 0) ctx->used = 0;
    checkpoint_lock_release();
}
int nx2_checkpoint(CheckpointBody body) {
    if (!body) return -EINVAL;
    checkpoint_lock_acquire();
    CheckpointCtx *volatile ctx = checkpoint_find(1);
    if (!ctx) {
        checkpoint_lock_release();
        return -E2BIG;
    }
    if (ctx->depth >= CHECKPOINT_MAX) {
        checkpoint_lock_release();
        return -E2BIG;
    }
    volatile int slot = ctx->depth++;
    ctx->slot_thread[slot] = checkpoint_thread_id();
    checkpoint_lock_release();
    int code = setjmp(ctx->env[slot]);
    if (code != 0) {
        checkpoint_release_ctx(ctx, slot);
        return code;
    }
    int result = body(0);
    checkpoint_release_ctx(ctx, slot);
    return result;
}
int nx2_checkpoint_jump(int code) {
    if (code == 0) return -EINVAL;
    checkpoint_lock_acquire();
    CheckpointCtx *ctx = checkpoint_find(0);
    if (!ctx || ctx->depth <= 0 ||
        ctx->slot_thread[ctx->depth - 1] !=
            checkpoint_thread_id()) {
        checkpoint_lock_release();
        return -EINVAL;
    }
    int slot = ctx->depth - 1;
    checkpoint_lock_release();
    /* Only this owner can release the context, and it is
       executing here, so ctx/env stay live across the
       unlock.  The resumed nx2_checkpoint frame performs
       the depth accounting. */
    longjmp(ctx->env[slot], code);
    return -EIO; /* unreachable */
}
int nx2_checkpoint_depth(void) {
    checkpoint_lock_acquire();
    CheckpointCtx *ctx = checkpoint_find(0);
    int depth = ctx ? ctx->depth : 0;
    checkpoint_lock_release();
    return depth;
}

/* ---- POSIX signals (depth) ----
   Handler is async-signal-safe: one atomic counter bump
   and one byte to a self-pipe. nx2_sig_wait polls the
   pipe. Install modes: 0 = capture, 1 = ignore,
   2 = restore default. SIGKILL/SIGSTOP cannot be captured,
   ignored or blocked: -EINVAL, never silently accepted. */
#ifndef _WIN32
enum { SIG_CAPTURE_MAX = 65 };
static volatile sig_atomic_t sig_counts[SIG_CAPTURE_MAX];
static int sig_pipe[2] = {-1, -1};
static void sig_capture_handler(int sig) {
    if (sig > 0 && sig < SIG_CAPTURE_MAX) sig_counts[sig]++;
    if (sig_pipe[1] >= 0) {
        unsigned char byte = (unsigned char)sig;
        ssize_t ignored = write(sig_pipe[1], &byte, 1);
        (void)ignored;
    }
}
static int sig_valid(int sig) {
    return sig > 0 && sig < SIG_CAPTURE_MAX &&
           sig != SIGKILL && sig != SIGSTOP;
}
int nx2_sig_install(int sig, int mode) {
    if (!sig_valid(sig) || mode < 0 || mode > 2)
        return -EINVAL;
    if (mode == 0 && sig_pipe[0] < 0) {
        if (pipe(sig_pipe) != 0) return -errno;
        int flags = fcntl(sig_pipe[0], F_GETFL, 0);
        if (flags >= 0)
            fcntl(sig_pipe[0], F_SETFL, flags | O_NONBLOCK);
        flags = fcntl(sig_pipe[1], F_GETFL, 0);
        if (flags >= 0)
            fcntl(sig_pipe[1], F_SETFL, flags | O_NONBLOCK);
    }
    struct sigaction sa; memset(&sa, 0, sizeof(sa));
    sa.sa_handler = mode == 0 ? sig_capture_handler
                    : mode == 1 ? SIG_IGN : SIG_DFL;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = 0;
    return sigaction(sig, &sa, NULL) ? -errno : 0;
}
int nx2_sig_count(int sig) {
    return sig > 0 && sig < SIG_CAPTURE_MAX
               ? (int)sig_counts[sig] : -EINVAL;
}
int nx2_sig_take(int sig) {
    if (sig <= 0 || sig >= SIG_CAPTURE_MAX) return -EINVAL;
    int seen = (int)sig_counts[sig];
    sig_counts[sig] = 0;
    return seen;
}
int nx2_sig_wait(long long timeout_ms) {
    if (sig_pipe[0] < 0) return -EINVAL;
    struct pollfd pfd;
    pfd.fd = sig_pipe[0]; pfd.events = POLLIN; pfd.revents = 0;
    int ready = poll(&pfd, 1,
                     timeout_ms > 2147483647LL ? 2147483647
                     : timeout_ms < 0 ? -1 : (int)timeout_ms);
    if (ready < 0) return errno == EINTR ? 0 : -errno;
    if (ready == 0) return 0;
    unsigned char byte = 0;
    ssize_t n = read(sig_pipe[0], &byte, 1);
    return n == 1 ? byte : 0;
}
int nx2_sig_raise(int sig) {
    if (sig <= 0 || sig >= SIG_CAPTURE_MAX) return -EINVAL;
    return raise(sig) ? -errno : 0;
}
int nx2_sig_block(int sig, int block) {
    if (!sig_valid(sig)) return -EINVAL;
    sigset_t set; sigemptyset(&set); sigaddset(&set, sig);
    int rc = pthread_sigmask(block ? SIG_BLOCK : SIG_UNBLOCK,
                             &set, NULL);
    return rc ? -rc : 0;
}
int nx2_sig_masked(int sig) {
    if (sig <= 0 || sig >= SIG_CAPTURE_MAX) return -EINVAL;
    sigset_t set;
    if (pthread_sigmask(SIG_BLOCK, NULL, &set) != 0)
        return -errno;
    return sigismember(&set, sig) ? 1 : 0;
}
#else
int nx2_sig_install(int sig, int mode) {
    (void)sig; (void)mode; return -ENOSYS;
}
int nx2_sig_count(int sig) { (void)sig; return -ENOSYS; }
int nx2_sig_take(int sig) { (void)sig; return -ENOSYS; }
int nx2_sig_wait(long long timeout_ms) {
    (void)timeout_ms; return -ENOSYS;
}
int nx2_sig_raise(int sig) { (void)sig; return -ENOSYS; }
int nx2_sig_block(int sig, int block) {
    (void)sig; (void)block; return -ENOSYS;
}
int nx2_sig_masked(int sig) { (void)sig; return -ENOSYS; }
#endif
