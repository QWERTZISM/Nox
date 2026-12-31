# Observability: logs, metrics, traces, health (0.96)

## The problem

A backend in production fails in ways you cannot reproduce
locally. Without structured logs you grep free text; without
metrics you cannot see rates or latency; without traces you
cannot follow one request across services; without health
probes your orchestrator cannot tell a hung process from a
healthy one.

## Why this feature exists

`import "std/observability.nx";` gives the four pillars in
the shapes Go services use: `log/slog` structured logging,
Prometheus metrics, OpenTelemetry tracing with OTLP export,
and Kubernetes-style health probes. `obs_init("my-service")`
wires the process defaults; the web framework then serves
`/metrics` and `/healthz` and traces each request when you
opt in on the app.

## What breaks without it

Hand-rolled logging loses fields, hand-rolled metrics
exposition breaks the Prometheus parser on the first escaped
label, and hand-rolled trace propagation accepts invalid
traceparents that silently split traces. Here each of those
is a checked behaviour — `tests/observability.py` parses the
exposition with a strict parser, validates W3C traceparents
against the invalid cases, and exports spans to a labelled
local fake collector.

## Try it

```Nox
import "std/observability.nx";
let provider=obs_init("shop");
provider.set_id_seed(7);
let labels=Vector<string>();
labels.push("result");
let registered=metrics_default_register_counter(
    "orders_total","Orders placed.",move labels);
let counted=metrics_default_counter_inc("orders_total",
    metrics_labels1("result","ok"));
print("registered",registered.is_ok(),"counted",counted.is_ok());
let tracer=provider.tracer("shop","1.0");
let root=tracer.start_kind("checkout",trace_KIND_SERVER());
let child=tracer.start_child("charge",trace_KIND_CLIENT(),
                             root.context());
print("same trace",child.trace_id==root.trace_id);
let child_ended=child.end();
let root_ended=root.end();
print("queued spans",provider.queued_count());
health_default_set_ready(false);
let report=health_default_evaluate(health_READY());
print("readiness code",report.http_code);
obs_shutdown_globals();
```

```output
registered true counted true
same trace true
queued spans 2
readiness code 503
```

In a web app, set `app.metrics_enabled=true`,
`app.health_enabled=true`, `app.tracing_enabled=true` and
`app.slog_access_log=true`; scrape `/metrics`, probe
`/readyz`, and flush spans at shutdown with
`otlp_flush(provider, otlp_exporter_from_env())`. Full
contract: OBSERVABILITY.md in the tree root.

## Exercise

Register a histogram `checkout_seconds` with the default
buckets, observe three values, render the default registry
and find the `le="+Inf"` bucket. Then set the sampler to
always-off on a second provider and confirm its spans are
non-recording but still carry a valid traceparent.

## Common mistake

Expecting spans to export themselves. There is no background
batch thread: ended spans queue on the provider and nothing
leaves the process until you call `otlp_flush` — on a timer,
after each request batch, or at shutdown. A full queue drops
spans and counts them in `provider.dropped_count()` rather
than blocking the request path, so flush before the queue
fills and check the dropped count in your own metrics.
