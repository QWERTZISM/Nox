# Observability — Go parity (0.96)

`import "std/observability.nx";` is the facade over four
pillars: structured logging (`std/slog.nx`, Go `log/slog`),
Prometheus metrics (`std/metrics.nx`, client_golang shape),
OpenTelemetry tracing (`std/trace.nx` +
`std/trace_propagation.nx`, export in `std/trace_otlp.nx`)
and health probes (`std/health.nx`). `obs_init(service)`
wires the process defaults the web endpoints use; each
pillar also works standalone with explicit objects. Proof is
loopback-only in `tests/observability.py` — the OTLP
collector there is a labelled local fake; no public
collector, Prometheus server or telemetry backend is
contacted.

## Structured logging (`std/slog.nx`)

- Levels are Go's numbers: `slog_LEVEL_DEBUG()` -4,
  `INFO` 0, `WARN` 4, `ERROR` 8, custom levels anywhere.
  `slog_level_name` renders `DEBUG+2`/`WARN+2` style;
  `slog_parse_level` parses names with offsets (err 3801).
  `SlogLevelVar` is Go's dynamically adjustable level, shared
  by handlers built with `slog_handler_with_level_var`.
- Typed attrs: `slog_string/int/float/bool/duration_ms/
  duration_ns/time_ns/group`. No reflection, so no
  `slog.Any` inference and no LogValuer — labelled.
- Handlers: `slog_text_handler` / `slog_json_handler`
  (stderr), `slog_file_handler(json, level, path)` append,
  `slog_discard_handler`, `slog_memory_handler` (tests/
  embedding, not a Go handler). Options via
  `with_add_source()` and `with_replace(from, to)` rename/
  drop rules (no ReplaceAttr callbacks, labelled).
- `SlogLogger`: `with_attrs` / `with_group` (Go With/
  WithGroup, groups merge in JSON instead of duplicating
  keys), `log`/`debug`/`info`/`warn`/`error` plus `_attrs`
  forms, `log_ctx` adds `trace_id`/`span_id` from the
  context. `SlogMultiLogger` fans out to children.
- Rendering is Go-shaped: JSON `{"time":RFC3339Nano UTC,
  "level":"INFO","msg":...}` with duration as integer ns,
  time attrs as RFC3339Nano, NaN/Inf floats as the `!ERROR:`
  string Go substitutes; text `time=... level=INFO msg=...`
  with Go quoting rules and `group.key=value`. Empty-key
  attrs and empty groups are omitted, duplicate keys are
  preserved, invalid UTF-8 becomes U+FFFD in JSON. Times are
  UTC (Go renders local offset) and source location is
  caller-supplied on the record (no caller introspection) —
  both labelled. Attr keys/values are legacy strings: an
  embedded NUL truncates at construction.
- Default logger: text to stderr at INFO like Go's;
  `slog_set_default`, package functions `slog_info` etc.

## Metrics (`std/metrics.nx`)

- `MetricsRegistry`: `register_counter/gauge/histogram`
  (name, help, label names; histogram buckets or
  `metrics_default_buckets()`), `register_or_get` for
  auto-instrumentation, `unregister`. Duplicate/invalid
  registration is an error Result, never a panic:
  3901 invalid name/label (incl. `__` reserved and histogram
  `le`), 3902 duplicate, 3903 label-set mismatch, 3904
  invalid value (negative counter delta, NaN observation,
  non-increasing buckets), 3905 unknown family/wrong type.
- Series via full label sets (`metrics_labels1/2/3`,
  `MetricsLabelSet.add`); label order does not matter.
  `counter_inc/add`, `gauge_set/add/inc/dec/
  set_to_current_time`, `histogram_observe`,
  `histogram_observe_elapsed` with `metrics_timer_start()`.
- `render()` is Prometheus text exposition 0.0.4: sorted
  families/series, HELP/TYPE, escaped help/label values,
  cumulative `le` buckets ending `+Inf`, `_sum`/`_count`,
  `+Inf`/`-Inf`/`NaN` float spellings. Content type via
  `metrics_CONTENT_TYPE()`.
- Default registry: `metrics_default_*` operations,
  `metrics_default_render()`, opt-in process collector
  (`process_resident_memory_bytes`,
  `process_cpu_seconds_total`, `process_start_time_seconds`,
  `nix_build_info{version}`) refreshed from `/proc` at
  render (Linux; USER_HZ=100 assumed, labelled).
  `metrics_record_http(method, status, seconds)` records
  bounded-cardinality HTTP auto-metrics.
- Limits, labelled: no summary type, no exemplars/
  OpenMetrics, a user-held registry is not internally
  synchronised (the default registry is lock-guarded; web
  workers are processes, so each has its own registry —
  scrape one worker or aggregate externally).

## Tracing (`std/trace.nx`, `std/trace_otlp.nx`)

- `trace_new_provider(service)` → `TracerProvider`
  (resource attrs incl. `service.name`/`telemetry.sdk.*`,
  sampler, limits 128 attrs/events/links, bounded queue
  2048) → `provider.tracer(name, version)` → spans:
  `start`, `start_kind`, `start_child`, `start_extracted`,
  `start_ctx`. Span kinds/status are OTel numbers.
- `TraceSpan`: `set_attribute(s)` (string/int/float/bool/
  string-array), `add_event`, `add_link`, `set_status`,
  `record_error` (exception event + error status),
  `update_name`, `end`/`end_at`. Spans are values: clones
  copy, ending a clone after the original is a no-op
  (provider token registry), attribute writes on a clone do
  not reach the original — labelled.
- Samplers: always-on, always-off, parent-based (default,
  ratio for roots), trace-id-ratio (deterministic on the
  trace id). Non-recording spans still propagate context.
  Ids are CSPRNG hex; `set_id_seed` makes them deterministic
  for tests (labelled test-only).
- Propagation is W3C: `trace_parse_traceparent` /
  `trace_format_traceparent` (version `ff`, all-zero ids,
  uppercase hex rejected, err 4001), tracestate validation,
  baggage parse/encode with percent-encoding (properties
  dropped, labelled), `trace_inject`/`trace_extract`
  carriers, and std/context integration
  (`trace_context_with_span`, `nix.traceparent` values) so
  handlers, clients and `slog log_ctx` correlate.
- Export: `OtlpExporter(endpoint)` posts OTLP/HTTP JSON to
  `/v1/traces` (proto3 JSON mapping: int64/nano times as
  strings), custom headers, `otlp_exporter_from_env()`
  honours `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` /
  `OTEL_EXPORTER_OTLP_ENDPOINT` / `OTEL_EXPORTER_OTLP_HEADERS`.
  `otlp_flush` drains the provider queue; failure requeues
  the batch at the front (err 4002), `otlp_flush_retry`
  backs off. Partial success (`rejectedSpans`) reduces the
  accepted count. `TraceMemoryExporter` for tests.
- Limits, labelled: OTLP/gRPC and protobuf encoding are not
  claimed, no compression, no background batch thread —
  ended spans queue and the application flushes on a timer
  or at shutdown. Queue overflow and post-shutdown ends are
  counted dropped on the provider, never silent.

## Health (`std/health.nx`)

- `HealthRegistry`: named checks tagged liveness/readiness/
  startup (`health_LIVE()|health_READY()|health_STARTUP()`)
  and critical or not; `set_up/set_down/set_status`
  (err 4101 unknown), `probe_tcp` for TCP dependencies,
  `set_live/set_ready/set_started` flags.
- `evaluate(probe)` returns status + HTTP code + JSON body
  (`status`, `probe`, `uptime_seconds`, per-check status/
  critical/detail/checked_at). Rules: liveness 503 when the
  live flag is off or a critical liveness check is down
  (unknown never kills); readiness 503 when not ready or a
  critical readiness check is down/unknown; startup 503
  until started. Degraded/non-critical failures report
  `degraded` with HTTP 200 — labelled choice.
- Checks are pushed state, not executed callbacks; stale
  checks keep their last status and timestamp.

## Web integration (`std/web`)

Opt-in `WebApp` flags, all default off like pprof:
`metrics_enabled` serves `GET /metrics` from the default
registry (auth applies) and records HTTP auto-metrics
(never for the scrape itself); `health_enabled` serves
`/healthz` + `/readyz` (readiness), `/livez`, `/startupz`
(auth-exempt like `/health`); `tracing_enabled` starts a
server span per request (method name, `http.*` attributes,
5xx = error status), extracts/injects W3C propagation and
carries the span in the request context; `slog_access_log`
emits one JSON access line per request through the default
logger. Probe/scrape traffic is not traced or access-logged.
`service_name` names the tracer scope. Flush spans at
shutdown with `otlp_flush` after `web_serve_worker` returns
(the test server does exactly this).

## Labelled limits

- Process-global defaults (default logger/registry/provider/
  health) live in lock-guarded seam boxes initialised through
  seq_cst atomic once-state (so `--strict-threads` builds
  accept them); heap-audited programs call
  `obs_shutdown_globals()` (or the per-pillar shutdown)
  before exit.
- No log rotation, no metrics pushgateway/remote-write, no
  trace tail sampling or span processors beyond the queue,
  no health-check scheduler. Native Windows/macOS execution
  remains owed from earlier tranches; the process collector
  is Linux `/proc` only.
