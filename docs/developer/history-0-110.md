# 0.110 — Full profiler (Go pprof depth)

User request "full copy profiler". Reused the 0.91 pprof
endpoints, 0.97 alloc interposition, 0.78 fiber table and
0.79 sync seam; no compiler change. New seam fragments
profile_core.inc (tables, ELF symtab + dladdr
symbolisation, folded merge, hand-encoded gzip pprof
protobuf) and profile_kinds.inc (SIGPROF sampler with
stack capture, heap site tracking through free/realloc,
block/mutex contention hooks, env autostart constructor,
Windows -ENOSYS stubs). std/profile.nx API + pure-Nox
flamegraph renderer; std/web/pprof.nx extended;
tools/profile.py behind `nx profile`. PROFILE.md contract,
handbook ch45, tests/profile.py gate (hot function, known
allocation site with in-use shrink, mutex/RwLock/channel
contention, fiber dump, flamegraph validity, endpoints,
go tool pprof proof, profiler-off overhead). Gates 12,480 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.109 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; upgrade+recovery from 0.109 verified (see release report).
