// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_SELECT_H
#define _NIX_SYS_SELECT_H
#include <sys/types.h>
#include <time.h>
typedef struct {
    long __fds[16];
} fd_set;
#define FD_SETSIZE 1024
#define FD_ZERO(set) __builtin_memset((set), 0, sizeof(fd_set))
#define FD_SET(fd, set) ((set)->__fds[(fd) / (8 * sizeof(long))] |= (1L << ((fd) % (8 * sizeof(long)))))
#define FD_CLR(fd, set) ((set)->__fds[(fd) / (8 * sizeof(long))] &= ~(1L << ((fd) % (8 * sizeof(long)))))
#define FD_ISSET(fd, set) (((set)->__fds[(fd) / (8 * sizeof(long))] >> ((fd) % (8 * sizeof(long)))) & 1L)
int select(int, fd_set *, fd_set *, fd_set *, struct timeval *);
int pselect(int, fd_set *, fd_set *, fd_set *,
            const struct timespec *, const void *);
#endif
