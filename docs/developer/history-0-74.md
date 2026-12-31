# 0.74 — Hardening

Why: several tranches gated on LLVM 20.1.2 because documented
19.1.1/17 libraries kept being wiped by VM restarts; tier-2
Windows was ENOSYS stubs; macOS branches were never compiled.
Problem: claims outran evidence on backends and platforms.
How: restored LLVM 19.1.1 + 17.0.6 user-locally and re-gated;
Makefile selects 19.1 -> 17 -> 20.1, never unmeasured newer.
Win32 seam implemented (Winsock/poll/WSAPoll reactor/threading/
fs; ssl/sqlite/compression/subprocess labelled ENOSYS), Wine
corpus + JSON PE + seam echo harness. macOS: canonical errno
normalization, kqueue reactor, lzma/SSL labelled unavailable,
getentropy chunking, stub-SDK branch syntax checks (execution
still owed). Seed open_memstream -> portable tmpfile memstream.
Flakes: TSan mapping retry under setarch -R, Wine retry/timeout
as failure, make relock + release stale-lock preflight.
Guard diagnostics name the split fix; lint L010 trusted-length.
