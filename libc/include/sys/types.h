// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_TYPES_H
#define _NIX_SYS_TYPES_H
#include "../_nix_libc.h"
#include <stddef.h>
#include <stdint.h>
#if defined(_NIX_WINDOWS)
typedef long long off_t;
typedef long long time_t;
typedef long clock_t;
typedef int suseconds_t;
typedef unsigned int useconds_t;
typedef int pid_t;
typedef unsigned int mode_t;
typedef unsigned int uid_t;
typedef unsigned int gid_t;
typedef unsigned long long ino_t;
typedef unsigned int dev_t;
typedef unsigned long long nlink_t;
typedef long ssize_t;
typedef unsigned short sa_family_t;
typedef unsigned int socklen_t;
#else
typedef long ssize_t;
typedef int pid_t;
typedef unsigned int uid_t;
typedef unsigned int gid_t;
typedef unsigned int mode_t;
#if defined(_NIX_MACOS)
typedef long long off_t;
typedef long time_t;
typedef unsigned long long ino_t;
typedef int dev_t;
typedef unsigned short nlink_t;
typedef int blksize_t;
typedef long long blkcnt_t;
typedef unsigned char sa_family_t;
typedef unsigned int socklen_t;
typedef long clock_t;
typedef unsigned int useconds_t;
typedef int suseconds_t;
#else
#if _NIX_OFF64
typedef long off_t;
#else
typedef int off_t;
#endif
#if _NIX_TIME64
typedef long time_t;
#else
typedef int time_t;
#endif
typedef unsigned long long dev_t;
#if defined(_NIX_ARCH_ARM32) && defined(_NIX_GLIBC)
typedef unsigned int ino_t;
typedef unsigned int nlink_t;
typedef int blksize_t;
typedef int blkcnt_t;
#else
typedef unsigned long ino_t;
typedef unsigned long nlink_t;
#if defined(_NIX_ARCH_AARCH64)
typedef int blksize_t;
#else
typedef long blksize_t;
#endif
typedef long blkcnt_t;
#endif
typedef unsigned short sa_family_t;
typedef unsigned int socklen_t;
typedef long clock_t;
typedef unsigned int useconds_t;
typedef long suseconds_t;
#endif
#endif
typedef unsigned int uint;
typedef unsigned short ushort;
typedef unsigned char uchar;
typedef unsigned long ulong;
#endif
