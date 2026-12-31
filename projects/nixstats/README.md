# nixstats — reusable C-facing library written in Nox

Shipped in-tree as the P2 item 5 "reusable C-facing library"
evidence. `nixstats.nx` is compiled in library mode
(`nxc-self obj nixstats.nx --lib -O2`) producing `mini_nixstats_*`
exports declared in the hand-written `nixstats.h`: a statistics
accumulator (count/mean/variance/summary struct), an EMA tracker, a
string-length probe and a callback applier, plus a version symbol
(`mini_nixstats_version_code()` = 600 for 0.60.0-dev).

Build and consume from C (repository root, after `make nxc-self`):

    cd projects/nixstats
    ../../nxc-self obj nixstats.nx --lib -O2 -o nixstats.o
    ar rcs libnixstats.a nixstats.o
    cc consumer.c -L. -lnixstats -lm -o consumer && ./consumer
    cc -shared nixstats.o -o libnixstats.so
    cc consumer.c -L. -lnixstats -Wl,-rpath,. -lm -o consumer-shared

Expected output:

    600 8 5.00 4.00
    100.0000
    105.0000
    8 81.0

ABI limits, honestly: only FFI-safe shapes cross (SEMANTICS
S7.1a/S7.1b) — scalars, the eightbyte-aligned summary struct, a
string parameter, a callback. Pointer-to-scalar parameters are not
expressible in the frontend, so the API is accumulator-style rather
than array-style; aggregate shapes outside the verified set are
rejected by the compiler in library mode instead of miscompiling.
Accumulator state is process-global and not thread-safe. This library is MIT licensed; see `../../LICENSE`.
