# Single-process web mode: workers=0

## The problem

The web server's default model is a supervisor process plus
`workers` SO_REUSEPORT worker processes. That buys panic
isolation — a handler trap kills one worker, the supervisor
restarts it — and worker recycling bounds legacy-string
arena growth. It also costs one full runtime copy per
process: the backend bench measured idle RSS of about
21 MiB for supervisor + 2 workers, against 4.4 MiB for the
Rust bench server, which is a single process. Before 0.116
there was no explicit way to ask for the Rust model:
`workers<=1` only served in-process when recycle was also
disabled, and with the default `max_requests_per_worker`
even `workers=0` silently became a supervised single
worker.

## Why this feature exists

`config.workers=0` is now the explicit single-process mode.
`web_serve_supervised` serves in the current process: no
supervisor spawn, no recycle (`max_requests_per_worker` is
ignored), `reuseport` forced off, and a startup line
announcing the mode. Graceful SIGINT/SIGTERM shutdown still
drains in-process. `workers=1` with recycle and
`workers>=2` keep the supervised model unchanged, and
negative `workers` is rejected with -22 (EINVAL) instead of
being clamped into a mode nobody asked for. Measured idle RSS (shared box, contention labelled): bench app workers=0 8.0-8.1 MiB vs workers=2 22.1-22.3 MiB (supervisor + 2 workers); minimal hello web app 5.6 MiB vs 17.3 MiB. The <10 MiB idle-RSS target is met in single-process mode; the Rust bench reference remains lower at 4.4 MiB.

## What breaks without it

Without an explicit mode, small deployments pay supervisor
+ workers memory for isolation they may not need, and the
only in-process path was an accident of two settings
combining (`workers<=1` and recycle off) that the default
recycle limit silently overrode. With the mode, the
tradeoff is the operator's explicit choice — and it is a
real tradeoff: a handler panic kills the whole process
(exit 101) with no restart, and nothing recycles the
process to bound arena growth.

## Exercise

Run a web app with `workers=0` and a tiny
`max_requests_per_worker`, send more requests than the
limit, and confirm the serving pid never changes and no
child processes appear. Then hit a panicking route and
watch the process exit 101. Repeat with `workers=2` and
compare: the panic is isolated and the supervisor restarts
the worker. `tests/web_single.py` automates exactly this.

## Common mistake

Starting background work (a job poller, a cache warmer)
only when `web_is_worker()` is true. In single-process mode
there is no worker re-exec, so that work never starts; gate
it on `web_is_worker() || config.workers==0`. The mirror
mistake is choosing `workers=0` for a service that needs
panic isolation or recycle-bounded memory — that is what
`workers>=1` is for.
