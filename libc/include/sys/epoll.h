// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_EPOLL_H
#define _NIX_SYS_EPOLL_H
#include "../_nix_libc.h"
#include <stdint.h>
typedef union epoll_data {
    void *ptr;
    int fd;
    uint32_t u32;
    uint64_t u64;
} epoll_data_t;
#if defined(_NIX_ARCH_X86_64)
struct epoll_event {
    uint32_t events;
    epoll_data_t data;
} __attribute__((packed));
#else
struct epoll_event {
    uint32_t events;
    epoll_data_t data;
};
#endif
#define EPOLLIN 0x001
#define EPOLLPRI 0x002
#define EPOLLOUT 0x004
#define EPOLLERR 0x008
#define EPOLLHUP 0x010
#define EPOLLRDNORM 0x040
#define EPOLLRDBAND 0x080
#define EPOLLWRNORM 0x100
#define EPOLLWRBAND 0x200
#define EPOLLMSG 0x400
#define EPOLLRDHUP 0x2000
#define EPOLLEXCLUSIVE (1U << 28)
#define EPOLLWAKEUP (1U << 29)
#define EPOLLONESHOT (1U << 30)
#define EPOLLET (1U << 31)
#define EPOLL_CTL_ADD 1
#define EPOLL_CTL_DEL 2
#define EPOLL_CTL_MOD 3
#define EPOLL_CLOEXEC 0x80000
int epoll_create(int);
int epoll_create1(int);
int epoll_ctl(int, int, int, struct epoll_event *);
int epoll_wait(int, struct epoll_event *, int, int);
struct timespec;
int epoll_pwait(int, struct epoll_event *, int, int, const void *);
#endif
