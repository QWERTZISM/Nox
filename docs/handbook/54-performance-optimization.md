# Performance optimization: profile-driven hot paths (0.120)

## The problem

0.119 sharded the scheduler, but profiling the remaining
hot paths showed costs hiding in ordinary code: JSON
object building copied every key into the never-freed
text arena once per comparison, the HTTP reactor rebuilt
its fd index hashmap and re-registered epoll interest on
every request, channel ring arithmetic paid two 64-bit
divisions per message, and every task dispatch read the
clock. None of these are safety features; they are waste.

## Why this feature exists

Hot paths should not pay for waste that buys no safety.
Each fix removes work whose result was already known:
copies of an immutable key, a hashmap rebuild whose
entries did not change, a syscall re-registering the
same mask, a division whose quotient is 0 or 1, a clock
read the timer thread already made.

## What changed

Same language, same async API, same Send/Sync proof, same
semantics. Internals only:

- JSON key scan hoists the escaped key text out of the
  loop; builder finish is zero-copy; integer append is
  direct with no intermediate strings or heap digit buffer.
- Base64/hex reserve exact capacity; hex digits are
  written directly instead of one allocation per byte.
- Channel ring uses conditional subtract instead of
  modulo division; rendezvous channels skip the buffered
  fast path they can never take.
- Quantum deadlines use the timer thread's cached clock;
  single-writer scheduler counters avoid locked RMWs.
- HTTP keeps the fd index entry across a request (removal
  only on close, so fd reuse stays safe) and skips
  no-change `epoll_ctl(MOD)` syscalls.
- `String.join` / `Vector.extend` are linear drains.

## What is gained / what is lost

Gained: object-heavy JSON and per-request HTTP overhead
drop materially (measured in the release report);
channel and dispatch paths do less work per operation.
Lost: nothing user-visible. The text arena remains
monotonic by design — 0.120 cuts its worst multipliers,
it does not add a GC or refcounting. Go still wins spawn
and ping-pong microbenchmarks; no blanket claim.

## What breaks without it

Nothing breaks — that is the point. Without 0.120 the
same programs produce the same results, only slower and
with more arena retention. The risk in this tranche is
the opposite: an optimization that quietly changes
semantics. That is why each change keeps the slow path
as the decider (rendezvous channels, failed epoll MOD,
close-branch index removal) and the full gate suite,
including TSan and Send/Sync rejects, must stay green.

## Exercise

Build a 200-key JSON object, parse it, look up every key,
and dump it, on 0.119 and 0.120. Compare wall time and
peak RSS. Then explain which of the two numbers comes
from the key-scan hoist and which from zero-copy finish.

## Common mistake

Quoting a single benchmark run on a shared machine as a
speedup claim. Contention moves absolutes by multiples;
use interleaved medians, identical checksums, and label
the load. A second mistake is optimizing before
profiling: the JSON key scan was invisible in code review
and obvious in the profile.
