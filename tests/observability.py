#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Observability (0.96): slog structured logging, Prometheus
metrics, OpenTelemetry tracing + OTLP/HTTP JSON export, and
health/readiness probes, with std/web endpoint integration.

Loopback only. The OTLP collector is a LABELLED LOCAL FAKE
(Python http.server) that records payloads, can fail with
500, and can answer partialSuccess; no public collector,
Prometheus server or telemetry backend is contacted.
"""
import http.client
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


APP = r'''
import "std:web/web";
import "std/observability.nx";

function print_section(name:string):void {
    print("===",name,"===");
}
function unit_slog(log_file:string):void {
    print_section("slog-json");
    let attrs=Vector<SlogAttr>();
    attrs.push(slog_string("user","ali bob"));
    attrs.push(slog_int("count",3));
    attrs.push(slog_float("ratio",1.5));
    attrs.push(slog_bool("ok",true));
    attrs.push(slog_duration_ms("took",1500));
    attrs.push(slog_time_ns("at",1700000000123456000));
    attrs.push(slog_string("","dropped-empty-key"));
    let empty_group=Vector<SlogAttr>();
    attrs.push(slog_group("empty",move empty_group));
    let inner=Vector<SlogAttr>();
    inner.push(slog_string("method","GET"));
    inner.push(slog_int("status",200));
    attrs.push(slog_group("http",move inner));
    attrs.push(slog_string("dup","first"));
    attrs.push(slog_string("dup","second"));
    let logger=slog_new(slog_memory_handler(true,
                                            slog_LEVEL_DEBUG()));
    let record=SlogRecord(slog_LEVEL_INFO(),"hello <world>");
    record.time_ns=1700000000123456000;
    record.attrs.extend(attrs.clone());
    let _logged=logger.log_record(move record);
    let out=logger.handler.output();
    print(out.to_string());
    print_section("slog-text");
    let text_logger=slog_new(slog_memory_handler(false,
                                                 slog_LEVEL_INFO()));
    let text_record=SlogRecord(6,"careful now");
    text_record.time_ns=1700000000000000000;
    text_record.attrs.extend(attrs.clone());
    let _logged2=text_logger.log_record(move text_record);
    let out2=text_logger.handler.output();
    print(out2.to_string());
    print_section("slog-groups");
    let grouped_base=slog_new(slog_memory_handler(true,
                                                  slog_LEVEL_INFO()));
    let bound=Vector<SlogAttr>();
    bound.push(slog_string("id","r-1"));
    let grouped_step=grouped_base.with_group("req");
    let grouped=grouped_step.with_attrs(move bound);
    let call_attrs=Vector<SlogAttr>();
    call_attrs.push(slog_string("path","/orders"));
    grouped.info_attrs("inside",move call_attrs);
    let out3=grouped.handler.output();
    print(out3.to_string());
    print_section("slog-replace");
    let replace_base=slog_memory_handler(true,
        slog_LEVEL_INFO());
    let replace_step=replace_base.with_replace("password","");
    let replace_handler=replace_step.with_replace(
        "user","account");
    let replace_logger=slog_new(move replace_handler);
    let secret_attrs=Vector<SlogAttr>();
    secret_attrs.push(slog_string("user","ali"));
    secret_attrs.push(slog_string("password","hunter2"));
    replace_logger.info_attrs("login",move secret_attrs);
    let out4=replace_logger.handler.output();
    print(out4.to_string());
    print_section("slog-levelvar");
    let level_var=SlogLevelVar(slog_LEVEL_WARN());
    let dyn_handler=slog_handler_with_level_var(
        slog_memory_handler(true,slog_LEVEL_INFO()),
        level_var.clone());
    let dyn=slog_new(move dyn_handler);
    dyn.info("suppressed");
    level_var.set(slog_LEVEL_DEBUG());
    dyn.info("visible");
    let out5=dyn.handler.output();
    print(out5.to_string());
    let level_neg=slog_level_name(-6);
    print("level-name-neg",level_neg.to_string());
    let level_pos=slog_level_name(11);
    print("level-name-pos",level_pos.to_string());
    let parsed=slog_parse_level("warn+2");
    print("parse-warn2",parsed.unwrap());
    let bad=slog_parse_level("verbose");
    print("parse-bad-err",bad.unwrap_err());
    print_section("slog-source");
    let source_handler=slog_memory_handler(true,
        slog_LEVEL_INFO());
    let source_logger=slog_new(
        source_handler.with_add_source());
    let source_record=SlogRecord(slog_LEVEL_ERROR(),"failed");
    source_record.set_source("main.checkout","app.nx",42);
    let _logged3=source_logger.log_record(move source_record);
    let out6=source_logger.handler.output();
    print(out6.to_string());
    print_section("slog-multi");
    let children=Vector<SlogLogger>();
    children.push(slog_new(slog_memory_handler(true,
                                               slog_LEVEL_INFO())));
    children.push(slog_new(slog_memory_handler(false,
                                               slog_LEVEL_ERROR())));
    let multi=SlogMultiLogger(move children);
    let multi_attrs=Vector<SlogAttr>();
    multi_attrs.push(slog_int("n",1));
    let multi_result=multi.log(slog_LEVEL_ERROR(),"boom",
                               move multi_attrs);
    print("multi-ok",multi_result.is_ok());
    for i in range(0,multi.loggers.length()) {
        let child=multi.loggers.at(i);
        let child_out=child.handler.output();
        print("child",i,child_out.to_string());
    }
    print_section("slog-file");
    let file_logger=slog_new(slog_file_handler(true,
        slog_LEVEL_INFO(),log_file));
    file_logger.info("to file");
    print("file-logged",true);
    print_section("slog-nan");
    let nan_logger=slog_new(slog_memory_handler(true,
                                                slog_LEVEL_INFO()));
    let nan_attrs=Vector<SlogAttr>();
    nan_attrs.push(slog_float("value",0.0/0.0));
    nan_logger.info_attrs("nan",move nan_attrs);
    let out7=nan_logger.handler.output();
    print(out7.to_string());
    print_section("slog-default");
    let default_attrs=Vector<SlogAttr>();
    default_attrs.push(slog_string("service","unit"));
    let base=slog_new(slog_json_handler(slog_LEVEL_INFO()));
    slog_set_default(base.with_attrs(move default_attrs));
    slog_warn("default line");
    print("default-done",true);
}
function unit_metrics():void {
    print_section("metrics");
    let registry=MetricsRegistry();
    let labels=Vector<string>();
    labels.push("method");labels.push("status");
    let registered=registry.register_counter(
        "http_requests_total","Total HTTP requests.",
        move labels);
    print("register-ok",registered.is_ok());
    let dup=registry.register_counter("http_requests_total",
        "dup",Vector<string>());
    print("dup-err",dup.unwrap_err());
    let invalid=registry.register_counter("9bad","bad",
        Vector<string>());
    print("invalid-err",invalid.unwrap_err());
    let bad_label_names=Vector<string>();
    bad_label_names.push("__reserved");
    let bad_label=registry.register_gauge("ok_name","x",
        move bad_label_names);
    print("bad-label-err",bad_label.unwrap_err());
    let _inc=registry.counter_inc("http_requests_total",
        metrics_labels2("status","200","method","GET"));
    let _add=registry.counter_add("http_requests_total",
        metrics_labels2("method","GET","status","200"),2.0);
    let negative=registry.counter_add("http_requests_total",
        metrics_labels2("method","GET","status","200"),-1.0);
    print("negative-err",negative.unwrap_err());
    let mismatch=registry.counter_inc("http_requests_total",
        metrics_labels1("method","GET"));
    print("mismatch-err",mismatch.unwrap_err());
    let unknown=registry.counter_inc("nope_total",
        metrics_no_labels());
    print("unknown-err",unknown.unwrap_err());
    let _gauge=registry.register_gauge("temperature_celsius",
        "Temperature \"quoted\" help.",Vector<string>());
    let _set=registry.gauge_set("temperature_celsius",
        metrics_no_labels(),21.5);
    let _inf_gauge=registry.register_gauge("queue_depth",
        "Depth.",Vector<string>());
    let _inf_set=registry.gauge_set("queue_depth",
        metrics_no_labels(),1.0/0.0);
    let hist_labels=Vector<string>();
    hist_labels.push("path");
    let _hist=registry.register_histogram(
        "request_duration_seconds","Latency.",
        move hist_labels,metrics_default_buckets());
    let _o1=registry.histogram_observe(
        "request_duration_seconds",
        metrics_labels1("path","/a\"b\nc"),0.03);
    let _o2=registry.histogram_observe(
        "request_duration_seconds",
        metrics_labels1("path","/a\"b\nc"),0.7);
    let _o3=registry.histogram_observe(
        "request_duration_seconds",
        metrics_labels1("path","/a\"b\nc"),30.0);
    let nan_obs=registry.histogram_observe(
        "request_duration_seconds",
        metrics_labels1("path","/x"),0.0/0.0);
    print("nan-obs-err",nan_obs.unwrap_err());
    let bad_buckets=Vector<double>();
    bad_buckets.push(1.0);bad_buckets.push(0.5);
    let bad_hist=registry.register_histogram("bad_hist","x",
        Vector<string>(),move bad_buckets);
    print("bad-buckets-err",bad_hist.unwrap_err());
    let le_labels=Vector<string>();
    le_labels.push("le");
    let le_hist=registry.register_histogram("le_hist","x",
        move le_labels,metrics_default_buckets());
    print("le-label-err",le_hist.unwrap_err());
    let process=registry.register_process_collector();
    print("process-ok",process.is_ok());
    let rendered=registry.render();
    print(rendered.to_string());
    print_section("metrics-unregister");
    print("unregister",registry.unregister("queue_depth"));
    print("unregister-again",
          registry.unregister("queue_depth"));
    let rendered2=registry.render();
    print("queue-depth-gone",
          rendered2.find("queue_depth")<0);
    print_section("metrics-default");
    metrics_record_http("GET",200,0.01);
    metrics_record_http("GET",200,0.02);
    metrics_record_http("POST",500,1.5);
    let default_rendered=metrics_default_render();
    print(default_rendered.to_string());
}
function unit_trace():void {
    print_section("trace-propagation");
    let parsed=trace_parse_traceparent(
        "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01");
    print("parse-ok",parsed.is_ok());
    let context=parsed.take();
    print("trace-id",context.trace_id);
    print("sampled",context.sampled());
    let roundtrip=context.traceparent();
    print("roundtrip",roundtrip.to_string());
    let invalids=Vector<string>();
    invalids.push("ff-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01");
    invalids.push("00-00000000000000000000000000000000-00f067aa0ba902b7-01");
    invalids.push("00-4bf92f3577b34da6a3ce929d0e0e4736-0000000000000000-01");
    invalids.push("00-4BF92F3577B34DA6A3CE929D0E0E4736-00f067aa0ba902b7-01");
    invalids.push("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7");
    invalids.push("garbage");
    for i in range(0,invalids.length()) {
        let bad=trace_parse_traceparent(invalids.at(i));
        print("invalid",i,bad.unwrap_err());
    }
    print("tracestate-ok",
          trace_valid_tracestate("rojo=00f067aa0ba902b7,congo=t61rcWkgMzE"));
    print("tracestate-bad",
          trace_valid_tracestate("Rojo=abc"));
    let baggage_r=trace_parse_baggage(
        "user=ali%20bob,tenant=acme;prop=1");
    print("baggage-ok",baggage_r.is_ok());
    let baggage=baggage_r.take();
    let user=baggage.get("user");
    let user_text=user.take();
    print("baggage-user",user_text.to_string());
    let baggage_header=baggage.header_text();
    print("baggage-header",baggage_header.to_string());
    print_section("trace-spans");
    let provider=trace_new_provider("unit-service");
    provider.set_id_seed(42);
    let tracer=provider.tracer("unit","1.0");
    let root=tracer.start_kind("root",trace_KIND_SERVER());
    root.set_attribute(trace_string("http.method","GET"));
    root.set_attribute(trace_int("http.status_code",200));
    let child=tracer.start_child("db",trace_KIND_CLIENT(),
                                 root.context());
    print("child-trace-same",child.trace_id==root.trace_id);
    print("child-parent",child.parent_span_id==root.span_id);
    child.record_error("boom","DbError");
    print("child-status",child.status_code);
    let child_clone=child.clone();
    print("child-end",child.end());
    print("child-clone-end-again",child_clone.end());
    print("root-end",root.end());
    print("queued",provider.queued_count());
    let memory=TraceMemoryExporter();
    print("drained",memory.export_from(provider.clone()));
    print("queued-after",provider.queued_count());
    print_section("trace-samplers");
    let off_provider=trace_new_provider("off-service");
    off_provider.set_sampler(trace_SAMPLER_ALWAYS_OFF(),0.0);
    let off_tracer=off_provider.tracer("unit","1.0");
    let off_span=off_tracer.start("never");
    print("off-recording",off_span.is_recording());
    print("off-sampled",off_span.sampled);
    print("off-end",off_span.end());
    print("off-queued",off_provider.queued_count());
    let ratio_provider=trace_new_provider("ratio-service");
    ratio_provider.set_sampler(
        trace_SAMPLER_TRACE_ID_RATIO(),0.0);
    let ratio_tracer=ratio_provider.tracer("unit","1.0");
    let ratio_span=ratio_tracer.start("never");
    print("ratio0-recording",ratio_span.is_recording());
    ratio_provider.set_sampler(
        trace_SAMPLER_TRACE_ID_RATIO(),1.0);
    let ratio_span2=ratio_tracer.start("always");
    print("ratio1-recording",ratio_span2.is_recording());
    let parent_context=TraceSpanContext(
        "4bf92f3577b34da6a3ce929d0e0e4736",
        "00f067aa0ba902b7",0);
    let unsampled_child=tracer.start_child("child",
        trace_KIND_INTERNAL(),parent_context.clone());
    print("parent-unsampled-recording",
          unsampled_child.is_recording());
    print("parent-unsampled-trace",
          unsampled_child.trace_id);
    print_section("trace-limits");
    let limit_provider=trace_new_provider("limit-service");
    limit_provider.set_limits(2,1,1);
    limit_provider.set_max_queue(1);
    let limit_tracer=limit_provider.tracer("unit","1.0");
    let limited=limit_tracer.start("limited");
    limited.set_attribute(trace_string("a","1"));
    limited.set_attribute(trace_string("b","2"));
    limited.set_attribute(trace_string("c","3"));
    limited.set_attribute(trace_string("a","updated"));
    print("dropped-attrs",limited.dropped_attrs);
    limited.add_event("one",trace_no_attrs());
    limited.add_event("two",trace_no_attrs());
    print("dropped-events",limited.dropped_events);
    print("limited-end",limited.end());
    let second=limit_tracer.start("second");
    print("second-end-full-queue",second.end());
    print("provider-dropped",limit_provider.dropped_count());
    let shutdown_queued=limit_provider.shutdown();
    print("shutdown-queued",shutdown_queued);
    let after=limit_tracer.start("after-shutdown");
    print("after-shutdown-recording",after.is_recording());
    print_section("trace-context");
    let ctx=trace_context_with_span(context_background(),
                                    root.clone());
    let from_ctx=trace_span_context_from_context(ctx.clone());
    print("ctx-has-context",from_ctx.is_some());
    let ctx_context=from_ctx.take();
    print("ctx-trace-same",ctx_context.trace_id==root.trace_id);
    let ctx_logger=slog_new(slog_memory_handler(true,
                                                slog_LEVEL_INFO()));
    let _logged=ctx_logger.log_ctx(ctx.clone(),
        slog_LEVEL_INFO(),"correlated",slog_no_attrs());
    let ctx_out=ctx_logger.handler.output();
    print(ctx_out.to_string());
    print_section("trace-otlp-encode");
    let encode_provider=trace_new_provider("encode-service");
    encode_provider.set_id_seed(9);
    let encode_tracer=encode_provider.tracer("encode","2.0");
    let span=encode_tracer.start_kind("op",trace_KIND_CLIENT());
    span.set_attribute(trace_string("db.system","postgres"));
    span.set_attribute(trace_int("db.rows",7));
    span.set_attribute(trace_float("ratio",0.25));
    span.set_attribute(trace_bool("cache.hit",false));
    let tags=Vector<string>();
    tags.push("blue");tags.push("green");
    span.set_attribute(trace_string_array("tags",move tags));
    let event_attrs=Vector<TraceAttr>();
    event_attrs.push(trace_string("exception.message","x"));
    span.add_event("exception",move event_attrs);
    span.add_link(context.clone(),trace_no_attrs());
    span.set_status(trace_STATUS_ERROR(),"failed");
    let span_ended=span.end();
    let spans=encode_provider.drain_spans();
    let encoded=otlp_encode_json(spans.clone());
    print(encoded.to_string());
}
function unit_health(probe_port:long long):void {
    print_section("health");
    let registry=HealthRegistry();
    registry.register("db",health_READY(),true);
    registry.register("cache",health_READY(),false);
    registry.register("self",health_LIVE(),true);
    let unknown=registry.set_status("nope",health_UP(),"");
    print("unknown-err",unknown.unwrap_err());
    let initial=registry.evaluate(health_READY());
    print("initial-ready-code",initial.http_code);
    let _db_up=registry.set_up("db","connected");
    let _cache_down=registry.set_down("cache","timeout");
    registry.set_ready(true);
    let degraded=registry.evaluate(health_READY());
    print("degraded-code",degraded.http_code);
    print("degraded-status",degraded.status);
    print(degraded.body.to_string());
    let _db_down=registry.set_down("db","gone");
    let down=registry.evaluate(health_READY());
    print("down-code",down.http_code);
    let live=registry.evaluate(health_LIVE());
    print("live-code",live.http_code);
    registry.set_live(false);
    let not_live=registry.evaluate(health_LIVE());
    print("not-live-code",not_live.http_code);
    let startup=registry.evaluate(health_STARTUP());
    print("startup-code",startup.http_code);
    registry.set_started(true);
    let started=registry.evaluate(health_STARTUP());
    print("started-code",started.http_code);
    registry.register("tcp-dep",health_READY(),true);
    print("probe-tcp-ok",
          registry.probe_tcp("tcp-dep","127.0.0.1",
                             probe_port,2000));
    let tcp_status=registry.check_status("tcp-dep");
    print("probe-tcp-status",tcp_status.unwrap());
    print("probe-tcp-closed",
          registry.probe_tcp("tcp-dep","127.0.0.1",1,500));
}
function otlp_mode(endpoint:string):void {
    let provider=trace_new_provider("otlp-service");
    provider.set_id_seed(1234);
    let tracer=provider.tracer("otlp","1.0");
    let root=tracer.start_kind("root",trace_KIND_SERVER());
    root.set_attribute(trace_string("http.method","GET"));
    let child=tracer.start_child("child",trace_KIND_INTERNAL(),
                                 root.context());
    let child_ended=child.end();
    let root_ended=root.end();
    let exporter=OtlpExporter(endpoint);
    exporter.set_header("x-api-key","test-key");
    let flushed=otlp_flush(provider.clone(),exporter.clone());
    print("flush-ok",flushed.is_ok());
    if flushed.is_ok() {print("flush-count",flushed.unwrap());}
    print("queued-after",provider.queued_count());
    // Failing endpoint: batch requeues, retry to good succeeds.
    let span=tracer.start("retry-me");
    let span_ended=span.end();
    let fail_exporter=OtlpExporter(concat(endpoint,"/fail"));
    let failed=otlp_flush(provider.clone(),
                          fail_exporter.clone());
    print("fail-err",failed.unwrap_err());
    print("queued-after-fail",provider.queued_count());
    let retried=otlp_flush_retry(provider.clone(),
                                 exporter.clone(),3,10);
    print("retry-ok",retried.is_ok());
    if retried.is_ok() {print("retry-count",retried.unwrap());}
    // Partial success reduces accepted count.
    let span2=tracer.start("partial");
    let span2_ended=span2.end();
    let partial_exporter=OtlpExporter(endpoint);
    partial_exporter.set_header("x-test-partial","1");
    let partial=otlp_flush(provider.clone(),
                           partial_exporter.clone());
    print("partial-ok",partial.is_ok());
    if partial.is_ok() {
        print("partial-count",partial.unwrap());
    }
    obs_shutdown_globals();
}
class App extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        if ctx.path.equals_text("/boom") {
            ctx.text(500,"boom");
            return move ctx;
        }
        let trace_id=ctx.get_item("trace_id");
        if trace_id.is_some() {
            let text=trace_id.take();
            ctx.text(200,text.to_string());
        }else {
            ctx.text(200,"hello");
        }
        return move ctx;
    }
}
function server_mode(port:long long,endpoint:string,
                     auth:bool):void {
    let provider=obs_init("web-service");
    let app=App();
    app.get("/",1);
    app.get("/boom",2);
    app.metrics_enabled=true;
    app.health_enabled=true;
    app.tracing_enabled=true;
    app.slog_access_log=true;
    app.service_name.append("web-service");
    if auth {app.auth_token.append("secret-token");}
    let config=WebServerConfig();
    config.port=port;
    config.workers=1;
    let code=web_serve_worker<App>(move app,move config);
    print("serve-code",code);
    let exporter=OtlpExporter(endpoint);
    let flushed=otlp_flush(provider.clone(),exporter.clone());
    print("flushed-ok",flushed.is_ok());
    if flushed.is_ok() {
        print("flushed-count",flushed.unwrap());
    }
    obs_shutdown_globals();
}
let mode=arg(1);
if mode=="unit" {
    unit_slog(arg(2));
    unit_metrics();
    unit_trace();
    unit_health((long long)0);
    obs_shutdown_globals();
}
if mode=="health-probe" {
    let parsed=pyi_parse_i64(arg(2));
    unit_health(parsed.unwrap());
    obs_shutdown_globals();
}
if mode=="otlp" {otlp_mode(arg(2));}
if mode=="server" {
    let parsed=pyi_parse_i64(arg(2));
    server_mode(parsed.unwrap(),arg(3),arg(4)=="auth");
}
'''


def build(tmp):
    src = ROOT / ".observability-test.nx"
    src.write_text(APP)
    exe = tmp / "obsapp"
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    r = subprocess.run(
        [FRONTEND, "build", str(src), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT,
        env=env)
    src.unlink(missing_ok=True)
    check("observability build", r.returncode == 0,
          (r.stdout + r.stderr)[:1500])
    return exe if r.returncode == 0 else None


def sections(out):
    result = {}
    current = None
    for line in out.splitlines():
        m = re.match(r"=== (\S+) ===", line)
        if m:
            current = m.group(1)
            result[current] = []
        elif current:
            result[current].append(line)
    return {k: "\n".join(v) for k, v in result.items()}


def parse_exposition(text):
    """Strict-enough Prometheus text format parser."""
    families = {}
    samples = []
    for line in text.splitlines():
        if not line:
            continue
        if line.startswith("# HELP "):
            parts = line[7:].split(" ", 1)
            families.setdefault(parts[0], {})["help"] = parts[1]
            continue
        if line.startswith("# TYPE "):
            name, kind = line[7:].split(" ")
            families.setdefault(name, {})["type"] = kind
            continue
        m = re.match(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)'
                     r'(\{.*\})? (\S+)$', line)
        assert m, f"bad exposition line: {line!r}"
        name, label_text, value = m.groups()
        labels = {}
        if label_text:
            inner = label_text[1:-1]
            for pair in re.findall(
                    r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:\\.|[^"\\])*)"',
                    inner):
                labels[pair[0]] = pair[1]
        samples.append((name, labels, value))
    return families, samples


class FakeCollector(BaseHTTPRequestHandler):
    payloads = []
    headers_seen = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        FakeCollector.headers_seen.append(
            (self.path, dict(self.headers)))
        if self.path.startswith("/fail"):
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"collector unavailable")
            return
        FakeCollector.payloads.append(
            (self.path, json.loads(body.decode())))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if self.headers.get("x-test-partial"):
            self.wfile.write(json.dumps(
                {"partialSuccess": {"rejectedSpans": "1"}}).encode())
        else:
            self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


def unit_checks(exe, tmp):
    log_file = tmp / "slog.log"
    # TCP probe target for health checks.
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    probe_port = listener.getsockname()[1]
    r = subprocess.run([str(exe), "health-probe", str(probe_port)],
                       capture_output=True, text=True, timeout=60,
                       cwd=ROOT)
    listener.close()
    check("health-probe rc", r.returncode == 0, r.stderr[-500:])
    check("health-probe heap", "0 live blocks" in r.stderr,
          r.stderr[-300:])
    sec = sections(r.stdout)
    health = sec.get("health", "")
    for needle in ["unknown-err 4101", "initial-ready-code 503",
                   "degraded-code 200", "degraded-status 2",
                   "down-code 503", "live-code 200",
                   "not-live-code 503", "startup-code 503",
                   "started-code 200", "probe-tcp-ok true",
                   "probe-tcp-status 0", "probe-tcp-closed false"]:
        check(f"health {needle}", needle in health, health[-800:])
    body_line = [ln for ln in health.splitlines()
                 if ln.startswith('{"status"')]
    check("health body present", len(body_line) == 1, health)
    if body_line:
        body = json.loads(body_line[0])
        check("health body status", body["status"] == "degraded",
              str(body))
        check("health body checks",
              body["checks"]["db"]["status"] == "up"
              and body["checks"]["cache"]["status"] == "down"
              and body["checks"]["cache"]["critical"] is False,
              str(body))

    r = subprocess.run([str(exe), "unit", str(log_file)],
                       capture_output=True, text=True, timeout=60,
                       cwd=ROOT)
    check("unit rc", r.returncode == 0, r.stderr[-800:])
    check("unit heap", "0 live blocks" in r.stderr,
          r.stderr[-300:])
    sec = sections(r.stdout)

    # --- slog JSON ---
    line = sec["slog-json"].strip().splitlines()[0]
    record = json.loads(line)
    check("slog json level/msg",
          record["level"] == "INFO"
          and record["msg"] == "hello <world>", line)
    check("slog json time",
          record["time"] == "2023-11-14T22:13:20.123456Z", line)
    check("slog json attrs",
          record["user"] == "ali bob" and record["count"] == 3
          and record["ratio"] == 1.5 and record["ok"] is True
          and record["took"] == 1500000000, line)
    check("slog json time attr",
          record["at"] == "2023-11-14T22:13:20.123456Z", line)
    check("slog json group",
          record["http"] == {"method": "GET", "status": 200},
          line)
    check("slog json empty omitted",
          "empty" not in record and "" not in record, line)
    check("slog json dup keys preserved",
          line.count('"dup"') == 2
          and '"first"' in line and '"second"' in line, line)
    # --- slog text ---
    text = sec["slog-text"].strip().splitlines()[0]
    check("slog text shape",
          text.startswith("time=2023-11-14T22:13:20Z "
                          "level=WARN+2 msg=\"careful now\""),
          text)
    check("slog text attrs",
          'user="ali bob"' in text and "count=3" in text
          and "took=1.5s" in text
          and "http.method=GET" in text
          and "http.status=200" in text, text)
    # --- groups / replace / level var / source / multi ---
    grouped = json.loads(sec["slog-groups"].strip().splitlines()[0])
    check("slog with_group+with_attrs nesting",
          grouped["req"] == {"id": "r-1", "path": "/orders"},
          str(grouped))
    replaced = sec["slog-replace"]
    check("slog replace rename+drop",
          '"account":"ali"' in replaced
          and "hunter2" not in replaced
          and "password" not in replaced, replaced)
    levelvar = sec["slog-levelvar"]
    check("slog levelvar dynamic",
          "suppressed" not in levelvar
          and "visible" in levelvar, levelvar)
    check("slog level names",
          "level-name-neg DEBUG-2" in levelvar
          and "level-name-pos ERROR+3" in levelvar, levelvar)
    check("slog parse level",
          "parse-warn2 6" in levelvar
          and "parse-bad-err 3801" in levelvar, levelvar)
    source = json.loads(sec["slog-source"].strip().splitlines()[0])
    check("slog source",
          source["source"] == {"function": "main.checkout",
                               "file": "app.nx", "line": 42},
          str(source))
    multi = sec["slog-multi"]
    check("slog multi fanout",
          "multi-ok true" in multi and '"msg":"boom"' in multi
          and "msg=boom" in multi, multi)
    check("slog file handler",
          log_file.is_file()
          and "to file" in log_file.read_text(),
          str(log_file))
    nan = sec["slog-nan"]
    check("slog NaN error string",
          "!ERROR: json: unsupported value: nan" in nan, nan)
    default_lines = [ln for ln in r.stderr.splitlines()
                     if ln.startswith("{")]
    check("slog default logger",
          len(default_lines) == 1
          and json.loads(default_lines[0])["msg"] == "default line"
          and json.loads(default_lines[0])["service"] == "unit",
          r.stderr[-500:])

    # --- metrics ---
    metrics = sec["metrics"]
    for needle in ["register-ok true", "dup-err 3902",
                   "invalid-err 3901", "bad-label-err 3901",
                   "negative-err 3904", "mismatch-err 3903",
                   "unknown-err 3905", "nan-obs-err 3904",
                   "bad-buckets-err 3904", "le-label-err 3901",
                   "process-ok true"]:
        check(f"metrics {needle}", needle in metrics,
              metrics[-800:])
    exposition = "\n".join(
        ln for ln in metrics.splitlines()
        if ln.startswith("#") or re.match(r"^[a-z_]+[ {]", ln)
        and " err" not in ln and "-ok " not in ln)
    families, samples = parse_exposition(exposition)
    check("metrics families typed",
          families["http_requests_total"]["type"] == "counter"
          and families["temperature_celsius"]["type"] == "gauge"
          and families["request_duration_seconds"]["type"]
          == "histogram", str(families))
    by_name = {}
    for name, labels, value in samples:
        by_name.setdefault(name, []).append((labels, value))
    check("metrics counter value",
          by_name["http_requests_total"][0][1] == "3"
          and by_name["http_requests_total"][0][0]
          == {"method": "GET", "status": "200"}, str(by_name))
    check("metrics gauge +Inf",
          by_name["queue_depth"][0][1] == "+Inf", str(by_name))
    buckets = [(float(labels["le"].replace("+Inf", "inf")),
                int(value))
               for labels, value
               in by_name["request_duration_seconds_bucket"]]
    check("metrics histogram cumulative",
          buckets == sorted(buckets)
          and buckets[-1] == (float("inf"), 3)
          and dict(buckets)[0.05] == 1
          and dict(buckets)[1.0] == 2, str(buckets))
    check("metrics histogram sum/count",
          by_name["request_duration_seconds_count"][0][1] == "3"
          and abs(float(
              by_name["request_duration_seconds_sum"][0][1])
              - 30.73) < 1e-9, str(by_name))
    check("metrics label escaping",
          any(labels.get("path") == '/a\\"b\\nc'
              for labels, _ in
              by_name["request_duration_seconds_bucket"]),
          str(by_name))
    check("metrics process collector",
          "process_resident_memory_bytes" in by_name
          and int(by_name["process_resident_memory_bytes"][0][1])
          > 0
          and by_name["nix_build_info"][0][0]
          == {"version": "0.96.0"}, str(by_name.keys()))
    unreg = sec["metrics-unregister"]
    check("metrics unregister",
          "unregister true" in unreg
          and "unregister-again false" in unreg
          and "queue-depth-gone true" in unreg, unreg)
    default_exp = sec["metrics-default"]
    _, default_samples = parse_exposition(default_exp)
    default_by_name = {}
    for name, labels, value in default_samples:
        default_by_name.setdefault(name, []).append((labels, value))
    check("metrics default http record",
          any(labels == {"method": "GET", "status": "200"}
              and value == "2"
              for labels, value
              in default_by_name["http_requests_total"])
          and any(labels == {"method": "POST", "status": "500"}
                  and value == "1"
                  for labels, value
                  in default_by_name["http_requests_total"]),
          str(default_by_name))

    # --- trace ---
    prop = sec["trace-propagation"]
    for needle in ["parse-ok true",
                   "trace-id 4bf92f3577b34da6a3ce929d0e0e4736",
                   "sampled true",
                   "roundtrip 00-4bf92f3577b34da6a3ce929d0e0e4736"
                   "-00f067aa0ba902b7-01",
                   "tracestate-ok true", "tracestate-bad false",
                   "baggage-ok true", "baggage-user ali bob",
                   "baggage-header user=ali%20bob,tenant=acme"]:
        check(f"trace {needle}", needle in prop, prop[-800:])
    for i in range(6):
        check(f"trace invalid {i} err 4001",
              f"invalid {i} 4001" in prop, prop)
    spans = sec["trace-spans"]
    for needle in ["child-trace-same true", "child-parent true",
                   "child-status 2", "child-end true",
                   "child-clone-end-again false", "root-end true",
                   "queued 2", "drained 2", "queued-after 0"]:
        check(f"trace {needle}", needle in spans, spans)
    samplers = sec["trace-samplers"]
    for needle in ["off-recording false", "off-sampled false",
                   "off-end false", "off-queued 0",
                   "ratio0-recording false",
                   "ratio1-recording true",
                   "parent-unsampled-recording false",
                   "parent-unsampled-trace "
                   "4bf92f3577b34da6a3ce929d0e0e4736"]:
        check(f"trace {needle}", needle in samplers, samplers)
    limits = sec["trace-limits"]
    for needle in ["dropped-attrs 1", "dropped-events 1",
                   "limited-end true",
                   "second-end-full-queue false",
                   "provider-dropped 1", "shutdown-queued 1",
                   "after-shutdown-recording false"]:
        check(f"trace {needle}", needle in limits, limits)
    ctx_sec = sec["trace-context"]
    check("trace context integration",
          "ctx-has-context true" in ctx_sec
          and "ctx-trace-same true" in ctx_sec, ctx_sec)
    correlated = [ln for ln in ctx_sec.splitlines()
                  if ln.startswith("{")]
    check("slog log_ctx correlation",
          len(correlated) == 1
          and json.loads(correlated[0])["msg"] == "correlated"
          and len(json.loads(correlated[0])["trace_id"]) == 32
          and len(json.loads(correlated[0])["span_id"]) == 16,
          ctx_sec)
    encoded = json.loads(
        sec["trace-otlp-encode"].strip().splitlines()[0])
    resource_spans = encoded["resourceSpans"]
    check("otlp encode resource",
          len(resource_spans) == 1
          and {a["key"]: a["value"].get("stringValue")
               for a in resource_spans[0]["resource"]
               ["attributes"]}["service.name"]
          == "encode-service", json.dumps(encoded)[:800])
    scope_spans = resource_spans[0]["scopeSpans"]
    span = scope_spans[0]["spans"][0]
    check("otlp encode scope/span",
          scope_spans[0]["scope"] == {"name": "encode",
                                      "version": "2.0"}
          and span["name"] == "op" and span["kind"] == 3
          and span["status"] == {"code": 2, "message": "failed"},
          json.dumps(span)[:800])
    attrs = {a["key"]: a["value"] for a in span["attributes"]}
    check("otlp encode attr types",
          attrs["db.system"] == {"stringValue": "postgres"}
          and attrs["db.rows"] == {"intValue": "7"}
          and attrs["ratio"] == {"doubleValue": 0.25}
          and attrs["cache.hit"] == {"boolValue": False}
          and attrs["tags"] == {"arrayValue": {"values": [
              {"stringValue": "blue"},
              {"stringValue": "green"}]}}, str(attrs))
    check("otlp encode event/link",
          span["events"][0]["name"] == "exception"
          and span["links"][0]["traceId"]
          == "4bf92f3577b34da6a3ce929d0e0e4736",
          json.dumps(span)[:800])


def otlp_checks(exe):
    FakeCollector.payloads = []
    FakeCollector.headers_seen = []
    collector = ThreadingHTTPServer(("127.0.0.1", 0),
                                    FakeCollector)
    port = collector.server_address[1]
    thread = threading.Thread(target=collector.serve_forever,
                              daemon=True)
    thread.start()
    try:
        r = subprocess.run(
            [str(exe), "otlp", f"http://127.0.0.1:{port}"],
            capture_output=True, text=True, timeout=60, cwd=ROOT)
    finally:
        collector.shutdown()
    check("otlp rc", r.returncode == 0, r.stderr[-500:])
    check("otlp heap", "0 live blocks" in r.stderr,
          r.stderr[-300:])
    for needle in ["flush-ok true", "flush-count 2",
                   "queued-after 0", "fail-err 4002",
                   "queued-after-fail 1", "retry-ok true",
                   "retry-count 1", "partial-ok true",
                   "partial-count 0"]:
        check(f"otlp {needle}", needle in r.stdout, r.stdout)
    check("otlp collector payloads",
          len(FakeCollector.payloads) == 3,
          str(len(FakeCollector.payloads)))
    paths = [p for p, _ in FakeCollector.payloads]
    check("otlp paths", all(p == "/v1/traces" for p in paths),
          str(paths))
    first = FakeCollector.payloads[0][1]
    spans = first["resourceSpans"][0]["scopeSpans"][0]["spans"]
    check("otlp first batch spans",
          len(spans) == 2
          and {s["name"] for s in spans} == {"root", "child"},
          json.dumps(spans)[:800])
    root = [s for s in spans if s["name"] == "root"][0]
    child = [s for s in spans if s["name"] == "child"][0]
    check("otlp parent linkage",
          child["parentSpanId"] == root["spanId"]
          and child["traceId"] == root["traceId"]
          and root["kind"] == 2, json.dumps(spans)[:800])
    api_keys = [h.get("x-api-key")
                for _, h in FakeCollector.headers_seen]
    check("otlp custom header", "test-key" in api_keys,
          str(api_keys))


def wait_port(port, proc, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port),
                                          timeout=1):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def http_get(port, path, headers=None, method="GET"):
    conn = http.client.HTTPConnection("127.0.0.1", port,
                                      timeout=10)
    conn.request(method, path, headers=headers or {})
    response = conn.getresponse()
    body = response.read().decode()
    result = (response.status, dict(response.getheaders()), body)
    conn.close()
    return result


def server_checks(exe):
    FakeCollector.payloads = []
    FakeCollector.headers_seen = []
    collector = ThreadingHTTPServer(("127.0.0.1", 0),
                                    FakeCollector)
    collector_port = collector.server_address[1]
    thread = threading.Thread(target=collector.serve_forever,
                              daemon=True)
    thread.start()
    port = free_port()
    proc = subprocess.Popen(
        [str(exe), "server", str(port),
         f"http://127.0.0.1:{collector_port}", "open"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=ROOT)
    try:
        check("web server up", wait_port(port, proc),
              f"rc={proc.poll()}")
        incoming = ("00-4bf92f3577b34da6a3ce929d0e0e4736"
                    "-00f067aa0ba902b7-01")
        status, headers, body = http_get(
            port, "/", {"traceparent": incoming,
                        "baggage": "user=ali"})
        check("web root trace id propagated",
              status == 200
              and body == "4bf92f3577b34da6a3ce929d0e0e4736",
              f"{status} {body}")
        check("web response traceparent",
              headers.get("traceparent", "").startswith(
                  "00-4bf92f3577b34da6a3ce929d0e0e4736-")
              and headers["traceparent"].endswith("-01"),
              str(headers))
        status, _, _ = http_get(port, "/boom")
        check("web boom 500", status == 500, str(status))
        status, headers, body = http_get(port, "/metrics")
        check("web /metrics status/content-type",
              status == 200
              and headers.get("Content-Type", "").startswith(
                  "text/plain; version=0.0.4"),
              f"{status} {headers}")
        families, samples = parse_exposition(body)
        by_name = {}
        for name, labels, value in samples:
            by_name.setdefault(name, []).append((labels, value))
        check("web /metrics http counter",
              any(labels == {"method": "GET", "status": "200"}
                  and value == "1"
                  for labels, value
                  in by_name.get("http_requests_total", []))
              and any(labels == {"method": "GET",
                                 "status": "500"}
                      and value == "1"
                      for labels, value
                      in by_name.get("http_requests_total", [])),
              str(by_name.get("http_requests_total")))
        check("web /metrics process+build info",
              "process_resident_memory_bytes" in by_name
              and by_name["nix_build_info"][0][0]
              == {"version": "0.96.0"}, str(by_name.keys()))
        status, _, _ = http_get(port, "/metrics", method="POST")
        check("web /metrics POST 405", status == 405, str(status))
        for path, probe in [("/healthz", "readiness"),
                            ("/readyz", "readiness"),
                            ("/livez", "liveness"),
                            ("/startupz", "startup")]:
            status, headers, body = http_get(port, path)
            parsed = json.loads(body)
            check(f"web {path}",
                  status == 200 and parsed["status"] == "up"
                  and parsed["probe"] == probe
                  and parsed["checks"]["process"]["status"]
                  == "up", f"{status} {body}")
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            out, err = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
        collector.shutdown()
    check("web server rc", proc.returncode == 0,
          out[-500:] + err[-500:])
    check("web server heap", "0 live blocks" in err, err[-300:])
    check("web flushed spans",
          "flushed-ok true" in out and "flushed-count 2" in out,
          out)
    access = [json.loads(ln) for ln in err.splitlines()
              if ln.startswith("{")]
    check("web slog access log",
          len(access) == 2
          and access[0]["msg"] == "http request"
          and access[0]["service"] == "web-service"
          and access[0]["trace_id"]
          == "4bf92f3577b34da6a3ce929d0e0e4736"
          and access[1]["status"] == 500, err[-800:])
    check("web collector payload", len(FakeCollector.payloads) == 1,
          str(len(FakeCollector.payloads)))
    if FakeCollector.payloads:
        payload = FakeCollector.payloads[0][1]
        spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
        check("web server spans exported",
              len(spans) == 2
              and all(s["kind"] == 2 for s in spans),
              json.dumps(spans)[:800])
        root = [s for s in spans
                if s["traceId"]
                == "4bf92f3577b34da6a3ce929d0e0e4736"]
        check("web server span parent",
              len(root) == 1
              and root[0]["parentSpanId"]
              == "00f067aa0ba902b7", json.dumps(spans)[:800])
        attrs = {a["key"]: a["value"]
                 for a in root[0]["attributes"]}
        check("web server span attrs",
              attrs["http.request.method"]
              == {"stringValue": "GET"}
              and attrs["http.response.status_code"]
              == {"intValue": "200"}, str(attrs))
        boom = [s for s in spans if s is not root[0]]
        check("web 5xx span status error",
              len(boom) == 1
              and boom[0]["status"]["code"] == 2,
              json.dumps(spans)[:800])

    # Auth: /metrics requires the bearer token, probes stay open.
    port = free_port()
    proc = subprocess.Popen(
        [str(exe), "server", str(port),
         f"http://127.0.0.1:{collector_port}", "auth"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=ROOT)
    try:
        check("web auth server up", wait_port(port, proc),
              f"rc={proc.poll()}")
        status, _, _ = http_get(port, "/metrics")
        check("web /metrics auth required", status == 401,
              str(status))
        status, _, _ = http_get(
            port, "/metrics",
            {"Authorization": "Bearer secret-token"})
        check("web /metrics auth ok", status == 200, str(status))
        status, _, body = http_get(port, "/readyz")
        check("web /readyz open under auth",
              status == 200 and json.loads(body)["status"] == "up",
              f"{status} {body}")
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            out, err = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
    check("web auth server rc", proc.returncode == 0,
          out[-300:] + err[-300:])


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = build(tmp)
        if exe is None:
            print(f"0/{checks} observability checks passed")
            return 1
        unit_checks(exe, tmp)
        otlp_checks(exe)
        server_checks(exe)
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              "observability checks passed")
        for failure in failures:
            print("FAIL", failure)
        return 1
    print(checks, "observability checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
