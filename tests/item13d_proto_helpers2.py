# SPDX-License-Identifier: MIT
"""OTel/loopback/generated-code fixtures for
tests/item13d_proto.py (split for the line cap)."""

OTEL_UNIT = r'''
import "std/otel_otlp.nx";
function is_err_ctx(result:Result<OdTraceContext,int>)
        :bool {return result.is_err();}
function is_err_ts(result:Result<Vector<OdKv>,int>)
        :bool {return result.is_err();}
function is_ok_ts(result:Result<Vector<OdKv>,int>)
        :bool {return result.is_ok();}
function is_err_baggage(
        result:Result<Vector<OdBaggageMember>,int>)
        :bool {return result.is_err();}
function is_err_sampler(
        result:Result<OdSamplerConfig,int>)
        :bool {return result.is_err();}
function is_err_pairs(result:Result<Vector<OdKv>,int>)
        :bool {return result.is_err();}
function is_err_string(result:Result<String,int>)
        :bool {return result.is_err();}
// traceparent strict
let ctx=od_parse_traceparent_strict(
    "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01");
let ctx_value=ctx.take();
let ctx_text=ctx_value.traceparent();
print("tp_ok",ctx_value.sampled(),
      ctx_value.reserved_flag_bits(),
      ctx_text.to_string());
let ctx_future=od_parse_traceparent_strict(
    "01-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-03-extra");
let ctx_future_value=ctx_future.take();
print("tp_future",ctx_future_value.version,
      ctx_future_value.sampled(),
      ctx_future_value.reserved_flag_bits());
print("tp_ff",is_err_ctx(od_parse_traceparent_strict("ff-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01")));
print("tp_upper",is_err_ctx(od_parse_traceparent_strict("00-4BF92F3577B34DA6A3CE929D0E0E4736-00f067aa0ba902b7-01")));
print("tp_zero_trace",is_err_ctx(od_parse_traceparent_strict("00-00000000000000000000000000000000-00f067aa0ba902b7-01")));
print("tp_zero_span",is_err_ctx(od_parse_traceparent_strict("00-4bf92f3577b34da6a3ce929d0e0e4736-0000000000000000-01")));
print("tp_whitespace",is_err_ctx(od_parse_traceparent_strict(" 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01")));
print("tp_v00_extra",is_err_ctx(od_parse_traceparent_strict("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01-extra")));
print("tp_short_flags",is_err_ctx(od_parse_traceparent_strict("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-1")));
// tracestate
let ts=od_parse_tracestate(
    "rojo=00f067aa0ba902b7, congo=t61rcWkgMzE");
let ts_members=ts.take();
let ts_encoded=od_tracestate_encode(ts_members.clone());
print("ts_ok",ts_members.length(),
      ts_encoded.to_string());
let ts_tenant=od_parse_tracestate(
    "fw529a3039@dt=tx:123,rojo=abc");
print("ts_tenant_ok",ts_tenant.is_ok());
print("ts_dup",is_err_ts(od_parse_tracestate("rojo=a,rojo=b")));
print("ts_key_digit",is_err_ts(od_parse_tracestate("9rojo=a")));
print("ts_value_space",is_ok_ts(od_parse_tracestate("rojo=a b")));
print("ts_value_trailing_space",is_err_ts(od_parse_tracestate("rojo=a\tb")));
print("ts_value_equals",is_err_ts(od_parse_tracestate("rojo=a=b")));
print("ts_empty_member",is_err_ts(od_parse_tracestate("rojo=a,,congo=b")));
let many=String();
for i in range(0,33) {
    if i>0 {many.append(",");}
    many.append("k");
    many.append_i64(i);
    many.append("=v");
}
print("ts_33_members",
      is_err_ts(od_parse_tracestate(many.to_string())));
let ts_set=od_tracestate_set(ts_members.clone(),
                             "congo","new");
let ts_set_members=ts_set.take();
let ts_set_encoded=od_tracestate_encode(
    ts_set_members.clone());
print("ts_set_front",ts_set_encoded.to_string());
let ts_deleted=od_tracestate_delete(
    ts_set_members.clone(),"congo");
let ts_deleted_encoded=od_tracestate_encode(
    ts_deleted.clone());
print("ts_delete",ts_deleted_encoded.to_string());
let ts_get=od_tracestate_get(ts_members.clone(),"rojo");
print("ts_get",ts_get.unwrap());
// baggage
let baggage=od_parse_baggage_strict(
    "userId=alice,serverNode=DF%2028;ttl=60");
let baggage_members=baggage.take();
let baggage_encoded=od_baggage_encode(
    baggage_members.clone());
print("baggage_ok",baggage_members.length(),
      baggage_encoded.to_string());
print("baggage_bad_percent",is_err_baggage(od_parse_baggage_strict("userId=alice%2")));
print("baggage_bad_key",is_err_baggage(od_parse_baggage_strict("user id=alice")));
// sampler
let sampler=od_parse_sampler_config(
    "parentbased_traceidratio","0.25");
let sampler_value=sampler.take();
let sampler_desc=sampler_value.description();
print("sampler_parse",sampler_value.kind,
      sampler_value.ratio_ppm,sampler_desc.to_string());
print("sampler_bad_name",is_err_sampler(od_parse_sampler_config("sometimes","")));
print("sampler_bad_ratio",is_err_sampler(od_parse_sampler_config("traceidratio","1.5")));
print("sampler_ratio_precision",is_err_sampler(od_parse_sampler_config("traceidratio","0.1234567")));
let ratio_cfg=OdSamplerConfig(2,250000);
print("sampler_ratio_low",od_sampler_decide(
    ratio_cfg.clone(),
    "00000000000000010000000000000000",false,false));
print("sampler_ratio_high",od_sampler_decide(
    ratio_cfg.clone(),
    "ffffffffffffffffffffffffffffffff",false,false));
let parent_cfg=OdSamplerConfig(5,0);
print("sampler_parent_sampled",od_sampler_decide(
    parent_cfg.clone(),
    "ffffffffffffffffffffffffffffffff",true,true));
print("sampler_parent_not",od_sampler_decide(
    parent_cfg.clone(),
    "00000000000000010000000000000000",true,false));
print("sampler_parent_root_ratio0",od_sampler_decide(
    parent_cfg.clone(),
    "00000000000000010000000000000000",false,false));
let sampled_count:long long=0;
for i in range(0,1000) {
    let trace_id=String();
    let hi=i*2654435761%4294967296;
    let hi_text=pyi_hex_text(
        (unsigned long long)hi,8);
    trace_id.append_owned(move hi_text);
    trace_id.append("000000000000000000000001");
    if od_ratio_sampled_ppm(trace_id.to_string(),
                            250000) {
        sampled_count=sampled_count+1;
    }
}
print("sampler_count_1000",sampled_count);
// env
let endpoint=od_otlp_signal_endpoint(
    "http://localhost:4318/","","traces");
print("env_endpoint_generic",endpoint.to_string());
let endpoint2=od_otlp_signal_endpoint(
    "http://localhost:4318",
    "http://collector:4318/custom","traces");
print("env_endpoint_specific",endpoint2.to_string());
let pairs=od_parse_env_pairs(
    "api-key=abc%20def,service.name=demo");
let pair_list=pairs.take();
print("env_pairs",pair_list.length(),
      pair_list.at(0).key,pair_list.at(0).value,
      pair_list.at(1).value);
print("env_pairs_bad",
      is_err_pairs(od_parse_env_pairs("noequals")));
// OTLP spans
let resource=Vector<TraceAttr>();
resource.push(trace_string("service.name","demo"));
resource.push(trace_int("instance",3));
let span=OdSpan("4bf92f3577b34da6a3ce929d0e0e4736",
                "00f067aa0ba902b7","GET /demo");
span.kind=2;
span.start_ns=1700000000000000000;
span.end_ns=1700000000500000000;
span.attrs.push(trace_string("http.method","GET"));
span.attrs.push(trace_int("http.status_code",200));
span.attrs.push(trace_float("ratio",0.5));
span.attrs.push(trace_bool("cached",true));
let event=OdSpanEvent(1700000000100000000,"exception");
event.attrs.push(trace_string("exception.type","E"));
span.events.push(move event);
let link=OdSpanLink("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                    "bbbbbbbbbbbbbbbb");
span.links.push(move link);
span.status_code=2;
span.status_message="boom";
span.has_remote_parent=true;
span.remote_parent=true;
let spans=Vector<OdSpan>();
spans.push(move span);
let traces_json=od_otlp_traces_json(resource.clone(),
    "demo-scope","1.2.3",move spans);
let traces_text=traces_json.take();
print("otlp_traces",traces_text.to_string());
let bad_span=OdSpan("xyz","00f067aa0ba902b7","bad");
print("otlp_span_invalid",is_err_string(bad_span.encode_json()));
// OTLP metrics
let gauge=OdMetric("temperature",0);
gauge.unit="Cel";
let gauge_point=OdNumberPoint(1700000000000000000);
gauge_point.is_double=true;
gauge_point.double_value=21.5;
gauge.number_points.push(move gauge_point);
let sum_metric=OdMetric("requests",1);
sum_metric.monotonic=true;
sum_metric.description="total requests";
let sum_point=OdNumberPoint(1700000000000000000);
sum_point.start_ns=1699999900000000000;
sum_point.int_value=42;
sum_point.attrs.push(trace_string("method","GET"));
sum_metric.number_points.push(move sum_point);
let histogram=OdMetric("latency",2);
let hist_point=OdHistogramPoint(1700000000000000000);
hist_point.count=10;
hist_point.sum=1.25;
hist_point.has_sum=true;
hist_point.bucket_counts.push(2);
hist_point.bucket_counts.push(5);
hist_point.bucket_counts.push(3);
hist_point.bounds.push(0.1);
hist_point.bounds.push(0.5);
hist_point.min_value=0.01;
hist_point.max_value=0.9;
hist_point.has_min_max=true;
histogram.histogram_points.push(move hist_point);
let metrics=Vector<OdMetric>();
metrics.push(move gauge);
metrics.push(move sum_metric);
metrics.push(move histogram);
let metrics_json=od_otlp_metrics_json(
    resource.clone(),"demo-scope","",move metrics);
let metrics_text=metrics_json.take();
print("otlp_metrics",metrics_text.to_string());
let bad_hist=OdMetric("bad",2);
let bad_point=OdHistogramPoint(1000);
bad_point.count=99;
bad_point.bucket_counts.push(1);
bad_point.bucket_counts.push(1);
bad_point.bounds.push(0.5);
bad_hist.histogram_points.push(move bad_point);
print("otlp_histogram_count_mismatch",
      is_err_string(bad_hist.encode_json()));
let bad_bounds=OdMetric("bad2",2);
let bad_bounds_point=OdHistogramPoint(1000);
bad_bounds_point.count=3;
bad_bounds_point.bucket_counts.push(1);
bad_bounds_point.bucket_counts.push(1);
bad_bounds_point.bucket_counts.push(1);
bad_bounds_point.bounds.push(0.5);
bad_bounds_point.bounds.push(0.5);
bad_bounds.histogram_points.push(move bad_bounds_point);
print("otlp_histogram_bounds",
      is_err_string(bad_bounds.encode_json()));
// OTLP logs
let record=OdLogRecord(1700000000000000000,
                       "hello \"world\"");
record.severity_number=17;
record.attrs.push(trace_string("logger","demo"));
record.trace_id="4bf92f3577b34da6a3ce929d0e0e4736";
record.span_id="00f067aa0ba902b7";
record.flags=1;
let records=Vector<OdLogRecord>();
records.push(move record);
let logs_json=od_otlp_logs_json(resource.clone(),
    "demo-scope","",move records);
let logs_text=logs_json.take();
print("otlp_logs",logs_text.to_string());
print("severity_name",od_severity_name(9),
      od_severity_name(21),od_severity_number("WARN"));
let bad_record=OdLogRecord(1000,"x");
bad_record.severity_number=25;
print("otlp_log_invalid",
      is_err_string(bad_record.encode_json()));
// partial success
let partial=od_parse_partial_success(String.from(
    "{\"partialSuccess\":{\"rejectedSpans\":\"2\",\"errorMessage\":\"bad \\\"span\\\"\"}}"),
    "traces");
print("partial_traces",partial.found,partial.rejected,
      partial.error_message.to_string());
let partial_metrics=od_parse_partial_success(
    String.from(
    "{\"partialSuccess\":{\"rejectedDataPoints\":\"5\"}}"),
    "metrics");
print("partial_metrics",partial_metrics.found,
      partial_metrics.rejected);
let partial_none=od_parse_partial_success(
    String.from("{}"),"logs");
print("partial_none",partial_none.found,
      partial_none.rejected);
print("err_name_4202",od_err_name(4202));
'''

LOOPBACK_PROG = r'''
import "std/grpc_depth.nx";
import "std:nx/sys";
class DepthService extends GrpcService {
    public constructor() {super();}
    public override function handle(call:GrpcCall)
            :GrpcResult {
        let metadata_check=gd_validate_metadata(
            call.metadata.clone(),false);
        if metadata_check.is_err() {
            return GrpcResult.error(3,
                "invalid metadata");
        }
        let path=call.path.clone();
        if path.equals_text(
                "/grpc.health.v1.Health/Check") {
            let request=gd_health_parse_request(
                call.messages.at(0));
            if request.is_err() {
                return GrpcResult.error(3,
                    "bad health request");
            }
            let service=request.take();
            let status=1;
            if service.length()>0
                    && !service.equals_text("demo") {
                status=3;
            }
            return GrpcResult.single(
                gd_health_check_response(status));
        }
        if path.equals_text("/demo.v1.People/Get") {
            let token=call.metadata_get("x-token");
            if !token.equals_text("secret") {
                let details=GdStatusDetails(16,
                    String.from("missing token"));
                details.details.push(PdAny(String.from(
                    "type.googleapis.com/google.rpc.ErrorInfo"),
                    String.from("demo")));
                let result=GrpcResult.error(16,
                    "missing token");
                let trailer=details.trailer_value();
                if trailer.is_ok() {
                    result.metadata.add_owned(
                        String.from(
                            "grpc-status-details-bin"),
                        trailer.take());
                }
                return move result;
            }
            let result=GrpcResult.ok();
            result.messages.add(call.messages.at(0));
            result.metadata.add("x-echo","yes");
            return move result;
        }
        if path.equals_text("/demo.v1.People/Watch") {
            let result=GrpcResult.ok();
            for i in range(0,3) {
                let message=String.from("person-");
                message.append_i64(i);
                result.messages.add(move message);
            }
            return move result;
        }
        if path.equals_text("/demo.v1.People/Collect") {
            let total:long long=0;
            for i in range(0,call.messages.length()) {
                let message=call.messages.at(i);
                total=total+message.length();
            }
            let reply=String.from("bytes:");
            reply.append_i64(total);
            return GrpcResult.single(move reply);
        }
        return GrpcResult.error(12,"unknown method");
    }
}
let args=sys_argv();
let mode=args.remove(1);
let port_text=args.remove(1);
let port=h2_parse_uint(move port_text);
if mode.equals_text("server") {
    let server=GrpcServer<DepthService>(DepthService());
    print(server.serve("127.0.0.1",port,1,0));
}else {
    let connected=grpc_connect("127.0.0.1",port,5000);
    print("connect",connected.is_ok());
    let client=connected.take();
    let health=client.unary(
        "/grpc.health.v1.Health/Check",
        gd_health_check_request(String.from("demo")),
        H2HeaderList());
    let health_result=health.take();
    let health_status=gd_health_parse_response(
        health_result.messages.at(0));
    print("health",health_result.status,
          health_status.unwrap());
    let health_unknown=client.unary(
        "/grpc.health.v1.Health/Check",
        gd_health_check_request(String.from("nope")),
        H2HeaderList());
    let health_unknown_result=health_unknown.take();
    let health_unknown_status=gd_health_parse_response(
        health_unknown_result.messages.at(0));
    print("health_unknown",
          health_unknown_status.unwrap());
    let metadata=H2HeaderList();
    metadata.add("x-token","secret");
    metadata.add_owned(String.from("grpc-timeout"),
                       grpc_timeout_header(5000));
    let get_result_r=client.unary("/demo.v1.People/Get",
        String.from("alice"),metadata.clone());
    let get_result=get_result_r.take();
    let get_message=get_result.messages.at(0);
    let echo_meta=get_result.metadata.get("x-echo");
    print("get",get_result.status,
          get_message.to_string(),echo_meta.to_string());
    let denied_r=client.unary("/demo.v1.People/Get",
        String.from("alice"),H2HeaderList());
    let denied=denied_r.take();
    let denied_details_text=denied.metadata.get(
        "grpc-status-details-bin");
    let denied_details=GdStatusDetails.from_trailer_value(
        denied_details_text.clone());
    let denied_details_value=denied_details.take();
    print("denied",denied.status,
          denied.message.to_string(),
          denied_details_value.code,
          denied_details_value.details.length());
    let watch_r=client.unary("/demo.v1.People/Watch",
        String.from("go"),H2HeaderList());
    let watch=watch_r.take();
    let watch_last=watch.messages.at(2);
    print("watch",watch.status,watch.messages.length(),
          watch_last.to_string());
    let collect_messages=GrpcMessages();
    collect_messages.add(String.from("a"));
    collect_messages.add(String.from("bb"));
    collect_messages.add(String.from("ccc"));
    let collect_r=client.call("/demo.v1.People/Collect",
        move collect_messages,H2HeaderList());
    let collect=collect_r.take();
    let collect_message=collect.messages.at(0);
    print("collect",collect.status,
          collect_message.to_string());
    let unknown_r=client.unary("/demo.v1.People/Nope",
        String.from("x"),H2HeaderList());
    let unknown=unknown_r.take();
    print("unknown",unknown.status);
    client.close();
}
'''

OTLP_LOOPBACK = r'''
import "std/otel_otlp.nx";
import "std:nx/http_client";
import "std:nx/sys";
let args=sys_argv();
let base=args.remove(1);
let resource=Vector<TraceAttr>();
resource.push(trace_string("service.name","demo"));
let span=OdSpan("4bf92f3577b34da6a3ce929d0e0e4736",
                "00f067aa0ba902b7","loopback");
span.start_ns=1700000000000000000;
span.end_ns=1700000001000000000;
let spans=Vector<OdSpan>();
spans.push(move span);
let traces=od_otlp_traces_json(resource.clone(),
    "scope","",move spans);
let metric=OdMetric("requests",1);
metric.monotonic=true;
let point=OdNumberPoint(1700000000000000000);
point.int_value=7;
metric.number_points.push(move point);
let metrics=Vector<OdMetric>();
metrics.push(move metric);
let metrics_json=od_otlp_metrics_json(
    resource.clone(),"scope","",move metrics);
let record=OdLogRecord(1700000000000000000,"loopback");
let records=Vector<OdLogRecord>();
records.push(move record);
let logs_json=od_otlp_logs_json(resource.clone(),
    "scope","",move records);
let bodies=Vector<String>();
bodies.push(traces.take());
bodies.push(metrics_json.take());
bodies.push(logs_json.take());
let paths=Vector<string>();
paths.push("/v1/traces");
paths.push("/v1/metrics");
paths.push("/v1/logs");
let signals=Vector<string>();
signals.push("traces");
signals.push("metrics");
signals.push("logs");
for i in range(0,3) {
    let url=base.clone();
    url.append(paths.at(i));
    let headers=PyHeaders();
    headers.add("Content-Type","application/json");
    let body=bodies.remove(0);
    let response_r=http_client_request("POST",
        url.to_string(),move body,move headers,5000);
    if response_r.is_err() {
        print(signals.at(i),"err",
              response_r.unwrap_err());
        continue;
    }
    let response=response_r.take();
    let partial=od_parse_partial_success(
        response.body.clone(),signals.at(i));
    print(signals.at(i),response.status,
          partial.found,partial.rejected);
}
'''

GEN_MAIN = r'''
let p=Person();
p.name.append("alice");
p.age=30;
p.samples.push(1); p.samples.push(-2);
p.scores.push(7); p.scores.push(8);
p.nickname.append("al"); p.has_nickname=true;
p.inner.note.append("hi"); p.inner.count=3;
p.has_inner=true;
p.color=1;
p.quotas.put_s_varint(String.from("b"),2);
p.quotas.put_s_varint(String.from("a"),1);
p.labels.put_i_len(-5,String.from("neg"));
p.set_email(String.from("a@example.com"));
let enc=p.encode();
let hex=pb_hex(enc.clone());
print("generated",hex.to_string());
let back_r=Person.decode(enc.clone());
let back=back_r.take();
print("decoded",back.name.to_string(),back.age,
      back.samples.at(1),back.contact_case,
      back.email.to_string(),back.quotas.length());
// oneof last-one-wins + unknown preservation from
// hand-crafted bytes: email, phone, unknown field 99.
let crafted=pb_from_hex("5201615807fa060761626364656667");
let crafted_r=Person.decode(crafted.clone());
let crafted_value=crafted_r.take();
print("oneof_last_wins",crafted_value.contact_case,
      crafted_value.phone,
      crafted_value.unknown.length());
let crafted_reenc=crafted_value.encode();
let crafted_hex=pb_hex(crafted_reenc.clone());
print("oneof_reencode",crafted_hex.to_string());
// map duplicate key decode: last wins.
let dup_r=Person.decode(pb_from_hex(
    "42050a0161100142050a01611002"));
let dup_value=dup_r.take();
let dup_get=dup_value.quotas.get_s_varint(
    String.from("a"));
print("map_dup",dup_value.quotas.length(),
      dup_get.unwrap());
// setter switches case.
let switched=Person();
switched.set_email(String.from("x@y.z"));
switched.set_phone(12345);
print("setter_switch",switched.contact_case);
let switched_enc=switched.encode();
let switched_hex=pb_hex(switched_enc.clone());
print("setter_encode",switched_hex.to_string());
'''

COMMON_MAIN = r'''
let request=SayRequest();
request.name.append("bob");
request.count=7;
request.samples.push(1);
request.samples.push(-2);
request.tags.push(String.from("x"));
request.tags.push(String.from("yy"));
let enc=request.encode();
let hex=pb_hex(enc.clone());
print("common",hex.to_string());
let back_r=SayRequest.decode(enc.clone());
let back=back_r.take();
print("common_decoded",back.name.to_string(),
      back.count,back.samples.at(1),
      back.tags.length());
'''
