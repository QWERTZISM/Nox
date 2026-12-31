// SPDX-License-Identifier: MIT
/* Full profiler (0.110): Go runtime/pprof depth for Nox.
   CPU sampling with symbolised stacks, heap allocation-site
   profile with live (in-use) tracking, block/mutex contention
   profile, fiber dump support, folded-stack export and pprof
   protobuf export. PROFILE.md is the contract; this fragment
   (core: tables, symbolisation, dump formats) plus
   profile_kinds.inc (capture) are the seam implementation.

   Design rules:
   - Everything is opt-in. When a profiler is off, its hot path
     is one relaxed atomic load (alloc wrappers and lock/cond/
     sem/event waits already pay atomics/clock calls).
   - Fixed tables, no allocation in sample/alloc/block hot
     paths. Overflow is counted as dropped, never silent.
   - Symbolisation at dump time: ELF .symtab of /proc/self/exe
     (Linux; internal functions still name, the same job the
     panic runtime's embedded table does in-module), then
     dladdr for shared libraries, then hex. A stripped binary
     degrades to dladdr/hex, labelled in the dump header.
   - Platform: Linux executed. Other POSIX keeps block
     profiling and dladdr symbolisation; CPU sampling and heap
     site tracking return -ENOSYS (labelled, as before).
     Windows returns -ENOSYS for the whole group. */
enum {
    NXPROF_DEPTH = 16,
    NXPROF_K_LOCK = 1, NXPROF_K_RW_READ, NXPROF_K_RW_WRITE,
    NXPROF_K_COND, NXPROF_K_SEM, NXPROF_K_EVENT,
    NXPROF_K_CHAN_SEND, NXPROF_K_CHAN_RECV, NXPROF_K_SELECT,
    NXPROF_K_JOIN, NXPROF_K_FD
};
#ifndef _WIN32
#include <stdio.h>
#include <time.h>
#include <unistd.h>
#if defined(__linux__)
#include <dlfcn.h>
#include <signal.h>
#include <sys/time.h>
#include <ucontext.h>
#elif defined(__APPLE__)
#include <dlfcn.h>
#endif
/* backtrace() is glibc/libSystem; musl has none, so the
   reference is weak and checked before every call (the panic
   runtime uses the same extern_weak shape). */
__attribute__((weak)) extern int backtrace(void **buffer,
                                           int size);

enum {
    NXPROF_CPU_SLOTS = 4096,
    NXPROF_HEAP_SLOTS = 2048,
    NXPROF_BLOCK_SLOTS = 1024,
    NXPROF_THREAD_SLOTS = 1024,
    NXPROF_LIVE_SLOTS = 32768
};
/* Block kinds above: 1-3 are the mutex profile (Go /mutex). */
static const char *nxprof_kind_name(int kind) {
    static const char *names[] = {
        "-", "mutex", "rwlock-read", "rwlock-write", "cond",
        "sem", "event", "chan-send", "chan-recv", "select",
        "join", "fd-wait"
    };
    return kind >= 1 && kind <= 11 ? names[kind] : "?";
}

typedef struct {
    int state; /* 0 empty, 1 claiming, 2 ready */
    int kind;
    int depth;
    uintptr_t frames[NXPROF_DEPTH];
    long long v[4];
    long long max_ns;
} NxProfStack;
/* Lazily allocated tables (0.113): as static arrays these
   were ~3.5 MiB of BSS in every binary that linked the seam,
   profiler or not. Pointers stay NULL until the first
   profiler entry point calls nxprof_ensure_tables(); record
   paths (signal handler, alloc hook, block note) only run
   after a start call ensured them. */
typedef struct {
    void *ptr;
    int stack; /* index into heap table */
    long long bytes;
    int state; /* 0 empty, 1 used, 2 tombstone */
} NxProfLive;
static NxProfStack *nxprof_cpu_table;
static NxProfStack *nxprof_heap_table;
static NxProfStack *nxprof_block_table;
static NxProfStack *nxprof_thread_table;
static NxProfLive *nxprof_live_table;
static NxProfStack *nxprof_delta_table;
static long long nxprof_thread_total;
static long long nxprof_thread_dropped;

static int nxprof_cpu_running;
static int nxprof_heap_on;
static int nxprof_block_on;
static long long nxprof_cpu_samples;
static long long nxprof_cpu_dropped;
static long long nxprof_heap_dropped;
static long long nxprof_block_dropped;
static long long nxprof_cpu_hz;
static long long nxprof_cpu_start_ns;
static long long nxprof_cpu_epoch_ns;
static long long nxprof_cpu_stop_ns;
static long long nxprof_heap_rate = 1;
static long long nxprof_heap_seen;
static long long nxprof_block_min_ns = 1000;
static _Thread_local int nxprof_in_profiler;

/* One spinlock for heap/block/live tables (normal context
   only; the CPU signal handler never takes it). */
static int nxprof_lock_state;
static void nxprof_lock(void) {
    int expected = 0;
    while (!__atomic_compare_exchange_n(
               &nxprof_lock_state, &expected, 1, 0,
               __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
        expected = 0;
#if defined(__x86_64__)
        __builtin_ia32_pause();
#endif
    }
}
static void nxprof_unlock(void) {
    __atomic_store_n(&nxprof_lock_state, 0, __ATOMIC_RELEASE);
}

static int nxprof_tables_ready;
static int nxprof_ensure_tables(void) {
    if (__atomic_load_n(&nxprof_tables_ready,
                        __ATOMIC_ACQUIRE))
        return 0;
    nxprof_lock();
    if (!nxprof_tables_ready) {
        nxprof_cpu_table = calloc(NXPROF_CPU_SLOTS,
                                  sizeof(NxProfStack));
        nxprof_heap_table = calloc(NXPROF_HEAP_SLOTS,
                                   sizeof(NxProfStack));
        nxprof_block_table = calloc(NXPROF_BLOCK_SLOTS,
                                    sizeof(NxProfStack));
        nxprof_thread_table = calloc(NXPROF_THREAD_SLOTS,
                                     sizeof(NxProfStack));
        nxprof_live_table = calloc(NXPROF_LIVE_SLOTS,
                                   sizeof(NxProfLive));
        nxprof_delta_table = calloc(NXPROF_HEAP_SLOTS,
                                    sizeof(NxProfStack));
        if (nxprof_cpu_table && nxprof_heap_table &&
            nxprof_block_table && nxprof_thread_table &&
            nxprof_live_table && nxprof_delta_table)
            __atomic_store_n(&nxprof_tables_ready, 1,
                             __ATOMIC_RELEASE);
    }
    int ready = nxprof_tables_ready;
    nxprof_unlock();
    return ready ? 0 : -ENOMEM;
}

/* Byte-loop zero: clang lowers memset(p,0,n) to bzero on
   macOS, which the bundled libSystem abilist lacks. */
static void nxprof_zero(void *ptr, size_t bytes) {
    volatile unsigned char *p =
        (volatile unsigned char *)ptr;
    for (size_t i = 0; i < bytes; i++) p[i] = 0;
}
static long long nxprof_now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}
static __attribute__((unused)) long long nxprof_epoch_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

/* Capture the current stack, leaf first, skipping `skip`
   frames above this function. Returns depth (0 when the
   platform has no backtrace()). */
static int nxprof_capture(uintptr_t *frames, int max, int skip) {
    if (!backtrace) return 0;
    void *raw[NXPROF_DEPTH + 8];
    int want = max + skip + 1;
    if (want > NXPROF_DEPTH + 8) want = NXPROF_DEPTH + 8;
    int got = backtrace(raw, want);
    int depth = 0;
    for (int i = skip + 1; i < got && depth < max; i++)
        frames[depth++] = (uintptr_t)raw[i];
    return depth;
}

static unsigned long long nxprof_hash(int kind,
                                      const uintptr_t *frames,
                                      int depth) {
    unsigned long long h = 1469598103934665603ULL ^
                           (unsigned long long)kind;
    for (int i = 0; i < depth; i++) {
        h ^= (unsigned long long)(frames[i] >> 4);
        h *= 1099511628211ULL;
    }
    return h;
}
static int nxprof_same(const NxProfStack *entry, int kind,
                       const uintptr_t *frames, int depth) {
    if (entry->kind != kind || entry->depth != depth) return 0;
    for (int i = 0; i < depth; i++)
        if (entry->frames[i] != frames[i]) return 0;
    return 1;
}
/* Find-or-claim under nxprof_lock (heap/block). NULL when the
   table is full; caller counts the drop. */
static NxProfStack *nxprof_intern_locked(NxProfStack *table,
                                         int slots, int kind,
                                         const uintptr_t *frames,
                                         int depth) {
    size_t at = (size_t)nxprof_hash(kind, frames, depth) &
                (size_t)(slots - 1);
    for (int probe = 0; probe < slots; probe++) {
        NxProfStack *entry = &table[(at + probe) & (slots - 1)];
        if (entry->state == 2) {
            if (nxprof_same(entry, kind, frames, depth))
                return entry;
            continue;
        }
        if (entry->state == 0) {
            entry->kind = kind;
            entry->depth = depth;
            for (int i = 0; i < depth; i++)
                entry->frames[i] = frames[i];
            entry->v[0] = entry->v[1] = entry->v[2] =
                entry->v[3] = 0;
            entry->max_ns = 0;
            __atomic_store_n(&entry->state, 2,
                             __ATOMIC_RELEASE);
            return entry;
        }
    }
    return NULL;
}
static void nxprof_clear(NxProfStack *table, int slots) {
    for (int i = 0; i < slots; i++) table[i].state = 0;
}

/* ---- symbolisation ---- */
typedef struct {
    uintptr_t value; /* runtime address */
    uintptr_t size;
    char *name;
} NxProfSym;
typedef struct {
    NxProfSym *syms;
    size_t count;
    int from_symtab;
    char exe_path[512];
    uintptr_t base;
} NxProfSymbols;

#if defined(__linux__)
/* Minimal ELF64 .symtab reader for /proc/self/exe. Returns 0
   on success (count may be 0 for a stripped binary). */
static int nxprof_load_symtab(NxProfSymbols *out) {
    FILE *f = fopen("/proc/self/exe", "rb");
    if (!f) return -1;
    unsigned char eh[64];
    if (fread(eh, 1, sizeof(eh), f) != sizeof(eh) ||
        eh[0] != 0x7f || eh[1] != 'E' || eh[4] != 2) {
        fclose(f);
        return -1;
    }
    unsigned short type, shentsize, shnum;
    unsigned long long shoff;
    memcpy(&type, eh + 16, 2);
    memcpy(&shoff, eh + 40, 8);
    memcpy(&shentsize, eh + 58, 2);
    memcpy(&shnum, eh + 60, 2);
    if (!shoff || shentsize < 64 || !shnum) {
        fclose(f);
        return 0; /* stripped: no section table */
    }
    for (int s = 0; s < shnum; s++) {
        unsigned char sh[64];
        if (fseek(f, (long)(shoff + (unsigned long long)s *
                                        shentsize),
                  SEEK_SET) ||
            fread(sh, 1, sizeof(sh), f) != sizeof(sh))
            continue;
        unsigned int shtype, link;
        unsigned long long offset, size, entsize;
        memcpy(&shtype, sh + 4, 4);
        memcpy(&offset, sh + 24, 8);
        memcpy(&size, sh + 32, 8);
        memcpy(&link, sh + 40, 4);
        memcpy(&entsize, sh + 56, 8);
        if (shtype != 2 || entsize < 24 || link >= shnum)
            continue; /* SHT_SYMTAB only */
        unsigned char lsh[64];
        if (fseek(f, (long)(shoff + (unsigned long long)link *
                                        shentsize),
                  SEEK_SET) ||
            fread(lsh, 1, sizeof(lsh), f) != sizeof(lsh))
            continue;
        unsigned long long stroff, strsize;
        memcpy(&stroff, lsh + 24, 8);
        memcpy(&strsize, lsh + 32, 8);
        char *strtab = malloc(strsize ? (size_t)strsize : 1);
        unsigned char *syms = malloc(size ? (size_t)size : 1);
        if (!strtab || !syms) {
            free(strtab); free(syms); fclose(f);
            return -1;
        }
        if (fseek(f, (long)stroff, SEEK_SET) ||
            fread(strtab, 1, (size_t)strsize, f) != strsize ||
            fseek(f, (long)offset, SEEK_SET) ||
            fread(syms, 1, (size_t)size, f) != size) {
            free(strtab); free(syms); fclose(f);
            return -1;
        }
        size_t total = (size_t)(size / entsize);
        out->syms = malloc(total * sizeof(NxProfSym));
        if (!out->syms) {
            free(strtab); free(syms); fclose(f);
            return -1;
        }
        size_t kept = 0;
        for (size_t i = 0; i < total; i++) {
            const unsigned char *sym = syms + i * entsize;
            unsigned int name_off;
            unsigned char info;
            unsigned long long value, ssize;
            memcpy(&name_off, sym, 4);
            info = sym[4];
            memcpy(&value, sym + 8, 8);
            memcpy(&ssize, sym + 16, 8);
            if ((info & 0xf) != 2 || !value ||
                name_off >= strsize || !strtab[name_off])
                continue; /* STT_FUNC with a name */
            out->syms[kept].value =
                (uintptr_t)value +
                (type == 3 ? out->base : 0); /* ET_DYN */
            out->syms[kept].size = (uintptr_t)ssize;
            out->syms[kept].name = strdup(strtab + name_off);
            if (out->syms[kept].name) kept++;
        }
        out->count = kept;
        out->from_symtab = kept > 0;
        free(strtab);
        free(syms);
        break;
    }
    fclose(f);
    return 0;
}
static int nxprof_sym_compare(const void *a, const void *b) {
    uintptr_t va = ((const NxProfSym *)a)->value;
    uintptr_t vb = ((const NxProfSym *)b)->value;
    return va < vb ? -1 : va > vb ? 1 : 0;
}
#endif /* __linux__ */

static void nxprof_symbols_load(NxProfSymbols *out) {
    nxprof_zero(out, sizeof(*out));
#if defined(__linux__) || defined(__APPLE__)
    Dl_info info;
    void *self = NULL;
    void (*fn)(NxProfSymbols *) = nxprof_symbols_load;
    memcpy(&self, &fn, sizeof(self));
    if (dladdr(self, &info) && info.dli_fbase)
        out->base = (uintptr_t)info.dli_fbase;
#endif
#if defined(__linux__)
    ssize_t n = readlink("/proc/self/exe", out->exe_path,
                         sizeof(out->exe_path) - 1);
    if (n > 0) out->exe_path[n] = '\0';
    if (nxprof_load_symtab(out) == 0 && out->count > 1)
        qsort(out->syms, out->count, sizeof(NxProfSym),
              nxprof_sym_compare);
#endif
}
static void nxprof_symbols_free(NxProfSymbols *syms) {
    for (size_t i = 0; i < syms->count; i++)
        free(syms->syms[i].name);
    free(syms->syms);
    nxprof_zero(syms, sizeof(*syms));
}
/* Resolve pc to name+offset. Returns name (borrowed) or NULL. */
static const char *nxprof_resolve(NxProfSymbols *syms,
                                  uintptr_t pc,
                                  long long *offset) {
    *offset = 0;
#if defined(__linux__)
    if (syms->count) {
        size_t lo = 0, hi = syms->count;
        while (lo < hi) {
            size_t mid = (lo + hi) / 2;
            if (syms->syms[mid].value <= pc) lo = mid + 1;
            else hi = mid;
        }
        if (lo > 0) {
            NxProfSym *sym = &syms->syms[lo - 1];
            uintptr_t off = pc - sym->value;
            if ((sym->size && off < sym->size + 16) ||
                (!sym->size && off < 65536)) {
                *offset = (long long)off;
                return sym->name;
            }
        }
    }
#endif
#if defined(__linux__) || defined(__APPLE__)
    Dl_info info;
    if (dladdr((void *)pc, &info) && info.dli_sname) {
        *offset = (long long)(pc - (uintptr_t)info.dli_saddr);
        return info.dli_sname;
    }
#endif
    (void)syms; (void)pc;
    return NULL;
}
/* Frames that are profiler/seam/libc plumbing, dropped from
   folded/proto stacks (kept in flat text with their names). */
static int nxprof_frame_internal(const char *name) {
    static const char *exact[] = {
        "malloc", "calloc", "realloc", "free", "backtrace",
        "_start", "__libc_start_main", "__libc_start_call_main",
        "clone", "clone3", "start_thread", "swapcontext",
        "makecontext", "as_park", "as_ctx_switch",
        "as_task_entry", "nxprof_handler", NULL
    };
    for (int i = 0; exact[i]; i++)
        if (!strcmp(name, exact[i])) return 1;
    return !strncmp(name, "nxprof_", 7) ||
           !strncmp(name, "nx2_", 4) ||
           !strncmp(name, "pthread_", 8);
}
/* Leaf-side frames to keep: root tail that is unknown or
   internal plumbing (libc/crt past main) is trimmed. */
static int nxprof_kept_depth(NxProfSymbols *syms,
                             const NxProfStack *entry) {
    int kept = entry->depth;
    while (kept > 1) {
        long long offset;
        const char *name = nxprof_resolve(
            syms, entry->frames[kept - 1], &offset);
        if (name && !nxprof_frame_internal(name)) break;
        kept--;
    }
    return kept;
}

/* ---- dump helpers ---- */
typedef struct {
    unsigned char *data;
    size_t len, cap;
    int failed;
} NxProfBuf;
static void nxprof_buf_put(NxProfBuf *buf, const void *data,
                           size_t n) {
    if (buf->failed) return;
    if (buf->len + n > buf->cap) {
        size_t next = buf->cap ? buf->cap : 4096;
        while (next < buf->len + n) next *= 2;
        unsigned char *grown = realloc(buf->data, next);
        if (!grown) { buf->failed = 1; return; }
        buf->data = grown;
        buf->cap = next;
    }
    memcpy(buf->data + buf->len, data, n);
    buf->len += n;
}
static int nxprof_out_append(const char *text) {
    return buf_append(&out_buf, &out_len, &out_cap, text,
                      strlen(text)) ? -ENOMEM : 0;
}
/* Snapshot used entries (kind_filter 0 = all, -1 = mutex
   kinds 1-3), sorted by v[sort_key] descending. Caller frees. */
static int nxprof_sort_key;
static int nxprof_entry_compare(const void *a, const void *b) {
    long long va = ((const NxProfStack *)a)->v[nxprof_sort_key];
    long long vb = ((const NxProfStack *)b)->v[nxprof_sort_key];
    return va < vb ? 1 : va > vb ? -1 : 0;
}
static NxProfStack *nxprof_snapshot(NxProfStack *table, int slots,
                                    int kind_filter, int sort_key,
                                    int locked, size_t *count) {
    NxProfStack *rows = malloc(sizeof(NxProfStack) * (size_t)slots);
    *count = 0;
    if (!rows) return NULL;
    if (locked) nxprof_lock();
    for (int i = 0; i < slots; i++) {
        if (__atomic_load_n(&table[i].state,
                            __ATOMIC_ACQUIRE) != 2)
            continue;
        if (kind_filter > 0 && table[i].kind != kind_filter)
            continue;
        if (kind_filter == -1 &&
            !(table[i].kind >= 1 && table[i].kind <= 3))
            continue;
        rows[*count] = table[i];
        rows[*count].v[0] = __atomic_load_n(
            &table[i].v[0], __ATOMIC_RELAXED);
        (*count)++;
    }
    if (locked) nxprof_unlock();
    nxprof_sort_key = sort_key;
    qsort(rows, *count, sizeof(NxProfStack),
          nxprof_entry_compare);
    return rows;
}
/* "root;...;leaf" with internal frames dropped. */
static void nxprof_stack_folded(NxProfSymbols *syms,
                                const NxProfStack *entry,
                                char *out, size_t out_size) {
    size_t used = 0;
    out[0] = '\0';
    int kept = nxprof_kept_depth(syms, entry);
    for (int i = kept - 1; i >= 0; i--) {
        long long offset;
        const char *name = nxprof_resolve(
            syms, entry->frames[i], &offset);
        char piece[256];
        if (name && nxprof_frame_internal(name)) continue;
        if (name) {
            size_t k = 0;
            for (; name[k] && k < sizeof(piece) - 1; k++) {
                char c = name[k];
                piece[k] = (c == ' ' || c == ';' || c == '\n')
                               ? '_' : c;
            }
            piece[k] = '\0';
        } else {
            snprintf(piece, sizeof(piece), "0x%llx",
                     (unsigned long long)entry->frames[i]);
        }
        size_t plen = strlen(piece);
        if (used + plen + 2 > out_size) break;
        if (used) out[used++] = ';';
        memcpy(out + used, piece, plen + 1);
        used += plen;
    }
    if (!used) snprintf(out, out_size, "unknown");
}
static int nxprof_dump_folded(NxProfStack *table, int slots,
                              int kind_filter, int value_key,
                              long long scale, int locked,
                              const char *comment) {
    nxprof_in_profiler++;
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    size_t count;
    NxProfStack *rows = nxprof_snapshot(
        table, slots, kind_filter, value_key, locked, &count);
    out_len = 0;
    int rc = 0;
    if (!rows) rc = -ENOMEM;
    if (!rc && comment) rc = nxprof_out_append(comment);
    /* Merge rows whose symbolised stacks are identical (PC
       granularity would otherwise repeat folded lines). */
    typedef struct { char *stack; long long value; } FoldedRow;
    FoldedRow *folded = malloc(sizeof(FoldedRow) *
                               (count ? count : 1));
    size_t folded_count = 0;
    if (!folded) rc = -ENOMEM;
    char stack[4096], line[4352];
    for (size_t i = 0; !rc && i < count; i++) {
        long long value = rows[i].v[value_key] * scale;
        if (value <= 0) continue;
        nxprof_stack_folded(&syms, &rows[i], stack,
                            sizeof(stack));
        size_t k = 0;
        while (k < folded_count &&
               strcmp(folded[k].stack, stack))
            k++;
        if (k == folded_count) {
            folded[k].stack = strdup(stack);
            folded[k].value = 0;
            if (!folded[k].stack) { rc = -ENOMEM; break; }
            folded_count++;
        }
        folded[k].value += value;
    }
    for (size_t i = 0; !rc && i < folded_count; i++) {
        snprintf(line, sizeof(line), "%s %lld\n",
                 folded[i].stack, folded[i].value);
        rc = nxprof_out_append(line);
    }
    if (folded) {
        for (size_t i = 0; i < folded_count; i++)
            free(folded[i].stack);
        free(folded);
    }
    free(rows);
    nxprof_symbols_free(&syms);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
}

/* ---- pprof protobuf export ----
   google/pprof profile.proto wire format, gzip-compressed,
   encoded directly. Verified against `go tool pprof` in
   tests/profile.py when Go is present; PROFILE.md records
   the proof and limits (line numbers are 0: no DWARF line
   program is read). */
static void nxprof_pb_varint(NxProfBuf *buf,
                             unsigned long long value) {
    unsigned char bytes[10];
    int n = 0;
    do {
        bytes[n++] = (unsigned char)(value & 0x7f);
        value >>= 7;
        if (value) bytes[n - 1] |= 0x80;
    } while (value);
    nxprof_buf_put(buf, bytes, (size_t)n);
}
static void nxprof_pb_tag(NxProfBuf *buf, int field, int wire) {
    nxprof_pb_varint(buf, (unsigned long long)(field << 3 | wire));
}
static void nxprof_pb_int(NxProfBuf *buf, int field,
                          long long value) {
    nxprof_pb_tag(buf, field, 0);
    nxprof_pb_varint(buf, (unsigned long long)value);
}
static void nxprof_pb_msg(NxProfBuf *buf, int field,
                          const NxProfBuf *sub) {
    nxprof_pb_tag(buf, field, 2);
    nxprof_pb_varint(buf, sub->len);
    nxprof_buf_put(buf, sub->data, sub->len);
}
typedef struct {
    char **items;
    size_t count, cap;
} NxProfStrings;
static long long nxprof_string_id(NxProfStrings *table,
                                  const char *text) {
    for (size_t i = 0; i < table->count; i++)
        if (!strcmp(table->items[i], text)) return (long long)i;
    if (table->count == table->cap) {
        size_t next = table->cap ? table->cap * 2 : 64;
        char **grown = realloc(table->items,
                               next * sizeof(char *));
        if (!grown) return 0;
        table->items = grown;
        table->cap = next;
    }
    table->items[table->count] = strdup(text);
    if (!table->items[table->count]) return 0;
    return (long long)table->count++;
}
typedef struct {
    const char *type;
    const char *unit;
} NxProfValueType;
static int nxprof_dump_proto(NxProfStack *table, int slots,
                             int kind_filter, int sort_key,
                             const NxProfValueType *types,
                             int type_count, long long scale,
                             int locked, long long time_ns,
                             long long duration_ns,
                             const char *period_type,
                             const char *period_unit,
                             long long period) {
    nxprof_in_profiler++;
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    size_t count;
    NxProfStack *rows = nxprof_snapshot(
        table, slots, kind_filter, sort_key, locked, &count);
    NxProfStrings strings = {0};
    nxprof_string_id(&strings, ""); /* index 0 is empty */
    uintptr_t *pcs = malloc(sizeof(uintptr_t) *
                            (count * NXPROF_DEPTH + 1));
    size_t pc_count = 0;
    NxProfBuf profile = {0};
    int rc = 0;
    if (!rows || !pcs) rc = -ENOMEM;
    for (size_t i = 0; !rc && i < count; i++) {
        int kept = nxprof_kept_depth(&syms, &rows[i]);
        for (int f = 0; f < kept; f++) {
            long long offset;
            const char *name = nxprof_resolve(
                &syms, rows[i].frames[f], &offset);
            if (name && nxprof_frame_internal(name)) continue;
            uintptr_t pc = rows[i].frames[f];
            size_t k = 0;
            while (k < pc_count && pcs[k] != pc) k++;
            if (k == pc_count) pcs[pc_count++] = pc;
        }
    }
    for (int t = 0; !rc && t < type_count; t++) {
        NxProfBuf sub = {0};
        nxprof_pb_int(&sub, 1,
                      nxprof_string_id(&strings, types[t].type));
        nxprof_pb_int(&sub, 2,
                      nxprof_string_id(&strings, types[t].unit));
        nxprof_pb_msg(&profile, 1, &sub);
        free(sub.data);
        if (sub.failed) rc = -ENOMEM;
    }
    for (size_t i = 0; !rc && i < count; i++) {
        NxProfBuf sub = {0}, packed = {0};
        int kept = nxprof_kept_depth(&syms, &rows[i]);
        for (int f = 0; f < kept; f++) {
            long long offset;
            const char *name = nxprof_resolve(
                &syms, rows[i].frames[f], &offset);
            if (name && nxprof_frame_internal(name)) continue;
            size_t k = 0;
            while (k < pc_count && pcs[k] != rows[i].frames[f])
                k++;
            nxprof_pb_varint(&packed, (unsigned long long)k + 1);
        }
        nxprof_pb_msg(&sub, 1, &packed);
        free(packed.data);
        NxProfBuf values = {0};
        for (int t = 0; t < type_count; t++) {
            long long value;
            if (table == nxprof_cpu_table)
                value = t == 0 ? rows[i].v[0]
                               : rows[i].v[0] * period;
            else
                value = rows[i].v[t] * scale;
            nxprof_pb_varint(&values,
                             (unsigned long long)value);
        }
        nxprof_pb_msg(&sub, 2, &values);
        free(values.data);
        if (rows[i].kind) {
            NxProfBuf label = {0};
            nxprof_pb_int(&label, 1,
                          nxprof_string_id(&strings, "kind"));
            nxprof_pb_int(&label, 2, nxprof_string_id(
                &strings, nxprof_kind_name(rows[i].kind)));
            nxprof_pb_msg(&sub, 3, &label);
            free(label.data);
        }
        nxprof_pb_msg(&profile, 2, &sub);
        free(sub.data);
        if (sub.failed) rc = -ENOMEM;
    }
    if (!rc) {
        NxProfBuf sub = {0};
        nxprof_pb_int(&sub, 1, 1);
        nxprof_pb_int(&sub, 2, (long long)syms.base);
        nxprof_pb_int(&sub, 5, nxprof_string_id(
            &strings, syms.exe_path[0] ? syms.exe_path : "Nox"));
        nxprof_pb_int(&sub, 7, 1); /* has_functions */
        nxprof_pb_msg(&profile, 3, &sub);
        free(sub.data);
        if (sub.failed) rc = -ENOMEM;
    }
    for (size_t k = 0; !rc && k < pc_count; k++) {
        long long offset;
        const char *name = nxprof_resolve(&syms, pcs[k], &offset);
        char fallback[32];
        if (!name) {
            snprintf(fallback, sizeof(fallback), "0x%llx",
                     (unsigned long long)pcs[k]);
            name = fallback;
        }
        NxProfBuf line = {0}, loc = {0}, fn = {0};
        nxprof_pb_int(&line, 1, (long long)k + 1);
        nxprof_pb_int(&line, 2, 0);
        nxprof_pb_int(&loc, 1, (long long)k + 1);
        nxprof_pb_int(&loc, 2, 1);
        nxprof_pb_int(&loc, 3, (long long)pcs[k]);
        nxprof_pb_msg(&loc, 4, &line);
        nxprof_pb_msg(&profile, 4, &loc);
        nxprof_pb_int(&fn, 1, (long long)k + 1);
        nxprof_pb_int(&fn, 2, nxprof_string_id(&strings, name));
        nxprof_pb_int(&fn, 3, nxprof_string_id(&strings, name));
        nxprof_pb_int(&fn, 4, nxprof_string_id(
            &strings, syms.exe_path[0] ? syms.exe_path : ""));
        nxprof_pb_msg(&profile, 5, &fn);
        free(line.data); free(loc.data); free(fn.data);
        if (loc.failed || fn.failed) rc = -ENOMEM;
    }
    long long period_type_id = period_type
        ? nxprof_string_id(&strings, period_type) : 0;
    long long period_unit_id = period_type
        ? nxprof_string_id(&strings, period_unit) : 0;
    for (size_t i = 0; !rc && i < strings.count; i++) {
        NxProfBuf sub = {0};
        nxprof_buf_put(&sub, strings.items[i],
                       strlen(strings.items[i]));
        nxprof_pb_msg(&profile, 6, &sub);
        free(sub.data);
        if (sub.failed) rc = -ENOMEM;
    }
    if (!rc && time_ns) nxprof_pb_int(&profile, 9, time_ns);
    if (!rc && duration_ns)
        nxprof_pb_int(&profile, 10, duration_ns);
    if (!rc && period_type) {
        NxProfBuf sub = {0};
        nxprof_pb_int(&sub, 1, period_type_id);
        nxprof_pb_int(&sub, 2, period_unit_id);
        nxprof_pb_msg(&profile, 11, &sub);
        free(sub.data);
        nxprof_pb_int(&profile, 12, period);
        if (sub.failed) rc = -ENOMEM;
    }
    if (!rc && profile.failed) rc = -ENOMEM;
    out_len = 0;
    if (!rc) {
        /* pprof wire format is gzip-compressed protobuf.
           Stored (uncompressed) deflate blocks keep this
           dependency-free; Go tool pprof reads it directly. */
        static const unsigned char gzip_head[10] = {
            0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 255
        };
        NxProfBuf gz = {0};
        nxprof_buf_put(&gz, gzip_head, sizeof(gzip_head));
        size_t at = 0;
        do {
            size_t chunk = profile.len - at;
            if (chunk > 65535) chunk = 65535;
            unsigned char block_head[5];
            block_head[0] =
                (unsigned char)(at + chunk >= profile.len);
            block_head[1] = (unsigned char)(chunk & 0xff);
            block_head[2] = (unsigned char)(chunk >> 8);
            block_head[3] =
                (unsigned char)(~chunk & 0xff);
            block_head[4] =
                (unsigned char)((~chunk >> 8) & 0xff);
            nxprof_buf_put(&gz, block_head, sizeof(block_head));
            nxprof_buf_put(&gz, profile.data + at, chunk);
            at += chunk;
        } while (at < profile.len);
        unsigned int crc = 0xffffffffu;
        for (size_t i = 0; i < profile.len; i++) {
            crc ^= profile.data[i];
            for (int bit = 0; bit < 8; bit++)
                crc = (crc >> 1) ^
                      (0xedb88320u & (unsigned int)-(int)(crc & 1));
        }
        crc ^= 0xffffffffu;
        unsigned char trailer[8];
        unsigned int isize = (unsigned int)profile.len;
        memcpy(trailer, &crc, 4);
        memcpy(trailer + 4, &isize, 4);
        nxprof_buf_put(&gz, trailer, sizeof(trailer));
        if (gz.failed ||
            buf_append(&out_buf, &out_len, &out_cap, gz.data,
                       gz.len))
            rc = -ENOMEM;
        free(gz.data);
    }
    free(profile.data);
    free(pcs);
    free(rows);
    for (size_t i = 0; i < strings.count; i++)
        free(strings.items[i]);
    free(strings.items);
    nxprof_symbols_free(&syms);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
}
#endif /* _WIN32 core */
