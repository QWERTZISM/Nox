/* SPDX-License-Identifier: MIT */
/* Profiler capture (0.110): CPU sampler, heap site tracking,
   block/mutex contention, env autostart. Tables, symbolisation
   and dump formats are in profile_core.inc; PROFILE.md is the
   contract. Windows: labelled -ENOSYS, hooks are no-ops. */
#ifndef _WIN32
#if defined(__linux__) && !defined(_NIX_LIBC_H)
#include <dirent.h>
#endif
/* ---- CPU sampling profiler ---- */
#if defined(__linux__) && (defined(__x86_64__) || \
    defined(__aarch64__)) && !defined(_NIX_LIBC_H)
#define NXPROF_CPU_AVAILABLE 1
static struct sigaction nxprof_old_action;
static void nxprof_handler(int sig, siginfo_t *info, void *ctx) {
    (void)sig; (void)info;
    ucontext_t *uc = (ucontext_t *)ctx;
#if defined(__x86_64__)
    uintptr_t pc = (uintptr_t)uc->uc_mcontext.gregs[REG_RIP];
#else
    uintptr_t pc = (uintptr_t)uc->uc_mcontext.pc;
#endif
    if (!pc) {
        __atomic_add_fetch(&nxprof_cpu_dropped, 1,
                           __ATOMIC_RELAXED);
        return;
    }
    uintptr_t frames[NXPROF_DEPTH];
    int depth = 0;
    frames[depth++] = pc;
    if (backtrace) {
        void *raw[NXPROF_DEPTH + 4];
        int got = backtrace(raw, NXPROF_DEPTH + 4);
        /* raw[0]=handler, raw[1]=signal trampoline,
           raw[2]=interrupted PC (already frames[0]); callers
           follow from raw[3]. */
        for (int i = 3; i < got && depth < NXPROF_DEPTH; i++)
            frames[depth++] = (uintptr_t)raw[i];
    }
    __atomic_add_fetch(&nxprof_cpu_samples, 1, __ATOMIC_RELAXED);
    size_t at = (size_t)nxprof_hash(0, frames, depth) &
                (NXPROF_CPU_SLOTS - 1);
    for (int probe = 0; probe < 128; probe++) {
        NxProfStack *entry =
            &nxprof_cpu_table[(at + probe) &
                              (NXPROF_CPU_SLOTS - 1)];
        int state = __atomic_load_n(&entry->state,
                                    __ATOMIC_ACQUIRE);
        if (state == 2 &&
            nxprof_same(entry, 0, frames, depth)) {
            __atomic_add_fetch(&entry->v[0], 1,
                               __ATOMIC_RELAXED);
            return;
        }
        if (state == 0) {
            int expected = 0;
            if (!__atomic_compare_exchange_n(
                    &entry->state, &expected, 1, 0,
                    __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
                continue; /* lost the claim; probe on */
            entry->kind = 0;
            entry->depth = depth;
            for (int i = 0; i < depth; i++)
                entry->frames[i] = frames[i];
            entry->v[0] = 1;
            entry->v[1] = entry->v[2] = entry->v[3] = 0;
            entry->max_ns = 0;
            __atomic_store_n(&entry->state, 2,
                             __ATOMIC_RELEASE);
            return;
        }
        /* state 1: another thread is claiming; probing past
           it may duplicate this stack, merged at dump. */
    }
    __atomic_add_fetch(&nxprof_cpu_dropped, 1, __ATOMIC_RELAXED);
}
int nx2_profile_cpu_start(long long hz) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    if (__atomic_load_n(&nxprof_cpu_running, __ATOMIC_RELAXED))
        return -EBUSY;
    if (hz < 1 || hz > 10000) return -EINVAL;
    struct sigaction current;
    if (sigaction(SIGPROF, NULL, &current) != 0)
        return -errno;
    if (current.sa_handler != SIG_DFL &&
        current.sa_handler != SIG_IGN)
        return -EBUSY; /* someone else owns SIGPROF */
    if (backtrace) { /* warm unwind tables outside handler */
        void *warm[4];
        (void)backtrace(warm, 4);
    }
    /* Samples accumulate across start/stop cycles (the
       flamegraph endpoint renders the accumulated profile);
       PROFILE.md labels this deviation from Go. */
    nxprof_cpu_hz = hz;
    nxprof_cpu_start_ns = nxprof_now_ns();
    nxprof_cpu_epoch_ns = nxprof_epoch_ns();
    nxprof_cpu_stop_ns = 0;
    struct sigaction action;
    nxprof_zero(&action, sizeof(action));
    action.sa_sigaction = nxprof_handler;
    action.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGPROF, &action, &nxprof_old_action) != 0)
        return -errno;
    struct itimerval timer;
    nxprof_zero(&timer, sizeof(timer));
    timer.it_interval.tv_usec = (suseconds_t)(1000000 / hz);
    timer.it_value = timer.it_interval;
    if (setitimer(ITIMER_PROF, &timer, NULL) != 0) {
        sigaction(SIGPROF, &nxprof_old_action, NULL);
        return -errno;
    }
    __atomic_store_n(&nxprof_cpu_running, 1, __ATOMIC_RELAXED);
    return 0;
}
static int nxprof_cpu_disarm(void) {
    if (!__atomic_load_n(&nxprof_cpu_running, __ATOMIC_RELAXED))
        return -EINVAL;
    struct itimerval timer;
    nxprof_zero(&timer, sizeof(timer));
    setitimer(ITIMER_PROF, &timer, NULL);
    sigaction(SIGPROF, &nxprof_old_action, NULL);
    __atomic_store_n(&nxprof_cpu_running, 0, __ATOMIC_RELAXED);
    nxprof_cpu_stop_ns = nxprof_now_ns();
    return 0;
}
#else
int nx2_profile_cpu_start(long long hz) {
    (void)hz;
    return -ENOSYS;
}
static int nxprof_cpu_disarm(void) { return -ENOSYS; }
#endif
long long nx2_profile_cpu_samples(void) {
    return __atomic_load_n(&nxprof_cpu_samples,
                           __ATOMIC_RELAXED);
}
int nx2_profile_cpu_text(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    nxprof_in_profiler++;
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    size_t count;
    NxProfStack *rows = nxprof_snapshot(
        nxprof_cpu_table, NXPROF_CPU_SLOTS, 0, 0, 0, &count);
    out_len = 0;
    int rc = rows ? 0 : -ENOMEM;
    char line[4352], stack[4096];
    if (!rc) {
        snprintf(line, sizeof(line),
                 "cpu profile: %lld samples at %lld Hz, %lld "
                 "dropped, %zu distinct stacks "
                 "(SIGPROF/ITIMER_PROF, process CPU time, "
                 "symbols: %s)\ncount pc symbol\n",
                 nx2_profile_cpu_samples(), nxprof_cpu_hz,
                 __atomic_load_n(&nxprof_cpu_dropped,
                                 __ATOMIC_RELAXED),
                 count,
                 syms.from_symtab ? "ELF symtab+dladdr"
                                  : "dladdr/hex (stripped?)");
        rc = nxprof_out_append(line);
    }
    for (size_t i = 0; !rc && i < count && i < 50; i++) {
        long long offset;
        const char *name = nxprof_resolve(
            &syms, rows[i].frames[0], &offset);
        snprintf(line, sizeof(line), "%lld 0x%llx %s+%lld\n",
                 rows[i].v[0],
                 (unsigned long long)rows[i].frames[0],
                 name ? name : "?", offset);
        rc = nxprof_out_append(line);
    }
    if (!rc)
        rc = nxprof_out_append(
            "stacks (folded root;...;leaf count):\n");
    /* Merge identical symbolised stacks (PC granularity
       would otherwise repeat folded lines). */
    typedef struct { char *stack; long long value; } CpuRow;
    CpuRow *merged = malloc(sizeof(CpuRow) *
                            (count ? count : 1));
    size_t merged_count = 0;
    if (!merged) rc = -ENOMEM;
    for (size_t i = 0; !rc && i < count; i++) {
        nxprof_stack_folded(&syms, &rows[i], stack,
                            sizeof(stack));
        size_t k = 0;
        while (k < merged_count &&
               strcmp(merged[k].stack, stack))
            k++;
        if (k == merged_count) {
            merged[k].stack = strdup(stack);
            merged[k].value = 0;
            if (!merged[k].stack) { rc = -ENOMEM; break; }
            merged_count++;
        }
        merged[k].value += rows[i].v[0];
    }
    for (size_t i = 0; !rc && i < merged_count; i++) {
        snprintf(line, sizeof(line), "%s %lld\n",
                 merged[i].stack, merged[i].value);
        rc = nxprof_out_append(line);
    }
    if (merged) {
        for (size_t i = 0; i < merged_count; i++)
            free(merged[i].stack);
        free(merged);
    }
    free(rows);
    nxprof_symbols_free(&syms);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
}
int nx2_profile_cpu_stop(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    int rc = nxprof_cpu_disarm();
    if (rc) return rc;
    return nx2_profile_cpu_text();
}
int nx2_profile_cpu_folded(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    char comment[128];
    snprintf(comment, sizeof(comment),
             "# nix-profile cpu folded value=samples hz=%lld\n",
             nxprof_cpu_hz);
    return nxprof_dump_folded(nxprof_cpu_table,
                              NXPROF_CPU_SLOTS, 0, 0, 1, 0,
                              comment);
}
int nx2_profile_cpu_proto(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    static const NxProfValueType types[] = {
        {"samples", "count"}, {"cpu", "nanoseconds"}
    };
    long long period = nxprof_cpu_hz
                           ? 1000000000LL / nxprof_cpu_hz : 0;
    long long duration = nxprof_cpu_stop_ns
        ? nxprof_cpu_stop_ns - nxprof_cpu_start_ns
        : nxprof_now_ns() - nxprof_cpu_start_ns;
    return nxprof_dump_proto(
        nxprof_cpu_table, NXPROF_CPU_SLOTS, 0, 0, types, 2, 1,
        0, nxprof_cpu_epoch_ns, duration, "cpu", "nanoseconds",
        period);
}
/* Legacy 0.91 entry points. */
int nx2_pprof_profile_start(long long hz) {
    return nx2_profile_cpu_start(hz);
}
int nx2_pprof_profile_stop(void) {
    return nx2_profile_cpu_stop();
}
long long nx2_pprof_profile_samples(void) {
    return nx2_profile_cpu_samples();
}

/* ---- heap allocation-site profile ---- */
#if defined(__linux__) && defined(__GLIBC__) && \
    !defined(__SANITIZE_THREAD__)
#define NXPROF_HEAP_AVAILABLE 1
#endif
/* NxProfLive + live table: profile_core.inc (lazy, 0.113). */
static void nxprof_live_insert(void *ptr, int stack,
                               long long bytes) {
    size_t at = (size_t)(((uintptr_t)ptr >> 4) * 2654435761u) &
                (NXPROF_LIVE_SLOTS - 1);
    size_t tombstone = NXPROF_LIVE_SLOTS;
    for (int probe = 0; probe < NXPROF_LIVE_SLOTS; probe++) {
        NxProfLive *entry =
            &nxprof_live_table[(at + probe) &
                               (NXPROF_LIVE_SLOTS - 1)];
        if (entry->state == 1 && entry->ptr == ptr) {
            entry->stack = stack;
            entry->bytes = bytes;
            return;
        }
        if (entry->state == 2 &&
            tombstone == NXPROF_LIVE_SLOTS)
            tombstone = (at + probe) & (NXPROF_LIVE_SLOTS - 1);
        if (entry->state == 0) {
            size_t use = tombstone != NXPROF_LIVE_SLOTS
                             ? tombstone
                             : (at + probe) &
                                   (NXPROF_LIVE_SLOTS - 1);
            nxprof_live_table[use].ptr = ptr;
            nxprof_live_table[use].stack = stack;
            nxprof_live_table[use].bytes = bytes;
            nxprof_live_table[use].state = 1;
            return;
        }
    }
    __atomic_add_fetch(&nxprof_heap_dropped, 1,
                       __ATOMIC_RELAXED);
}
static NxProfLive *nxprof_live_find(void *ptr) {
    size_t at = (size_t)(((uintptr_t)ptr >> 4) * 2654435761u) &
                (NXPROF_LIVE_SLOTS - 1);
    for (int probe = 0; probe < NXPROF_LIVE_SLOTS; probe++) {
        NxProfLive *entry =
            &nxprof_live_table[(at + probe) &
                               (NXPROF_LIVE_SLOTS - 1)];
        if (entry->state == 0) return NULL;
        if (entry->state == 1 && entry->ptr == ptr)
            return entry;
    }
    return NULL;
}
/* Called from the alloc interposition wrappers after a real
   allocation succeeds. Rate 1 = exact; rate N records every
   Nth allocation and dumps scale by N (labelled sampled). */
static void nxprof_alloc_note(void *ptr, size_t bytes) {
    if (!ptr || nxprof_in_profiler ||
        !__atomic_load_n(&nxprof_heap_on, __ATOMIC_RELAXED))
        return;
    long long seen = __atomic_add_fetch(&nxprof_heap_seen, 1,
                                        __ATOMIC_RELAXED);
    if (nxprof_heap_rate > 1 && seen % nxprof_heap_rate != 0)
        return;
    uintptr_t frames[NXPROF_DEPTH];
    int depth = nxprof_capture(frames, NXPROF_DEPTH, 2);
    if (!depth) {
        frames[0] = (uintptr_t)nxprof_alloc_note;
        depth = 1;
    }
    nxprof_in_profiler++;
    nxprof_lock();
    NxProfStack *entry = nxprof_intern_locked(
        nxprof_heap_table, NXPROF_HEAP_SLOTS, 0, frames, depth);
    if (entry) {
        entry->v[0]++;
        entry->v[1] += (long long)bytes;
        entry->v[2]++;
        entry->v[3] += (long long)bytes;
        nxprof_live_insert(ptr,
                           (int)(entry - nxprof_heap_table),
                           (long long)bytes);
    } else {
        __atomic_add_fetch(&nxprof_heap_dropped, 1,
                           __ATOMIC_RELAXED);
    }
    nxprof_unlock();
    nxprof_in_profiler--;
}
static void nxprof_free_note(void *ptr) {
    if (!ptr || nxprof_in_profiler ||
        !__atomic_load_n(&nxprof_heap_on, __ATOMIC_RELAXED))
        return;
    nxprof_lock();
    NxProfLive *live = nxprof_live_find(ptr);
    if (live) {
        NxProfStack *entry = &nxprof_heap_table[live->stack];
        if (entry->state == 2) {
            entry->v[2]--;
            entry->v[3] -= live->bytes;
        }
        live->state = 2;
        live->ptr = NULL;
    }
    nxprof_unlock();
}
static __attribute__((unused)) void nxprof_realloc_note(
                                void *old_ptr, void *new_ptr,
                                size_t bytes) {
    if (old_ptr && (new_ptr || !bytes))
        nxprof_free_note(old_ptr);
    if (new_ptr && bytes) nxprof_alloc_note(new_ptr, bytes);
}
int nx2_profile_heap_start(long long rate) {
    if (nxprof_ensure_tables()) return -ENOMEM;
#ifndef NXPROF_HEAP_AVAILABLE
    (void)rate;
    return -ENOSYS;
#else
    if (__atomic_load_n(&nxprof_heap_on, __ATOMIC_RELAXED))
        return -EBUSY;
    if (rate < 1 || rate > 1000000) return -EINVAL;
    if (backtrace) {
        void *warm[4];
        (void)backtrace(warm, 4);
    }
    nxprof_lock();
    nxprof_clear(nxprof_heap_table, NXPROF_HEAP_SLOTS);
    nxprof_zero(nxprof_live_table,
                NXPROF_LIVE_SLOTS * sizeof(NxProfLive));
    nxprof_unlock();
    nxprof_heap_rate = rate;
    __atomic_store_n(&nxprof_heap_seen, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&nxprof_heap_dropped, 0,
                     __ATOMIC_RELAXED);
    __atomic_store_n(&nxprof_heap_on, 1, __ATOMIC_RELAXED);
    return 0;
#endif
}
static __attribute__((unused)) int nxprof_heap_text_locked(void) {
    nxprof_in_profiler++;
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    size_t count;
    NxProfStack *rows = nxprof_snapshot(
        nxprof_heap_table, NXPROF_HEAP_SLOTS, 0, 3, 1, &count);
    out_len = 0;
    int rc = rows ? 0 : -ENOMEM;
    long long totals[4] = {0, 0, 0, 0};
    for (size_t i = 0; i < count; i++)
        for (int k = 0; k < 4; k++)
            totals[k] += rows[i].v[k] * nxprof_heap_rate;
    char line[4352], stack[4096];
    if (!rc) {
        snprintf(line, sizeof(line),
                 "heap profile: alloc_objects=%lld "
                 "alloc_bytes=%lld inuse_objects=%lld "
                 "inuse_bytes=%lld rate=%lld%s dropped=%lld "
                 "sites=%zu (symbols: %s)\n"
                 "alloc_objects alloc_bytes inuse_objects "
                 "inuse_bytes stack\n",
                 totals[0], totals[1], totals[2], totals[3],
                 nxprof_heap_rate,
                 nxprof_heap_rate > 1 ? " sampled-scaled" : "",
                 __atomic_load_n(&nxprof_heap_dropped,
                                 __ATOMIC_RELAXED),
                 count,
                 syms.from_symtab ? "ELF symtab+dladdr"
                                  : "dladdr/hex (stripped?)");
        rc = nxprof_out_append(line);
    }
    for (size_t i = 0; !rc && i < count; i++) {
        nxprof_stack_folded(&syms, &rows[i], stack,
                            sizeof(stack));
        snprintf(line, sizeof(line), "%lld %lld %lld %lld %s\n",
                 rows[i].v[0] * nxprof_heap_rate,
                 rows[i].v[1] * nxprof_heap_rate,
                 rows[i].v[2] * nxprof_heap_rate,
                 rows[i].v[3] * nxprof_heap_rate, stack);
        rc = nxprof_out_append(line);
    }
    free(rows);
    nxprof_symbols_free(&syms);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
}
int nx2_profile_heap_text(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
#ifndef NXPROF_HEAP_AVAILABLE
    out_len = 0;
    int rc = nxprof_out_append(
        "heap profile: unavailable on this platform "
        "(allocation-site tracking needs Linux/glibc "
        "interposition)\n");
    return rc ? rc : (int)out_len;
#else
    return nxprof_heap_text_locked();
#endif
}
int nx2_profile_heap_stop(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    if (!__atomic_load_n(&nxprof_heap_on, __ATOMIC_RELAXED))
        return -EINVAL;
    __atomic_store_n(&nxprof_heap_on, 0, __ATOMIC_RELAXED);
    return nx2_profile_heap_text();
}
long long nx2_profile_heap_enabled(void) {
    return __atomic_load_n(&nxprof_heap_on, __ATOMIC_RELAXED);
}
int nx2_profile_heap_folded(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    char comment[160];
    snprintf(comment, sizeof(comment),
             "# nix-profile heap folded value=alloc_bytes "
             "rate=%lld\n", nxprof_heap_rate);
    return nxprof_dump_folded(nxprof_heap_table,
                              NXPROF_HEAP_SLOTS, 0, 1,
                              nxprof_heap_rate, 1, comment);
}
int nx2_profile_heap_proto(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    static const NxProfValueType types[] = {
        {"alloc_objects", "count"}, {"alloc_space", "bytes"},
        {"inuse_objects", "count"}, {"inuse_space", "bytes"}
    };
    return nxprof_dump_proto(nxprof_heap_table,
                             NXPROF_HEAP_SLOTS, 0, 3, types, 4,
                             nxprof_heap_rate, 1, 0, 0,
                             "space", "bytes", 1);
}

/* ---- block / mutex contention profile ---- */
static int nxprof_block_enabled(void) {
    return __atomic_load_n(&nxprof_block_on,
                           __ATOMIC_RELAXED);
}
static void nxprof_block_note_stack(int kind, long long ns,
                                    const uintptr_t *frames,
                                    int depth) {
    if (!nxprof_block_enabled() || ns < nxprof_block_min_ns)
        return;
    if (!depth) {
        static uintptr_t fallback;
        fallback = (uintptr_t)nxprof_block_note_stack;
        frames = &fallback;
        depth = 1;
    }
    nxprof_lock();
    NxProfStack *entry = nxprof_intern_locked(
        nxprof_block_table, NXPROF_BLOCK_SLOTS, kind, frames,
        depth);
    if (entry) {
        entry->v[0]++;
        entry->v[1] += ns;
        if (ns > entry->max_ns) entry->max_ns = ns;
    } else {
        __atomic_add_fetch(&nxprof_block_dropped, 1,
                           __ATOMIC_RELAXED);
    }
    nxprof_unlock();
}
/* Public note for waits implemented in Nox (RwLock polling):
   captures the caller's stack, skipping the seam frame and
   the std/sync.nx frame; kind carries the wait type. */
long long nx2_profile_block_note(long long kind, long long ns) {
    if (!nxprof_block_enabled()) return 0;
    uintptr_t frames[NXPROF_DEPTH];
    int depth = nxprof_capture(frames, NXPROF_DEPTH, 2);
    nxprof_block_note_stack((int)kind, ns, frames, depth);
    return 1;
}
int nx2_profile_block_start(long long min_ns) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    if (__atomic_load_n(&nxprof_block_on, __ATOMIC_RELAXED))
        return -EBUSY;
    if (min_ns < 0) return -EINVAL;
    nxprof_lock();
    nxprof_clear(nxprof_block_table, NXPROF_BLOCK_SLOTS);
    nxprof_unlock();
    nxprof_block_min_ns = min_ns;
    __atomic_store_n(&nxprof_block_dropped, 0,
                     __ATOMIC_RELAXED);
    __atomic_store_n(&nxprof_block_on, 1, __ATOMIC_RELAXED);
    return 0;
}
static int nxprof_block_text(int kind_filter,
                             const char *title) {
    nxprof_in_profiler++;
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    size_t count;
    NxProfStack *rows = nxprof_snapshot(
        nxprof_block_table, NXPROF_BLOCK_SLOTS, kind_filter, 1,
        1, &count);
    out_len = 0;
    int rc = rows ? 0 : -ENOMEM;
    long long events = 0, delay = 0;
    for (size_t i = 0; i < count; i++) {
        events += rows[i].v[0];
        delay += rows[i].v[1];
    }
    char line[4352], stack[4096];
    if (!rc) {
        snprintf(line, sizeof(line),
                 "%s profile: events=%lld delay_ns=%lld "
                 "min_ns=%lld dropped=%lld sites=%zu\n"
                 "kind count total_ns max_ns stack\n",
                 title, events, delay, nxprof_block_min_ns,
                 __atomic_load_n(&nxprof_block_dropped,
                                 __ATOMIC_RELAXED),
                 count);
        rc = nxprof_out_append(line);
    }
    for (size_t i = 0; !rc && i < count; i++) {
        nxprof_stack_folded(&syms, &rows[i], stack,
                            sizeof(stack));
        snprintf(line, sizeof(line), "%s %lld %lld %lld %s\n",
                 nxprof_kind_name(rows[i].kind), rows[i].v[0],
                 rows[i].v[1], rows[i].max_ns, stack);
        rc = nxprof_out_append(line);
    }
    free(rows);
    nxprof_symbols_free(&syms);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
}
int nx2_profile_block_text(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    return nxprof_block_text(0, "block");
}
int nx2_profile_mutex_text(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    return nxprof_block_text(-1, "mutex");
}
int nx2_profile_block_stop(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    if (!__atomic_load_n(&nxprof_block_on, __ATOMIC_RELAXED))
        return -EINVAL;
    __atomic_store_n(&nxprof_block_on, 0, __ATOMIC_RELAXED);
    return nx2_profile_block_text();
}
long long nx2_profile_block_enabled(void) {
    return nxprof_block_enabled();
}
int nx2_profile_block_folded(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    return nxprof_dump_folded(
        nxprof_block_table, NXPROF_BLOCK_SLOTS, 0, 1, 1, 1,
        "# nix-profile block folded value=delay_ns\n");
}
int nx2_profile_mutex_folded(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    return nxprof_dump_folded(
        nxprof_block_table, NXPROF_BLOCK_SLOTS, -1, 1, 1, 1,
        "# nix-profile mutex folded value=delay_ns\n");
}
static int nxprof_block_proto(int kind_filter) {
    static const NxProfValueType types[] = {
        {"contentions", "count"}, {"delay", "nanoseconds"}
    };
    return nxprof_dump_proto(nxprof_block_table,
                             NXPROF_BLOCK_SLOTS, kind_filter, 1,
                             types, 2, 1, 1, 0, 0,
                             "contentions", "count", 1);
}
int nx2_profile_block_proto(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    return nxprof_block_proto(0);
}
int nx2_profile_mutex_proto(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    return nxprof_block_proto(-1);
}
int nx2_profile_symbol(long long pc) {
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    long long offset;
    const char *name = nxprof_resolve(&syms, (uintptr_t)pc,
                                      &offset);
    char line[512];
    snprintf(line, sizeof(line), "%s+%lld\n",
             name ? name : "?", offset);
    out_len = 0;
    int rc = nxprof_out_append(line);
    nxprof_symbols_free(&syms);
    return rc ? rc : (int)out_len;
}
/* Folded OS-thread profile: thread;<state>;<comm> 1 per
   thread (Linux /proc; labelled -ENOSYS elsewhere). The
   goroutine endpoint appends this to the fiber folded dump
   so reactor-worker processes still show their threads. */
int nx2_profile_threads_folded(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
#if defined(__linux__) && !defined(_NIX_LIBC_H)
    nxprof_in_profiler++;
    DIR *dir = opendir("/proc/self/task");
    if (!dir) { nxprof_in_profiler--; return -ENOSYS; }
    out_len = 0;
    int rc = nxprof_out_append(
        "# nix-profile thread folded value=count\n");
    struct dirent *entry;
    while (!rc && (entry = readdir(dir)) != NULL) {
        if (entry->d_name[0] == '.') continue;
        char path[512], line[1024];
        snprintf(path, sizeof(path), "/proc/self/task/%s/stat",
                 entry->d_name);
        FILE *f = fopen(path, "r");
        if (!f) continue;
        char *got = fgets(line, sizeof(line), f);
        fclose(f);
        if (!got) continue;
        char *open_paren = strchr(line, '(');
        char *close_paren = strrchr(line, ')');
        if (!open_paren || !close_paren) continue;
        *close_paren = '\0';
        char comm[128];
        snprintf(comm, sizeof(comm), "%s", open_paren + 1);
        for (char *q = comm; *q; q++)
            if (*q == ' ' || *q == ';' || *q == '\n') *q = '_';
        char *rest = close_paren + 1;
        while (*rest == ' ') rest++;
        char state = *rest ? *rest : '?';
        char out_line[256];
        snprintf(out_line, sizeof(out_line),
                 "thread;%c;%s 1\n", state, comm);
        rc = nxprof_out_append(out_line);
    }
    closedir(dir);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
#else
    return -ENOSYS;
#endif
}


/* ---- threadcreate profile (Go /threadcreate) ----
   Always recorded (thread creation is rare, Go parity):
   creator stack -> count. Reset with
   nx2_profile_threadcreate_reset. */
static void nxprof_thread_note(void) {
    if (nxprof_in_profiler) return;
    /* Threadcreate recording is always on (Go parity), so the
       first spawned thread allocates the lazy tables. */
    if (nxprof_ensure_tables()) return;
    uintptr_t frames[NXPROF_DEPTH];
    int depth = nxprof_capture(frames, NXPROF_DEPTH, 2);
    if (!depth) {
        frames[0] = (uintptr_t)nxprof_thread_note;
        depth = 1;
    }
    nxprof_in_profiler++;
    nxprof_lock();
    NxProfStack *entry = nxprof_intern_locked(
        nxprof_thread_table, NXPROF_THREAD_SLOTS, 0, frames,
        depth);
    if (entry) entry->v[0]++;
    else __atomic_add_fetch(&nxprof_thread_dropped, 1,
                            __ATOMIC_RELAXED);
    __atomic_add_fetch(&nxprof_thread_total, 1,
                       __ATOMIC_RELAXED);
    nxprof_unlock();
    nxprof_in_profiler--;
}
long long nx2_profile_threadcreate_count(void) {
    return __atomic_load_n(&nxprof_thread_total,
                           __ATOMIC_RELAXED);
}
int nx2_profile_threadcreate_reset(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    nxprof_lock();
    nxprof_clear(nxprof_thread_table, NXPROF_THREAD_SLOTS);
    nxprof_unlock();
    __atomic_store_n(&nxprof_thread_total, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&nxprof_thread_dropped, 0,
                     __ATOMIC_RELAXED);
    return 0;
}
int nx2_profile_threadcreate_text(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    nxprof_in_profiler++;
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    size_t count;
    NxProfStack *rows = nxprof_snapshot(
        nxprof_thread_table, NXPROF_THREAD_SLOTS, 0, 0, 1,
        &count);
    out_len = 0;
    int rc = rows ? 0 : -ENOMEM;
    char line[4352], stack[4096];
    if (!rc) {
        snprintf(line, sizeof(line),
                 "threadcreate profile: created=%lld "
                 "dropped=%lld sites=%zu\n"
                 "count creator_stack\n",
                 nx2_profile_threadcreate_count(),
                 __atomic_load_n(&nxprof_thread_dropped,
                                 __ATOMIC_RELAXED),
                 count);
        rc = nxprof_out_append(line);
    }
    for (size_t i = 0; !rc && i < count; i++) {
        nxprof_stack_folded(&syms, &rows[i], stack,
                            sizeof(stack));
        snprintf(line, sizeof(line), "%lld %s\n", rows[i].v[0],
                 stack);
        rc = nxprof_out_append(line);
    }
    free(rows);
    nxprof_symbols_free(&syms);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
}
int nx2_profile_threadcreate_folded(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    return nxprof_dump_folded(
        nxprof_thread_table, NXPROF_THREAD_SLOTS, 0, 0, 1, 1,
        "# nix-profile threadcreate folded value=count\n");
}
int nx2_profile_threadcreate_proto(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    static const NxProfValueType types[] = {
        {"thread", "count"}
    };
    return nxprof_dump_proto(nxprof_thread_table,
                             NXPROF_THREAD_SLOTS, 0, 0, types,
                             1, 1, 1, 0, 0, NULL, NULL, 0);
}

/* ---- delta profiles (Go ?seconds=N on heap/block/mutex/
   allocs/threadcreate): snapshot at begin, subtract at dump.
   One delta in flight per process; begin replaces any prior.
   Kinds: 1 heap/allocs, 2 block, 3 mutex, 4 threadcreate. */
static NxProfStack *nxprof_delta_rows;
static size_t nxprof_delta_count;
static int nxprof_delta_kind;
/* Delta table: profile_core.inc (lazy, 0.113). */
static void nxprof_delta_source(int kind, NxProfStack **table,
                                int *slots, int *filter,
                                int *sort_key) {
    if (kind == 1) {
        *table = nxprof_heap_table;
        *slots = NXPROF_HEAP_SLOTS; *filter = 0; *sort_key = 3;
    } else if (kind == 2 || kind == 3) {
        *table = nxprof_block_table;
        *slots = NXPROF_BLOCK_SLOTS;
        *filter = kind == 3 ? -1 : 0; *sort_key = 1;
    } else {
        *table = nxprof_thread_table;
        *slots = NXPROF_THREAD_SLOTS; *filter = 0; *sort_key = 0;
    }
}
int nx2_profile_delta_begin(long long kind) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    if (kind < 1 || kind > 4) return -EINVAL;
    NxProfStack *table; int slots, filter, sort_key;
    nxprof_delta_source((int)kind, &table, &slots, &filter,
                        &sort_key);
    nxprof_in_profiler++;
    size_t count;
    NxProfStack *rows = nxprof_snapshot(table, slots, filter,
                                        sort_key, 1, &count);
    nxprof_in_profiler--;
    if (!rows) return -ENOMEM;
    free(nxprof_delta_rows);
    nxprof_delta_rows = rows;
    nxprof_delta_count = count;
    nxprof_delta_kind = (int)kind;
    return 0;
}
/* Fill nxprof_delta_table with current-minus-begin rows.
   Returns row count or negative errno. */
static int nxprof_delta_build(void) {
    if (!nxprof_delta_kind) return -EINVAL;
    NxProfStack *table; int slots, filter, sort_key;
    nxprof_delta_source(nxprof_delta_kind, &table, &slots,
                        &filter, &sort_key);
    nxprof_in_profiler++;
    size_t count;
    NxProfStack *rows = nxprof_snapshot(table, slots, filter,
                                        sort_key, 1, &count);
    nxprof_in_profiler--;
    if (!rows) return -ENOMEM;
    nxprof_zero(nxprof_delta_table,
                NXPROF_HEAP_SLOTS * sizeof(NxProfStack));
    size_t used = 0;
    for (size_t i = 0; i < count && used < NXPROF_HEAP_SLOTS;
         i++) {
        NxProfStack row = rows[i];
        for (size_t j = 0; j < nxprof_delta_count; j++) {
            if (nxprof_same(&nxprof_delta_rows[j], row.kind,
                            row.frames, row.depth)) {
                for (int k = 0; k < 4; k++)
                    row.v[k] -= nxprof_delta_rows[j].v[k];
                break;
            }
        }
        if (!row.v[0] && !row.v[1] && !row.v[2] && !row.v[3])
            continue;
        row.state = 2;
        nxprof_delta_table[used++] = row;
    }
    free(rows);
    return (int)used;
}
int nx2_profile_delta_proto(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    int used = nxprof_delta_build();
    if (used < 0) return used;
    static const NxProfValueType heap_types[] = {
        {"alloc_objects", "count"}, {"alloc_space", "bytes"},
        {"inuse_objects", "count"}, {"inuse_space", "bytes"}
    };
    static const NxProfValueType block_types[] = {
        {"contentions", "count"}, {"delay", "nanoseconds"}
    };
    static const NxProfValueType thread_types[] = {
        {"thread", "count"}
    };
    if (nxprof_delta_kind == 1)
        return nxprof_dump_proto(
            nxprof_delta_table, NXPROF_HEAP_SLOTS, 0, 3,
            heap_types, 4, nxprof_heap_rate, 0, 0, 0,
            "space", "bytes", 1);
    if (nxprof_delta_kind == 4)
        return nxprof_dump_proto(
            nxprof_delta_table, NXPROF_HEAP_SLOTS, 0, 0,
            thread_types, 1, 1, 0, 0, 0, NULL, NULL, 0);
    return nxprof_dump_proto(nxprof_delta_table,
                             NXPROF_HEAP_SLOTS, 0, 1,
                             block_types, 2, 1, 0, 0, 0,
                             "contentions", "count", 1);
}
int nx2_profile_delta_folded(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    int used = nxprof_delta_build();
    if (used < 0) return used;
    int value_key = nxprof_delta_kind == 4 ? 0 : 1;
    long long scale = nxprof_delta_kind == 1
                          ? nxprof_heap_rate : 1;
    return nxprof_dump_folded(nxprof_delta_table,
                              NXPROF_HEAP_SLOTS, 0, value_key,
                              scale, 0,
                              "# nix-profile delta folded\n");
}
int nx2_profile_delta_text(void) {
    if (nxprof_ensure_tables()) return -ENOMEM;
    int used = nxprof_delta_build();
    if (used < 0) return used;
    nxprof_in_profiler++;
    NxProfSymbols syms;
    nxprof_symbols_load(&syms);
    size_t count;
    int sort_key = nxprof_delta_kind == 1 ? 3
                   : nxprof_delta_kind == 4 ? 0 : 1;
    NxProfStack *rows = nxprof_snapshot(
        nxprof_delta_table, NXPROF_HEAP_SLOTS, 0, sort_key, 0,
        &count);
    out_len = 0;
    int rc = rows ? 0 : -ENOMEM;
    char line[4352], stack[4096];
    static const char *names[] = {"-", "heap", "block",
                                  "mutex", "threadcreate"};
    if (!rc) {
        snprintf(line, sizeof(line),
                 "%s delta profile: sites=%zu\n"
                 "v0 v1 v2 v3 stack\n",
                 names[nxprof_delta_kind], count);
        rc = nxprof_out_append(line);
    }
    long long scale = nxprof_delta_kind == 1
                          ? nxprof_heap_rate : 1;
    for (size_t i = 0; !rc && i < count; i++) {
        nxprof_stack_folded(&syms, &rows[i], stack,
                            sizeof(stack));
        snprintf(line, sizeof(line),
                 "%lld %lld %lld %lld %s\n",
                 rows[i].v[0] * scale, rows[i].v[1] * scale,
                 rows[i].v[2] * scale, rows[i].v[3] * scale,
                 stack);
        rc = nxprof_out_append(line);
    }
    free(rows);
    nxprof_symbols_free(&syms);
    nxprof_in_profiler--;
    return rc ? rc : (int)out_len;
}

/* ---- env autostart (nx profile run) ----
   NIX_PROFILE=cpu,heap,block starts profilers before main in
   any program linking the seam; dumps land in NIX_PROFILE_DIR
   (default ".") at exit. Off unless the variable is set: the
   constructor cost when unset is one getenv. */
int nx2_pprof_fibers(void);
static int nxprof_env_want(const char *list, const char *name) {
    size_t n = strlen(name);
    const char *at = list;
    while (at && *at) {
        if (!strncmp(at, name, n) &&
            (at[n] == ',' || at[n] == '\0'))
            return 1;
        at = strchr(at, ',');
        if (at) at++;
    }
    return 0;
}
static void nxprof_env_write(const char *dir, const char *name) {
    char path[1024];
    snprintf(path, sizeof(path), "%s/%s", dir, name);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    if (out_len) fwrite(out_buf, 1, out_len, f);
    fclose(f);
}
static char nxprof_env_dir[512] = ".";
static int nxprof_env_cpu, nxprof_env_heap, nxprof_env_block;
static void nxprof_env_dump(void) {
    const char *dir = nxprof_env_dir;
    if (nxprof_env_cpu) {
        if (__atomic_load_n(&nxprof_cpu_running,
                            __ATOMIC_RELAXED))
            nxprof_cpu_disarm();
        if (nx2_profile_cpu_text() >= 0)
            nxprof_env_write(dir, "cpu.txt");
        if (nx2_profile_cpu_folded() >= 0)
            nxprof_env_write(dir, "cpu.folded");
        if (nx2_profile_cpu_proto() >= 0)
            nxprof_env_write(dir, "cpu.pprof");
    }
    if (nxprof_env_heap) {
        __atomic_store_n(&nxprof_heap_on, 0, __ATOMIC_RELAXED);
        if (nx2_profile_heap_text() >= 0)
            nxprof_env_write(dir, "heap.txt");
        if (nx2_profile_heap_folded() >= 0)
            nxprof_env_write(dir, "heap.folded");
        if (nx2_profile_heap_proto() >= 0)
            nxprof_env_write(dir, "heap.pprof");
    }
    if (nxprof_env_block) {
        __atomic_store_n(&nxprof_block_on, 0,
                         __ATOMIC_RELAXED);
        if (nx2_profile_block_text() >= 0)
            nxprof_env_write(dir, "block.txt");
        if (nx2_profile_block_folded() >= 0)
            nxprof_env_write(dir, "block.folded");
        if (nx2_profile_block_proto() >= 0)
            nxprof_env_write(dir, "block.pprof");
        if (nx2_profile_mutex_text() >= 0)
            nxprof_env_write(dir, "mutex.txt");
    }
    if (nx2_pprof_fibers() >= 0)
        nxprof_env_write(dir, "fibers.txt");
}
__attribute__((constructor)) static void nxprof_env_init(void) {
    const char *want = getenv("NIX_PROFILE");
    if (!want || !*want) return;
    const char *dir = getenv("NIX_PROFILE_DIR");
    if (dir && *dir)
        snprintf(nxprof_env_dir, sizeof(nxprof_env_dir), "%s",
                 dir);
    long long hz = 100;
    const char *hz_text = getenv("NIX_PROFILE_HZ");
    if (hz_text) {
        long long parsed = strtoll(hz_text, NULL, 10);
        if (parsed >= 1 && parsed <= 10000) hz = parsed;
    }
    long long rate = 1;
    const char *rate_text = getenv("NIX_PROFILE_HEAP_RATE");
    if (rate_text) {
        long long parsed = strtoll(rate_text, NULL, 10);
        if (parsed >= 1) rate = parsed;
    }
    if (nxprof_env_want(want, "heap"))
        nxprof_env_heap = nx2_profile_heap_start(rate) == 0;
    if (nxprof_env_want(want, "block"))
        nxprof_env_block = nx2_profile_block_start(1000) == 0;
    if (nxprof_env_want(want, "cpu"))
        nxprof_env_cpu = nx2_profile_cpu_start(hz) == 0;
    if (nxprof_env_cpu || nxprof_env_heap || nxprof_env_block)
        atexit(nxprof_env_dump);
}
#else /* _WIN32: labelled -ENOSYS, internal hooks are no-ops */
static long long nxprof_now_ns(void) { return 0; }
static int nxprof_capture(uintptr_t *frames, int max, int skip) {
    (void)frames; (void)max; (void)skip;
    return 0;
}
static int nxprof_block_enabled(void) { return 0; }
static void nxprof_block_note_stack(int kind, long long ns,
                                    const uintptr_t *frames,
                                    int depth) {
    (void)kind; (void)ns; (void)frames; (void)depth;
}
static void nxprof_alloc_note(void *ptr, size_t bytes) {
    (void)ptr; (void)bytes;
}
static void nxprof_free_note(void *ptr) { (void)ptr; }
static __attribute__((unused)) void nxprof_realloc_note(
                                void *old_ptr, void *new_ptr,
                                size_t bytes) {
    (void)old_ptr; (void)new_ptr; (void)bytes;
}
#define NXPROF_STUB_I(name) int name(void) { return -38; }
NXPROF_STUB_I(nx2_profile_cpu_stop)
NXPROF_STUB_I(nx2_profile_cpu_text)
NXPROF_STUB_I(nx2_profile_cpu_folded)
NXPROF_STUB_I(nx2_profile_cpu_proto)
NXPROF_STUB_I(nx2_profile_heap_stop)
NXPROF_STUB_I(nx2_profile_heap_text)
NXPROF_STUB_I(nx2_profile_heap_folded)
NXPROF_STUB_I(nx2_profile_heap_proto)
NXPROF_STUB_I(nx2_profile_block_stop)
NXPROF_STUB_I(nx2_profile_block_text)
NXPROF_STUB_I(nx2_profile_block_folded)
NXPROF_STUB_I(nx2_profile_block_proto)
NXPROF_STUB_I(nx2_profile_mutex_text)
NXPROF_STUB_I(nx2_profile_mutex_folded)
NXPROF_STUB_I(nx2_profile_mutex_proto)
NXPROF_STUB_I(nx2_profile_fibers_folded)
NXPROF_STUB_I(nx2_profile_fibers_proto)
NXPROF_STUB_I(nx2_profile_threadcreate_text)
NXPROF_STUB_I(nx2_profile_threadcreate_folded)
NXPROF_STUB_I(nx2_profile_threadcreate_proto)
NXPROF_STUB_I(nx2_profile_threadcreate_reset)
NXPROF_STUB_I(nx2_profile_delta_proto)
NXPROF_STUB_I(nx2_profile_delta_folded)
NXPROF_STUB_I(nx2_profile_delta_text)
NXPROF_STUB_I(nx2_profile_threads_folded)
int nx2_profile_cpu_start(long long hz) {
    (void)hz; return -38;
}
int nx2_profile_heap_start(long long rate) {
    (void)rate; return -38;
}
int nx2_profile_block_start(long long min_ns) {
    (void)min_ns; return -38;
}
int nx2_profile_symbol(long long pc) {
    (void)pc; return -38;
}
long long nx2_profile_cpu_samples(void) { return -38; }
long long nx2_profile_heap_enabled(void) { return 0; }
long long nx2_profile_block_enabled(void) { return 0; }
long long nx2_profile_block_note(long long kind, long long ns) {
    (void)kind; (void)ns; return 0;
}
long long nx2_profile_threadcreate_count(void) { return -38; }
int nx2_profile_delta_begin(long long kind) {
    (void)kind; return -38;
}
static void nxprof_thread_note(void) {}
int nx2_pprof_profile_start(long long hz) {
    (void)hz; return -38;
}
int nx2_pprof_profile_stop(void) { return -38; }
long long nx2_pprof_profile_samples(void) { return -38; }
#undef NXPROF_STUB_I
#endif /* _WIN32 */
