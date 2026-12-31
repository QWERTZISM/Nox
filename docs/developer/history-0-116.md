# 0.116 — Single-process web mode (workers=0)

The backend bench's Rust server is one process
(thread-per-connection, idle RSS 4.4 MiB); Nox ran a
supervisor + 2 workers at about 21 MiB idle. The user asked
for the Rust model as an option. Before this tranche there
was no explicit way to ask for it: `web_serve_supervised`
served in-process only when `workers<=1` AND
`max_requests_per_worker<=0`, so with the default recycle
limit (20,000) even `workers=0` silently became a
supervised single worker — pinned by writing
`tests/web_single.py` first and watching it fail on the
0.114 base (child process present, serving pid != process
pid).

`config.workers=0` is now explicit single-process mode in
`std/web/supervisor.nx`: serve in the current process, no
supervisor spawn, no recycle (`max_requests_per_worker`
ignored), `reuseport` forced off so a second instance
cannot silently share the port, one startup line announcing
the mode. `WebServer.serve()` in `std/web/server.nx`
enforces the same contract for direct use (recycle and
reuseport disabled at workers=0). Graceful SIGINT/SIGTERM
shutdown still drains in-process. The tradeoff is
documented wherever the mode is: a handler panic kills the
whole process (exit 101) with no restart, and no recycle
bounds legacy-string arena growth; `workers>=1` keeps
supervisor panic isolation/restart unchanged, including
`workers=1` with a recycle limit. Negative `workers` is
rejected with -22 (EINVAL) from both entry points rather
than clamped into an unrequested mode. Applications that
start background work only in workers must also start it
when `config.workers==0` (the bench app's job poller is
the example).

Measured idle RSS (shared box, contention labelled): bench app workers=0 8.0-8.1 MiB vs workers=2 22.1-22.3 MiB (supervisor + 2 workers); minimal hello web app 5.6 MiB vs 17.3 MiB. The <10 MiB idle-RSS target is met in single-process mode; the Rust bench reference remains lower at 4.4 MiB.

The gate run also exposed a pre-existing supervisor race:
handlers were installed after spawning, so a SIGTERM while
workers already answered health checks could kill the
supervisor by default action (rc -15, orphaned workers).
Handlers now install before spawning (the handler only
records a pending flag the loop consumes); web,
web_backend and web_single re-verified.

Regression: `tests/web_single.py` (workers=0 no children +
serving pid == process pid, recycle limit ignored past the
limit, panic exits 101 unrestarted, negative rejected,
workers=2 spawn + panic restart, workers=1 recycle
supervision, graceful shutdown in each mode). Bench and
gate numbers are in the release report; no blanket
faster-than-Rust claim. Based on the 0.114 tree — a rebase
onto 0.115 may be needed when the concurrency tranche
lands; no 0.115 contents are claimed here.
