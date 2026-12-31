/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.85 split): posix_reactor_ssl. Included by
   std/nx_host.c inside the POSIX branch, original order. */
/* ---- backend reactor / signals (0.68, std/web) ---- */
int nx2_sock_set_reuseport(int fd, int on) {
#ifdef SO_REUSEPORT
    int v = on ? 1 : 0;
    return setsockopt(fd, SOL_SOCKET, SO_REUSEPORT, &v, sizeof(v)) ? nx2_neg_errno() : 0;
#else
    (void)fd; (void)on; return -NX2_ENOSYS;
#endif
}
int nx2_reactor_create(void) {
#ifdef __linux__
    int ep = epoll_create1(EPOLL_CLOEXEC);
    return ep < 0 ? nx2_neg_errno() : ep;
#elif defined(__APPLE__)
    /* kqueue backend (0.74): same surface as epoll reactor, so
       std/web and asyncio run on macOS. Cross-compile checked;
       native execution still owed. */
    int kq = kqueue();
    if (kq < 0) return nx2_neg_errno();
    int flags = fcntl(kq, F_GETFD);
    if (flags >= 0) fcntl(kq, F_SETFD, flags | FD_CLOEXEC);
    return kq;
#else
    return -NX2_ENOSYS;
#endif
}
#ifdef __APPLE__
static int reactor_kqueue_ctl(int kq, int fd, int events, int is_del) {
    struct kevent kev[2]; int n = 0;
    if (is_del || (events & 1)) {
        EV_SET(&kev[n], (uintptr_t)fd, EVFILT_READ,
               is_del ? EV_DELETE : EV_ADD | EV_ENABLE, 0, 0, NULL); n++;
    }
    if (is_del || (events & 2)) {
        EV_SET(&kev[n], (uintptr_t)fd, EVFILT_WRITE,
               is_del ? EV_DELETE : EV_ADD | EV_ENABLE, 0, 0, NULL); n++;
    }
    if (!is_del && !(events & 3)) return -EINVAL;
    if (kevent(kq, kev, n, NULL, 0, NULL) < 0) {
        if (is_del && errno == ENOENT) return 0;
        return nx2_neg_errno();
    }
    return 0;
}
#endif
static __attribute__((unused)) int reactor_ctl(int ep, int fd, int events, int op) {
#ifdef __linux__
    struct epoll_event ev; memset(&ev, 0, sizeof(ev));
    if (events & 1) ev.events |= EPOLLIN;
    if (events & 2) ev.events |= EPOLLOUT;
    ev.events |= EPOLLRDHUP;
    ev.data.fd = fd;
    return epoll_ctl(ep, op, fd, op == EPOLL_CTL_DEL ? NULL : &ev) ? nx2_neg_errno() : 0;
#else
    (void)ep; (void)fd; (void)events; (void)op; return -NX2_ENOSYS;
#endif
}
int nx2_reactor_add(int ep, int fd, int events) {
#ifdef __linux__
    return reactor_ctl(ep, fd, events, EPOLL_CTL_ADD);
#elif defined(__APPLE__)
    return reactor_kqueue_ctl(ep, fd, events, 0);
#else
    (void)ep; (void)fd; (void)events; return -NX2_ENOSYS;
#endif
}
int nx2_reactor_mod(int ep, int fd, int events) {
#ifdef __linux__
    return reactor_ctl(ep, fd, events, EPOLL_CTL_MOD);
#elif defined(__APPLE__)
    /* kqueue has no mod: delete both filters, re-add wanted set. */
    int r = reactor_kqueue_ctl(ep, fd, 3, 1);
    if (r) return r;
    return reactor_kqueue_ctl(ep, fd, events, 0);
#else
    (void)ep; (void)fd; (void)events; return -NX2_ENOSYS;
#endif
}
int nx2_reactor_del(int ep, int fd) {
#ifdef __linux__
    return reactor_ctl(ep, fd, 0, EPOLL_CTL_DEL);
#elif defined(__APPLE__)
    return reactor_kqueue_ctl(ep, fd, 3, 1);
#else
    (void)ep; (void)fd; return -NX2_ENOSYS;
#endif
}
int nx2_reactor_wait(int ep, long long timeout_ms) {
#ifdef __linux__
    struct epoll_event evs[256];
    int timeout = timeout_ms < 0 ? -1
                  : timeout_ms > INT_MAX ? INT_MAX : (int)timeout_ms;
    int ready;
    do { ready = epoll_wait(ep, evs, 256, timeout); }
    while (ready < 0 && errno == EINTR);
    if (ready < 0) return nx2_neg_errno();
    out_len = 0;
    for (int i = 0; i < ready; i++) {
        int mask = 0;
        if (evs[i].events & EPOLLIN) mask |= 1;
        if (evs[i].events & EPOLLOUT) mask |= 2;
        if (evs[i].events & (EPOLLERR | EPOLLHUP | EPOLLRDHUP)) mask |= 4;
        char line[64];
        int n = snprintf(line, sizeof(line), "%d\t%d\n", evs[i].data.fd, mask);
        if (buf_append(&out_buf, &out_len, &out_cap, line, (size_t)n))
            return -ENOMEM;
    }
    return ready;
#elif defined(__APPLE__)
    struct kevent evs[256];
    struct timespec ts; struct timespec *tsp = NULL;
    if (timeout_ms >= 0) {
        ts.tv_sec = (time_t)(timeout_ms / 1000);
        ts.tv_nsec = (long)(timeout_ms % 1000) * 1000000L;
        tsp = &ts;
    }
    int ready;
    do { ready = kevent(ep, NULL, 0, evs, 256, tsp); }
    while (ready < 0 && errno == EINTR);
    if (ready < 0) return nx2_neg_errno();
    /* Merge read/write filters of one fd into one mask line,
       matching the epoll output contract. */
    out_len = 0; int lines = 0;
    for (int i = 0; i < ready; i++) {
        int fd = (int)evs[i].ident; int mask = 0; int dup = 0;
        for (int j = 0; j < i; j++)
            if ((int)evs[j].ident == fd) { dup = 1; break; }
        if (dup) continue;
        for (int j = i; j < ready; j++) {
            if ((int)evs[j].ident != fd) continue;
            if (evs[j].filter == EVFILT_READ) mask |= 1;
            if (evs[j].filter == EVFILT_WRITE) mask |= 2;
            if (evs[j].flags & (EV_EOF | EV_ERROR)) mask |= 4;
        }
        char line[64];
        int n = snprintf(line, sizeof(line), "%d\t%d\n", fd, mask);
        if (buf_append(&out_buf, &out_len, &out_cap, line, (size_t)n))
            return -ENOMEM;
        lines++;
    }
    return lines;
#else
    (void)ep; (void)timeout_ms; return -NX2_ENOSYS;
#endif
}
int nx2_reactor_close(int ep) { return close(ep) ? nx2_neg_errno() : 0; }
static volatile sig_atomic_t nx2_pending_signal;
static void nx2_signal_handler(int sig) { nx2_pending_signal = sig; }
int nx2_signal_install(int sig) {
    struct sigaction sa; memset(&sa, 0, sizeof(sa));
    sa.sa_handler = nx2_signal_handler;
    sigemptyset(&sa.sa_mask);
    return sigaction(sig, &sa, NULL) ? nx2_neg_errno() : 0;
}
int nx2_signal_pending(void) {
    int sig = (int)nx2_pending_signal;
    nx2_pending_signal = 0;
    return sig;
}
/* 0.111 worker-recycle handoff: a draining worker asks its
   supervisor (SIGUSR1) to spawn the replacement before it
   exits, so a listener is always accepting. */
int nx2_signal_pid(long long pid, int sig) {
    if (pid <= 0) return -EINVAL;
    return kill((pid_t)pid, sig) ? nx2_neg_errno() : 0;
}
int nx2_rlimit_nofile(long long soft) {
    struct rlimit rl;
    if (getrlimit(RLIMIT_NOFILE, &rl)) return nx2_neg_errno();
    if (soft > 0 && (unsigned long long)soft > rl.rlim_cur) {
        rl.rlim_cur = (unsigned long long)soft > rl.rlim_max
                          ? rl.rlim_max : (rlim_t)soft;
        if (setrlimit(RLIMIT_NOFILE, &rl)) return nx2_neg_errno();
    }
    if (getrlimit(RLIMIT_NOFILE, &rl)) return nx2_neg_errno();
    return rl.rlim_cur > INT_MAX ? INT_MAX : (int)rl.rlim_cur;
}

/* ---- OpenSSL TLS (client + server) ---- */
#ifndef __APPLE__
enum { SSL_CTX_MAX = 64, SSL_MAX = 256 };
static SSL_CTX *ssl_ctxs[SSL_CTX_MAX];
static int ssl_ctx_server[SSL_CTX_MAX];
/* ALPN (0.91): per-context wire-format protocol list
   (len-prefixed names, RFC 7301). Server selection is
   server-preference order (first configured protocol the
   client also offered), matching Go net/http (h2 first). */
static unsigned char ssl_ctx_alpn[SSL_CTX_MAX][256];
static int ssl_ctx_alpn_len[SSL_CTX_MAX];
static int ssl_alpn_select(SSL *ssl, const unsigned char **out,
                           unsigned char *out_len,
                           const unsigned char *in,
                           unsigned int in_len, void *arg) {
    (void)ssl;
    int id = (int)(intptr_t)arg - 1;
    if (id < 0 || id >= SSL_CTX_MAX || !ssl_ctx_alpn_len[id])
        return SSL_TLSEXT_ERR_NOACK;
    const unsigned char *want = ssl_ctx_alpn[id];
    int want_len = ssl_ctx_alpn_len[id];
    for (int i = 0; i < want_len;) {
        int n = want[i];
        for (unsigned int j = 0; j < in_len;) {
            int m = in[j];
            int same = m == n &&
                       j + 1 + (unsigned int)m <= in_len;
            for (int k = 0; same && k < n; k++)
                if (want[i + 1 + k] != in[j + 1 + k]) same = 0;
            if (same) {
                *out = want + i + 1;
                *out_len = (unsigned char)n;
                return SSL_TLSEXT_ERR_OK;
            }
            j += 1 + (unsigned int)m;
        }
        i += 1 + n;
    }
    /* No overlap: continue without ALPN (caller falls back to
       HTTP/1.1), never abort the handshake for this alone. */
    return SSL_TLSEXT_ERR_NOACK;
}
static int ssl_ctx_verify[SSL_CTX_MAX];
static SSL *ssls[SSL_MAX];
static pthread_mutex_t ssl_table_lock = PTHREAD_MUTEX_INITIALIZER;
static _Thread_local char ssl_error_text[512];
static _Thread_local long long ssl_last_verify_code;
static void capture_ssl_error(void) {
    unsigned long err = ERR_get_error();
    if (err) ERR_error_string_n(err, ssl_error_text, sizeof(ssl_error_text));
    else snprintf(ssl_error_text, sizeof(ssl_error_text), "tls error");
    ERR_clear_error();
}
/* ---- crypto/tls depth (0.95): policy, mTLS, SNI multi-cert,
   session resumption/tickets, cert inspection/generation,
   EC account keys for ACME JWS. OpenSSL is the labelled TLS
   record/crypto engine (not pure Nox); all policy/protocol
   logic above this seam lives in std/tls.nx + std/tls_acme.nx.
   SNI: per-context table of (hostname, cert, chain, key); the
   servername callback swaps cert/key on the connection, so
   version/cipher/ALPN/verify policy stays the context's.
   Wildcard "*.example.test" matches exactly one label. No
   match keeps the default cert unless strict mode alerts
   unrecognized_name. ---- */
enum { SSL_SNI_MAX = 16 };
struct Nx2SniEntry {
    char host[256];
    X509 *cert;
    EVP_PKEY *key;
    STACK_OF(X509) *chain;
};
static struct Nx2SniEntry ssl_sni[SSL_CTX_MAX][SSL_SNI_MAX];
static int ssl_sni_count[SSL_CTX_MAX];
static int ssl_sni_strict[SSL_CTX_MAX];
static void ssl_sni_entry_clear(struct Nx2SniEntry *entry) {
    if (entry->cert) X509_free(entry->cert);
    if (entry->key) EVP_PKEY_free(entry->key);
    if (entry->chain) sk_X509_pop_free(entry->chain, X509_free);
    memset(entry, 0, sizeof(*entry));
}
static int ssl_name_eq_ci(const char *a, const char *b) {
    while (*a && *b) {
        int ca = (unsigned char)*a, cb = (unsigned char)*b;
        if (ca >= 'A' && ca <= 'Z') ca += 32;
        if (cb >= 'A' && cb <= 'Z') cb += 32;
        if (ca != cb) return 0;
        a++; b++;
    }
    return *a == *b;
}
static int ssl_sni_match(const char *pattern, const char *name) {
    if (pattern[0] == '*' && pattern[1] == '.') {
        const char *dot = strchr(name, '.');
        if (!dot || dot == name) return 0;
        return ssl_name_eq_ci(pattern + 1, dot);
    }
    return ssl_name_eq_ci(pattern, name);
}
static int ssl_sni_select(SSL *ssl, int *ad, void *arg) {
    int id = (int)(intptr_t)arg - 1;
    if (id < 0 || id >= SSL_CTX_MAX) return SSL_TLSEXT_ERR_NOACK;
    const char *name = SSL_get_servername(ssl, TLSEXT_NAMETYPE_host_name);
    if (!name || !*name) return SSL_TLSEXT_ERR_NOACK;
    for (int i = 0; i < ssl_sni_count[id]; i++) {
        struct Nx2SniEntry *entry = &ssl_sni[id][i];
        if (!ssl_sni_match(entry->host, name)) continue;
        if (SSL_use_certificate(ssl, entry->cert) != 1 ||
            SSL_use_PrivateKey(ssl, entry->key) != 1 ||
            SSL_check_private_key(ssl) != 1) {
            *ad = SSL_AD_INTERNAL_ERROR;
            return SSL_TLSEXT_ERR_ALERT_FATAL;
        }
        SSL_clear_chain_certs(ssl);
        if (entry->chain) {
            for (int j = 0; j < sk_X509_num(entry->chain); j++)
                SSL_add1_chain_cert(ssl, sk_X509_value(entry->chain, j));
        }
        return SSL_TLSEXT_ERR_OK;
    }
    if (ssl_sni_strict[id] && ssl_sni_count[id] > 0) {
        *ad = SSL_AD_UNRECOGNIZED_NAME;
        return SSL_TLSEXT_ERR_ALERT_FATAL;
    }
    return SSL_TLSEXT_ERR_NOACK;
}
int nx2_ssl_ctx_new(int server, int verify) {
    const SSL_METHOD *method = server ? TLS_server_method() : TLS_client_method();
    SSL_CTX *ctx = SSL_CTX_new(method);
    if (!ctx) { capture_ssl_error(); return -EIO; }
    SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION);
    int mode = verify == 0 ? SSL_VERIFY_NONE
               : verify == 1 ? SSL_VERIFY_PEER
                             : SSL_VERIFY_PEER | SSL_VERIFY_FAIL_IF_NO_PEER_CERT;
    if (!server && verify == 1) mode = SSL_VERIFY_PEER;
    SSL_CTX_set_verify(ctx, mode, NULL);
    /* SNI callback registered once the table slot is known,
       below; see nx2_ssl_ctx_add_sni. */
    if (!server && verify != 0) SSL_CTX_set_default_verify_paths(ctx);
    pthread_mutex_lock(&ssl_table_lock);
    int id = -1;
    for (int i = 0; i < SSL_CTX_MAX; i++)
        if (!ssl_ctxs[i]) { id = i; break; }
    if (id >= 0) {
        ssl_ctxs[id] = ctx;
        ssl_ctx_server[id] = server;
        ssl_ctx_verify[id] = verify;
    }
    pthread_mutex_unlock(&ssl_table_lock);
    if (id < 0) { SSL_CTX_free(ctx); return -ENOSPC; }
    return id;
}
static SSL_CTX *ssl_ctx_at(int id) {
    return id >= 0 && id < SSL_CTX_MAX ? ssl_ctxs[id] : NULL;
}
int nx2_ssl_ctx_free(int id) {
    pthread_mutex_lock(&ssl_table_lock);
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (ctx) {
        ssl_ctxs[id] = NULL; ssl_ctx_alpn_len[id] = 0;
        for (int i = 0; i < ssl_sni_count[id]; i++)
            ssl_sni_entry_clear(&ssl_sni[id][i]);
        ssl_sni_count[id] = 0; ssl_sni_strict[id] = 0;
    }
    pthread_mutex_unlock(&ssl_table_lock);
    if (!ctx) return -EBADF;
    SSL_CTX_free(ctx);
    return 0;
}
int nx2_ssl_ctx_load_verify(int id, const char *cafile, const char *capath) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    int ok = SSL_CTX_load_verify_locations(
        ctx, cafile && *cafile ? cafile : NULL,
        capath && *capath ? capath : NULL);
    if (!ok) { capture_ssl_error(); return -EIO; }
    return 0;
}
int nx2_ssl_ctx_load_cert(int id, const char *certfile, const char *keyfile) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (SSL_CTX_use_certificate_chain_file(ctx, certfile) != 1 ||
        SSL_CTX_use_PrivateKey_file(ctx, keyfile, SSL_FILETYPE_PEM) != 1 ||
        SSL_CTX_check_private_key(ctx) != 1) {
        capture_ssl_error();
        return -EIO;
    }
    return 0;
}
int nx2_ssl_ctx_set_min_version(int id, int version) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    int proto = version >= 13 ? TLS1_3_VERSION : TLS1_2_VERSION;
    return SSL_CTX_set_min_proto_version(ctx, proto) ? 0 : -EIO;
}
/* Configure ALPN from a comma-separated list, e.g.
   "h2,http/1.1" (preference order). Client: offered in the
   ClientHello. Server: selection callback, server order.
   Returns 0, -EINVAL on a malformed list, -EBADF bad ctx. */
int nx2_ssl_ctx_set_alpn(int id, const char *protocols) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (!protocols || !*protocols) return -EINVAL;
    unsigned char wire[256];
    int used = 0;
    const char *p = protocols;
    while (*p) {
        const char *comma = strchr(p, ',');
        size_t n = comma ? (size_t)(comma - p) : strlen(p);
        if (n == 0 || n > 255 || used + 1 + (int)n > 255)
            return -EINVAL;
        for (size_t i = 0; i < n; i++)
            if ((unsigned char)p[i] <= ' ' || p[i] == 127)
                return -EINVAL;
        wire[used++] = (unsigned char)n;
        memcpy(wire + used, p, n);
        used += (int)n;
        if (!comma) break;
        p = comma + 1;
        if (!*p) return -EINVAL;
    }
    if (ssl_ctx_server[id]) {
        memcpy(ssl_ctx_alpn[id], wire, (size_t)used);
        ssl_ctx_alpn_len[id] = used;
        SSL_CTX_set_alpn_select_cb(ctx, ssl_alpn_select,
                                   (void *)(intptr_t)(id + 1));
        return 0;
    }
    return SSL_CTX_set_alpn_protos(ctx, wire, (unsigned int)used)
               ? -EIO : 0;
}
int nx2_ssl_alpn(int id) {
    SSL *ssl = NULL;
    /* ssl_at is defined below nx2_ssl_wrap; index directly. */
    if (id >= 0 && id < SSL_MAX) ssl = ssls[id];
    if (!ssl) return -EBADF;
    const unsigned char *proto = NULL;
    unsigned int len = 0;
    SSL_get0_alpn_selected(ssl, &proto, &len);
    if (!proto || !len) return set_out_text("");
    return set_out(proto, len);
}
int nx2_ssl_wrap(int ctx_id, int fd, const char *hostname) {
    SSL_CTX *ctx = ssl_ctx_at(ctx_id);
    if (!ctx) return -EBADF;
    ignore_sigpipe();
    SSL *ssl = SSL_new(ctx);
    if (!ssl) { capture_ssl_error(); return -EIO; }
    SSL_set_fd(ssl, fd);
    int server = ssl_ctx_server[ctx_id];
    int verify = ssl_ctx_verify[ctx_id];
    if (!server && hostname && *hostname) {
        SSL_set_tlsext_host_name(ssl, hostname);
        if (verify != 0) {
            SSL_set1_host(ssl, hostname);
            SSL_set_hostflags(ssl, X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS);
        }
    }
    ERR_clear_error();
    int rc = server ? SSL_accept(ssl) : SSL_connect(ssl);
    ssl_last_verify_code = (long long)SSL_get_verify_result(ssl);
    if (rc != 1) {
        capture_ssl_error();
        SSL_free(ssl);
        return -EIO;
    }
    if (!server && verify != 0 && ssl_last_verify_code != X509_V_OK) {
        snprintf(ssl_error_text, sizeof(ssl_error_text),
                 "certificate verify failed: %s",
                 X509_verify_cert_error_string((long)ssl_last_verify_code));
        SSL_free(ssl);
        return -EIO;
    }
    pthread_mutex_lock(&ssl_table_lock);
    int id = -1;
    for (int i = 0; i < SSL_MAX; i++)
        if (!ssls[i]) { id = i; break; }
    if (id >= 0) ssls[id] = ssl;
    pthread_mutex_unlock(&ssl_table_lock);
    if (id < 0) { SSL_free(ssl); return -ENOSPC; }
    return id;
}
static SSL *ssl_at(int id) {
    return id >= 0 && id < SSL_MAX ? ssls[id] : NULL;
}
int nx2_ssl_read(int id, int max) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    if (max <= 0) return -EINVAL;
    if (buf_reserve(&out_buf, &out_cap, (size_t)max)) return -ENOMEM;
    ERR_clear_error();
    int n = SSL_read(ssl, out_buf, max);
    if (n > 0) { out_len = (size_t)n; return n; }
    int err = SSL_get_error(ssl, n);
    if (err == SSL_ERROR_ZERO_RETURN) { out_len = 0; return 0; }
    if (err == SSL_ERROR_WANT_READ || err == SSL_ERROR_WANT_WRITE)
        return -EAGAIN;
    if (err == SSL_ERROR_SYSCALL && n == 0) { out_len = 0; return 0; }
    capture_ssl_error();
    return -EIO;
}
int nx2_ssl_write_staged(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    if (!stage_len) return 0;
    ERR_clear_error();
    int n = SSL_write(ssl, stage_buf, (int)stage_len);
    if (n > 0) return n;
    int err = SSL_get_error(ssl, n);
    if (err == SSL_ERROR_WANT_READ || err == SSL_ERROR_WANT_WRITE)
        return -EAGAIN;
    capture_ssl_error();
    return -EIO;
}
int nx2_ssl_shutdown(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    SSL_shutdown(ssl);
    return 0;
}
int nx2_ssl_free(int id) {
    pthread_mutex_lock(&ssl_table_lock);
    SSL *ssl = ssl_at(id);
    if (ssl) ssls[id] = NULL;
    pthread_mutex_unlock(&ssl_table_lock);
    if (!ssl) return -EBADF;
    SSL_free(ssl);
    return 0;
}
long long nx2_ssl_verify_result(int id) {
    SSL *ssl = ssl_at(id);
    return ssl ? (long long)SSL_get_verify_result(ssl) : -EBADF;
}
int nx2_ssl_version(int id) {
    SSL *ssl = ssl_at(id);
    return ssl ? set_out_text(SSL_get_version(ssl)) : -EBADF;
}
int nx2_ssl_cipher(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    const char *name = SSL_get_cipher_name(ssl);
    return set_out_text(name ? name : "");
}
int nx2_ssl_peer_subject(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    X509 *cert = SSL_get_peer_certificate(ssl);
    if (!cert) return set_out_text("");
    char buf[512];
    X509_NAME_oneline(X509_get_subject_name(cert), buf, sizeof(buf));
    X509_free(cert);
    return set_out_text(buf);
}
int nx2_ssl_last_error(void) { return set_out_text(ssl_error_text); }
long long nx2_ssl_last_verify(void) { return ssl_last_verify_code; }
int nx2_ssl_ctx_add_sni(int id, const char *hostname,
                        const char *certfile, const char *keyfile) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx || !hostname || !*hostname || strlen(hostname) > 254)
        return -EINVAL;
    if (!ssl_ctx_server[id]) return -EINVAL;
    pthread_mutex_lock(&ssl_table_lock);
    int slot = -1;
    for (int i = 0; i < ssl_sni_count[id]; i++)
        if (ssl_name_eq_ci(ssl_sni[id][i].host, hostname)) slot = i;
    if (slot < 0) {
        if (ssl_sni_count[id] >= SSL_SNI_MAX) {
            pthread_mutex_unlock(&ssl_table_lock);
            return -ENOSPC;
        }
        slot = ssl_sni_count[id]++;
    } else {
        ssl_sni_entry_clear(&ssl_sni[id][slot]);
    }
    struct Nx2SniEntry *entry = &ssl_sni[id][slot];
    snprintf(entry->host, sizeof(entry->host), "%s", hostname);
    pthread_mutex_unlock(&ssl_table_lock);
    BIO *bio = BIO_new_file(certfile, "r");
    if (!bio) { capture_ssl_error(); return -EIO; }
    entry->cert = PEM_read_bio_X509(bio, NULL, NULL, NULL);
    if (entry->cert) {
        X509 *extra;
        while ((extra = PEM_read_bio_X509(bio, NULL, NULL, NULL)) != NULL) {
            if (!entry->chain) entry->chain = sk_X509_new_null();
            sk_X509_push(entry->chain, extra);
        }
        ERR_clear_error();
    }
    BIO_free(bio);
    FILE *kf = fopen(keyfile, "r");
    if (kf) {
        entry->key = PEM_read_PrivateKey(kf, NULL, NULL, NULL);
        fclose(kf);
    }
    if (!entry->cert || !entry->key ||
        X509_check_private_key(entry->cert, entry->key) != 1) {
        capture_ssl_error();
        ssl_sni_entry_clear(entry);
        return -EIO;
    }
    SSL_CTX_set_tlsext_servername_callback(ctx, ssl_sni_select);
    SSL_CTX_set_tlsext_servername_arg(ctx, (void *)(intptr_t)(id + 1));
    return 0;
}
int nx2_ssl_ctx_clear_sni(int id) {
    if (!ssl_ctx_at(id)) return -EBADF;
    for (int i = 0; i < ssl_sni_count[id]; i++)
        ssl_sni_entry_clear(&ssl_sni[id][i]);
    ssl_sni_count[id] = 0;
    return 0;
}
int nx2_ssl_ctx_set_sni_strict(int id, int on) {
    if (!ssl_ctx_at(id)) return -EBADF;
    ssl_sni_strict[id] = on ? 1 : 0;
    return 0;
}
int nx2_ssl_ctx_set_max_version(int id, int version) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    int proto = version == 0 ? 0
                : version >= 13 ? TLS1_3_VERSION : TLS1_2_VERSION;
    return SSL_CTX_set_max_proto_version(ctx, proto) ? 0 : -EIO;
}
int nx2_ssl_ctx_set_ciphers(int id, const char *list) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (!list || !*list) return -EINVAL;
    if (SSL_CTX_set_cipher_list(ctx, list) != 1) {
        capture_ssl_error();
        return -EINVAL;
    }
    SSL_CTX_set_options(ctx, SSL_OP_CIPHER_SERVER_PREFERENCE);
    return 0;
}
int nx2_ssl_ctx_set_ciphersuites(int id, const char *list) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (!list || !*list) return -EINVAL;
    if (SSL_CTX_set_ciphersuites(ctx, list) != 1) {
        capture_ssl_error();
        return -EINVAL;
    }
    return 0;
}
int nx2_ssl_ctx_set_groups(int id, const char *list) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (!list || !*list) return -EINVAL;
    if (SSL_CTX_set1_groups_list(ctx, list) != 1) {
        capture_ssl_error();
        return -EINVAL;
    }
    return 0;
}
int nx2_ssl_ctx_set_verify(int id, int verify) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    int mode = verify == 0 ? SSL_VERIFY_NONE
               : verify == 1 ? SSL_VERIFY_PEER
                             : SSL_VERIFY_PEER |
                                   SSL_VERIFY_FAIL_IF_NO_PEER_CERT;
    SSL_CTX_set_verify(ctx, mode, NULL);
    ssl_ctx_verify[id] = verify;
    return 0;
}
int nx2_ssl_ctx_set_client_ca(int id, const char *cafile) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    STACK_OF(X509_NAME) *names = SSL_load_client_CA_file(cafile);
    if (!names) { capture_ssl_error(); return -EIO; }
    SSL_CTX_set_client_CA_list(ctx, names);
    return 0;
}
int nx2_ssl_ctx_set_tickets(int id, int on) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (on) {
        SSL_CTX_clear_options(ctx, SSL_OP_NO_TICKET);
        SSL_CTX_set_num_tickets(ctx, 2);
    } else {
        SSL_CTX_set_options(ctx, SSL_OP_NO_TICKET);
        SSL_CTX_set_num_tickets(ctx, 0);
    }
    return 0;
}
int nx2_ssl_ctx_set_session_cache(int id, int mode, long long timeout_s) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    long cache = mode == 0 ? SSL_SESS_CACHE_OFF
                 : mode == 1 ? SSL_SESS_CACHE_SERVER
                 : mode == 2 ? SSL_SESS_CACHE_CLIENT
                             : SSL_SESS_CACHE_BOTH;
    SSL_CTX_set_session_cache_mode(ctx, cache);
    if (timeout_s > 0) SSL_CTX_set_timeout(ctx, (long)timeout_s);
    static const unsigned char sid_ctx[] = "nix-tls-095";
    SSL_CTX_set_session_id_context(ctx, sid_ctx, sizeof(sid_ctx) - 1);
    return 0;
}
int nx2_ssl_ctx_rotate_ticket_keys(int id) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    unsigned char keys[80]; /* OpenSSL 3 ticket key struct */
    if (RAND_bytes(keys, sizeof(keys)) != 1) return -EIO;
    /* Deprecated in OpenSSL 3.0 in favour of the ticket-key
       callback, still functional; rotation invalidates tickets
       issued under the previous key. */
    if (SSL_CTX_set_tlsext_ticket_keys(ctx, keys, sizeof(keys)) != 1) {
        capture_ssl_error();
        return -EIO;
    }
    return 0;
}
int nx2_ssl_ctx_load_cert_mem_staged(int id) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (!stage_len) return -EINVAL;
    BIO *bio = BIO_new_mem_buf(stage_buf, (int)stage_len);
    if (!bio) return -ENOMEM;
    X509 *leaf = PEM_read_bio_X509(bio, NULL, NULL, NULL);
    if (!leaf) { BIO_free(bio); capture_ssl_error(); return -EIO; }
    SSL_CTX_clear_extra_chain_certs(ctx);
    int ok = SSL_CTX_use_certificate(ctx, leaf);
    X509 *extra;
    while (ok == 1 &&
           (extra = PEM_read_bio_X509(bio, NULL, NULL, NULL)) != NULL) {
        if (SSL_CTX_add_extra_chain_cert(ctx, extra) != 1) {
            X509_free(extra);
            ok = 0;
        }
    }
    ERR_clear_error();
    X509_free(leaf);
    BIO_free(bio);
    if (ok != 1) { capture_ssl_error(); return -EIO; }
    return 0;
}
int nx2_ssl_ctx_load_key_file(int id, const char *keyfile) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (SSL_CTX_use_PrivateKey_file(ctx, keyfile, SSL_FILETYPE_PEM) != 1 ||
        SSL_CTX_check_private_key(ctx) != 1) {
        capture_ssl_error();
        return -EIO;
    }
    return 0;
}
int nx2_ssl_ctx_load_key_mem_staged(int id) {
    SSL_CTX *ctx = ssl_ctx_at(id);
    if (!ctx) return -EBADF;
    if (!stage_len) return -EINVAL;
    BIO *bio = BIO_new_mem_buf(stage_buf, (int)stage_len);
    if (!bio) return -ENOMEM;
    EVP_PKEY *key = PEM_read_bio_PrivateKey(bio, NULL, NULL, NULL);
    BIO_free(bio);
    if (!key) { capture_ssl_error(); return -EIO; }
    int ok = SSL_CTX_use_PrivateKey(ctx, key);
    EVP_PKEY_free(key);
    if (ok != 1 || SSL_CTX_check_private_key(ctx) != 1) {
        capture_ssl_error();
        return -EIO;
    }
    return 0;
}
int nx2_ssl_session_export(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    SSL_SESSION *session = SSL_get1_session(ssl);
    if (!session) return set_out("", 0);
    int len = i2d_SSL_SESSION(session, NULL);
    if (len <= 0) { SSL_SESSION_free(session); return -EIO; }
    if (buf_reserve(&out_buf, &out_cap, (size_t)len)) {
        SSL_SESSION_free(session);
        return -ENOMEM;
    }
    unsigned char *p = out_buf;
    int written = i2d_SSL_SESSION(session, &p);
    SSL_SESSION_free(session);
    if (written <= 0) return -EIO;
    out_len = (size_t)written;
    return written;
}
int nx2_ssl_session_reused(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    return SSL_session_reused(ssl) ? 1 : 0;
}
static int ssl_append_sans(X509 *cert) {
    GENERAL_NAMES *names = X509_get_ext_d2i(
        cert, NID_subject_alt_name, NULL, NULL);
    int first = 1;
    if (names) {
        for (int i = 0; i < sk_GENERAL_NAME_num(names); i++) {
            GENERAL_NAME *gn = sk_GENERAL_NAME_value(names, i);
            if (!first) buf_append(&out_buf, &out_len, &out_cap, ",", 1);
            first = 0;
            if (gn->type == GEN_DNS) {
                const unsigned char *data =
                    ASN1_STRING_get0_data(gn->d.dNSName);
                int n = ASN1_STRING_length(gn->d.dNSName);
                buf_append(&out_buf, &out_len, &out_cap, "DNS:", 4);
                buf_append(&out_buf, &out_len, &out_cap, data, (size_t)n);
            } else if (gn->type == GEN_IPADD) {
                const unsigned char *data =
                    ASN1_STRING_get0_data(gn->d.iPAddress);
                int n = ASN1_STRING_length(gn->d.iPAddress);
                char text[64];
                if (n == 4)
                    snprintf(text, sizeof(text), "IP:%u.%u.%u.%u",
                             data[0], data[1], data[2], data[3]);
                else
                    snprintf(text, sizeof(text), "IP:ipv6-%d-bytes", n);
                buf_append(&out_buf, &out_len, &out_cap, text,
                           strlen(text));
            } else {
                char text[32];
                snprintf(text, sizeof(text), "type%d", gn->type);
                buf_append(&out_buf, &out_len, &out_cap, text,
                           strlen(text));
            }
        }
        sk_GENERAL_NAME_pop_free(names, GENERAL_NAME_free);
    }
    return first ? 0 : 1;
}
static int ssl_info_line(const char *key, const char *value) {
    if (buf_append(&out_buf, &out_len, &out_cap, key, strlen(key)) ||
        buf_append(&out_buf, &out_len, &out_cap, "=", 1) ||
        buf_append(&out_buf, &out_len, &out_cap, value, strlen(value)) ||
        buf_append(&out_buf, &out_len, &out_cap, "\n", 1))
        return -ENOMEM;
    return 0;
}
int nx2_ssl_info(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    out_len = 0;
    char num[64];
    if (ssl_info_line("version", SSL_get_version(ssl))) return -ENOMEM;
    const char *cipher = SSL_get_cipher_name(ssl);
    if (ssl_info_line("cipher", cipher ? cipher : "")) return -ENOMEM;
    const unsigned char *proto = NULL;
    unsigned int proto_len = 0;
    SSL_get0_alpn_selected(ssl, &proto, &proto_len);
    char alpn[256];
    if (proto && proto_len < sizeof(alpn)) {
        memcpy(alpn, proto, proto_len);
        alpn[proto_len] = 0;
    } else alpn[0] = 0;
    if (ssl_info_line("alpn", alpn)) return -ENOMEM;
    const char *sni = SSL_get_servername(ssl, TLSEXT_NAMETYPE_host_name);
    if (ssl_info_line("sni", sni ? sni : "")) return -ENOMEM;
    snprintf(num, sizeof(num), "%d", SSL_session_reused(ssl) ? 1 : 0);
    if (ssl_info_line("reused", num)) return -ENOMEM;
    snprintf(num, sizeof(num), "%lld",
             (long long)SSL_get_verify_result(ssl));
    if (ssl_info_line("verify", num)) return -ENOMEM;
    int group = SSL_get_negotiated_group(ssl);
    const char *group_name = group > 0 ? OBJ_nid2sn(group) : "";
    if (ssl_info_line("group", group_name ? group_name : ""))
        return -ENOMEM;
    X509 *peer = SSL_get_peer_certificate(ssl);
    char name[512];
    if (peer) {
        X509_NAME_oneline(X509_get_subject_name(peer), name, sizeof(name));
        if (ssl_info_line("peer_subject", name)) { X509_free(peer); return -ENOMEM; }
        X509_NAME_oneline(X509_get_issuer_name(peer), name, sizeof(name));
        if (ssl_info_line("peer_issuer", name)) { X509_free(peer); return -ENOMEM; }
        if (buf_append(&out_buf, &out_len, &out_cap, "peer_sans=", 10))
            { X509_free(peer); return -ENOMEM; }
        ssl_append_sans(peer);
        if (buf_append(&out_buf, &out_len, &out_cap, "\n", 1))
            { X509_free(peer); return -ENOMEM; }
        X509_free(peer);
    } else {
        if (ssl_info_line("peer_subject", "") ||
            ssl_info_line("peer_issuer", "") ||
            ssl_info_line("peer_sans", ""))
            return -ENOMEM;
    }
    return (int)out_len;
}
int nx2_ssl_sni(int id) {
    SSL *ssl = ssl_at(id);
    if (!ssl) return -EBADF;
    const char *sni = SSL_get_servername(ssl, TLSEXT_NAMETYPE_host_name);
    return set_out_text(sni ? sni : "");
}
#endif /* __APPLE__; X.509 depth + Apple stubs follow
          in posix_tls_x509.inc */
