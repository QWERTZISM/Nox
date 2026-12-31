/* SPDX-License-Identifier: MIT */
/* Host seam facade (0.85 structure split): the former
   4,480-line nx_host.c is now fragments under std/nx_host/
   included in original source order, so the preprocessed
   translation unit is unchanged apart from line markers.
   common.inc: staged buffers + atomics (all platforms).
   win_*.inc: Winsock/reactor/stubs/threads/filesystem.
   posix_*.inc: sockets/reactor/TLS/sqlite/compression/
   subprocess/threads/filesystem/fibers/channels.
   Contract documentation lives in nx_host/common.inc. */
#include "nx_host/common.inc"
#include "nx_host/profile_core.inc"
#include "nx_host/profile_kinds.inc"
#include "nx_host/cinterop.inc"
#ifdef _WIN32
#include "nx_host/win_sockets.inc"
#include "nx_host/win_reactor_stubs.inc"
#include "nx_host/win_threads_fs.inc"
#else /* POSIX */
#include "nx_host/posix_sockets.inc"
#include "nx_host/posix_reactor_ssl.inc"
#include "nx_host/posix_tls_x509.inc"
#include "nx_host/posix_sqlite_compression.inc"
#include "nx_host/posix_subprocess_threads.inc"
#include "nx_host/posix_fs.inc"
#include "nx_host/posix_async_core.inc"
#include "nx_host/posix_async_core2.inc"
#include "nx_host/posix_async_spawn.inc"
#include "nx_host/posix_async_sched.inc"
#include "nx_host/posix_fs_async.inc"
#endif
