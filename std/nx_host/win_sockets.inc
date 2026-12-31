/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.85 split): win_sockets. Included by
   std/nx_host.c inside the _WIN32 branch, original order. */
/* Windows (0.74): Winsock2 sockets/DNS/poll, WSAPoll reactor,
   Win32 threads/locks/events/semaphores/condition variables,
   signals and filesystem helpers are implemented below against
   the same contracts as the POSIX section. Still labelled
   -ENOSYS stubs (no libraries in the mingw/Windows SDK link
   line, or pipe plumbing not yet ported): OpenSSL ssl,
   sqlite3, zlib/bz2/lzma, and subprocess (CreateProcess pipe
   capture is the remainder). All failures return negative
   canonical Linux errno values, matching the .nx layer. */
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <winioctl.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>

/* Canonical Linux errno values (mingw errno numbering differs
   for the socket range, so literals are used throughout). */
enum {
    W_EPERM = 1, W_ENOENT = 2, W_EINTR = 4, W_EIO = 5,
    W_EBADF = 9, W_ENOMEM = 12, W_EACCES = 13, W_EFAULT = 14,
    W_EBUSY = 16, W_EEXIST = 17, W_ENOTDIR = 20, W_EISDIR = 21,
    W_EINVAL = 22, W_ENFILE = 23, W_EMFILE = 24, W_EFBIG = 27,
    W_ENOSPC = 28, W_EPIPE = 32, W_EDEADLK = 35,
    W_ENAMETOOLONG = 36, W_ENOSYS = 38, W_ENOTEMPTY = 39,
    W_ELOOP = 40, W_EAGAIN = 11, W_ETIMEDOUT = 110
};
static int w_wsa_neg(int err) {
    switch (err) {
    case WSAEINTR: return -W_EINTR;
    case WSAEBADF: return -W_EBADF;
    case WSAEACCES: return -W_EACCES;
    case WSAEFAULT: return -W_EFAULT;
    case WSAEINVAL: return -W_EINVAL;
    case WSAEMFILE: return -W_EMFILE;
    case WSAEWOULDBLOCK: return -W_EAGAIN;
    case WSAEINPROGRESS: return -115;
    case WSAEALREADY: return -114;
    case WSAENOTSOCK: return -88;
    case WSAEDESTADDRREQ: return -89;
    case WSAEMSGSIZE: return -90;
    case WSAEPROTOTYPE: return -91;
    case WSAENOPROTOOPT: return -92;
    case WSAEPROTONOSUPPORT: return -93;
    case WSAEOPNOTSUPP: return -95;
    case WSAEAFNOSUPPORT: return -97;
    case WSAEADDRINUSE: return -98;
    case WSAEADDRNOTAVAIL: return -99;
    case WSAENETDOWN: return -100;
    case WSAENETUNREACH: return -101;
    case WSAECONNABORTED: return -103;
    case WSAECONNRESET: return -104;
    case WSAENOBUFS: return -105;
    case WSAEISCONN: return -106;
    case WSAENOTCONN: return -107;
    case WSAESHUTDOWN: return -108;
    case WSAETIMEDOUT: return -W_ETIMEDOUT;
    case WSAECONNREFUSED: return -111;
    case WSAELOOP: return -W_ELOOP;
    case WSAENAMETOOLONG: return -W_ENAMETOOLONG;
    case WSAEHOSTUNREACH: return -113;
    case WSAENOTEMPTY: return -W_ENOTEMPTY;
    case WSANOTINITIALISED: return -W_EIO;
    case WSAENETRESET: return -102;
    case WSAEHOSTDOWN: return -112;
    default: return -W_EIO;
    }
}
static int w_last_neg(void) {
    switch (GetLastError()) {
    case ERROR_FILE_NOT_FOUND:
    case ERROR_PATH_NOT_FOUND: return -W_ENOENT;
    case ERROR_ACCESS_DENIED: return -W_EACCES;
    case ERROR_INVALID_HANDLE: return -W_EBADF;
    case ERROR_NOT_ENOUGH_MEMORY:
    case ERROR_OUTOFMEMORY: return -W_ENOMEM;
    case ERROR_INVALID_PARAMETER:
    case ERROR_INVALID_NAME: return -W_EINVAL;
    case ERROR_FILE_EXISTS:
    case ERROR_ALREADY_EXISTS: return -W_EEXIST;
    case ERROR_DISK_FULL: return -W_ENOSPC;
    case ERROR_BROKEN_PIPE: return -W_EPIPE;
    case ERROR_FILENAME_EXCED_RANGE: return -W_ENAMETOOLONG;
    case ERROR_DIR_NOT_EMPTY: return -W_ENOTEMPTY;
    case ERROR_DIRECTORY: return -W_ENOTDIR;
    case ERROR_PRIVILEGE_NOT_HELD: return -W_EPERM;
    case ERROR_TOO_MANY_OPEN_FILES: return -W_EMFILE;
    case ERROR_HANDLE_DISK_FULL: return -W_ENOSPC;
    default: return -W_EIO;
    }
}
#ifndef INIT_ONCE_STATIC_INIT
#define INIT_ONCE_STATIC_INIT {0}
#endif
static INIT_ONCE w_wsa_once = INIT_ONCE_STATIC_INIT;
static volatile LONG w_wsa_error;
static BOOL CALLBACK w_wsa_init(PINIT_ONCE once, PVOID param, PVOID *ctx) {
    (void)once; (void)param; (void)ctx;
    WSADATA data;
    int rc = WSAStartup(MAKEWORD(2, 2), &data);
    if (rc) { InterlockedExchange(&w_wsa_error, rc); return FALSE; }
    return TRUE;
}
static int w_wsa(void) {
    if (InitOnceExecuteOnce(&w_wsa_once, w_wsa_init, NULL, NULL)) return 0;
    LONG err = InterlockedCompareExchange(&w_wsa_error, 0, 0);
    return err ? w_wsa_neg((int)err) : -W_EIO;
}
static DWORD w_timeout_dword(long long ms) {
    if (ms < 0) return INFINITE;
    return ms > 0x7fffffffLL ? 0x7fffffffUL : (DWORD)ms;
}

/* ---- sockets / DNS / poll ---- */
enum { W_SOCK_MAX = 256 };
typedef struct { SOCKET sock; int used; int blocking; } WSockSlot;
static WSockSlot w_socks[W_SOCK_MAX];
static SRWLOCK w_table_lock = SRWLOCK_INIT;
static _Thread_local char w_last_peer[128];
static int w_sock_lookup(int fd, SOCKET *out) {
    if (fd < 0 || fd >= W_SOCK_MAX) return -W_EBADF;
    AcquireSRWLockShared(&w_table_lock);
    int ok = w_socks[fd].used;
    if (ok && out) *out = w_socks[fd].sock;
    ReleaseSRWLockShared(&w_table_lock);
    return ok ? 0 : -W_EBADF;
}
static int w_sock_alloc(SOCKET sock) {
    AcquireSRWLockExclusive(&w_table_lock);
    int fd = -1;
    for (int i = 0; i < W_SOCK_MAX; i++)
        if (!w_socks[i].used) { fd = i; break; }
    if (fd >= 0) {
        w_socks[fd].sock = sock;
        w_socks[fd].used = 1;
        w_socks[fd].blocking = 1;
    }
    ReleaseSRWLockExclusive(&w_table_lock);
    return fd < 0 ? -W_ENOSPC : fd;
}
int nx2_sock_create(int family, int type) {
    int rc = w_wsa();
    if (rc) return rc;
    int fam = family == 10 ? AF_INET6 : AF_INET;
    int typ = type == 2 ? SOCK_DGRAM : SOCK_STREAM;
    SOCKET sock = socket(fam, typ, 0);
    if (sock == INVALID_SOCKET) return w_wsa_neg(WSAGetLastError());
    SetHandleInformation((HANDLE)sock, HANDLE_FLAG_INHERIT, 0);
    int fd = w_sock_alloc(sock);
    if (fd < 0) closesocket(sock);
    return fd;
}
static void w_reactor_purge_fd(int fd); /* defined with reactor */
int nx2_sock_close(int fd) {
    if (fd < 0 || fd >= W_SOCK_MAX) return -W_EBADF;
    AcquireSRWLockExclusive(&w_table_lock);
    int ok = w_socks[fd].used;
    SOCKET sock = ok ? w_socks[fd].sock : INVALID_SOCKET;
    if (ok) w_socks[fd].used = 0;
    ReleaseSRWLockExclusive(&w_table_lock);
    if (!ok) return -W_EBADF;
    w_reactor_purge_fd(fd);
    return closesocket(sock) ? w_wsa_neg(WSAGetLastError()) : 0;
}
int nx2_sock_shutdown(int fd, int how) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    int h = how == 0 ? SD_RECEIVE : how == 1 ? SD_SEND : SD_BOTH;
    return shutdown(sock, h) ? w_wsa_neg(WSAGetLastError()) : 0;
}
int nx2_sock_set_blocking(int fd, int blocking) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    u_long mode = blocking ? 0 : 1;
    if (ioctlsocket(sock, FIONBIO, &mode))
        return w_wsa_neg(WSAGetLastError());
    AcquireSRWLockExclusive(&w_table_lock);
    if (w_socks[fd].used && w_socks[fd].sock == sock)
        w_socks[fd].blocking = blocking ? 1 : 0;
    ReleaseSRWLockExclusive(&w_table_lock);
    return 0;
}
int nx2_sock_set_timeout(int fd, long long ms) {
    /* Same contract as POSIX: ms < 0 blocking, ms == 0
       non-blocking, ms > 0 SO_RCVTIMEO/SO_SNDTIMEO. */
    if (ms == 0) return nx2_sock_set_blocking(fd, 0);
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    rc = nx2_sock_set_blocking(fd, 1);
    if (rc) return rc;
    DWORD tv = ms < 0 ? 0 : (DWORD)(ms > 0x7fffffffLL ? 0x7fffffffLL : ms);
    if (setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, (const char *)&tv,
                   sizeof(tv)))
        return w_wsa_neg(WSAGetLastError());
    if (setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, (const char *)&tv,
                   sizeof(tv)))
        return w_wsa_neg(WSAGetLastError());
    return 0;
}
int nx2_sock_set_reuseaddr(int fd, int on) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    BOOL v = on ? TRUE : FALSE;
    return setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, (const char *)&v,
                      sizeof(v)) ? w_wsa_neg(WSAGetLastError()) : 0;
}
int nx2_sock_set_nodelay(int fd, int on) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    BOOL v = on ? TRUE : FALSE;
    return setsockopt(sock, IPPROTO_TCP, TCP_NODELAY, (const char *)&v,
                      sizeof(v)) ? w_wsa_neg(WSAGetLastError()) : 0;
}
int nx2_sock_set_reuseport(int fd, int on) {
    /* Winsock has no SO_REUSEPORT; SO_REUSEADDR semantics
       already differ, so do not fake it. */
    (void)fd; (void)on;
    return -W_ENOSYS;
}
static int w_resolve(const char *host, int port, int socktype,
                     int passive, struct addrinfo **out) {
    int rc = w_wsa();
    if (rc) return rc;
    struct addrinfo hints;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = socktype == 2 ? SOCK_DGRAM : SOCK_STREAM;
    if (passive) hints.ai_flags = AI_PASSIVE;
    char service[16];
    snprintf(service, sizeof(service), "%d", port);
    int grc = getaddrinfo(host && *host ? host : NULL, service, &hints, out);
    if (grc) return grc == EAI_NONAME ? -W_ENOENT : -W_EIO;
    return 0;
}
static int w_socktype_of(SOCKET sock) {
    int type = 0, tlen = sizeof(type);
    if (!getsockopt(sock, SOL_SOCKET, SO_TYPE, (char *)&type, &tlen) &&
        type == SOCK_DGRAM)
        return 2;
    return 1;
}
int nx2_sock_bind(int fd, const char *host, int port) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    struct addrinfo *list = NULL;
    rc = w_resolve(host, port, w_socktype_of(sock), 1, &list);
    if (rc) return rc;
    int last = -99; /* EADDRNOTAVAIL */
    for (struct addrinfo *ai = list; ai; ai = ai->ai_next) {
        if (!bind(sock, ai->ai_addr, (int)ai->ai_addrlen)) { last = 0; break; }
        last = w_wsa_neg(WSAGetLastError());
    }
    freeaddrinfo(list);
    return last;
}
int nx2_sock_listen(int fd, int backlog) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    return listen(sock, backlog > 0 ? backlog : 128)
               ? w_wsa_neg(WSAGetLastError()) : 0;
}
int nx2_sock_accept(int fd) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    SOCKET peer = accept(sock, NULL, NULL);
    if (peer == INVALID_SOCKET) return w_wsa_neg(WSAGetLastError());
    SetHandleInformation((HANDLE)peer, HANDLE_FLAG_INHERIT, 0);
    int pfd = w_sock_alloc(peer);
    if (pfd < 0) closesocket(peer);
    return pfd;
}
int nx2_sock_connect(int fd, const char *host, int port,
                     long long timeout_ms) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    struct addrinfo *list = NULL;
    rc = w_resolve(host, port, w_socktype_of(sock), 0, &list);
    if (rc) return rc;
    int last = -111; /* ECONNREFUSED */
    for (struct addrinfo *ai = list; ai; ai = ai->ai_next) {
        if (timeout_ms < 0) {
            if (!connect(sock, ai->ai_addr, (int)ai->ai_addrlen)) {
                last = 0;
                break;
            }
            last = w_wsa_neg(WSAGetLastError());
            continue;
        }
        rc = nx2_sock_set_blocking(fd, 0);
        if (rc) { last = rc; break; }
        int r = connect(sock, ai->ai_addr, (int)ai->ai_addrlen);
        if (!r) {
            last = 0;
        } else if (WSAGetLastError() == WSAEWOULDBLOCK) {
            WSAPOLLFD pfd;
            pfd.fd = sock;
            pfd.events = POLLOUT;
            pfd.revents = 0;
            int timeout = timeout_ms > INT_MAX ? INT_MAX : (int)timeout_ms;
            int pr = WSAPoll(&pfd, 1, timeout);
            if (pr == 0) {
                last = -W_ETIMEDOUT;
            } else if (pr < 0) {
                last = w_wsa_neg(WSAGetLastError());
            } else {
                int err = 0, elen = sizeof(err);
                if (getsockopt(sock, SOL_SOCKET, SO_ERROR, (char *)&err,
                               &elen))
                    last = w_wsa_neg(WSAGetLastError());
                else
                    last = err ? w_wsa_neg(err) : 0;
            }
        } else {
            last = w_wsa_neg(WSAGetLastError());
        }
        nx2_sock_set_blocking(fd, 1);
        if (!last) break;
    }
    freeaddrinfo(list);
    return last;
}
int nx2_sock_send_staged(int fd) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    if (!stage_len) return 0;
    int want = stage_len > 0x40000000u ? 0x40000000 : (int)stage_len;
    int n = send(sock, (const char *)stage_buf, want, 0);
    return n < 0 ? w_wsa_neg(WSAGetLastError()) : n;
}
int nx2_sock_send_from_addr(int fd, long long addr,
                            long long offset) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    if (!addr || offset < 0) return -W_EINVAL;
    const unsigned char *bytes;
    long long len;
    memcpy(&bytes, (const void *)(uintptr_t)addr, sizeof(bytes));
    memcpy(&len, (const char *)(uintptr_t)addr + sizeof(bytes),
           sizeof(len));
    if (len < 0 || offset > len || (len > 0 && !bytes))
        return -W_EINVAL;
    if (offset == len) return 0;
    long long want_ll = len - offset;
    int want = want_ll > 0x40000000LL ? 0x40000000 : (int)want_ll;
    int n = send(sock, (const char *)(bytes + offset), want, 0);
    return n < 0 ? w_wsa_neg(WSAGetLastError()) : n;
}
int nx2_sock_recv(int fd, int max) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    if (max <= 0) return -W_EINVAL;
    if (buf_reserve(&out_buf, &out_cap, (size_t)max)) return -W_ENOMEM;
    int n = recv(sock, (char *)out_buf, max, 0);
    if (n < 0) return w_wsa_neg(WSAGetLastError());
    out_len = (size_t)n;
    return n;
}
int nx2_sock_sendto_staged(int fd, const char *host, int port) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    struct addrinfo *list = NULL;
    rc = w_resolve(host, port, 2, 0, &list);
    if (rc) return rc;
    int want = stage_len > 0x40000000u ? 0x40000000 : (int)stage_len;
    int n = sendto(sock, (const char *)stage_buf, want, 0,
                   list->ai_addr, (int)list->ai_addrlen);
    if (n < 0 && WSAGetLastError() == WSAEACCES) {
        /* Wine (and some Windows firewall paths) refuse sendto
           on an unbound UDP socket with WSAEACCES; connect+send
           is equivalent for one peer (the socket becomes
           connected, so recvfrom is peer-filtered), mirroring
           the POSIX EPERM fallback. */
        if (!connect(sock, list->ai_addr, (int)list->ai_addrlen))
            n = send(sock, (const char *)stage_buf, want, 0);
    }
    int err = n < 0 ? WSAGetLastError() : 0;
    freeaddrinfo(list);
    return n < 0 ? w_wsa_neg(err) : n;
}
static void w_format_peer(const struct sockaddr *addr, char *buf,
                          size_t size) {
    char ip[INET6_ADDRSTRLEN] = "?";
    int port = 0;
    if (addr->sa_family == AF_INET) {
        const struct sockaddr_in *in = (const struct sockaddr_in *)addr;
        InetNtopA(AF_INET, (void *)&in->sin_addr, ip, sizeof(ip));
        port = ntohs(in->sin_port);
    } else if (addr->sa_family == AF_INET6) {
        const struct sockaddr_in6 *in6 = (const struct sockaddr_in6 *)addr;
        InetNtopA(AF_INET6, (void *)&in6->sin6_addr, ip, sizeof(ip));
        port = ntohs(in6->sin6_port);
    }
    snprintf(buf, size, "%s\t%d", ip, port);
}
int nx2_sock_recvfrom(int fd, int max) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    if (max <= 0) return -W_EINVAL;
    if (buf_reserve(&out_buf, &out_cap, (size_t)max)) return -W_ENOMEM;
    struct sockaddr_storage addr;
    int alen = sizeof(addr);
    int n = recvfrom(sock, (char *)out_buf, max, 0,
                     (struct sockaddr *)&addr, &alen);
    if (n < 0) return w_wsa_neg(WSAGetLastError());
    out_len = (size_t)n;
    w_format_peer((struct sockaddr *)&addr, w_last_peer,
                  sizeof(w_last_peer));
    return n;
}
int nx2_sock_last_peer(void) { return set_out_text(w_last_peer); }
int nx2_sock_peername(int fd) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    struct sockaddr_storage addr;
    int alen = sizeof(addr);
    if (getpeername(sock, (struct sockaddr *)&addr, &alen))
        return w_wsa_neg(WSAGetLastError());
    char buf[128];
    w_format_peer((struct sockaddr *)&addr, buf, sizeof(buf));
    return set_out_text(buf);
}
int nx2_sock_sockname(int fd) {
    SOCKET sock;
    int rc = w_sock_lookup(fd, &sock);
    if (rc) return rc;
    struct sockaddr_storage addr;
    int alen = sizeof(addr);
    if (getsockname(sock, (struct sockaddr *)&addr, &alen))
        return w_wsa_neg(WSAGetLastError());
    char buf[128];
    w_format_peer((struct sockaddr *)&addr, buf, sizeof(buf));
    return set_out_text(buf);
}
int nx2_dns_resolve(const char *host, int port, int socktype) {
    struct addrinfo *list = NULL;
    int rc = w_resolve(host, port, socktype, 0, &list);
    if (rc) return rc;
    out_len = 0;
    for (struct addrinfo *ai = list; ai; ai = ai->ai_next) {
        char peer[128], line[192];
        w_format_peer(ai->ai_addr, peer, sizeof(peer));
        int fam = ai->ai_family == AF_INET6 ? 10 : 2;
        int n = snprintf(line, sizeof(line), "%d\t%s\n", fam, peer);
        if (buf_append(&out_buf, &out_len, &out_cap, line, (size_t)n)) {
            freeaddrinfo(list);
            return -W_ENOMEM;
        }
    }
    freeaddrinfo(list);
    return (int)out_len;
}
static _Thread_local struct { int fd; int events; } w_poll_set[256];
static _Thread_local int w_poll_count;
int nx2_poll_clear(void) { w_poll_count = 0; return 0; }
int nx2_poll_add(int fd, int events) {
    if (w_poll_count >= 256) return -W_ENOSPC;
    w_poll_set[w_poll_count].fd = fd;
    w_poll_set[w_poll_count].events = events;
    return ++w_poll_count;
}
static int w_emit_ready(int fd, int mask) {
    char line[64];
    int n = snprintf(line, sizeof(line), "%d\t%d\n", fd, mask);
    return buf_append(&out_buf, &out_len, &out_cap, line, (size_t)n)
               ? -W_ENOMEM : 0;
}
static int w_revents_mask(short revents) {
    int mask = 0;
    if (revents & (POLLIN | POLLRDNORM | POLLRDBAND | POLLPRI)) mask |= 1;
    if (revents & (POLLOUT | POLLWRNORM | POLLWRBAND)) mask |= 2;
    if (revents & (POLLERR | POLLHUP | POLLNVAL)) mask |= 4;
    return mask;
}
int nx2_poll_run(long long timeout_ms) {
    int rc = w_wsa();
    if (rc) return rc;
    if (!w_poll_count) {
        if (timeout_ms != 0) Sleep(w_timeout_dword(timeout_ms));
        out_len = 0;
        return 0;
    }
    WSAPOLLFD pfds[256];
    int index_of[256];
    int valid = 0, invalid = 0;
    for (int i = 0; i < w_poll_count; i++) {
        SOCKET sock;
        if (w_sock_lookup(w_poll_set[i].fd, &sock)) { invalid++; continue; }
        pfds[valid].fd = sock;
        pfds[valid].events = 0;
        if (w_poll_set[i].events & 1) pfds[valid].events |= POLLIN;
        if (w_poll_set[i].events & 2) pfds[valid].events |= POLLOUT;
        pfds[valid].revents = 0;
        index_of[valid] = i;
        valid++;
    }
    int timeout = timeout_ms < 0 ? -1
                  : timeout_ms > INT_MAX ? INT_MAX : (int)timeout_ms;
    if (invalid && timeout != 0) timeout = 0; /* POLLNVAL is immediate */
    int ready = 0;
    if (valid) {
        ready = WSAPoll(pfds, (ULONG)valid, timeout);
        if (ready < 0) return w_wsa_neg(WSAGetLastError());
    }
    out_len = 0;
    int lines = 0;
    int vi = 0;
    for (int i = 0; i < w_poll_count; i++) {
        int mask;
        if (vi < valid && index_of[vi] == i) {
            if (!pfds[vi].revents) { vi++; continue; }
            mask = w_revents_mask(pfds[vi].revents);
            vi++;
        } else {
            mask = 4; /* POLLNVAL */
        }
        rc = w_emit_ready(w_poll_set[i].fd, mask);
        if (rc) return rc;
        lines++;
    }
    (void)ready;
    return lines;
}

