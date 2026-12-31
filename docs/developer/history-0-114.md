# 0.114 — Jobs performance tranche

Jobs enqueue was the weakest bench scenario at 0.113
(0.48x Go, 0.42x Rust, p99 ~798 ms). Isolated profiling of
the queue pattern (multi-process writers + pollers, WAL,
synchronous=NORMAL, disk-backed DB) found checkpoint
starvation, not statement cost: default
`wal_autocheckpoint=1000` makes committing writers attempt
checkpoints whose WAL restart is blocked by the other active
connections, so commits repeatedly copy pages and fsync the
database file; the WAL grew to 267 MB in one 5 s load.
Secondary costs: three write transactions per job (insert,
claim, done) plus losing claim attempts from the second
poller, a full `(status,id)` index maintained on every
transaction, and SQLite's progressive multi-ms busy sleeps
overshooting lock releases on reactor threads.

`std/web/jobs.nx` (`WebJobQueue`, in the `std:web/web`
facade) is the fix as a reusable module: checkpoint
ownership (`wal_autocheckpoint=0`, `journal_size_limit`,
periodic `wal_checkpoint(RESTART)` from the worker), batch
claim (`UPDATE ... RETURNING`, one write transaction per
batch) and batch complete (one transaction, all-or-nothing),
partial queued/running indexes, lease reclaim for crashed
workers (`reclaim_expired`, at-least-once), and explicit
durability modes (NORMAL default, FULL durable; ack only
after commit, no async-ack mode). The sqlite seam gains a
short-nap busy handler (250 us) behind
`PySqliteConnection.set_busy_timeout` /
`nx2_sqlite_busy_timeout` (Windows stub ENOSYS, labelled);
`PRAGMA busy_timeout` from user code replaces it with the
default handler, documented in WEB.md. Every connection to a
queue database must disable autocheckpoint or the pathology
returns — the bench app's items/rate connection does so too.

Regression: `tests/web_jobs.py` (batch sizes/disjoint
claimants, lease reclaim, busy-timeout error 5 under a held
write lock, checkpoint/WAL bound, 2000-job backlog shape,
durable-mode synchronous=FULL readback). Bench numbers and
gate counts are in the release report; no blanket
faster-than-Go/Rust claim.
