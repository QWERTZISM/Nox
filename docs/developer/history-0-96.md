# 0.96 — observability (Go parity)

Why: 0.91–0.95 closed net/http, context/concurrency,
database/sql, encoding and crypto/tls+ACME; the next Go
backend pillar is observability — `log/slog`, Prometheus
metrics, OpenTelemetry tracing and health probes, the
surface every production Go service wires up on day one.

How: four pure-Nox modules plus a facade, no new seam calls.
`std/slog_attr.nx` (levels, typed attrs, Go JSON/text
rendering) under `std/slog.nx` (handlers, logger, LevelVar,
default logger, multi-logger); `std/metrics.nx` (registry,
counter/gauge/histogram, Prometheus text exposition, process
collector from `/proc`, default registry, HTTP
auto-instrumentation); `std/trace_propagation.nx` (attrs,
W3C traceparent/tracestate/baggage) under `std/trace.nx`
(provider/tracer/span, samplers, bounded queue, context
integration) with `std/trace_otlp.nx` exporting OTLP/HTTP
JSON; `std/health.nx` (probe registry and verdict rules);
`std/observability.nx` facade (`obs_init`). The web server
gains opt-in flags: `/metrics`, `/healthz`/`/readyz`/
`/livez`/`/startupz`, a server span per request with W3C
propagation, HTTP auto-metrics and a slog access log;
probe/scrape traffic is excluded from tracing/logging.

Two design constraints shaped the code. The compiler has no
self-referential generic fields and no static class values,
so attrs/spans/handlers are copyable value types with
length-prefixed encoded children (the PyJsonValue precedent)
and process globals live in lock-guarded seam boxes (the
context precedent), with explicit shutdown functions for
heap-audited programs. And there is no background batch
thread, so span export is an explicit flush — labelled, with
queue drops counted, never silent.

The deprecated `std:py/` import alias, extended through
0.95, is removed in this release: frontend and `nx` launcher
reject it naming the `std:nx/` replacement.

Proof: `tests/observability.py` (146 checks) — slog JSON/
text/groups/replace/LevelVar/source/multi/file/default
parsed back with Python json, exposition parsed with a
strict Prometheus parser (cumulative buckets, escaping,
process collector), W3C golden + invalid traceparents,
samplers/limits/queue/shutdown, OTLP encode structure and
export to a labelled local fake collector (failure requeue,
retry, partial success), health verdict matrix + TCP probe,
and a live web server: traceparent in/out, `/metrics`
auto-instrumentation, probes, auth behaviour, access-log
JSON, server spans flushed to the fake collector on SIGTERM.
No public collector or telemetry backend. Handbook ch32,
OBSERVABILITY.md, reference regenerated. Not stable/1.0.
