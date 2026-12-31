// SPDX-License-Identifier: MIT
// std/wasm_runtime.c -- the wasm32 (WASI preview1) runtime seam.
//
// Item 16 core: a Nox program built with --target wasm32 is one
// wasm module. The frontend emits the same IR as native (only
// the triple and the 32-bit-pointer ABI wrappers differ); this
// object supplies the C symbols that IR references (puts/printf
// subset, calloc/realloc/free, strlen/strcmp/memcpy/...,
// fputs/fprintf/fflush over stdout/stderr sentinels, getenv,
// _Exit) plus _start, and imports exactly six WASI preview1
// functions from wasi_snapshot_preview1: fd_write, proc_exit,
// clock_time_get, random_get, args_sizes_get, args_get. That is
// the whole host surface: Node's built-in WASI and Wasmtime run
// the module directly, and a browser shim only has to implement
// those six imports (later item-16 child).
//
// Labelled limits (see evidence/wasm-item16-core.md):
// - Panic prints to stderr then proc_exit(101), same exit code
//   as native; no backtrace frames (frontend reports them
//   unavailable on wasm32), NIX_BACKTRACE is ignored because
//   getenv always returns NULL (no environ import).
// - Host/tier-2/threads seam symbols (nx_*, nx2_*,
//   nix_parallel, ...) are NOT provided: a program that really
//   references them fails the wasm-ld link with the undefined
//   symbols named. Pure std modules link fine.
// - fopen always fails (NULL), fread returns 0: read_file /
//   write_file report failure instead of touching a filesystem
//   the core does not model. No fd_read/fd_open import.
// - Out of memory prints a panic line and proc_exit(101)
//   instead of returning NULL (the frontend would panic on a
//   NULL calloc anyway; this keeps every caller honest).
// - abort() is proc_exit(134) (128+SIGABRT); there are no
//   signals. Stack overflow is not guarded: the linker stack
//   is 1 MiB (bridge -z stack-size) inside linear memory.
// - Transcendental libm (pow/exp/log/sin/...) is not provided;
//   sqrt/fabs/floor/ceil/trunc/round/fmin/fmax/copysign/fmod
//   are. std/math.nx is pure Nox and does not need them.
//
// This file is a C seam like std/host.c: it is compiled by the
// bridge on demand with clang --target=wasm32 -nostdlib -O2
// -fno-builtin (cached next to the libc cache) and linked with
// wasm-ld --gc-sections, so only referenced groups survive.
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

#define WASI_IMPORT(name) __attribute__((import_module( \
    "wasi_snapshot_preview1"), import_name(name)))
WASI_IMPORT("fd_write")
int __wasi_fd_write(int fd, const void *iovs, size_t iovs_len,
                    size_t *nwritten);
WASI_IMPORT("proc_exit")
_Noreturn void __wasi_proc_exit(int code);
WASI_IMPORT("clock_time_get")
int __wasi_clock_time_get(int clockid, uint64_t precision,
                          uint64_t *result);
WASI_IMPORT("random_get")
int __wasi_random_get(void *buf, size_t len);
WASI_IMPORT("args_sizes_get")
int __wasi_args_sizes_get(size_t *argc, size_t *argv_buf_size);
WASI_IMPORT("args_get")
int __wasi_args_get(char **argv, char *argv_buf);

/* clang renames a C main to __main_argc_argv on wasm (the WASI
   crt convention); the Nox frontend emits @main directly, so
   bind to it with an asm label. */
int nix_program_main(int argc, char **argv) __asm__("main");

/* ---- raw output -------------------------------------------------- */
struct iovec { const void *buf; size_t len; };
static void fd_write_all(int fd, const char *data, size_t len) {
    while (len) {
        struct iovec iov = {data, len};
        size_t written = 0;
        if (__wasi_fd_write(fd, &iov, 1, &written) || !written)
            return; /* broken host fd: nothing else we can do */
        data += written;
        len -= written;
    }
}
static size_t cstr_len(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}

/* ---- heap: address-ordered freelist over memory.grow ------------- */
/* Blocks are 16-byte aligned; header is 16 bytes so payloads
   keep 16-byte alignment (records with i64/double fields and
   the text arena rely on at least 8). */
extern unsigned char __heap_base;
struct block { size_t size; struct block *next; };
static unsigned char *heap_top;
static struct block *free_list;

_Noreturn static void oom(void) {
    static const char msg[] =
        "panic: out of memory (wasm runtime)\n";
    fd_write_all(2, msg, sizeof(msg) - 1);
    __wasi_proc_exit(101);
}
static size_t round16(size_t n) { return (n + 15) & ~(size_t)15; }
static void heap_init(void) {
    if (!heap_top)
        heap_top = (unsigned char *)round16(
            (size_t)(uintptr_t)&__heap_base);
}
static void *heap_grow(size_t need) {
    heap_init();
    size_t pages_now = __builtin_wasm_memory_size(0);
    size_t have = pages_now * 65536 - (size_t)(uintptr_t)heap_top;
    if (have < need) {
        size_t pages = (need - have + 65535) / 65536;
        if (__builtin_wasm_memory_grow(0, pages) ==
                (size_t)-1)
            oom();
    }
    void *p = heap_top;
    heap_top += need;
    return p;
}
void *malloc(size_t n) {
    if (n > (size_t)1 << 31) oom();
    size_t need = round16(n + sizeof(struct block));
    if (need < 32) need = 32;
    struct block **link = &free_list;
    while (*link) {
        struct block *b = *link;
        if (b->size >= need) {
            if (b->size >= need + 32) {
                struct block *rest =
                    (struct block *)((unsigned char *)b + need);
                rest->size = b->size - need;
                rest->next = b->next;
                *link = rest;
                b->size = need;
            } else {
                *link = b->next;
            }
            return (unsigned char *)b + sizeof(struct block);
        }
        link = &b->next;
    }
    struct block *b = heap_grow(need);
    b->size = need;
    return (unsigned char *)b + sizeof(struct block);
}
void free(void *ptr) {
    if (!ptr) return;
    struct block *b = (struct block *)(
        (unsigned char *)ptr - sizeof(struct block));
    struct block **link = &free_list;
    while (*link && *link < b) link = &(*link)->next;
    b->next = *link;
    *link = b;
    /* Coalesce with the following block, then the previous. */
    if (b->next &&
            (unsigned char *)b + b->size ==
                (unsigned char *)b->next) {
        b->size += b->next->size;
        b->next = b->next->next;
    }
    if (link != &free_list) {
        struct block *prev = (struct block *)(
            (unsigned char *)link -
            offsetof(struct block, next));
        if ((unsigned char *)prev + prev->size ==
                (unsigned char *)b) {
            prev->size += b->size;
            prev->next = b->next;
        }
    }
}
void *calloc(size_t count, size_t size) {
    if (size && count > ((size_t)1 << 31) / size) oom();
    size_t total = count * size;
    unsigned char *p = malloc(total);
    for (size_t i = 0; i < total; i++) p[i] = 0;
    return p;
}
void *realloc(void *ptr, size_t n) {
    if (!ptr) return malloc(n);
    if (!n) { free(ptr); return NULL; }
    struct block *b = (struct block *)(
        (unsigned char *)ptr - sizeof(struct block));
    size_t have = b->size - sizeof(struct block);
    if (have >= n) return ptr;
    void *fresh = malloc(n);
    unsigned char *dst = fresh;
    const unsigned char *src = ptr;
    for (size_t i = 0; i < have; i++) dst[i] = src[i];
    free(ptr);
    return fresh;
}
void *aligned_alloc(size_t align, size_t n) {
    (void)align; /* payloads are always 16-byte aligned */
    return malloc(n);
}
char *strdup(const char *s) {
    size_t n = cstr_len(s) + 1;
    char *p = malloc(n);
    for (size_t i = 0; i < n; i++) p[i] = s[i];
    return p;
}

/* ---- memory / string --------------------------------------------- */
void *memcpy(void *dst, const void *src, size_t n) {
    unsigned char *d = dst;
    const unsigned char *s = src;
    for (size_t i = 0; i < n; i++) d[i] = s[i];
    return dst;
}
void *memmove(void *dst, const void *src, size_t n) {
    unsigned char *d = dst;
    const unsigned char *s = src;
    if (d < s) {
        for (size_t i = 0; i < n; i++) d[i] = s[i];
    } else {
        for (size_t i = n; i > 0; i--) d[i - 1] = s[i - 1];
    }
    return dst;
}
void *memset(void *dst, int c, size_t n) {
    unsigned char *d = dst;
    for (size_t i = 0; i < n; i++) d[i] = (unsigned char)c;
    return dst;
}
int memcmp(const void *a, const void *b, size_t n) {
    const unsigned char *x = a, *y = b;
    for (size_t i = 0; i < n; i++)
        if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
}
void *memchr(const void *p, int c, size_t n) {
    const unsigned char *s = p;
    for (size_t i = 0; i < n; i++)
        if (s[i] == (unsigned char)c) return (void *)(s + i);
    return NULL;
}
size_t strlen(const char *s) { return cstr_len(s); }
int strcmp(const char *a, const char *b) {
    size_t i = 0;
    while (a[i] && a[i] == b[i]) i++;
    return (int)(unsigned char)a[i] - (int)(unsigned char)b[i];
}
int strncmp(const char *a, const char *b, size_t n) {
    for (size_t i = 0; i < n; i++) {
        if (a[i] != b[i] || !a[i])
            return (int)(unsigned char)a[i] -
                   (int)(unsigned char)b[i];
    }
    return 0;
}
char *strcpy(char *dst, const char *src) {
    size_t i = 0;
    while ((dst[i] = src[i])) i++;
    return dst;
}
char *strncpy(char *dst, const char *src, size_t n) {
    size_t i = 0;
    while (i < n && src[i]) { dst[i] = src[i]; i++; }
    while (i < n) dst[i++] = 0;
    return dst;
}
char *strcat(char *dst, const char *src) {
    strcpy(dst + cstr_len(dst), src);
    return dst;
}
char *strchr(const char *s, int c) {
    for (size_t i = 0;; i++) {
        if (s[i] == (char)c) return (char *)s + i;
        if (!s[i]) return NULL;
    }
}
char *strrchr(const char *s, int c) {
    const char *hit = NULL;
    for (size_t i = 0;; i++) {
        if (s[i] == (char)c) hit = s + i;
        if (!s[i]) return (char *)hit;
    }
}
char *strstr(const char *hay, const char *needle) {
    size_t n = cstr_len(needle);
    if (!n) return (char *)hay;
    for (size_t i = 0; hay[i]; i++)
        if (!strncmp(hay + i, needle, n)) return (char *)hay + i;
    return NULL;
}

/* ---- printf subset ------------------------------------------------ */
/* The frontend emits %lld/%llu/%g (print), %s/%lld/%llx/%p
   (panic), and f-string specs translated to flags/width/
   precision with d/i/u/x/X/o/c/s/e/E/f/F/g/G conversions.
   Floats are formatted from the exact binary value (big-integer
   decimal expansion, round-half-even like glibc), so %g/%f/%e
   match the native build digit for digit. */
struct sink {
    char *buf; size_t cap; size_t len; int fd;
    char stage[256]; size_t staged;
};
static void sink_flush(struct sink *s) {
    if (s->fd >= 0 && s->staged)
        fd_write_all(s->fd, s->stage, s->staged);
    s->staged = 0;
}
static void sink_putc(struct sink *s, char c) {
    if (s->buf) {
        if (s->len + 1 < s->cap) s->buf[s->len] = c;
    } else if (s->fd >= 0) {
        s->stage[s->staged++] = c;
        if (s->staged == sizeof(s->stage)) sink_flush(s);
    }
    s->len++;
}
static void sink_write(struct sink *s, const char *p, size_t n) {
    for (size_t i = 0; i < n; i++) sink_putc(s, p[i]);
}
static void sink_repeat(struct sink *s, char c, size_t n) {
    for (size_t i = 0; i < n; i++) sink_putc(s, c);
}

struct decimal {
    int sign; int exp10; int ndig; char digits[800];
};
static void decimal_from_double(double v, struct decimal *d) {
    uint64_t bits;
    __builtin_memcpy(&bits, &v, 8);
    d->sign = (int)(bits >> 63);
    int exp = (int)((bits >> 52) & 0x7ff);
    uint64_t frac = bits & ((1ULL << 52) - 1);
    d->ndig = 1; d->digits[0] = '0'; d->exp10 = 0;
    if (exp == 0x7ff || (!exp && !frac)) return;
    uint64_t m;
    int e;
    if (!exp) { m = frac; e = -1074; }
    else { m = frac | (1ULL << 52); e = exp - 1075; }
    /* Big integer N: value = N * 10^shift. */
    uint32_t limbs[160];
    int nlimb = 0;
    uint64_t rest = m;
    while (rest) { limbs[nlimb++] = (uint32_t)rest; rest >>= 32; }
    int shift = 0;
    if (e >= 0) {
        for (int i = 0; i < e; i++) {
            uint64_t carry = 0;
            for (int j = 0; j < nlimb; j++) {
                uint64_t cur = (uint64_t)limbs[j] * 2 + carry;
                limbs[j] = (uint32_t)cur; carry = cur >> 32;
            }
            if (carry) limbs[nlimb++] = (uint32_t)carry;
        }
    } else {
        shift = e;
        for (int i = 0; i < -e; i++) {
            uint64_t carry = 0;
            for (int j = 0; j < nlimb; j++) {
                uint64_t cur = (uint64_t)limbs[j] * 5 + carry;
                limbs[j] = (uint32_t)cur; carry = cur >> 32;
            }
            if (carry) limbs[nlimb++] = (uint32_t)carry;
        }
    }
    /* Extract decimal digits, least significant group first. */
    char rev[800];
    int nrev = 0;
    while (nlimb > 0) {
        uint64_t rem = 0;
        for (int j = nlimb - 1; j >= 0; j--) {
            uint64_t cur = (rem << 32) | limbs[j];
            limbs[j] = (uint32_t)(cur / 1000000000ULL);
            rem = cur % 1000000000ULL;
        }
        while (nlimb > 0 && !limbs[nlimb - 1]) nlimb--;
        if (nlimb == 0) {
            /* Most significant group: no zero padding. */
            char tmp[10]; int t = 0;
            if (!rem) tmp[t++] = '0';
            while (rem) { tmp[t++] = (char)('0' + rem % 10); rem /= 10; }
            for (int j = 0; j < t; j++) rev[nrev++] = tmp[j];
        } else {
            for (int j = 0; j < 9; j++) {
                rev[nrev++] = (char)('0' + rem % 10);
                rem /= 10;
            }
        }
    }
    d->ndig = nrev;
    for (int i = 0; i < nrev; i++) d->digits[i] = rev[nrev - 1 - i];
    d->exp10 = nrev - 1 + shift;
    while (d->ndig > 1 && d->digits[d->ndig - 1] == '0') d->ndig--;
}
/* Round to keep significant digits (keep >= 1) into out
   (zero-padded to keep); returns the possibly bumped exp10. */
static int decimal_round(const struct decimal *d, int keep,
                         char *out) {
    for (int i = 0; i < keep; i++)
        out[i] = i < d->ndig ? d->digits[i] : '0';
    int up = 0;
    if (d->ndig > keep) {
        char next = d->digits[keep];
        int rest = 0;
        for (int i = keep + 1; i < d->ndig; i++)
            if (d->digits[i] != '0') rest = 1;
        if (next > '5' || (next == '5' && rest)) up = 1;
        else if (next == '5' && ((out[keep - 1] - '0') & 1)) up = 1;
    }
    int exp10 = d->exp10;
    if (up) {
        int i = keep - 1;
        while (i >= 0 && out[i] == '9') out[i--] = '0';
        if (i < 0) { out[0] = '1'; exp10++; }
        else out[i]++;
    }
    return exp10;
}
static int format_float(char *out, double v, int conv, int prec,
                        int alt, int plus, int space) {
    uint64_t bits;
    __builtin_memcpy(&bits, &v, 8);
    int sign = (int)(bits >> 63);
    int exp = (int)((bits >> 52) & 0x7ff);
    uint64_t frac = bits & ((1ULL << 52) - 1);
    int upper = conv == 'E' || conv == 'F' || conv == 'G';
    char *p = out;
    if (sign) *p++ = '-';
    else if (plus) *p++ = '+';
    else if (space) *p++ = ' ';
    if (exp == 0x7ff) {
        const char *word = frac ? (upper ? "NAN" : "nan")
                                : (upper ? "INF" : "inf");
        while (*word) *p++ = *word++;
        *p = 0;
        return (int)(p - out);
    }
    struct decimal d;
    decimal_from_double(v, &d);
    if (prec < 0) prec = 6;
    if (conv == 'g' || conv == 'G') {
        int sig = prec ? prec : 1;
        char rounded[820];
        /* Exact digits never exceed ~767, so rounding past 800
           significant digits cannot change the exponent. */
        int x = decimal_round(&d, sig < 800 ? sig : 800, rounded);
        if (x < -4 || x >= sig) {
            /* e-style with prec sig-1, then strip. */
            prec = sig - 1;
            conv = upper ? 'E' : 'e';
        } else {
            prec = sig - 1 - x;
            conv = 'f';
        }
        int n = format_float(out, v, conv, prec, alt, plus, space);
        if (!alt) {
            /* Strip trailing zeros in the fraction (not in the
               exponent part). */
            char *epos = out;
            while (*epos && *epos != 'e' && *epos != 'E') epos++;
            char *dot = out;
            while (dot < epos && *dot != '.') dot++;
            if (dot < epos) {
                char *end = epos;
                while (end > dot + 1 && end[-1] == '0') end--;
                if (end == dot + 1) end = dot;
                int tail = (int)(out + n - epos);
                for (int i = 0; i < tail; i++) end[i] = epos[i];
                n = (int)(end - out) + tail;
                out[n] = 0;
            }
        }
        return n;
    }
    if (conv == 'e' || conv == 'E') {
        char rounded[820];
        int keep = (prec < 800 ? prec : 800) + 1;
        int x = decimal_round(&d, keep, rounded);
        *p++ = rounded[0];
        if (prec > 0 || alt) *p++ = '.';
        for (int i = 1; i <= prec; i++)
            *p++ = i < keep ? rounded[i] : '0';
        *p++ = upper ? 'E' : 'e';
        *p++ = x < 0 ? '-' : '+';
        int ax = x < 0 ? -x : x;
        if (ax >= 100) *p++ = (char)('0' + ax / 100);
        *p++ = (char)('0' + (ax / 10) % 10);
        *p++ = (char)('0' + ax % 10);
        *p = 0;
        return (int)(p - out);
    }
    /* %f: keep = digits through the last fraction place. */
    int keep = d.exp10 + prec + 1;
    char rounded[820];
    int x;
    if (keep < 0) {
        x = -prec - 1; /* rounds to zero */
        rounded[0] = '0';
        keep = 1;
    } else if (keep == 0) {
        /* First significant digit is the rounding digit; the
           digit before it is an even zero. */
        int up = d.digits[0] > '5' ||
            (d.digits[0] == '5' && d.ndig > 1);
        rounded[0] = up ? '1' : '0';
        x = up ? -prec : -prec - 1;
        keep = 1;
    } else {
        if (keep > 810) keep = 810; /* prec is capped by callers */
        x = decimal_round(&d, keep, rounded);
    }
    if (x < 0) *p++ = '0';
    for (int q = x; q >= 0; q--) {
        int idx = x - q;
        *p++ = idx < keep ? rounded[idx] : '0';
    }
    if (prec > 0 || alt) *p++ = '.';
    for (int q = -1; q >= -prec; q--) {
        int idx = x - q;
        *p++ = idx >= 0 && idx < keep ? rounded[idx] : '0';
    }
    *p = 0;
    return (int)(p - out);
}

struct spec {
    int minus, plus, space, alt, zero;
    int width, prec; /* prec -1 = omitted */
    int length;      /* 0 int, 1 long, 2 long long, -1 short, -2 char */
};
static void emit_padded(struct sink *s, const char *body, int n,
                        const struct spec *sp, int numeric) {
    int pad = sp->width > n ? sp->width - n : 0;
    if (sp->minus) {
        sink_write(s, body, (size_t)n);
        sink_repeat(s, ' ', (size_t)pad);
        return;
    }
    if (numeric && sp->zero && sp->prec < 0) {
        int lead = 0;
        if (lead < n && (body[lead] == '-' || body[lead] == '+' ||
                         body[lead] == ' '))
            lead++;
        if (lead + 1 < n && body[lead] == '0' &&
                (body[lead + 1] == 'x' || body[lead + 1] == 'X'))
            lead += 2;
        /* inf/nan never zero-pad (glibc space-pads them). */
        int alpha = 0;
        for (int i = lead; i < n; i++)
            if ((body[i] >= 'a' && body[i] <= 'z') ||
                    (body[i] >= 'A' && body[i] <= 'Z')) {
                if (!(body[i] == 'x' || body[i] == 'X' ||
                      (body[i] >= 'a' && body[i] <= 'f') ||
                      (body[i] >= 'A' && body[i] <= 'F')))
                    alpha = 1;
            }
        if (!alpha) {
            sink_write(s, body, (size_t)lead);
            sink_repeat(s, '0', (size_t)pad);
            sink_write(s, body + lead, (size_t)(n - lead));
            return;
        }
    }
    sink_repeat(s, ' ', (size_t)pad);
    sink_write(s, body, (size_t)n);
}
static int format_int(char *out, uint64_t mag, int negative,
                      int conv, const struct spec *sp) {
    int base = conv == 'o' ? 8 : (conv == 'x' || conv == 'X')
                   ? 16 : 10;
    char digits[24];
    int nd = 0;
    if (mag == 0) {
        if (sp->prec != 0) digits[nd++] = '0';
    } else {
        char rev[24]; int nr = 0;
        while (mag) {
            int digit = (int)(mag % (uint64_t)base);
            rev[nr++] = (char)(digit < 10 ? '0' + digit
                : (conv == 'X' ? 'A' : 'a') + digit - 10);
            mag /= (uint64_t)base;
        }
        while (nr) digits[nd++] = rev[--nr];
    }
    char *p = out;
    if (negative) *p++ = '-';
    else if (conv == 'd' || conv == 'i') {
        if (sp->plus) *p++ = '+';
        else if (sp->space) *p++ = ' ';
    }
    if (sp->alt && (conv == 'x' || conv == 'X') && nd &&
            !(nd == 1 && digits[0] == '0')) {
        *p++ = '0'; *p++ = conv;
    }
    int zeros = sp->prec > nd ? sp->prec - nd : 0;
    if (sp->alt && conv == 'o' && !zeros &&
            !(nd && digits[0] == '0'))
        zeros = 1;
    for (int i = 0; i < zeros; i++) *p++ = '0';
    for (int i = 0; i < nd; i++) *p++ = digits[i];
    *p = 0;
    return (int)(p - out);
}
static int vformat(struct sink *s, const char *fmt, va_list ap) {
    static char fbuf[12000];
    while (*fmt) {
        if (*fmt != '%') { sink_putc(s, *fmt++); continue; }
        fmt++;
        if (*fmt == '%') { sink_putc(s, '%'); fmt++; continue; }
        struct spec sp = {0, 0, 0, 0, 0, 0, -1, 0};
        for (;;) {
            if (*fmt == '-') sp.minus = 1;
            else if (*fmt == '+') sp.plus = 1;
            else if (*fmt == ' ') sp.space = 1;
            else if (*fmt == '#') sp.alt = 1;
            else if (*fmt == '0') sp.zero = 1;
            else if (*fmt == '\'') { /* grouping: ignored */ }
            else break;
            fmt++;
        }
        if (*fmt == '*') {
            fmt++;
            sp.width = va_arg(ap, int);
            if (sp.width < 0) { sp.minus = 1; sp.width = -sp.width; }
        } else {
            while (*fmt >= '0' && *fmt <= '9')
                sp.width = sp.width * 10 + (*fmt++ - '0');
        }
        if (*fmt == '.') {
            fmt++;
            if (*fmt == '*') {
                fmt++;
                sp.prec = va_arg(ap, int);
                if (sp.prec < 0) sp.prec = -1;
            } else {
                sp.prec = 0;
                while (*fmt >= '0' && *fmt <= '9')
                    sp.prec = sp.prec * 10 + (*fmt++ - '0');
            }
        }
        if (*fmt == 'h') {
            fmt++; sp.length = -1;
            if (*fmt == 'h') { fmt++; sp.length = -2; }
        } else if (*fmt == 'l') {
            fmt++; sp.length = 1;
            if (*fmt == 'l') { fmt++; sp.length = 2; }
        } else if (*fmt == 'z' || *fmt == 't' || *fmt == 'j') {
            fmt++; sp.length = 1; /* size_t/ptrdiff_t are 32-bit */
        } else if (*fmt == 'L' || *fmt == 'q') {
            fmt++; sp.length = 2;
        }
        int conv = (unsigned char)*fmt;
        if (!conv) break;
        fmt++;
        char body[96];
        int n;
        switch (conv) {
        case 'd': case 'i': {
            int64_t v;
            if (sp.length == 2) v = va_arg(ap, int64_t);
            else if (sp.length == 1) v = va_arg(ap, long);
            else v = va_arg(ap, int);
            if (sp.length == -1) v = (short)v;
            if (sp.length == -2) v = (signed char)v;
            uint64_t mag = v < 0 ? (uint64_t)(-(v + 1)) + 1
                                 : (uint64_t)v;
            n = format_int(body, mag, v < 0, conv, &sp);
            emit_padded(s, body, n, &sp, 1);
            break;
        }
        case 'u': case 'x': case 'X': case 'o': {
            uint64_t v;
            if (sp.length == 2) v = va_arg(ap, uint64_t);
            else if (sp.length == 1) v = va_arg(ap, unsigned long);
            else v = va_arg(ap, unsigned int);
            if (sp.length == -1) v = (unsigned short)v;
            if (sp.length == -2) v = (unsigned char)v;
            n = format_int(body, v, 0, conv, &sp);
            emit_padded(s, body, n, &sp, 1);
            break;
        }
        case 'c': {
            char c = (char)va_arg(ap, int);
            emit_padded(s, &c, 1, &sp, 0);
            break;
        }
        case 's': {
            const char *str = va_arg(ap, const char *);
            if (!str) str = "(null)";
            size_t len = cstr_len(str);
            if (sp.prec >= 0 && len > (size_t)sp.prec)
                len = (size_t)sp.prec;
            int pad = sp.width > (int)len ? sp.width - (int)len : 0;
            if (!sp.minus) sink_repeat(s, ' ', (size_t)pad);
            sink_write(s, str, len);
            if (sp.minus) sink_repeat(s, ' ', (size_t)pad);
            break;
        }
        case 'p': {
            void *ptr = va_arg(ap, void *);
            if (!ptr) {
                emit_padded(s, "(nil)", 5, &sp, 0);
            } else {
                struct spec hex = sp;
                hex.alt = 1; hex.prec = -1;
                n = format_int(body, (uint32_t)(uintptr_t)ptr, 0,
                               'x', &hex);
                emit_padded(s, body, n, &sp, 1);
            }
            break;
        }
        case 'f': case 'F': case 'e': case 'E':
        case 'g': case 'G': {
            double v = va_arg(ap, double);
            int prec = sp.prec;
            if (prec > 10000) prec = 10000;
            n = format_float(fbuf, v, conv, prec, sp.alt,
                             sp.plus, sp.space);
            struct spec pad = sp;
            if (sp.prec >= 0 && (conv == 'f' || conv == 'F' ||
                    conv == 'e' || conv == 'E' ||
                    conv == 'g' || conv == 'G'))
                pad.prec = -1; /* zero pad still applies */
            emit_padded(s, fbuf, n, &pad, 1);
            break;
        }
        case 'n': {
            int *out = va_arg(ap, int *);
            if (out) *out = (int)s->len;
            break;
        }
        default:
            sink_putc(s, '%');
            sink_putc(s, (char)conv);
            break;
        }
    }
    sink_flush(s);
    return (int)s->len;
}
int vsnprintf(char *buf, size_t cap, const char *fmt, va_list ap) {
    struct sink s = {buf, cap, 0, -1, {0}, 0};
    int n = vformat(&s, fmt, ap);
    if (buf && cap) buf[s.len < cap ? s.len : cap - 1] = 0;
    return n;
}
int snprintf(char *buf, size_t cap, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, cap, fmt, ap);
    va_end(ap);
    return n;
}
int vsprintf(char *buf, const char *fmt, va_list ap) {
    return vsnprintf(buf, (size_t)-1, fmt, ap);
}
int sprintf(char *buf, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vsprintf(buf, fmt, ap);
    va_end(ap);
    return n;
}

/* ---- stdio sentinels, exit, environment -------------------------- */
/* stdout/stderr are the fd numbers themselves as pointers; the
   frontend only loads the globals and passes them back here. */
void *stdout = (void *)1;
void *stderr = (void *)2;
void *stdin = (void *)0;
static int stream_fd(void *stream) {
    return (int)(uintptr_t)stream;
}
int fputs(const char *s, void *stream) {
    if (!s) return -1;
    fd_write_all(stream_fd(stream), s, cstr_len(s));
    return 0;
}
int puts(const char *s) {
    if (!s) s = "(null)";
    fd_write_all(1, s, cstr_len(s));
    fd_write_all(1, "\n", 1);
    return 0;
}
int putchar(int c) {
    char ch = (char)c;
    fd_write_all(1, &ch, 1);
    return c;
}
int fputc(int c, void *stream) {
    char ch = (char)c;
    fd_write_all(stream_fd(stream), &ch, 1);
    return c;
}
int vfprintf(void *stream, const char *fmt, va_list ap) {
    struct sink s = {NULL, 0, 0, stream_fd(stream), {0}, 0};
    return vformat(&s, fmt, ap);
}
int fprintf(void *stream, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vfprintf(stream, fmt, ap);
    va_end(ap);
    return n;
}
int vprintf(const char *fmt, va_list ap) {
    return vfprintf(stdout, fmt, ap);
}
int printf(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vprintf(fmt, ap);
    va_end(ap);
    return n;
}
int fflush(void *stream) {
    (void)stream; /* output is unbuffered fd_write */
    return 0;
}
size_t fwrite(const void *ptr, size_t size, size_t count,
              void *stream) {
    if (!size || !count) return 0;
    fd_write_all(stream_fd(stream), ptr, size * count);
    return count;
}
/* No filesystem in the core runtime (labelled in the header):
   fopen fails, so read_file/write_file report failure. */
void *fopen(const char *path, const char *mode) {
    (void)path; (void)mode;
    return NULL;
}
size_t fread(void *ptr, size_t size, size_t count, void *stream) {
    (void)ptr; (void)size; (void)count; (void)stream;
    return 0;
}
int fclose(void *stream) { (void)stream; return -1; }
int ferror(void *stream) { (void)stream; return 0; }
char *getenv(const char *name) {
    (void)name; /* no environ import; NIX_BACKTRACE ignored */
    return NULL;
}
static void (*exit_handlers[32])(void);
static int exit_handler_count;
int atexit(void (*handler)(void)) {
    if (exit_handler_count >= 32) return -1;
    exit_handlers[exit_handler_count++] = handler;
    return 0;
}
_Noreturn void _Exit(int code) { __wasi_proc_exit(code); }
_Noreturn void _exit(int code) { __wasi_proc_exit(code); }
_Noreturn void exit(int code) {
    while (exit_handler_count > 0)
        exit_handlers[--exit_handler_count]();
    __wasi_proc_exit(code);
}
_Noreturn void abort(void) { __wasi_proc_exit(134); }
int raise(int sig) { __wasi_proc_exit(128 + sig); }

/* ---- clock / random seam helpers --------------------------------- */
/* Documented runtime symbols a Nox program may extern directly;
   std time/random modules go through the nx2_ host seam and do
   not link on wasm32 yet (named undefined symbols). */
int64_t nix_wasm_now_ns(void) {
    uint64_t ns = 0;
    if (__wasi_clock_time_get(1, 0, &ns)) return -1;
    return (int64_t)ns;
}
int64_t nix_wasm_realtime_ns(void) {
    uint64_t ns = 0;
    if (__wasi_clock_time_get(0, 0, &ns)) return -1;
    return (int64_t)ns;
}
int nix_wasm_random_fill(void *buf, size_t len) {
    return __wasi_random_get(buf, len) ? -1 : 0;
}
/* Nox extern declarations cannot take a raw pointer parameter,
   so the Nox-visible random helper returns 64 random bits. */
int64_t nix_wasm_random_u64(void) {
    uint64_t v = 0;
    if (__wasi_random_get(&v, sizeof(v))) return -1;
    return (int64_t)v;
}

/* ---- libm basics (exact instructions) ---------------------------- */
double sqrt(double v) { return __builtin_sqrt(v); }
float sqrtf(float v) { return __builtin_sqrtf(v); }
double fabs(double v) { return __builtin_fabs(v); }
float fabsf(float v) { return __builtin_fabsf(v); }
double floor(double v) { return __builtin_floor(v); }
double ceil(double v) { return __builtin_ceil(v); }
double trunc(double v) { return __builtin_trunc(v); }
double round(double v) { return __builtin_round(v); }
double rint(double v) { return __builtin_rint(v); }
double nearbyint(double v) { return __builtin_nearbyint(v); }
double fmin(double a, double b) { return __builtin_fmin(a, b); }
double fmax(double a, double b) { return __builtin_fmax(a, b); }
double copysign(double a, double b) {
    return __builtin_copysign(a, b);
}
double fmod(double a, double b) {
    if (b == 0 || a != a || b != b) return a + b; /* NaN */
    double q = __builtin_trunc(a / b);
    double r = a - q * b;
    /* Correct a possible one-ulp quotient error. */
    if (r != 0 && ((r < 0) != (a < 0))) r += b;
    else if (__builtin_fabs(r) >= __builtin_fabs(b))
        r -= __builtin_copysign(b, a);
    return r;
}

/* ---- entry -------------------------------------------------------- */
void _start(void) {
    size_t argc = 0, buf_size = 0;
    char **argv = NULL;
    if (!__wasi_args_sizes_get(&argc, &buf_size) && argc) {
        argv = malloc((argc + 1) * sizeof(char *));
        char *buf = malloc(buf_size ? buf_size : 1);
        if (__wasi_args_get(argv, buf)) {
            argc = 0;
            argv = NULL;
        } else {
            argv[argc] = NULL;
        }
    }
    if (!argv) {
        static char *empty[] = {NULL};
        argv = empty;
        argc = 0;
    }
    int code = nix_program_main((int)argc, argv);
    while (exit_handler_count > 0)
        exit_handlers[--exit_handler_count]();
    __wasi_proc_exit(code);
}

/* ---- i128 compiler-rt helpers ------------------------------------ */
/* LLVM legalizes i128 arithmetic (hash mixing, std/int128) to
   these libcalls on wasm32. Bodies use only 64-bit limb math so
   they do not recurse into themselves. */
typedef unsigned __int128 u128;
typedef __int128 i128;
static void u128_parts(u128 v, uint64_t *lo, uint64_t *hi) {
    *lo = (uint64_t)v;
    *hi = (uint64_t)(v >> 64);
}
static u128 u128_join(uint64_t lo, uint64_t hi) {
    return ((u128)hi << 64) | lo;
}
u128 __multi3(u128 a, u128 b) {
    uint64_t alo, ahi, blo, bhi;
    u128_parts(a, &alo, &ahi);
    u128_parts(b, &blo, &bhi);
    /* 32-bit limb schoolbook for the low 128 bits. */
    uint64_t al[4] = {(uint32_t)alo, alo >> 32,
                      (uint32_t)ahi, ahi >> 32};
    uint64_t bl[4] = {(uint32_t)blo, blo >> 32,
                      (uint32_t)bhi, bhi >> 32};
    uint64_t out[4] = {0, 0, 0, 0};
    for (int i = 0; i < 4; i++) {
        uint64_t carry = 0;
        for (int j = 0; i + j < 4; j++) {
            uint64_t cur = out[i + j] + al[i] * bl[j] + carry;
            out[i + j] = (uint32_t)cur;
            carry = cur >> 32;
        }
    }
    return u128_join(out[0] | (out[1] << 32),
                     out[2] | (out[3] << 32));
}
static u128 udivmod128(u128 a, u128 b, u128 *rem) {
    if (!b) __builtin_trap(); /* division by zero traps, as i64 */
    uint64_t alo, ahi, blo, bhi;
    u128_parts(a, &alo, &ahi);
    u128_parts(b, &blo, &bhi);
    uint64_t qlo = 0, qhi = 0, rlo = 0, rhi = 0;
    for (int i = 127; i >= 0; i--) {
        rhi = (rhi << 1) | (rlo >> 63);
        rlo = (rlo << 1) |
              (i >= 64 ? (ahi >> (i - 64)) & 1 : (alo >> i) & 1);
        if (rhi > bhi || (rhi == bhi && rlo >= blo)) {
            uint64_t borrow = rlo < blo;
            rlo -= blo;
            rhi -= bhi + borrow;
            if (i >= 64) qhi |= 1ULL << (i - 64);
            else qlo |= 1ULL << i;
        }
    }
    if (rem) *rem = u128_join(rlo, rhi);
    return u128_join(qlo, qhi);
}
u128 __udivti3(u128 a, u128 b) { return udivmod128(a, b, NULL); }
u128 __umodti3(u128 a, u128 b) {
    u128 rem;
    udivmod128(a, b, &rem);
    return rem;
}
static u128 neg128(u128 v) {
    uint64_t lo, hi;
    u128_parts(v, &lo, &hi);
    return u128_join(~lo + 1, ~hi + (lo == 0));
}
i128 __divti3(i128 a, i128 b) {
    int neg = (a < 0) != (b < 0);
    u128 q = udivmod128(a < 0 ? neg128((u128)a) : (u128)a,
                        b < 0 ? neg128((u128)b) : (u128)b, NULL);
    return (i128)(neg ? neg128(q) : q);
}
i128 __modti3(i128 a, i128 b) {
    u128 rem;
    udivmod128(a < 0 ? neg128((u128)a) : (u128)a,
               b < 0 ? neg128((u128)b) : (u128)b, &rem);
    return (i128)(a < 0 ? neg128(rem) : rem);
}
u128 __ashlti3(u128 a, int n) {
    uint64_t lo, hi;
    u128_parts(a, &lo, &hi);
    if (n >= 128) return 0;
    if (n >= 64) return u128_join(0, lo << (n - 64));
    if (!n) return a;
    return u128_join(lo << n, (hi << n) | (lo >> (64 - n)));
}
u128 __lshrti3(u128 a, int n) {
    uint64_t lo, hi;
    u128_parts(a, &lo, &hi);
    if (n >= 128) return 0;
    if (n >= 64) return u128_join(hi >> (n - 64), 0);
    if (!n) return a;
    return u128_join((lo >> n) | (hi << (64 - n)), hi >> n);
}
i128 __ashrti3(i128 a, int n) {
    uint64_t lo, hi;
    u128_parts((u128)a, &lo, &hi);
    int64_t shi = (int64_t)hi;
    if (n >= 128) return a < 0 ? -1 : 0;
    if (n >= 64) return (i128)u128_join((uint64_t)(shi >> (n - 64)),
                                        (uint64_t)(shi >> 63));
    if (!n) return a;
    return (i128)u128_join((lo >> n) | (hi << (64 - n)),
                           (uint64_t)(shi >> n));
}
