// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_STATVFS_H
#define _NIX_SYS_STATVFS_H
#include "../_nix_libc.h"
#include <sys/types.h>
#if defined(_NIX_MACOS)
struct statvfs {
    unsigned long f_bsize;
    unsigned long f_frsize;
    unsigned int f_blocks;
    unsigned int f_bfree;
    unsigned int f_bavail;
    unsigned int f_files;
    unsigned int f_ffree;
    unsigned int f_favail;
    unsigned long f_fsid;
    unsigned long f_flag;
    unsigned long f_namemax;
};
#else
struct statvfs {
    unsigned long f_bsize;
    unsigned long f_frsize;
#if defined(_NIX_ARCH_ARM32) && defined(_NIX_GLIBC)
    unsigned int f_blocks;
    unsigned int f_bfree;
    unsigned int f_bavail;
    unsigned int f_files;
    unsigned int f_ffree;
    unsigned int f_favail;
    unsigned long long f_fsid;
    int __f_unused;
    unsigned long f_flag;
    unsigned long f_namemax;
    int __f_spare[6];
#else
    unsigned long f_blocks;
    unsigned long f_bfree;
    unsigned long f_bavail;
    unsigned long f_files;
    unsigned long f_ffree;
    unsigned long f_favail;
    unsigned long f_fsid;
    unsigned long f_flag;
    unsigned long f_namemax;
    int __f_spare[6];
#endif
};
#endif
#define ST_RDONLY 1
#define ST_NOSUID 2
int statvfs(const char *, struct statvfs *);
int fstatvfs(int, struct statvfs *);
#endif
