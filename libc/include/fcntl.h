// SPDX-License-Identifier: MIT
#ifndef _NIX_FCNTL_H
#define _NIX_FCNTL_H
#include "_nix_libc.h"
#include <sys/types.h>
#if defined(_NIX_WINDOWS)
#define O_RDONLY 0x0000
#define O_WRONLY 0x0001
#define O_RDWR 0x0002
#define O_APPEND 0x0008
#define O_CREAT 0x0100
#define O_TRUNC 0x0200
#define O_EXCL 0x0400
#define O_BINARY 0x8000
#define O_TEXT 0x4000
#define _O_RDONLY O_RDONLY
#define _O_WRONLY O_WRONLY
#define _O_RDWR O_RDWR
#define _O_APPEND O_APPEND
#define _O_CREAT O_CREAT
#define _O_TRUNC O_TRUNC
#define _O_EXCL O_EXCL
#define _O_BINARY O_BINARY
#define _O_TEXT O_TEXT
#define _O_NOINHERIT 0x0080
#else
#if defined(_NIX_MACOS)
#define O_RDONLY 0x0000
#define O_WRONLY 0x0001
#define O_RDWR 0x0002
#define O_NONBLOCK 0x0004
#define O_APPEND 0x0008
#define O_CREAT 0x0200
#define O_TRUNC 0x0400
#define O_EXCL 0x0800
#define O_CLOEXEC 0x1000000
#define O_NOFOLLOW 0x0100
#define O_DIRECTORY 0x100000
#define O_SYNC 0x0080
#define O_DSYNC 0x400000
#define O_RSYNC O_SYNC
#else
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#if defined(_NIX_ARCH_ARM32)
#define O_CREAT 0x0200
#define O_EXCL 0x0400
#define O_NOCTTY 0x0800
#define O_TRUNC 0x1000
#define O_APPEND 0x2000
#define O_NONBLOCK 0x4000
#define O_DSYNC 0x10000
#define O_DIRECT 0x20000
#define O_LARGEFILE 0x40000
#define O_DIRECTORY 0x100000
#define O_NOFOLLOW 0x200000
#define O_CLOEXEC 0x800000
#define O_SYNC 0x101000
#define O_RSYNC O_SYNC
#else
#define O_CREAT 0x40
#define O_EXCL 0x80
#define O_NOCTTY 0x100
#define O_TRUNC 0x200
#define O_APPEND 0x400
#define O_NONBLOCK 0x800
#define O_DSYNC 0x1000
#define O_DIRECT 0x4000
#define O_LARGEFILE 0x8000
#define O_DIRECTORY 0x10000
#define O_NOFOLLOW 0x20000
#define O_CLOEXEC 0x80000
#define O_SYNC 0x101000
#define O_RSYNC O_SYNC
#endif
#endif
#define O_ACCMODE 3
#define F_DUPFD 0
#define F_GETFD 1
#define F_SETFD 2
#define F_GETFL 3
#define F_SETFL 4
#define F_GETLK 5
#define F_SETLK 6
#define F_SETLKW 7
#define FD_CLOEXEC 1
#define AT_FDCWD (-100)
#define AT_SYMLINK_NOFOLLOW 0x100
#define AT_REMOVEDIR 0x200
#define AT_SYMLINK_FOLLOW 0x400
#define AT_EACCESS 0x200
struct flock {
    short l_type;
    short l_whence;
    off_t l_start;
    off_t l_len;
    pid_t l_pid;
};
int open(const char *, int, ...);
int openat(int, const char *, int, ...);
int creat(const char *, mode_t);
int fcntl(int, int, ...);
int posix_fadvise(int, off_t, off_t, int);
int posix_fallocate(int, off_t, off_t);
#endif
#endif
