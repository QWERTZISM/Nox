/* SPDX-License-Identifier: MIT */
/*
 * nixdrv_test.c - userspace test for /dev/nixdrv (item18).
 *
 * ABI (fixed, see ../nixdrv_uapi.h when the shim provides it):
 *   /dev/nixdrv miscdevice, /proc/nixdrv, capacity 128, exclusive open
 *   (second open -> EBUSY). write() replaces the whole content from
 *   offset 0, capped at 128, returns bytes accepted, pos = accepted.
 *   read() from pos, EOF returns 0. llseek clamps to 0..len.
 *   ioctl numbers are _IOWR('N', cmd, long long) and the argument is
 *   passed BY VALUE in the ioctl arg slot (never a pointer):
 *     0 GET_LEN  1 GET_CAP  2 CHECKSUM (FNV-1a32 of content)
 *     3 TRANSFORM (arg = key byte, XOR content, returns len)
 *     4 GET_OPENS  5 GET_WRITES  6 GET_READS
 *     7 CLEAR  8 APPEND_BYTE (arg = byte)
 *   Unknown cmd -> ENOTTY. TRANSFORM key > 255 -> EINVAL.
 *
 * Prints one "CHECK <name> PASS|FAIL" line per check and a final
 * "NIXDRV-TEST PASS <n>/<n>" (or FAIL). Exit 0 iff every check passes.
 * Designed to pass on a freshly loaded module (init.sh reloads the
 * module and runs this twice); it also CLEARs first, so a re-run
 * against a still-loaded module is deterministic too.
 */
#define _POSIX_C_SOURCE 200809L
#define _DEFAULT_SOURCE 1 /* usleep() */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#if defined(__has_include)
#  if __has_include("../nixdrv_uapi.h")
#    include "../nixdrv_uapi.h"
#  endif
#endif

/* Prefer the shim's own encoding macro when its header is present;
 * otherwise define the identical encoding here. */
#ifdef NIXDRV_IOC
#  define NX_IOC(n) NIXDRV_IOC(n)
#else
#  define NX_IOC(n) _IOWR('N', (n), long long)
#endif

#define NX_GET_LEN     NX_IOC(0)
#define NX_GET_CAP     NX_IOC(1)
#define NX_CHECKSUM    NX_IOC(2)
#define NX_TRANSFORM   NX_IOC(3)
#define NX_GET_OPENS   NX_IOC(4)
#define NX_GET_WRITES  NX_IOC(5)
#define NX_GET_READS   NX_IOC(6)
#define NX_CLEAR       NX_IOC(7)
#define NX_APPEND_BYTE NX_IOC(8)
#define NX_BAD_CMD     NX_IOC(99)

#define NX_CAP 128

static int g_total;
static int g_passed;

static void check(const char *name, int ok)
{
    g_total++;
    if (ok)
        g_passed++;
    printf("CHECK %s %s\n", name, ok ? "PASS" : "FAIL");
    fflush(stdout);
}

static uint32_t fnv1a32(const unsigned char *data, size_t len)
{
    uint32_t h = 2166136261u;
    size_t i;
    for (i = 0; i < len; i++) {
        h ^= data[i];
        h *= 16777619u;
    }
    return h;
}

/* ioctl with the argument passed by value, per the ABI. */
static long nx_ioctl(int fd, unsigned long req, long long arg)
{
    if (fd < 0) {
        errno = EBADF;
        return -1;
    }
    return ioctl(fd, req, arg);
}

/* Read up to cap bytes from the current position; returns read() result. */
static ssize_t read_full(int fd, unsigned char *buf, size_t cap)
{
    if (fd < 0)
        return -1;
    return read(fd, buf, cap);
}

/*
 * Concurrent-open child: retry on EBUSY until the exclusive open is
 * granted (so the four children are serialised by the driver), then
 * replace the content with this child's unique pattern and close.
 * Exit 0 on success, 1 on any non-EBUSY error or timeout.
 */
static void concurrent_child(int idx)
{
    char pattern[32];
    int fd = -1;
    int tries;
    ssize_t n;

    snprintf(pattern, sizeof(pattern), "child%d-content", idx);
    for (tries = 0; tries < 500; tries++) {
        fd = open("/dev/nixdrv", O_RDWR);
        if (fd >= 0)
            break;
        if (errno != EBUSY)
            _exit(1);
        usleep(10000); /* 10 ms; 500 tries = 5 s budget */
    }
    if (fd < 0)
        _exit(1);
    n = write(fd, pattern, strlen(pattern));
    if (n != (ssize_t)strlen(pattern)) {
        close(fd);
        _exit(1);
    }
    /* Hold briefly so siblings really do contend for the open. */
    usleep(50000);
    if (close(fd) != 0)
        _exit(1);
    _exit(0);
}

int main(void)
{
    static const char hello[] = "hello Nox"; /* 9 bytes */
    unsigned char buf[256];
    unsigned char big[200];
    char pattern[32];
    char saved_pattern[32] = "";
    ssize_t n;
    long r;
    int fd, fd2, i, ok;

    setvbuf(stdout, NULL, _IOLBF, 0);

    /* 1: open */
    fd = open("/dev/nixdrv", O_RDWR);
    check("open", fd >= 0);

    /* 2-3: start from a known-empty state */
    r = nx_ioctl(fd, NX_CLEAR, 0);
    check("clear_initial", r >= 0);
    r = nx_ioctl(fd, NX_GET_LEN, 0);
    check("get_len_after_clear", r == 0);

    /* 4: write "hello Nox" returns 9 */
    n = (fd >= 0) ? write(fd, hello, 9) : -1;
    check("write_hello_returns_9", n == 9);

    /* 5-6: lseek to 0, read back exact */
    check("lseek_zero", fd >= 0 && lseek(fd, 0, SEEK_SET) == 0);
    memset(buf, 0, sizeof(buf));
    n = read_full(fd, buf, sizeof(buf));
    check("read_back_exact", n == 9 && memcmp(buf, hello, 9) == 0);

    /* 7-9: partial read from offset 6, then EOF */
    check("lseek_partial", fd >= 0 && lseek(fd, 6, SEEK_SET) == 6);
    memset(buf, 0, sizeof(buf));
    n = read_full(fd, buf, sizeof(buf));
    check("partial_read_nix", n == 3 && memcmp(buf, "Nox", 3) == 0);
    n = read_full(fd, buf, sizeof(buf));
    check("read_eof_zero", n == 0);

    /* 10-12: GET_LEN / GET_CAP / CHECKSUM */
    r = nx_ioctl(fd, NX_GET_LEN, 0);
    check("ioctl_get_len_9", r == 9);
    r = nx_ioctl(fd, NX_GET_CAP, 0);
    check("ioctl_get_cap_128", r == NX_CAP);
    r = nx_ioctl(fd, NX_CHECKSUM, 0);
    /* Compare bit-exactly: the checksum may set the sign bit of the
     * int ioctl return value. */
    check("ioctl_checksum_fnv1a32",
          (uint32_t)r == fnv1a32((const unsigned char *)hello, 9));

    /* 13-14: TRANSFORM with key 0x5a, read transformed bytes */
    r = nx_ioctl(fd, NX_TRANSFORM, 0x5a);
    check("ioctl_transform_returns_len", r == 9);
    ok = (fd >= 0 && lseek(fd, 0, SEEK_SET) == 0);
    memset(buf, 0, sizeof(buf));
    n = ok ? read_full(fd, buf, sizeof(buf)) : -1;
    ok = (n == 9);
    for (i = 0; ok && i < 9; i++)
        ok = (buf[i] == (unsigned char)(hello[i] ^ 0x5a));
    check("read_transformed_bytes", ok);

    /* 15-16: TRANSFORM back restores the original */
    r = nx_ioctl(fd, NX_TRANSFORM, 0x5a);
    check("ioctl_transform_back", r == 9);
    ok = (fd >= 0 && lseek(fd, 0, SEEK_SET) == 0);
    memset(buf, 0, sizeof(buf));
    n = ok ? read_full(fd, buf, sizeof(buf)) : -1;
    check("read_restored_hello", n == 9 && memcmp(buf, hello, 9) == 0);

    /* 17-19: APPEND_BYTE '!' */
    r = nx_ioctl(fd, NX_APPEND_BYTE, '!');
    check("ioctl_append_byte", r >= 0);
    r = nx_ioctl(fd, NX_GET_LEN, 0);
    check("get_len_after_append_10", r == 10);
    ok = (fd >= 0 && lseek(fd, 0, SEEK_SET) == 0);
    memset(buf, 0, sizeof(buf));
    n = ok ? read_full(fd, buf, sizeof(buf)) : -1;
    check("read_appended_content",
          n == 10 && memcmp(buf, "hello Nox!", 10) == 0);

    /* 20-22: counters */
    r = nx_ioctl(fd, NX_GET_OPENS, 0);
    check("ioctl_get_opens_ge_1", r >= 1);
    r = nx_ioctl(fd, NX_GET_WRITES, 0);
    check("ioctl_get_writes_ge_1", r >= 1);
    r = nx_ioctl(fd, NX_GET_READS, 0);
    check("ioctl_get_reads_ge_1", r >= 1);

    /* 23-25: oversize write of 200 bytes is capped at 128 */
    for (i = 0; i < 200; i++)
        big[i] = (unsigned char)('a' + (i % 26));
    n = (fd >= 0) ? write(fd, big, sizeof(big)) : -1;
    check("oversize_write_returns_128", n == NX_CAP);
    r = nx_ioctl(fd, NX_GET_LEN, 0);
    check("get_len_after_oversize_128", r == NX_CAP);
    ok = (fd >= 0 && lseek(fd, 0, SEEK_SET) == 0);
    memset(buf, 0, sizeof(buf));
    n = ok ? read_full(fd, buf, sizeof(buf)) : -1;
    check("read_oversize_first_128",
          n == NX_CAP && memcmp(buf, big, NX_CAP) == 0);

    /* 26: unknown ioctl cmd 99 -> ENOTTY */
    errno = 0;
    r = nx_ioctl(fd, NX_BAD_CMD, 0);
    check("bad_ioctl_enotty", r == -1 && errno == ENOTTY);

    /* 27: TRANSFORM with out-of-range key 300 -> EINVAL */
    errno = 0;
    r = nx_ioctl(fd, NX_TRANSFORM, 300);
    check("transform_bad_key_einval", r == -1 && errno == EINVAL);

    /* 28: second open while held -> EBUSY */
    errno = 0;
    fd2 = open("/dev/nixdrv", O_RDWR);
    ok = (fd2 == -1 && errno == EBUSY);
    if (fd2 >= 0)
        close(fd2);
    check("second_open_ebusy", ok);

    /* 29: close so the concurrent children can contend */
    check("close_before_concurrent", fd >= 0 && close(fd) == 0);
    fd = -1;

    /* 30: 4 children, exclusive open serialises them; all succeed */
    {
        pid_t kids[4];
        int spawned = 0, reaped_ok = 0;

        for (i = 0; i < 4; i++) {
            kids[i] = fork();
            if (kids[i] == 0)
                concurrent_child(i); /* never returns */
            if (kids[i] > 0)
                spawned++;
        }
        for (i = 0; i < spawned; i++) {
            int status = 0;
            pid_t w;
            do {
                w = waitpid(-1, &status, 0);
            } while (w == -1 && errno == EINTR);
            if (w > 0 && WIFEXITED(status) && WEXITSTATUS(status) == 0)
                reaped_ok++;
        }
        check("concurrent_4_children_serialised",
              spawned == 4 && reaped_ok == 4);
    }

    /* 31-32: reopen; final content is exactly one child's pattern */
    fd = open("/dev/nixdrv", O_RDWR);
    check("reopen_after_concurrent", fd >= 0);
    memset(buf, 0, sizeof(buf));
    n = read_full(fd, buf, sizeof(buf) - 1);
    ok = 0;
    if (n > 0) {
        buf[n] = '\0';
        for (i = 0; i < 4; i++) {
            snprintf(pattern, sizeof(pattern), "child%d-content", i);
            if (strcmp((const char *)buf, pattern) == 0) {
                ok = 1;
                snprintf(saved_pattern, sizeof(saved_pattern),
                         "%s", pattern);
                break;
            }
        }
    }
    check("concurrent_content_consistent", ok);

    /* 33: /proc/nixdrv readable and contains opens= */
    {
        int pfd = open("/proc/nixdrv", O_RDONLY);
        char pbuf[1024];
        ssize_t pn = -1;

        if (pfd >= 0) {
            pn = read(pfd, pbuf, sizeof(pbuf) - 1);
            close(pfd);
        }
        ok = 0;
        if (pn > 0) {
            pbuf[pn] = '\0';
            ok = (strstr(pbuf, "opens=") != NULL);
        }
        check("proc_nixdrv_contains_opens", ok);
    }

    /* 34-36: close, reopen, content persists (module state) */
    check("close_for_persist", fd >= 0 && close(fd) == 0);
    fd = open("/dev/nixdrv", O_RDWR);
    check("reopen_after_close", fd >= 0);
    memset(buf, 0, sizeof(buf));
    n = read_full(fd, buf, sizeof(buf) - 1);
    ok = 0;
    if (n > 0 && saved_pattern[0] != '\0') {
        buf[n] = '\0';
        ok = (strcmp((const char *)buf, saved_pattern) == 0);
    }
    check("content_persists_across_close", ok);

    /* 37-39: CLEAR, len 0, read EOF */
    r = nx_ioctl(fd, NX_CLEAR, 0);
    check("clear_final", r >= 0);
    r = nx_ioctl(fd, NX_GET_LEN, 0);
    check("get_len_after_clear_final_0", r == 0);
    ok = (fd >= 0 && lseek(fd, 0, SEEK_SET) == 0);
    n = ok ? read_full(fd, buf, sizeof(buf)) : -1;
    check("read_eof_after_clear", n == 0);

    /* 40: final close */
    check("close_final", fd >= 0 && close(fd) == 0);
    fd = -1;

    if (g_passed == g_total) {
        printf("NIXDRV-TEST PASS %d/%d\n", g_passed, g_total);
        return 0;
    }
    printf("NIXDRV-TEST FAIL %d/%d\n", g_passed, g_total);
    return 1;
}
