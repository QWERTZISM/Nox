/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.85 split): posix_sockets. Included by
   std/nx_host.c inside the POSIX branch, original order. */
#include <arpa/inet.h>
#include <fcntl.h>
#include <limits.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <sqlite3.h>
#include <stdio.h>
#include <sys/socket.h>
#include <sys/resource.h>
#ifdef __linux__
#include <sys/epoll.h>
#endif
#ifdef __APPLE__
#include <sys/event.h>
#endif
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>
#include <bzlib.h>
#ifndef __APPLE__
#include <lzma.h>
#endif
#ifndef __APPLE__
#include <openssl/err.h>
#include <openssl/ssl.h>
#include <openssl/x509v3.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/rand.h>
#include <openssl/bn.h>
#include <openssl/ecdsa.h>
#include <openssl/core_names.h>
#include <openssl/asn1.h>
#include <openssl/objects.h>
#endif
extern char **environ;
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif
/* Canonical errno numbering (0.74 hardening): the .nx layer checks
   Linux/Python errno values (EAGAIN=11, ENOSYS=38, EADDRINUSE=98,
   ECONNREFUSED=111, ETIMEDOUT=110). macOS numbers differ
   (35/78/48/61/60), so every -errno return goes through this
   normalizer; on Linux it is the identity. */
#define NX2_ENOSYS 38
static int nx2_neg_errno(void) {
#ifdef __APPLE__
    switch (errno) {
    case EAGAIN: return -11;
    case ENOSYS: return -38;
    case EADDRINUSE: return -98;
    case EADDRNOTAVAIL: return -99;
    case ECONNRESET: return -104;
    case ETIMEDOUT: return -110;
    case ECONNREFUSED: return -111;
    case EPIPE: return -32;
    case EINTR: return -4;
    case EINVAL: return -22;
    case ENOMEM: return -12;
    case EBADF: return -9;
    case EIO: return -5;
    case ENOSPC: return -28;
    case EACCES: return -13;
    case ENOENT: return -2;
    case EEXIST: return -17;
    case ENOTDIR: return -20;
    case EISDIR: return -21;
    case ELOOP: return -40;
    case ENAMETOOLONG: return -36;
    case EFBIG: return -27;
    case ENOSR: return -63;
    default: return -errno;
    }
#else
    return -errno;
#endif
}

static long long now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}
static struct timespec deadline_ts(long long timeout_ms) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    ts.tv_sec += timeout_ms / 1000;
    ts.tv_nsec += (long)(timeout_ms % 1000) * 1000000L;
    if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; }
    return ts;
}
static void ignore_sigpipe(void) {
    static pthread_once_t once = PTHREAD_ONCE_INIT;
    /* signal() in a once-init: writing to a closed socket must
       return EPIPE (Python ignores SIGPIPE), never kill the host. */
    extern void nx2_sigpipe_init(void);
    pthread_once(&once, nx2_sigpipe_init);
}
void nx2_sigpipe_init(void) { signal(SIGPIPE, SIG_IGN); }

/* ---- sockets / DNS / poll ---- */
static _Thread_local char last_peer[128];
int nx2_sock_create(int family, int type) {
    ignore_sigpipe();
    int fam = family == 10 ? AF_INET6 : AF_INET;
    int typ = type == 2 ? SOCK_DGRAM : SOCK_STREAM;
    int fd = socket(fam, typ, 0);
    if (fd < 0) return nx2_neg_errno();
    int flags = fcntl(fd, F_GETFD);
    if (flags >= 0) fcntl(fd, F_SETFD, flags | FD_CLOEXEC);
#ifdef SO_NOSIGPIPE
    int on = 1;
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof(on));
#endif
    return fd;
}
int nx2_sock_close(int fd) { return close(fd) ? nx2_neg_errno() : 0; }
int nx2_sock_shutdown(int fd, int how) {
    int h = how == 0 ? SHUT_RD : how == 1 ? SHUT_WR : SHUT_RDWR;
    return shutdown(fd, h) ? nx2_neg_errno() : 0;
}
int nx2_sock_set_blocking(int fd, int blocking) {
    int flags = fcntl(fd, F_GETFL);
    if (flags < 0) return nx2_neg_errno();
    flags = blocking ? flags & ~O_NONBLOCK : flags | O_NONBLOCK;
    return fcntl(fd, F_SETFL, flags) ? nx2_neg_errno() : 0;
}
int nx2_sock_set_timeout(int fd, long long ms) {
    /* ms < 0 blocking, ms == 0 non-blocking (Python settimeout(0)),
       ms > 0 SO_RCVTIMEO/SO_SNDTIMEO. */
    if (ms == 0) return nx2_sock_set_blocking(fd, 0);
    int r = nx2_sock_set_blocking(fd, 1);
    if (r) return r;
    struct timeval tv;
    tv.tv_sec = ms < 0 ? 0 : (time_t)(ms / 1000);
    tv.tv_usec = ms < 0 ? 0 : (suseconds_t)((ms % 1000) * 1000);
    if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv))) return nx2_neg_errno();
    if (setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv))) return nx2_neg_errno();
    return 0;
}
int nx2_sock_set_reuseaddr(int fd, int on) {
    return setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on)) ? nx2_neg_errno() : 0;
}
int nx2_sock_set_nodelay(int fd, int on) {
    return setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &on, sizeof(on)) ? nx2_neg_errno() : 0;
}
static int resolve(const char *host, int port, int socktype, int passive,
                   struct addrinfo **out) {
    struct addrinfo hints;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = socktype == 2 ? SOCK_DGRAM : SOCK_STREAM;
    if (passive) hints.ai_flags = AI_PASSIVE;
    char service[16];
    snprintf(service, sizeof(service), "%d", port);
    int rc = getaddrinfo(host && *host ? host : NULL, service, &hints, out);
    if (rc) return rc == EAI_NONAME ? -ENOENT : -EIO;
    return 0;
}
int nx2_sock_bind(int fd, const char *host, int port) {
    struct addrinfo *list = NULL;
    int socktype = 1;
    int type = 0;
    socklen_t tlen = sizeof(type);
    if (!getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &tlen) && type == SOCK_DGRAM)
        socktype = 2;
    int rc = resolve(host, port, socktype, 1, &list);
    if (rc) return rc;
    int last = -EADDRNOTAVAIL;
    for (struct addrinfo *ai = list; ai; ai = ai->ai_next) {
        if (!bind(fd, ai->ai_addr, ai->ai_addrlen)) { last = 0; break; }
        last = nx2_neg_errno();
    }
    freeaddrinfo(list);
    return last;
}
int nx2_sock_listen(int fd, int backlog) {
    return listen(fd, backlog > 0 ? backlog : 128) ? nx2_neg_errno() : 0;
}
int nx2_sock_accept(int fd) {
    int peer = accept(fd, NULL, NULL);
    if (peer < 0) return nx2_neg_errno();
    int flags = fcntl(peer, F_GETFD);
    if (flags >= 0) fcntl(peer, F_SETFD, flags | FD_CLOEXEC);
#ifdef SO_NOSIGPIPE
    int on = 1;
    setsockopt(peer, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof(on));
#endif
    return peer;
}
int nx2_sock_connect(int fd, const char *host, int port, long long timeout_ms) {
    struct addrinfo *list = NULL;
    int socktype = 1;
    int type = 0;
    socklen_t tlen = sizeof(type);
    if (!getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &tlen) && type == SOCK_DGRAM)
        socktype = 2;
    int rc = resolve(host, port, socktype, 0, &list);
    if (rc) return rc;
    int last = -ECONNREFUSED;
    for (struct addrinfo *ai = list; ai; ai = ai->ai_next) {
        if (timeout_ms < 0) {
            if (!connect(fd, ai->ai_addr, ai->ai_addrlen)) { last = 0; break; }
            last = nx2_neg_errno();
            continue;
        }
        if (nx2_sock_set_blocking(fd, 0)) { last = nx2_neg_errno(); break; }
        int r = connect(fd, ai->ai_addr, ai->ai_addrlen);
        if (!r) { last = 0; }
        else if (errno == EINPROGRESS) {
            struct pollfd pfd = {fd, POLLOUT, 0};
            int pr;
            do { pr = poll(&pfd, 1, timeout_ms > INT_MAX ? INT_MAX : (int)timeout_ms); }
            while (pr < 0 && errno == EINTR);
            if (pr == 0) last = -ETIMEDOUT;
            else if (pr < 0) last = nx2_neg_errno();
            else {
                int err = 0;
                socklen_t elen = sizeof(err);
                if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &elen)) last = nx2_neg_errno();
                else last = err ? -err : 0;
            }
        } else last = nx2_neg_errno();
        nx2_sock_set_blocking(fd, 1);
        if (!last) break;
    }
    freeaddrinfo(list);
    return last;
}
int nx2_sock_send_staged(int fd) {
    if (!stage_len) return 0;
    ssize_t n = send(fd, stage_buf, stage_len, MSG_NOSIGNAL);
    return n < 0 ? nx2_neg_errno() : (int)n;
}
/* Zero-copy send (0.113): send String descriptor bytes from
   offset without staging a copy; addr layout contract as
   nx2_stage_from_addr. Partial sends return the short count
   and the caller keeps the buffer (flush drain correctness:
   taking the buffer out before send lost the remainder). */
int nx2_sock_send_from_addr(int fd, long long addr,
                            long long offset) {
    if (!addr || offset < 0) return -EINVAL;
    const unsigned char *bytes;
    long long len;
    memcpy(&bytes, (const void *)(uintptr_t)addr, sizeof(bytes));
    memcpy(&len, (const char *)(uintptr_t)addr + sizeof(bytes),
           sizeof(len));
    if (len < 0 || offset > len || (len > 0 && !bytes))
        return -EINVAL;
    if (offset == len) return 0;
    ssize_t n = send(fd, bytes + offset, (size_t)(len - offset),
                     MSG_NOSIGNAL);
    return n < 0 ? nx2_neg_errno() : (int)n;
}
int nx2_sock_recv(int fd, int max) {
    if (max <= 0) return -EINVAL;
    if (buf_reserve(&out_buf, &out_cap, (size_t)max)) return -ENOMEM;
    ssize_t n = recv(fd, out_buf, (size_t)max, 0);
    if (n < 0) return nx2_neg_errno();
    out_len = (size_t)n;
    return (int)n;
}
int nx2_sock_sendto_staged(int fd, const char *host, int port) {
    struct addrinfo *list = NULL;
    int rc = resolve(host, port, 2, 0, &list);
    if (rc) return rc;
    ssize_t n = sendto(fd, stage_buf, stage_len, MSG_NOSIGNAL,
                       list->ai_addr, list->ai_addrlen);
    if (n < 0 && errno == EPERM) {
        /* Some sandboxes block sendto/sendmsg with an address;
           connect+send is equivalent for one peer (the socket
           becomes connected, so recvfrom is peer-filtered). */
        if (connect(fd, list->ai_addr, list->ai_addrlen) == 0)
            n = send(fd, stage_buf, stage_len, MSG_NOSIGNAL);
    }
    int saved = errno;
    freeaddrinfo(list);
    return n < 0 ? -saved : (int)n;
}
static void format_peer(const struct sockaddr *addr, char *buf, size_t size) {
    char ip[INET6_ADDRSTRLEN] = "?";
    int port = 0;
    if (addr->sa_family == AF_INET) {
        const struct sockaddr_in *in = (const struct sockaddr_in *)addr;
        inet_ntop(AF_INET, &in->sin_addr, ip, sizeof(ip));
        port = ntohs(in->sin_port);
    } else if (addr->sa_family == AF_INET6) {
        const struct sockaddr_in6 *in6 = (const struct sockaddr_in6 *)addr;
        inet_ntop(AF_INET6, &in6->sin6_addr, ip, sizeof(ip));
        port = ntohs(in6->sin6_port);
    }
    snprintf(buf, size, "%s\t%d", ip, port);
}
int nx2_sock_recvfrom(int fd, int max) {
    if (max <= 0) return -EINVAL;
    if (buf_reserve(&out_buf, &out_cap, (size_t)max)) return -ENOMEM;
    struct sockaddr_storage addr;
    socklen_t alen = sizeof(addr);
    ssize_t n = recvfrom(fd, out_buf, (size_t)max, 0,
                         (struct sockaddr *)&addr, &alen);
    if (n < 0) return nx2_neg_errno();
    out_len = (size_t)n;
    format_peer((struct sockaddr *)&addr, last_peer, sizeof(last_peer));
    return (int)n;
}
int nx2_sock_last_peer(void) { return set_out_text(last_peer); }
int nx2_sock_peername(int fd) {
    struct sockaddr_storage addr;
    socklen_t alen = sizeof(addr);
    if (getpeername(fd, (struct sockaddr *)&addr, &alen)) return nx2_neg_errno();
    char buf[128];
    format_peer((struct sockaddr *)&addr, buf, sizeof(buf));
    return set_out_text(buf);
}
int nx2_sock_sockname(int fd) {
    struct sockaddr_storage addr;
    socklen_t alen = sizeof(addr);
    if (getsockname(fd, (struct sockaddr *)&addr, &alen)) return nx2_neg_errno();
    char buf[128];
    format_peer((struct sockaddr *)&addr, buf, sizeof(buf));
    return set_out_text(buf);
}
int nx2_dns_resolve(const char *host, int port, int socktype) {
    struct addrinfo *list = NULL;
    int rc = resolve(host, port, socktype, 0, &list);
    if (rc) return rc;
    out_len = 0;
    int count = 0;
    for (struct addrinfo *ai = list; ai; ai = ai->ai_next) {
        char peer[128], line[192];
        format_peer(ai->ai_addr, peer, sizeof(peer));
        int fam = ai->ai_family == AF_INET6 ? 10 : 2;
        int n = snprintf(line, sizeof(line), "%d\t%s\n", fam, peer);
        if (buf_append(&out_buf, &out_len, &out_cap, line, (size_t)n)) {
            freeaddrinfo(list);
            return -ENOMEM;
        }
        count++;
    }
    freeaddrinfo(list);
    (void)count;
    return (int)out_len;
}
static _Thread_local struct pollfd poll_fds[256];
static _Thread_local int poll_count;
int nx2_poll_clear(void) { poll_count = 0; return 0; }
int nx2_poll_add(int fd, int events) {
    if (poll_count >= 256) return -ENOSPC;
    short ev = 0;
    if (events & 1) ev |= POLLIN;
    if (events & 2) ev |= POLLOUT;
    poll_fds[poll_count].fd = fd;
    poll_fds[poll_count].events = ev;
    poll_fds[poll_count].revents = 0;
    return ++poll_count;
}
int nx2_poll_run(long long timeout_ms) {
    int timeout = timeout_ms < 0 ? -1
                  : timeout_ms > INT_MAX ? INT_MAX : (int)timeout_ms;
    int ready;
    do { ready = poll(poll_fds, (nfds_t)poll_count, timeout); }
    while (ready < 0 && errno == EINTR);
    if (ready < 0) return nx2_neg_errno();
    out_len = 0;
    for (int i = 0; i < poll_count; i++) {
        if (!poll_fds[i].revents) continue;
        int mask = 0;
        if (poll_fds[i].revents & POLLIN) mask |= 1;
        if (poll_fds[i].revents & POLLOUT) mask |= 2;
        if (poll_fds[i].revents & (POLLERR | POLLHUP | POLLNVAL)) mask |= 4;
        char line[64];
        int n = snprintf(line, sizeof(line), "%d\t%d\n", poll_fds[i].fd, mask);
        if (buf_append(&out_buf, &out_len, &out_cap, line, (size_t)n))
            return -ENOMEM;
    }
    return ready;
}


