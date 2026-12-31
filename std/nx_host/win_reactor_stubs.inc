/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.85 split): win_reactor_stubs. Included by
   std/nx_host.c inside the _WIN32 branch, original order. */
/* ---- reactor via WSAPoll / signals / rlimit ---- */
enum { W_REACTOR_MAX = 64, W_REACTOR_FDS = 256 };
typedef struct {
    int used;
    int count;
    struct { int fd; int events; } entries[W_REACTOR_FDS];
} WReactor;
static WReactor w_reactors[W_REACTOR_MAX];
static SRWLOCK w_reactor_lock = SRWLOCK_INIT;
static void w_reactor_purge_fd(int fd) {
    AcquireSRWLockExclusive(&w_reactor_lock);
    for (int r = 0; r < W_REACTOR_MAX; r++) {
        if (!w_reactors[r].used) continue;
        int kept = 0;
        for (int i = 0; i < w_reactors[r].count; i++)
            if (w_reactors[r].entries[i].fd != fd)
                w_reactors[r].entries[kept++] = w_reactors[r].entries[i];
        w_reactors[r].count = kept;
    }
    ReleaseSRWLockExclusive(&w_reactor_lock);
}
int nx2_reactor_create(void) {
    int rc = w_wsa();
    if (rc) return rc;
    AcquireSRWLockExclusive(&w_reactor_lock);
    int id = -1;
    for (int i = 0; i < W_REACTOR_MAX; i++)
        if (!w_reactors[i].used) { id = i; break; }
    if (id >= 0) {
        w_reactors[id].used = 1;
        w_reactors[id].count = 0;
    }
    ReleaseSRWLockExclusive(&w_reactor_lock);
    return id < 0 ? -W_ENOSPC : id;
}
static int w_reactor_ctl(int ep, int fd, int events, int op) {
    /* op: 0 add, 1 mod, 2 del; epoll errno semantics. */
    if (op != 2) {
        int rc = w_sock_lookup(fd, NULL);
        if (rc) return rc;
    }
    if (ep < 0 || ep >= W_REACTOR_MAX) return -W_EBADF;
    AcquireSRWLockExclusive(&w_reactor_lock);
    WReactor *reactor = &w_reactors[ep];
    int result;
    if (!reactor->used) {
        result = -W_EBADF;
    } else {
        int at = -1;
        for (int i = 0; i < reactor->count; i++)
            if (reactor->entries[i].fd == fd) { at = i; break; }
        if (op == 0) {
            if (at >= 0) result = -W_EEXIST;
            else if (reactor->count >= W_REACTOR_FDS) result = -W_ENOSPC;
            else {
                reactor->entries[reactor->count].fd = fd;
                reactor->entries[reactor->count].events = events;
                reactor->count++;
                result = 0;
            }
        } else if (at < 0) {
            result = -W_ENOENT;
        } else if (op == 1) {
            reactor->entries[at].events = events;
            result = 0;
        } else {
            reactor->entries[at] = reactor->entries[--reactor->count];
            result = 0;
        }
    }
    ReleaseSRWLockExclusive(&w_reactor_lock);
    return result;
}
int nx2_reactor_add(int ep, int fd, int events) {
    return w_reactor_ctl(ep, fd, events, 0);
}
int nx2_reactor_mod(int ep, int fd, int events) {
    return w_reactor_ctl(ep, fd, events, 1);
}
int nx2_reactor_del(int ep, int fd) {
    return w_reactor_ctl(ep, fd, 0, 2);
}
int nx2_reactor_wait(int ep, long long timeout_ms) {
    if (ep < 0 || ep >= W_REACTOR_MAX) return -W_EBADF;
    struct { int fd; int events; } entries[W_REACTOR_FDS];
    int count;
    AcquireSRWLockShared(&w_reactor_lock);
    if (!w_reactors[ep].used) {
        ReleaseSRWLockShared(&w_reactor_lock);
        return -W_EBADF;
    }
    count = w_reactors[ep].count;
    memcpy(entries, w_reactors[ep].entries,
           sizeof(entries[0]) * (size_t)count);
    ReleaseSRWLockShared(&w_reactor_lock);
    if (!count) {
        if (timeout_ms != 0) Sleep(w_timeout_dword(timeout_ms));
        out_len = 0;
        return 0;
    }
    /* Level-triggered, like the epoll/kqueue surface here:
       WSAPoll reports current readiness on every wait. */
    WSAPOLLFD pfds[W_REACTOR_FDS];
    int index_of[W_REACTOR_FDS];
    int valid = 0, invalid = 0;
    for (int i = 0; i < count; i++) {
        SOCKET sock;
        if (w_sock_lookup(entries[i].fd, &sock)) { invalid++; continue; }
        pfds[valid].fd = sock;
        pfds[valid].events = 0;
        if (entries[i].events & 1) pfds[valid].events |= POLLIN;
        if (entries[i].events & 2) pfds[valid].events |= POLLOUT;
        pfds[valid].revents = 0;
        index_of[valid] = i;
        valid++;
    }
    int timeout = timeout_ms < 0 ? -1
                  : timeout_ms > INT_MAX ? INT_MAX : (int)timeout_ms;
    if (invalid && timeout != 0) timeout = 0;
    if (valid && WSAPoll(pfds, (ULONG)valid, timeout) < 0)
        return w_wsa_neg(WSAGetLastError());
    out_len = 0;
    int lines = 0, vi = 0;
    for (int i = 0; i < count; i++) {
        int mask;
        if (vi < valid && index_of[vi] == i) {
            if (!pfds[vi].revents) { vi++; continue; }
            mask = w_revents_mask(pfds[vi].revents);
            vi++;
        } else {
            mask = 4;
        }
        int rc = w_emit_ready(entries[i].fd, mask);
        if (rc) return rc;
        lines++;
    }
    return lines;
}
int nx2_reactor_close(int ep) {
    if (ep < 0 || ep >= W_REACTOR_MAX) return -W_EBADF;
    AcquireSRWLockExclusive(&w_reactor_lock);
    int ok = w_reactors[ep].used;
    if (ok) {
        w_reactors[ep].used = 0;
        w_reactors[ep].count = 0;
    }
    ReleaseSRWLockExclusive(&w_reactor_lock);
    return ok ? 0 : -W_EBADF;
}
static volatile LONG w_pending_signal;
static void w_signal_handler(int sig) {
    int linux_sig = sig == SIGINT ? 2
                    : sig == SIGTERM ? 15
                    : sig == SIGABRT ? 6
                    : sig == SIGFPE ? 8
                    : sig == SIGILL ? 4
                    : sig == SIGSEGV ? 11 : sig;
    InterlockedExchange(&w_pending_signal, linux_sig);
}
int nx2_signal_install(int sig) {
    /* .nx passes Linux numbers; Windows CRT signal() only
       supports this subset (SIGTERM is rarely delivered). */
    int win_sig;
    switch (sig) {
    case 2: win_sig = SIGINT; break;
    case 15: win_sig = SIGTERM; break;
    case 6: win_sig = SIGABRT; break;
    case 8: win_sig = SIGFPE; break;
    case 4: win_sig = SIGILL; break;
    case 11: win_sig = SIGSEGV; break;
    default: return -W_EINVAL;
    }
    return signal(win_sig, w_signal_handler) == SIG_ERR ? -W_EINVAL : 0;
}
int nx2_signal_pending(void) {
    return (int)InterlockedExchange(&w_pending_signal, 0);
}
int nx2_signal_pid(long long pid, int sig) {
    /* No POSIX signals on Windows; recycle handoff is
       unavailable and draining falls back to exit+respawn. */
    (void)pid; (void)sig; return -W_ENOSYS;
}
int nx2_rlimit_nofile(long long soft) {
    /* No RLIMIT_NOFILE on Windows; handles are not fd-capped
       (this seam's own socket table is 256). Report a large
       value so callers do not clamp concurrency to a tiny
       POSIX-style default. */
    (void)soft;
    return 16384;
}

/* ---- labelled -ENOSYS stubs: ssl / sqlite / compression /
   subprocess. No OpenSSL, sqlite3, zlib, bz2 or lzma library
   is in the Windows link line, and CreateProcess pipe capture
   (argv quoting, env block, reader threads) is not ported
   yet; these groups stay unavailable rather than faked. ---- */
#ifdef __GNUC__
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#endif
#define NX2_STUB_I(name, args) int name args { return -38; }
#define NX2_STUB_LL(name, args) long long name args { return -38; }
/* Item 26: POSIX-only fixed-arity shims (pty/terminal/
   X11 are Linux-labelled; these keep the symbol set
   complete on Windows and report ENOSYS). */
NX2_STUB_I(nx2_open_flags, (const char *path, int flags))
NX2_STUB_I(nx2_fcntl_int, (int fd, int cmd, int arg))
NX2_STUB_I(nx2_ioctl_ptr, (int fd, long long request, long long addr))
NX2_STUB_LL(nx2_xcreate_ic, (long long im, const char *n1,
    long long v1, const char *n2, long long v2))
NX2_STUB_I(nx2_pty_exec_prepare, (const char *file,
    long long argv_addr, long long env_addr, int env_count))
NX2_STUB_I(nx2_pty_exec_run, (int handle))
NX2_STUB_I(nx2_pty_exec_release, (int handle))
NX2_STUB_I(nx2_ssl_ctx_new, (int server, int verify))
NX2_STUB_I(nx2_ssl_ctx_free, (int ctx))
NX2_STUB_I(nx2_ssl_ctx_load_verify, (int ctx, const char *cafile, const char *capath))
NX2_STUB_I(nx2_ssl_ctx_load_cert, (int ctx, const char *certfile, const char *keyfile))
NX2_STUB_I(nx2_ssl_ctx_set_min_version, (int ctx, int version))
NX2_STUB_I(nx2_ssl_wrap, (int ctx, int fd, const char *hostname))
NX2_STUB_I(nx2_ssl_read, (int id, int max))
NX2_STUB_I(nx2_ssl_write_staged, (int id))
NX2_STUB_I(nx2_ssl_shutdown, (int id))
NX2_STUB_I(nx2_ssl_free, (int id))
NX2_STUB_LL(nx2_ssl_verify_result, (int id))
NX2_STUB_I(nx2_ssl_version, (int id))
NX2_STUB_I(nx2_ssl_cipher, (int id))
NX2_STUB_I(nx2_ssl_peer_subject, (int id))
NX2_STUB_I(nx2_ssl_ctx_set_alpn, (int ctx, const char *protocols))
NX2_STUB_I(nx2_ssl_alpn, (int id))
NX2_STUB_I(nx2_ssl_ctx_set_max_version, (int ctx, int v))
NX2_STUB_I(nx2_ssl_ctx_set_ciphers, (int ctx, const char *a))
NX2_STUB_I(nx2_ssl_ctx_set_ciphersuites, (int ctx, const char *a))
NX2_STUB_I(nx2_ssl_ctx_set_groups, (int ctx, const char *a))
NX2_STUB_I(nx2_ssl_ctx_set_verify, (int ctx, int v))
NX2_STUB_I(nx2_ssl_ctx_set_client_ca, (int ctx, const char *a))
NX2_STUB_I(nx2_ssl_ctx_set_tickets, (int ctx, int on))
NX2_STUB_I(nx2_ssl_ctx_set_session_cache, (int ctx, int mode, long long t))
NX2_STUB_I(nx2_ssl_ctx_rotate_ticket_keys, (int ctx))
NX2_STUB_I(nx2_ssl_ctx_add_sni, (int ctx, const char *a, const char *b, const char *c))
NX2_STUB_I(nx2_ssl_ctx_clear_sni, (int ctx))
NX2_STUB_I(nx2_ssl_ctx_set_sni_strict, (int ctx, int on))
NX2_STUB_I(nx2_ssl_ctx_load_cert_mem_staged, (int ctx))
NX2_STUB_I(nx2_ssl_ctx_load_key_file, (int ctx, const char *a))
NX2_STUB_I(nx2_ssl_ctx_load_key_mem_staged, (int ctx))
NX2_STUB_I(nx2_ssl_wrap_session, (int ctx, int fd, const char *h))
NX2_STUB_I(nx2_ssl_session_export, (int id))
NX2_STUB_I(nx2_ssl_session_reused, (int id))
NX2_STUB_I(nx2_ssl_info, (int id))
NX2_STUB_I(nx2_ssl_sni, (int id))
NX2_STUB_I(nx2_x509_inspect_file, (const char *a))
NX2_STUB_I(nx2_x509_inspect_staged, (void))
NX2_STUB_I(nx2_x509_verify_pair, (const char *a, const char *b))
NX2_STUB_I(nx2_x509_selfsigned, (const char *a, const char *b, const char *c, const char *d, long long days, const char *e))
NX2_STUB_I(nx2_x509_csr, (const char *a, const char *b, const char *c))
NX2_STUB_I(nx2_ec_account_key, (const char *a))
NX2_STUB_I(nx2_ec_sign_staged, (const char *a))
NX2_STUB_I(nx2_pprof_stats, (void))
NX2_STUB_I(nx2_pprof_threads, (void))
NX2_STUB_I(nx2_pprof_fibers, (void))
long long nx2_alloc_count(void) { return -1; }
long long nx2_alloc_bytes(void) { return -1; }
int nx2_ssl_last_error(void) {
    const char *text = "OpenSSL unavailable on Windows";
    buf_set(&err_buf, &err_len, &err_cap, text, strlen(text));
    return set_out_text(text);
}
long long nx2_ssl_last_verify(void) { return -1; }
NX2_STUB_I(nx2_sqlite_open, (const char *path))
NX2_STUB_I(nx2_sqlite_close, (int id))
NX2_STUB_I(nx2_sqlite_prepare, (int id, const char *sql))
NX2_STUB_I(nx2_sqlite_bind_int, (int stmt, int idx, long long value))
NX2_STUB_I(nx2_sqlite_bind_double, (int stmt, int idx, double value))
NX2_STUB_I(nx2_sqlite_bind_null, (int stmt, int idx))
NX2_STUB_I(nx2_sqlite_bind_text, (int stmt, int idx, const char *text))
NX2_STUB_I(nx2_sqlite_bind_staged, (int stmt, int idx, int kind))
NX2_STUB_I(nx2_sqlite_step, (int stmt))
NX2_STUB_I(nx2_sqlite_column_count, (int stmt))
NX2_STUB_I(nx2_sqlite_column_type, (int stmt, int i))
NX2_STUB_LL(nx2_sqlite_column_int, (int stmt, int i))
double nx2_sqlite_column_double(int stmt, int i) { (void)stmt; (void)i; return 0.0; }
NX2_STUB_I(nx2_sqlite_column_bytes, (int stmt, int i))
NX2_STUB_I(nx2_sqlite_column_name, (int stmt, int i))
NX2_STUB_I(nx2_sqlite_finalize, (int stmt))
NX2_STUB_I(nx2_sqlite_reset, (int stmt))
NX2_STUB_LL(nx2_sqlite_changes, (int id))
NX2_STUB_LL(nx2_sqlite_last_rowid, (int id))
NX2_STUB_I(nx2_sqlite_errmsg, (int id))
NX2_STUB_I(nx2_sqlite_busy_timeout, (int id, long long ms))
NX2_STUB_I(nx2_zlib_compress, (int level, int wbits))
NX2_STUB_I(nx2_zlib_decompress, (int wbits, long long max_out))
NX2_STUB_I(nx2_inflate_open, (int wbits, long long max_out))
NX2_STUB_I(nx2_inflate_feed, (int id))
NX2_STUB_I(nx2_inflate_drain, (int id))
NX2_STUB_I(nx2_inflate_finish, (int id))
NX2_STUB_LL(nx2_inflate_unused, (int id))
NX2_STUB_I(nx2_inflate_close, (int id))
NX2_STUB_I(nx2_bz2_compress, (int level))
NX2_STUB_I(nx2_bz2_decompress, (long long max_out))
NX2_STUB_I(nx2_lzma_compress, (int preset))
NX2_STUB_I(nx2_lzma_decompress, (long long max_out))
/* brotli/zstd/argon2id (0.122 P6): no such library in the
   Windows link line; labelled -ENOSYS (err 38 in .nx),
   available() probes read -38 as unavailable. */
NX2_STUB_I(nx2_brotli_available, (void))
NX2_STUB_I(nx2_brotli_compress, (int quality))
NX2_STUB_I(nx2_brotli_decompress, (long long max_out))
NX2_STUB_I(nx2_zstd_available, (void))
NX2_STUB_I(nx2_zstd_compress, (int level))
NX2_STUB_I(nx2_zstd_decompress, (long long max_out))
NX2_STUB_I(nx2_argon2_available, (void))
NX2_STUB_I(nx2_argon2id_hash, (long long pwd_len, int t,
    int m_kib, int lanes, int dklen, int encoded))
NX2_STUB_I(nx2_argon2id_verify, (long long pwd_len))
NX2_STUB_I(nx2_proc_clear, (void))
NX2_STUB_I(nx2_proc_arg, (const char *text))
NX2_STUB_I(nx2_proc_env, (const char *name, const char *value))
NX2_STUB_I(nx2_proc_cwd, (const char *path))
NX2_STUB_I(nx2_proc_start, (int capture_out, int capture_err))
NX2_STUB_I(nx2_proc_poll, (int id))
NX2_STUB_I(nx2_proc_status, (int id))
NX2_STUB_LL(nx2_proc_pid, (int id))
NX2_STUB_I(nx2_proc_wait, (int id, long long timeout_ms))
NX2_STUB_I(nx2_proc_kill, (int id, int sig))
NX2_STUB_I(nx2_proc_stdout, (int id))
NX2_STUB_I(nx2_proc_stderr, (int id))
NX2_STUB_I(nx2_proc_free, (int id))
/* async fibers (0.78): -ENOSYS on Windows, labelled. */
NX2_STUB_I(nx2_async_supported, (void))
NX2_STUB_LL(nx2_async_now_ms, (void))
NX2_STUB_LL(nx2_async_current, (void))
NX2_STUB_LL(nx2_async_live_tasks, (void))
NX2_STUB_LL(nx2_async_switches, (void))
NX2_STUB_LL(nx2_async_stack_bytes, (void))
NX2_STUB_I(nx2_async_runtime_create, (void))
NX2_STUB_LL(nx2_async_spawn, (long long a, long long b,
    long long c, long long d, long long e, long long f))
NX2_STUB_I(nx2_async_run, (void))
NX2_STUB_I(nx2_async_yield, (void))
NX2_STUB_I(nx2_async_sleep_ms, (long long ms))
NX2_STUB_I(nx2_async_cancelled, (void))
NX2_STUB_I(nx2_async_cancel, (long long id))
NX2_STUB_I(nx2_async_task_state, (long long id))
NX2_STUB_LL(nx2_async_result, (long long id))
NX2_STUB_I(nx2_async_join, (long long id, long long ms))
NX2_STUB_I(nx2_async_await_fd, (int fd, int ev, long long ms))
NX2_STUB_LL(nx2_async_chan_create,
    (long long cap, long long ps, long long pt))
NX2_STUB_I(nx2_async_chan_try_send,
    (long long id, long long a, long long ps, long long pt))
NX2_STUB_I(nx2_async_chan_try_recv,
    (long long id, long long a, long long ps, long long pt))
NX2_STUB_I(nx2_async_chan_send,
    (long long id, long long a, long long ms, long long ps,
     long long pt))
NX2_STUB_I(nx2_async_chan_recv,
    (long long id, long long a, long long ms, long long ps,
     long long pt))
NX2_STUB_I(nx2_async_chan_close, (long long id))
NX2_STUB_LL(nx2_async_chan_len, (long long id))
NX2_STUB_LL(nx2_async_chan_cap, (long long id))
NX2_STUB_I(nx2_async_chan_closed, (long long id))
NX2_STUB_LL(nx2_async_chan_destroy, (long long id))
NX2_STUB_I(nx2_async_select_clear, (void))
NX2_STUB_I(nx2_async_select_add, (long long id))
NX2_STUB_I(nx2_async_select_wait, (long long ms))
NX2_STUB_LL(nx2_async_ptr_read, (long long a, long long o))
NX2_STUB_I(nx2_async_ptr_write,
    (long long a, long long o, long long v))
NX2_STUB_LL(nx2_async_alloc, (long long size))
NX2_STUB_I(nx2_async_free, (long long addr))
NX2_STUB_I(nx2_async_payload_detach,
           (long long box, long long slot))
NX2_STUB_I(nx2_async_pipe, (void))
NX2_STUB_I(nx2_async_pipe_write_fd, (void))
NX2_STUB_I(nx2_async_fd_write_byte, (int fd, int byte))
NX2_STUB_I(nx2_async_fd_read_byte, (int fd))
NX2_STUB_I(nx2_async_fd_close, (int fd))
NX2_STUB_I(nx2_async_fd_set_nonblocking, (int fd, int on))
NX2_STUB_LL(nx2_panic_task_id, (void))
const char *nx2_panic_task_name(void) { return NULL; }
NX2_STUB_I(nx2_async_set_name, (long long id, const char *name))
/* M:N scheduler surface (0.115): -ENOSYS on Windows. */
NX2_STUB_I(nx2_async_set_workers, (long long n))
NX2_STUB_LL(nx2_async_workers, (void))
NX2_STUB_I(nx2_async_set_preemption,
    (long long on, long long quantum_ms))
NX2_STUB_I(nx2_async_preemption_enabled, (void))
NX2_STUB_I(nx2_async_set_stack_copy, (long long on))
NX2_STUB_LL(nx2_async_stat, (long long kind))
NX2_STUB_LL(nx2_async_worker_tasks, (long long index))
NX2_STUB_LL(nx2_async_select_cursor, (void))
long long nx2_thread_ident(void);
long long nx2_async_owner_id(void) {
    return nx2_thread_ident();
}
void nx2_async_lock_pin(int delta) { (void)delta; }
#ifdef __GNUC__
#pragma GCC diagnostic pop
#endif

