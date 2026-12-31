# Flip-Rust backend: zero-copy hot paths, lazy linking

## The problem

The four-language bench (Nox/Go/PHP/Rust, same contract)
left Nox weakest on upload (0.59x Go) and jobs enqueue
(0.61x Go), with Rust ahead on p50 latency and idle RAM,
and the Nox binary apparently growing 1.84 -> 3.45 MB at
0.112. The 0.110 profiler plus heap alloc counts showed
why: String clone/substring/append were checked
byte-by-byte push loops, multipart and header search
cloned the whole body per search, the server cloned the
connection buffer per parse, seam staging was one extern
call per byte, SHA-256 cloned its message and allocated
a String per hex byte, and SQLite prepared/finalized a
statement per request.

## Why this feature exists

0.113 removes copies where ownership allows it safely.
Frontend bulk primitives (`append_from`/`extend_from`
borrow a live String place for one memmove, bounds trap
like substring; `take()` moves a field out; `adopt_from`
swaps descriptors) make clone/substring/append bulk
operations and let `append_owned` adopt a buffer into an
empty receiver. The HTTP parser consumes the connection
buffer in place and returns the pipelined tail in
`ctx.leftover`, recycling buffer capacity on exact
consumption. Headers become one blob + span quadruples.
Response framing writes directly without mutating
headers or cloning the body. The router scans segment
offsets in one array. Multipart borrows the body.
SQLite statements cache per connection with DDL
invalidation. Seam stage/output is one memcpy.

The size audit found the 3.45 MB binary was a
build-environment artifact (broken .so symlinks forced
static sqlite/lzma), not crypto modules. Lazy linking
still landed: function/data sections + --gc-sections,
internalize+globaldce for hosted -O2 executables, and
lazy profiler tables (bench BSS 3.88 -> 0.94 MB).

## The honest limits

Health allocations fell ~98 -> 34/request; the <20
target was not met (context/cancel state boxes and
per-request buffers remain). Idle RSS is still
supervisor + workers (~23 MiB at 2 workers) vs Rust
4.4 MiB single-process; the <10 MiB target was not met.
Scalar SHA-256 is round-bound (~40 us/4 KiB); the
rewrite removed allocations, not round cost. See the
release report for the per-scenario bench table; no
blanket faster-than-Rust claim.

## What breaks without it

Without bulk primitives every String copy is a checked
push loop and every header search clones the body;
upload stays at 0.59x Go. Without leftover capacity
recycle, keep-alive requests regrow the connection
buffer from zero each time. Without the statement
cache, jobs enqueue pays prepare/finalize per request.
Without lazy profiler tables every binary carries
~3.5 MiB of profiler BSS whether it profiles or not.

## Exercise

Build a handler that echoes a 4 KiB multipart upload,
start the heap profile (`/debug/pprof/heap/start`),
send 1000 requests, stop it, and read allocs/request
from the site table. Then replace a `clone()` in your
handler with `append_from` and measure again.

## Common mistake

Calling `append_owned` on a non-empty String expecting
adoption: adoption only happens into an empty receiver;
otherwise it is a bulk memmove copy. The other classic
is taking a buffer out before a partial send and losing
the remainder — flush sends from the descriptor in
place precisely so partial sends keep their tail.
