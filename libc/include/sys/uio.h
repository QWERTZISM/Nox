// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_UIO_H
#define _NIX_SYS_UIO_H
#include <stddef.h>
#include <sys/types.h>
struct iovec {
    void *iov_base;
    size_t iov_len;
};
ssize_t readv(int, const struct iovec *, int);
ssize_t writev(int, const struct iovec *, int);
ssize_t pread(int, void *, size_t, off_t);
ssize_t pwrite(int, const void *, size_t, off_t);
#endif
