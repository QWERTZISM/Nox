// SPDX-License-Identifier: MIT
#ifndef _NIX_POLL_H
#define _NIX_POLL_H
#include "_nix_libc.h"
struct pollfd {
    int fd;
    short events;
    short revents;
};
typedef unsigned long nfds_t;
#define POLLIN 0x001
#define POLLPRI 0x002
#define POLLOUT 0x004
#define POLLERR 0x008
#define POLLHUP 0x010
#define POLLNVAL 0x020
#define POLLRDNORM 0x040
#define POLLRDBAND 0x080
#define POLLWRNORM 0x100
#define POLLWRBAND 0x200
#if defined(_NIX_MACOS)
#define POLLRDHUP 0x0000
#else
#define POLLRDHUP 0x2000
#endif
int poll(struct pollfd *, nfds_t, int);
struct timespec;
int ppoll(struct pollfd *, nfds_t, const struct timespec *, const void *);
#endif
