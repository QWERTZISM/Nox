# Jobs queue: checkpoint ownership and batch claiming

## The problem

After 0.113 the backend bench had one clear loser: jobs
enqueue at 0.48x Go and 0.42x Rust, p99 around 800 ms,
while health, DB, SSE and WebSocket were at or ahead. The
enqueue path was one SQLite INSERT, so the statement itself
was not the cost. Profiling the queue pattern in isolation
(two writer connections, two pollers, WAL,
synchronous=NORMAL) showed the WAL file growing without
bound — 267 MB during one 5 s load — and insert throughput
collapsing when a second poller was added.

The cause is checkpoint starvation. SQLite's default
`wal_autocheckpoint=1000` makes the committing writer attempt
a checkpoint once the WAL passes 1000 pages. Restarting the
WAL needs a moment with no active readers; with several
connections continuously active that moment rarely comes, so
nearly every commit retries the checkpoint: copying pages
into the database file and fsyncing it, on the enqueue path.
On a reactor thread that stall also blocks every other
connection the worker owns, which is how a 1 ms insert became
an 800 ms p99.

## Why this feature exists

`std:web/jobs` is a durable SQLite queue that owns its
checkpointing: `wal_autocheckpoint=0` on queue connections,
`journal_size_limit` bounds the WAL file, and the worker
calls `checkpoint()` (`wal_checkpoint(RESTART)`) about every
250 ms, amortizing one copy+fsync over a quarter second of
commits instead of paying it per commit. Claiming and
completing are batched — one `UPDATE ... RETURNING`
transaction claims up to 32 jobs, one transaction stores 32
results — so poller write transactions per job fall from two
to 2/32. Partial indexes cover only queued rows (claim scan)
and running rows (lease reclaim); done rows cost no index
maintenance. The sqlite seam's busy handler naps 250 us
between retries instead of SQLite's progressive multi-ms
sleeps, so a writer waiting on another process wakes close
to the lock release.

Durability is unchanged: enqueue acknowledges only after its
INSERT commits. `durable=false` is synchronous=NORMAL
(process-crash safe; power loss may lose the last
transactions), `durable=true` is synchronous=FULL. There is
no async-ack mode. Batch claiming widens the crash window to
one batch of `running` rows, so `reclaim_expired` returns
rows whose lease expired to `queued`: at-least-once
execution, never exactly-once.

## What breaks without it

Without checkpoint ownership, any multi-connection WAL
writer set on a disk with expensive fsync re-enters the
starvation loop: unbounded WAL, checkpoint attempts on the
commit path, p99 backlog. Without batch claiming, each job
costs three write transactions (insert, claim, done) plus a
losing claim attempt from every extra poller, and writer
contention — not CPU — caps enqueue throughput. Without
lease reclaim, a crashed worker's claimed jobs would stay
`running` forever.

## Exercise

Open two `WebJobQueue` objects on one database file, enqueue
2000 jobs from one while the other claims and completes
batches of 32, and watch the WAL file size with and without
periodic `checkpoint()` calls. Then set
`PRAGMA wal_autocheckpoint=1000` on a third connection that
inserts in a loop and measure enqueue latency again.

## Common mistake

Setting `wal_autocheckpoint=0` on the queue connection but
leaving another connection to the same database at the
default: that connection's commits reintroduce checkpoint
attempts for everyone. The same applies to issuing
`PRAGMA busy_timeout`, which replaces the seam's short-nap
busy handler with SQLite's progressive-sleep handler — use
`set_busy_timeout` instead.
