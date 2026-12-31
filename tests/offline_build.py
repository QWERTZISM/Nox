# SPDX-License-Identifier: MIT
"""Run the offline fixture on Linux when network namespaces are unavailable.

This process has no inherited network sockets. Deny creating or connecting
sockets in the build and its children. This is a test of offline operation,
not an isolation boundary for untrusted code.
"""
import ctypes as c
import errno
import os
import socket
import sys


def main():
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [c.c_uint32]
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    lib.seccomp_load.argtypes = [c.c_void_p]
    lib.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("Cannot initialize offline test")
    deny = 0x00050000 | errno.ENETDOWN  # SCMP_ACT_ERRNO
    for name in (b"socket", b"connect", b"io_uring_setup"):
        nr = lib.seccomp_syscall_resolve_name(name)
        if nr < 0 or lib.seccomp_rule_add(ctx, deny, nr, 0):
            raise RuntimeError(f"Cannot deny {name!r}")
    if lib.seccomp_load(ctx):
        raise RuntimeError("Cannot enforce offline operation")
    try:
        socket.socket()
    except OSError as exc:
        if exc.errno != errno.ENETDOWN:
            raise
    else:
        raise RuntimeError("Network control failed")
    os.execv(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
