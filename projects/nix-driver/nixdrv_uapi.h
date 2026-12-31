/* SPDX-License-Identifier: MIT */
/*
 * nixdrv_uapi.h - shared userspace/kernel ABI for /dev/nixdrv.
 *
 * Device: miscdevice "nixdrv", capacity 128 bytes, exclusive open
 * (a second concurrent open fails with EBUSY). write() replaces the
 * whole content from offset 0, is capped at 128 bytes, returns the
 * number of bytes accepted and leaves the file position at that
 * count. read() returns min(count, length - pos) bytes, 0 at EOF,
 * and advances the position. llseek clamps the new position to
 * 0..length (SEEK_SET/SEEK_CUR/SEEK_END); an unknown whence is
 * EINVAL. /proc/nixdrv reports length/capacity and the counters.
 *
 * ioctl: every request is _IOWR('N', cmd, long long) for cmd 0..8
 * below. The argument is passed BY VALUE in the ioctl arg slot
 * itself - it is never a user pointer, and nothing is copied to or
 * from userspace for an ioctl. The ioctl return value is the
 * result (a negative value is the errno, as usual):
 *   0 GET_LEN      current content length
 *   1 GET_CAP      capacity (128)
 *   2 CHECKSUM     FNV-1a32 of the content (unsigned 32-bit value;
 *                  note the C library ioctl() returns int, so
 *                  compare the low 32 bits)
 *   3 TRANSFORM    arg = key byte 0..255 (else EINVAL); XOR every
 *                  content byte with the key, return the length
 *   4 GET_OPENS    successful opens so far
 *   5 GET_WRITES   completed writes so far
 *   6 GET_READS    completed reads that returned data so far
 *   7 CLEAR        empty the buffer, return 0 (counters kept)
 *   8 APPEND_BYTE  arg = byte 0..255 (else EINVAL); append it and
 *                  return the new length, or ENOSPC when full
 * A request whose type is not 'N', or whose cmd is not 0..8, fails
 * with ENOTTY.
 */
#ifndef NIXDRV_UAPI_H
#define NIXDRV_UAPI_H

#ifdef __KERNEL__
#include <linux/ioctl.h>
#else
#include <sys/ioctl.h>
#endif

#define NIXDRV_IOC_MAGIC 'N'
#define NIXDRV_IOC(nr) _IOWR(NIXDRV_IOC_MAGIC, (nr), long long)

#define NIXDRV_IOC_GET_LEN     NIXDRV_IOC(0)
#define NIXDRV_IOC_GET_CAP     NIXDRV_IOC(1)
#define NIXDRV_IOC_CHECKSUM    NIXDRV_IOC(2)
#define NIXDRV_IOC_TRANSFORM   NIXDRV_IOC(3)
#define NIXDRV_IOC_GET_OPENS   NIXDRV_IOC(4)
#define NIXDRV_IOC_GET_WRITES  NIXDRV_IOC(5)
#define NIXDRV_IOC_GET_READS   NIXDRV_IOC(6)
#define NIXDRV_IOC_CLEAR       NIXDRV_IOC(7)
#define NIXDRV_IOC_APPEND_BYTE NIXDRV_IOC(8)

#endif /* NIXDRV_UAPI_H */
