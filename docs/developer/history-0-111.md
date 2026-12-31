# 0.111 — Beat-Go backend tranche

Profiler-guided std/web correctness + hot path.
Supervisor drain-vector loops fix workers>=3 shutdown;
recycle handoff (pid-staggered thresholds, SIGUSR1
replacement spawn via NIX_WEB_SUPERVISOR_PID, 500ms
grace, backlog drain, Connection: close) removes
keep-alive drops; workers=1+recycle runs supervised.
SSE finite batches frame Content-Length + keep-alive.
Precomputed route segments, allocation-free header
lookup, JSON copyable canonical children, dispatch fast
path, cached Date, flat reactor event parsing, throttled
reap. New std/web/http_parse.nx, seam nx2_signal_pid
(Windows ENOSYS fallback). tests/web_backend.py fixture.
Same-contract bench vs Go/PHP: SSE parity, template/
rate/WS/DB-create ahead, health/JWT/upload/jobs behind
Go; zero transport errors. Gates 12,509 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost
byte-identical; parity vs 0.110 78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery
from 0.110 verified (see release report).
