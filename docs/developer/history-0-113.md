# 0.113 — Flip-Rust backend tranche

Profiler-guided backend hot-path work (0.110 profiler + heap
alloc counts), measured A/B per change; see the release
report for numbers and killed experiments.

Zero-copy body handling: frontend bulk primitives
`Vector<unsigned char>.extend_from(source,lo,hi)`,
`String.append_from(source,lo,hi)` (borrowed live place,
bounds trap like substring, one memmove),
`String.take()` (field move out, empty left behind) and
`String.adopt_from(source)` (descriptor swap);
`String.append_owned` on an empty receiver adopts the
source buffer zero-copy. String clone/substring/append are
bulk memmoves, not checked push loops (4 KiB clone
~2.9 us -> ~0.13 us). Seam staging/output is bulk memcpy
(`nx2_stage_from_addr`, `nx2_out_copy_to_addr`) instead of
one extern call per byte; embedded NULs survive.

HTTP parse is an in-place offset scan: the connection
buffer is consumed via take(), pipelined tail returns in
`ctx.leftover`, and on exact consumption the leftover
recycles the buffer capacity so keep-alive requests stop
regrowing it. Headers are blob+spans storage (PyHeaders):
one blob String + span quadruples, NUL values survive,
`value_contains` checks without allocating. Response
framing is direct (no header mutation, no body clone) in
the common case; handler-set Server/Connection keeps the
old replace semantics via fallback. Router match scans
segment offsets in one alloc array and materializes params
only for the matched route. Multipart scan borrows the
body; only part head/data copy. SHA-256 is scalar-state
with virtual padding (no message clone) and one-alloc hex;
measured time is round-bound (~40 us/4 KiB), no large
speedup claimed. SQLite seam caches prepared statements
per connection (reset + clear bindings on return, DDL
invalidates, close finalizes); in-use statements are never
handed out twice.

Allocations on the health path: ~98/request (0.111) ->
34/request measured with the heap profiler (rate=1, 2000
keep-alive requests, 1 worker). The <20 target was not
met; remaining allocs are context/cancel state boxes,
recv/response buffers and per-request header/blob storage.
See report for the site table.

Size/RAM audit: the reported 0.112 binary growth
1.84 -> 3.45 MB was a build-environment artifact (broken
libsqlite3.so/liblzma.so symlinks in the user-local LLVM
tree made the linker fall back to static archives), not
crypto modules. With dynamic linking the bench binary is
1.84 MB. Lazy linking landed: seam objects build with
function/data sections, Linux ELF links use
--gc-sections + --as-needed, hosted -O2 executables
internalize + globaldce (library/object/freestanding/race
keep every symbol), ELF functions get .text.<name>
sections, and the profiler tables (~3.5 MiB BSS) allocate
lazily on first profiler use (threadcreate recording
allocates on first spawned thread, Go parity). Bench BSS
3.88 MB -> 0.94 MB. Idle RSS remains supervisor + workers
(~23 MiB total for 2 workers) vs Rust single-process
4.4 MiB; the <10 MiB total target was not met.

Gates 12,575 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.112 78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery from 0.112 verified (see release report). Not stable/1.0; native Windows/macOS unproven.
