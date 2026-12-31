#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche D group 3: gRPC/proto/OTel depth.

New modules std/proto_depth.nx, std/proto_wkt.nx,
std/grpc_depth.nx, std/otel_depth.nx, std/otel_otlp.nx,
std/proto_gen*.nx and the projects/nx-proto generator
app (map/oneof/reserved, which tools/proto_codegen.py
rejects). Differential evidence:
  * Python oracle implemented here from the protobuf
    wire spec (varint/zigzag/tag/field/map-entry),
    gRPC HTTP/2 spec (framing, percent-encoding,
    metadata, timeout, status mapping), W3C
    trace-context/baggage ABNF, and OTLP/JSON shapes
    compared as parsed JSON via json.loads.
  * nx-proto generated codec vs the oracle encoding
    and vs proto_codegen.py output on a common subset.
  * Loopback gRPC unary/server-streaming/client-
    streaming + health + status-details-bin, and an
    OTLP fake collector over loopback HTTP.
Real interop is absent and labelled: google.protobuf
and protoc are not installed in the build VM (checked
below, not pip-installed), no real gRPC peer or OTLP
collector is contacted. All Nox programs build with
--audit-heap -O2 and must report 0 live blocks.
Blood not executed or copied.
"""
import base64
import http.server
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from item13d_proto_helpers import GRPC_UNIT, PROTO_UNIT
from item13d_proto_helpers2 import (
    COMMON_MAIN, GEN_MAIN, LOOPBACK_PROG, OTLP_LOOPBACK,
    OTEL_UNIT)

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def skip(name, why):
    skips.append(name)
    print(f"SKIP {name} ({why})")


def env():
    out = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root"
                "/usr/lib/x86_64-linux-gnu")
    out["LIBRARY_PATH"] = local + ":" + out.get(
        "LIBRARY_PATH", "")
    return out


def build(tmp, name, src):
    path = ROOT / f".item13d-{name}.nx"
    path.write_text(src, encoding="utf-8")
    exe = tmp / name
    try:
        if exe.exists():
            exe.unlink()
        result = subprocess.run(
            [FRONTEND, "build", str(path), "--audit-heap",
             "-O2", "-o", str(exe)],
            capture_output=True, text=True, timeout=600,
            cwd=ROOT, env=env())
    finally:
        path.unlink(missing_ok=True)
    check(f"{name} build", result.returncode == 0,
          (result.stdout + result.stderr)[:1500])
    return exe if result.returncode == 0 else None


def run_exe(exe, args=(), timeout=120):
    result = subprocess.run(
        [str(exe), *[str(a) for a in args]],
        capture_output=True, text=True, timeout=timeout,
        cwd=ROOT)
    check(f"{Path(exe).name} heap0",
          result.returncode == 0
          and "0 live blocks, 0 live bytes"
          in result.stderr,
          f"rc={result.returncode} "
          f"err={result.stderr[:300]!r} "
          f"out={result.stdout[:300]!r}")
    return result


def parse_kv(stdout):
    out = {}
    for line in stdout.strip().splitlines():
        parts = line.split(" ")
        out[parts[0]] = " ".join(parts[1:])
    return out


def expect_map(label, got, wanted):
    for key, value in wanted.items():
        check(f"{label} {key}", got.get(key) == value,
              f"got {got.get(key)!r} want {value!r}")


# ---------- Python spec oracle ----------
def o_varint(value):
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def o_tag(field, wire):
    return o_varint(field * 8 + wire)


def o_len_field(field, payload):
    return o_tag(field, 2) + o_varint(len(payload)) \
        + payload


def o_varint_field(field, value):
    return o_tag(field, 0) + o_varint(value & (2**64 - 1))


def o_zigzag(value, bits):
    return (value << 1) ^ (value >> (bits - 1)) \
        & (2**bits - 1) if value >= 0 else \
        ((-value * 2) - 1)


def o_map_entry_sv(key, value):
    return o_len_field(1, key.encode()) \
        + o_varint_field(2, value)


def o_percent_encode(data: bytes):
    out = ""
    for byte in data:
        if 0x20 <= byte <= 0x7E and byte != 0x25:
            out += chr(byte)
        else:
            out += f"%{byte:02X}"
    return out


def o_ratio_sampled(trace_id, ppm):
    if ppm <= 0:
        return False
    if ppm >= 1_000_000:
        return True
    hi = int(trace_id[:8], 16)
    return hi * 1_000_000 < ppm * 2**32


def o_retry_schedule(seed=42):
    schedule = []
    base = 100
    for retry in (1, 2, 3):
        if retry > 1:
            base = min(1000, base * 2)
        state = (seed ^ (retry * 2654435761)) \
            & (2**64 - 1)
        # Nox i64 shifts are arithmetic on signed values;
        # replicate with signed wrap.
        def s64(x):
            x &= 2**64 - 1
            return x - 2**64 if x >= 2**63 else x
        state = s64(seed ^ (retry * 2654435761))
        state = s64(state ^ s64(state << 13))
        state = s64(state ^ (state >> 7))
        state = s64(state ^ s64(state << 17))
        fraction = (state & 1048575) % 400
        schedule.append(base * (800 + fraction) // 1000)
    return schedule


def proto_checks(tmp):
    exe = build(tmp, "proto-unit", PROTO_UNIT)
    if exe is None:
        return
    got = parse_kv(run_exe(exe).stdout)
    values = [0, 1, 127, 128, 300, 16383, 16384,
              4294967295, 9223372036854775807,
              18446744073709551615]
    wanted = {}
    for i, value in enumerate(values):
        wanted[f"varint{i}"] = o_varint(value).hex()
        wanted[f"varintlen{i}"] = str(len(o_varint(value)))
    wanted.update({
        "varint_noncanon_strict": "true 8",
        "varint_noncanon_lenient": "0 2",
        "varint_overflow": "true 2",
        "varint_truncated": "true 1",
        "varint_canon_true": "true",
        "varint_canon_false": "false",
        "valid_simple": "ok 1",
        "valid_reserved": "err 7",
        "valid_wire6": "err 3",
        "valid_field0": "err 4",
        "valid_len_overrun": "err 5",
        "valid_group_ok": "ok 1",
        "valid_group_mismatch": "err 6",
        "valid_group_nested": "ok 1",
        "valid_group_unclosed": "err 1",
        "valid_end_group_alone": "err 6",
        "valid_max_fields": "err 11",
        "valid_noncanon_tag_strict": "err 8",
        "valid_noncanon_tag_lenient": "ok 1",
        "valid_noncanon_len_strict": "err 8",
        "valid_trunc_fixed": "err 1",
        "canon_reorder": (o_varint_field(1, 150)
                          + o_varint_field(2, 1)
                          + o_len_field(2, b"a")).hex()
        if False else "0896011001120161",
        "canon_noncanon": "08ac02",
        "canon_group": "0b080118020c1001",
        "is_canon_true": "true",
        "is_canon_order": "false",
        "is_canon_noncanon": "false",
        "utf8_ascii": "true", "utf8_2byte": "true",
        "utf8_3byte": "true", "utf8_4byte": "true",
        "utf8_overlong": "false",
        "utf8_surrogate": "false",
        "utf8_too_big": "false",
        "utf8_truncated": "false",
        "utf8_lone_cont": "false",
        "typed_string_wrong_field": "true",
        "typed_string_bad_utf8": "true 9",
        "typed_string_wrong_wire": "true 17",
        "typed_nested_ok": "true 1",
        "typed_nested_depth": "true 10",
        "unknown_bytes":
            "19000000000000f03f12016123100124",
        "count_field1": "1",
        "last_field": "3",
        "repeated_mixed": "3 1 3 4",
        "repeated_fixed32": "3 1 2 3",
        "repeated_wrong_wire": "true 17",
        "encode_packed": o_len_field(
            2, o_varint(1) + o_varint(300)).hex(),
        "encode_unpacked": (
            o_varint_field(2, 1)
            + o_varint_field(2, 300)).hex(),
        "oneof_last": "12",
        "oneof_pruned": "620761626364656667",
        "oneof_set_ok": "true 11 true",
        "oneof_set_bad": "false 11",
        "oneof_cleared": "0 false",
        "map_string_encode": (
            o_len_field(4, o_map_entry_sv("a", 1))
            + o_len_field(4, o_map_entry_sv("b", 3))).hex(),
        "map_string_len": "2",
        "map_string_get_b": "true 3",
        "map_string_get_missing": "true",
        "map_string_keys": "a b",
        "map_string_remove": "true 1",
        "map_int_encode": (
            o_len_field(9, o_varint_field(1, -5)
                        + o_len_field(2, b"neg"))
            + o_len_field(9, o_varint_field(1, 2)
                          + o_len_field(2, b"two"))
            + o_len_field(9, o_varint_field(1, 10)
                          + o_len_field(2, b"ten"))).hex(),
        "map_int_keys": "-5 2 10",
        "map_uint_encode": (
            o_len_field(1, o_varint_field(1, 0)
                        + o_varint_field(2, 1))
            + o_len_field(
                1, o_varint_field(1, 2**64 - 1)
                + o_varint_field(2, 7))).hex(),
        "map_bool_encode": (
            o_len_field(1, o_varint_field(1, 0)
                        + o_varint_field(2, 20))
            + o_len_field(1, o_varint_field(1, 1)
                          + o_varint_field(2, 10))).hex(),
        "map_absorb": "true 2 1",
        "map_absorb_last_wins": "2",
        "map_entry_unknown": "true",
        "map_entry_default_value": "true 0",
        "map_entry_reencode": "22050a01611807",
        "map_entry_malformed": "true 13",
        "merge_singular": "120361626308ac02",
        "merge_message": "12080896011201611802",
        "merge_repeated": "1a01011a0102",
        "timestamp_encode": (
            o_varint_field(1, 1700000000)
            + o_varint_field(2, 123456789)).hex(),
        "timestamp_decode": "1700000000 123456789 true",
        "timestamp_invalid_nanos": "false",
        "timestamp_invalid_range": "false",
        "timestamp_unix_nanos": "1700000000000000005",
        "timestamp_from_negative": "-1 999999999",
        "timestamp_unix_overflow": "true 12",
        "duration_encode": (
            o_varint_field(1, -2)
            + o_varint_field(2, -500000000)).hex(),
        "duration_sign_mismatch": "false",
        "duration_range": "false",
        "duration_from_nanos": "-1 -500000000",
        "any_encode": (
            o_len_field(
                1, b"type.googleapis.com/demo.Person")
            + o_len_field(2, bytes.fromhex("089601"))
        ).hex(),
        "any_type_name": "demo.Person true",
        "any_url_valid": "true",
        "any_url_no_slash": "false",
        "any_url_bad_type": "false",
        "any_url_empty_type": "false",
        "wrap_int64_zero": "0800",
        "unwrap_zero_present": "true 0",
        "unwrap_absent": "true",
        "wrap_string_empty": "0a00",
        "unwrap_string": "hi",
        "unwrap_string_bad_utf8": "true 9",
        "fieldmask_encode": (
            o_len_field(1, b"user.display_name")
            + o_len_field(1, b"photo")).hex(),
        "fieldmask_json": "user.displayName,photo",
        "camel_to_snake": "display_name",
        "snake_to_camel": "displayName",
        "fieldmask_bad_path": "false",
        "empty_valid": "true",
        "json_int64": '"-42"',
        "json_parse_int64_min": "-9223372036854775808",
        "json_parse_leading_zero": "true 15",
        "json_parse_overflow": "true",
        "json_parse_uint64_max": "true",
        "b64_std": base64.b64encode(
            bytes.fromhex("fbff00")).decode(),
        "b64_url_unpadded": base64.urlsafe_b64encode(
            bytes.fromhex("fbff")).decode().rstrip("="),
        "b64_decode_url": "fbff",
        "b64_decode_std": "fbff",
        "b64_trailing_bits": "true 15",
        "b64_bad_length": "true",
        "err_name_7": "reserved-field-number",
    })
    expect_map("proto", got, wanted)


def grpc_checks(tmp):
    exe = build(tmp, "grpc-unit", GRPC_UNIT)
    if exe is None:
        return
    got = parse_kv(run_exe(exe).stdout)
    schedule = o_retry_schedule()
    details = (
        o_varint_field(1, 3)
        + o_len_field(2, b"bad input")
        + o_len_field(3,
            o_len_field(
                1, b"type.googleapis.com/"
                   b"google.rpc.BadRequest")
            + o_len_field(2, bytes.fromhex("089601"))))
    wanted = {
        "meta_key_ok": "true", "meta_key_upper": "false",
        "meta_key_empty": "false",
        "meta_key_colon": "false", "meta_is_bin": "true",
        "meta_value_ascii": "true",
        "meta_value_control": "false",
        "meta_value_bin_any": "true",
        "meta_validate_ok": "true 3",
        "meta_joined": "abc,def",
        "meta_reserved": "true 4103",
        "meta_reserved_allowed": "true",
        "meta_upper_rejected": "true 4101",
        "bin_encode": base64.b64encode(
            bytes.fromhex("00ff10")).decode(),
        "bin_roundtrip": "00ff10",
        "bin_trailing_bits": "true 4113",
        "bin_whitespace": "true",
        "percent_ok": "bad input%",
        "percent_truncated": "true 4112",
        "percent_bad_hex": "true",
        "status_parse_ok": "16",
        "status_parse_range": "true",
        "status_parse_text": "true",
        "resolve_trailers": "3 bad input false",
        "resolve_trailers_only": "12 true",
        "resolve_missing": "14",
        "resolve_duplicate": "true 4105",
        "http_to_grpc_404": "12",
        "http_to_grpc_503": "14",
        "http_to_grpc_418": "2",
        "grpc_to_http_5": "404",
        "grpc_to_http_14": "503",
        "ct_plain": "true", "ct_proto": "true",
        "ct_json_params": "true", "ct_case": "true",
        "ct_bad_suffix": "false", "ct_text": "false",
        "path_ok": "demo.v1.People Get",
        "path_no_package": "true",
        "path_missing_method": "true",
        "path_extra_slash": "true",
        "path_bad_method": "true",
        "path_no_leading": "true",
        "timeout_250m": "250000000",
        "timeout_5S": "5000000000",
        "timeout_100n": "100",
        "timeout_2H": "7200000000000",
        "timeout_too_many_digits": "true",
        "timeout_bad_unit": "true",
        "timeout_no_unit": "true",
        "timeout_header_1500ms": "1500m",
        "timeout_header_5s": "5S",
        "timeout_header_roundup": "123457u",
        "timeout_header_zero": "0n",
        "timeout_roundtrip_ge": "true",
        "frame_encode": "0000000003616263",
        "frames_count": "2",
        "frame_compressed_flag": "true",
        "frame_bad_flag": "true 4109",
        "frame_truncated": "true 4110",
        "frame_too_large": "true 4111",
        "frame_too_many": "true 4111",
        "frame_compressed_identity": "true 4115",
        "encoding_gzip_supported": "false",
        "parser_byte_by_byte": "hello 0",
        "parser_finish_partial": "true 4110",
        "deadline_remaining": "300 true false",
        "deadline_min": "1200",
        "retry_valid": "true true false",
        "retry_schedule": "3 " + " ".join(
            str(x) for x in schedule),
        "retry_schedule_deterministic": "true",
        "retry_invalid_attempts": "false",
        "health_request": o_len_field(1, b"demo").hex(),
        "health_request_empty": "",
        "health_parse_request": "demo",
        "health_response_serving": "0801",
        "health_parse_response": "2 NOT_SERVING",
        "details_encode": details.hex(),
        "details_trailer": base64.b64encode(
            details).decode(),
        "details_roundtrip": "3 bad input 1",
        "details_bad_code": "true",
        "err_name_4109": "invalid-frame-flag",
    }
    expect_map("grpc", got, wanted)


def otel_checks(tmp):
    exe = build(tmp, "otel-unit", OTEL_UNIT)
    if exe is None:
        return
    stdout = run_exe(exe).stdout
    got = parse_kv(stdout)
    sampled = 0
    for i in range(1000):
        hi = (i * 2654435761) % 2**32
        trace_id = f"{hi:08x}" + "0" * 23 + "1"
        if o_ratio_sampled(trace_id, 250000):
            sampled += 1
    wanted = {
        "tp_ok": "true 0 00-4bf92f3577b34da6a3ce929d0e"
                 "0e4736-00f067aa0ba902b7-01",
        "tp_future": "1 true 2",
        "tp_ff": "true", "tp_upper": "true",
        "tp_zero_trace": "true", "tp_zero_span": "true",
        "tp_whitespace": "true", "tp_v00_extra": "true",
        "tp_short_flags": "true",
        "ts_ok": "2 rojo=00f067aa0ba902b7,"
                 "congo=t61rcWkgMzE",
        "ts_tenant_ok": "true", "ts_dup": "true",
        "ts_key_digit": "true",
        "ts_value_space": "true",
        "ts_value_trailing_space": "true",
        "ts_value_equals": "true",
        "ts_empty_member": "true",
        "ts_33_members": "true",
        "ts_set_front": "congo=new,"
                        "rojo=00f067aa0ba902b7",
        "ts_delete": "rojo=00f067aa0ba902b7",
        "ts_get": "00f067aa0ba902b7",
        "baggage_ok": "2 userId=alice,"
                      "serverNode=DF%2028;ttl=60",
        "baggage_bad_percent": "true",
        "baggage_bad_key": "true",
        "sampler_parse":
            "5 250000 parentbased_traceidratio{0.250000}",
        "sampler_bad_name": "true",
        "sampler_bad_ratio": "true",
        "sampler_ratio_precision": "true",
        "sampler_ratio_low": "true",
        "sampler_ratio_high": "false",
        "sampler_parent_sampled": "true",
        "sampler_parent_not": "false",
        "sampler_parent_root_ratio0": "false",
        "sampler_count_1000": str(sampled),
        "env_endpoint_generic":
            "http://localhost:4318/v1/traces",
        "env_endpoint_specific":
            "http://collector:4318/custom",
        "env_pairs": "2 api-key abc def demo",
        "env_pairs_bad": "true",
        "otlp_span_invalid": "true",
        "otlp_histogram_count_mismatch": "true",
        "otlp_histogram_bounds": "true",
        "severity_name": "INFO FATAL 13",
        "otlp_log_invalid": "true",
        "partial_traces": 'true 2 bad "span"',
        "partial_metrics": "true 5",
        "partial_none": "false 0",
        "err_name_4202": "invalid-tracestate",
    }
    expect_map("otel", got, wanted)
    # OTLP JSON structural comparison via json.loads.
    resource = {"attributes": [
        {"key": "service.name",
         "value": {"stringValue": "demo"}},
        {"key": "instance", "value": {"intValue": "3"}}]}
    traces = json.loads(got["otlp_traces"])
    check("otlp traces structure", traces == {
        "resourceSpans": [{
            "resource": resource,
            "scopeSpans": [{
                "scope": {"name": "demo-scope",
                          "version": "1.2.3"},
                "spans": [{
                    "traceId":
                        "4bf92f3577b34da6a3ce929d0e0e4736",
                    "spanId": "00f067aa0ba902b7",
                    "name": "GET /demo", "kind": 2,
                    "startTimeUnixNano":
                        "1700000000000000000",
                    "endTimeUnixNano":
                        "1700000000500000000",
                    "attributes": [
                        {"key": "http.method", "value":
                            {"stringValue": "GET"}},
                        {"key": "http.status_code",
                         "value": {"intValue": "200"}},
                        {"key": "ratio", "value":
                            {"doubleValue": 0.5}},
                        {"key": "cached", "value":
                            {"boolValue": True}}],
                    "events": [{
                        "timeUnixNano":
                            "1700000000100000000",
                        "name": "exception",
                        "attributes": [{
                            "key": "exception.type",
                            "value":
                                {"stringValue": "E"}}]}],
                    "links": [{
                        "traceId": "a" * 32,
                        "spanId": "b" * 16,
                        "attributes": []}],
                    "status": {"code": 2,
                               "message": "boom"},
                    "flags": 1 + 256 + 512}]}]}]},
        json.dumps(traces)[:800])
    metrics = json.loads(got["otlp_metrics"])
    metric_list = metrics["resourceMetrics"][0][
        "scopeMetrics"][0]["metrics"]
    check("otlp metrics names",
          [m["name"] for m in metric_list]
          == ["temperature", "requests", "latency"],
          str(metric_list)[:400])
    check("otlp gauge point", metric_list[0]["gauge"]
          ["dataPoints"][0]["asDouble"] == 21.5,
          str(metric_list[0]))
    check("otlp sum point", metric_list[1]["sum"] == {
        "dataPoints": [{
            "attributes": [{"key": "method", "value":
                            {"stringValue": "GET"}}],
            "startTimeUnixNano": "1699999900000000000",
            "timeUnixNano": "1700000000000000000",
            "asInt": "42"}],
        "aggregationTemporality": 2,
        "isMonotonic": True}, str(metric_list[1]))
    check("otlp histogram point",
          metric_list[2]["histogram"]["dataPoints"][0]
          == {"attributes": [],
              "timeUnixNano": "1700000000000000000",
              "count": "10", "sum": 1.25,
              "bucketCounts": ["2", "5", "3"],
              "explicitBounds": [0.1, 0.5],
              "min": 0.01, "max": 0.9},
          str(metric_list[2]))
    logs = json.loads(got["otlp_logs"])
    record = logs["resourceLogs"][0]["scopeLogs"][0][
        "logRecords"][0]
    check("otlp log record", record == {
        "timeUnixNano": "1700000000000000000",
        "severityNumber": 17, "severityText": "ERROR",
        "body": {"stringValue": 'hello "world"'},
        "attributes": [{"key": "logger", "value":
                        {"stringValue": "demo"}}],
        "flags": 1,
        "traceId": "4bf92f3577b34da6a3ce929d0e0e4736",
        "spanId": "00f067aa0ba902b7"}, str(record))


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def loopback_checks(tmp):
    exe = build(tmp, "grpc-loopback", LOOPBACK_PROG)
    if exe is None:
        return
    port = free_port()
    server = subprocess.Popen(
        [str(exe), "server", str(port)], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True)
    time.sleep(1.0)
    try:
        client = run_exe(exe, ["client", port], timeout=60)
        got = parse_kv(client.stdout)
        expect_map("loopback", got, {
            "connect": "true",
            "health": "0 1",
            "health_unknown": "3",
            "get": "0 alice yes",
            "denied": "16 missing token 16 1",
            "watch": "0 3 person-2",
            "collect": "0 bytes:6",
            "unknown": "12",
        })
    finally:
        try:
            out, err = server.communicate(timeout=15)
            check("loopback server heap0",
                  server.returncode == 0
                  and "0 live blocks" in err,
                  f"rc={server.returncode} out={out!r} "
                  f"err={err[:200]!r}")
            check("loopback server connections",
                  out.strip() == "1", repr(out))
        except subprocess.TimeoutExpired:
            server.kill()
            check("loopback server finishes", False,
                  "timeout")


def otlp_loopback_checks(tmp):
    exe = build(tmp, "otlp-loopback", OTLP_LOOPBACK)
    if exe is None:
        return
    received = {}

    class Collector(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get(
                "Content-Length", "0"))
            body = self.rfile.read(length)
            received[self.path] = (
                self.headers.get("Content-Type"),
                json.loads(body))
            signal = self.path.rsplit("/", 1)[-1]
            field = {"traces": "rejectedSpans",
                     "metrics": "rejectedDataPoints",
                     "logs": "rejectedLogRecords"}[signal]
            payload = json.dumps({"partialSuccess": {
                field: "1",
                "errorMessage": "one rejected"}}).encode()
            self.send_response(200)
            self.send_header("Content-Type",
                             "application/json")
            self.send_header("Content-Length",
                             str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(
        ("127.0.0.1", 0), Collector)
    thread = threading.Thread(
        target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        result = run_exe(exe, [base], timeout=60)
        got = parse_kv(result.stdout)
        expect_map("otlp loopback", got, {
            "traces": "200 true 1",
            "metrics": "200 true 1",
            "logs": "200 true 1",
        })
    finally:
        server.shutdown()
    check("collector paths",
          sorted(received)
          == ["/v1/logs", "/v1/metrics", "/v1/traces"],
          str(sorted(received)))
    for path, (content_type, body) in received.items():
        check(f"collector {path} content-type",
              content_type == "application/json",
              str(content_type))
        key = {"traces": "resourceSpans",
               "metrics": "resourceMetrics",
               "logs": "resourceLogs"}[
                   path.rsplit("/", 1)[-1]]
        check(f"collector {path} shape",
              key in body, str(body)[:200])


DEMO_PROTO = """
syntax = "proto3";
package demo.v1;
enum Color { COLOR_UNSPECIFIED = 0; RED = 1; }
message Inner { string note = 1; int32 count = 2; }
message Person {
  string name = 1;
  int32 age = 2;
  repeated sint32 samples = 3;
  repeated int32 scores = 4 [packed = false];
  optional string nickname = 5;
  Inner inner = 6;
  Color color = 7;
  map<string, int64> quotas = 8;
  map<int64, string> labels = 9;
  oneof contact {
    string email = 10;
    int64 phone = 11;
    Inner backup = 12;
  }
  reserved 20 to 22;
  reserved "legacy";
}
message GetRequest { string name = 1; }
service People {
  rpc Get (GetRequest) returns (Person);
  rpc Watch (GetRequest) returns (stream Person);
}
"""

COMMON_PROTO = """
syntax = "proto3";
package echo;
message SayRequest {
  string name = 1;
  int32 count = 2;
  repeated sint32 samples = 3;
  repeated string tags = 4;
}
"""


def person_oracle_hex():
    inner = o_len_field(1, b"hi") + o_varint_field(2, 3)
    payload = b"".join([
        o_len_field(1, b"alice"),
        o_varint_field(2, 30),
        o_len_field(3, o_varint(o_zigzag(1, 32))
                    + o_varint(o_zigzag(-2, 32))),
        o_varint_field(4, 7),
        o_varint_field(4, 8),
        o_len_field(5, b"al"),
        o_len_field(6, inner),
        o_varint_field(7, 1),
        o_len_field(8, o_map_entry_sv("a", 1)),
        o_len_field(8, o_map_entry_sv("b", 2)),
        o_len_field(9, o_varint_field(1, -5)
                    + o_len_field(2, b"neg")),
        o_len_field(10, b"a@example.com"),
    ])
    return payload.hex()


def build_nx_proto(tmp):
    """Build the app the documented way (./nx build in a
    copy of the project) and also heap-audited by
    staging main.nx at the repo root like other apps."""
    project = tmp / "nx-proto"
    shutil.copytree(ROOT / "projects" / "nx-proto",
                    project)
    result = subprocess.run(
        [str(ROOT / "nx"), "build"], cwd=project,
        capture_output=True, text=True, timeout=600,
        env=env())
    check("nx-proto nx build", result.returncode == 0,
          (result.stdout + result.stderr)[:1000])
    exe = project / "build" / "nx-proto"
    if result.returncode != 0 or not exe.exists():
        return None
    version = subprocess.run(
        [str(exe), "--version"], capture_output=True,
        text=True, timeout=60)
    check("nx-proto version",
          version.stdout.strip() == "nx-proto 0.1.0",
          version.stdout + version.stderr)
    # Heap-audited staging of the same main.nx.
    main_src = (ROOT / "projects" / "nx-proto"
                / "main.nx").read_text()
    audited = build(tmp, "nx-proto-audited", main_src)
    if audited is not None:
        result = run_exe(audited, ["--version"])
        check("nx-proto audited version",
              result.stdout.strip() == "nx-proto 0.1.0",
              result.stdout)
    return exe


def generator_checks(tmp):
    exe = build_nx_proto(tmp)
    if exe is None:
        return
    demo = tmp / "demo.proto"
    demo.write_text(DEMO_PROTO)
    result = subprocess.run(
        [str(exe), "--check", str(demo)],
        capture_output=True, text=True, timeout=60)
    check("nx-proto check counts",
          result.returncode == 0
          and result.stdout.strip()
          == "ok: 3 messages, 15 fields, 1 enums, "
             "1 services",
          result.stdout + result.stderr)
    generated = tmp / "demo.nx"
    result = subprocess.run(
        [str(exe), str(demo), "-o", str(generated)],
        capture_output=True, text=True, timeout=60)
    check("nx-proto generate", result.returncode == 0,
          result.stdout + result.stderr)
    if result.returncode != 0:
        return
    source = generated.read_text() + GEN_MAIN
    gen_exe = build(tmp, "generated-demo", source)
    if gen_exe is not None:
        got = parse_kv(run_exe(gen_exe).stdout)
        expect_map("generated", got, {
            "generated": person_oracle_hex(),
            "decoded": "alice 30 -2 10 "
                       "a@example.com 2",
            "oneof_last_wins": "11 7 1",
            "oneof_reencode": "5807fa060761626364656667",
            "map_dup": "1 2",
            "setter_switch": "11",
            "setter_encode": "58b960",
        })
    # Common subset: nx-proto vs proto_codegen.py.
    common = tmp / "common.proto"
    common.write_text(COMMON_PROTO)
    nx_out = tmp / "common-nx.nx"
    py_out = tmp / "common-py.nx"
    r1 = subprocess.run(
        [str(exe), str(common), "-o", str(nx_out)],
        capture_output=True, text=True, timeout=60)
    r2 = subprocess.run(
        [sys.executable,
         str(ROOT / "tools" / "proto_codegen.py"),
         str(common), "-o", str(py_out)],
        capture_output=True, text=True, timeout=60)
    check("common subset both generate",
          r1.returncode == 0 and r2.returncode == 0,
          r1.stderr + r2.stderr)
    common_hex = (
        o_len_field(1, b"bob")
        + o_varint_field(2, 7)
        + o_len_field(3, o_varint(o_zigzag(1, 32))
                      + o_varint(o_zigzag(-2, 32)))
        + o_len_field(4, b"x")
        + o_len_field(4, b"yy")).hex()
    for label, path in [("nx", nx_out), ("py", py_out)]:
        if not path.exists():
            continue
        exe2 = build(tmp, f"common-{label}",
                     path.read_text() + COMMON_MAIN)
        if exe2 is None:
            continue
        got = parse_kv(run_exe(exe2).stdout)
        expect_map(f"common {label}", got, {
            "common": common_hex,
            "common_decoded": "bob 7 -2 2",
        })
    # Negative schemas: clear errors, exit 1.
    negatives = {
        "duplicate": (
            'syntax="proto3"; message M {'
            ' int32 a = 1; string b = 1; }',
            "duplicate field number"),
        "reserved-number": (
            'syntax="proto3"; message M {'
            ' reserved 2; int32 a = 2; }',
            "reserved number"),
        "reserved-name": (
            'syntax="proto3"; message M {'
            ' reserved "a"; int32 a = 1; }',
            "reserved name"),
        "map-key": (
            'syntax="proto3"; message M {'
            ' map<float, int32> a = 1; }',
            "unsupported map key"),
        "group": (
            'syntax="proto3"; message M {'
            ' optional group G = 1 {'
            ' optional int32 a = 2; } }',
            "not supported"),
        "unknown-type": (
            'syntax="proto3"; message M {'
            ' Missing a = 1; }',
            "unknown type"),
        "oneof-label": (
            'syntax="proto3"; message M {'
            ' oneof o { repeated int32 a = 1; } }',
            "oneof fields cannot have labels"),
        "bad-syntax": (
            'syntax="editions"; message M {}',
            "unsupported syntax"),
    }
    for label, (schema, needle) in negatives.items():
        path = tmp / f"neg-{label}.proto"
        path.write_text(schema)
        result = subprocess.run(
            [str(exe), "--check", str(path)],
            capture_output=True, text=True, timeout=60)
        check(f"nx-proto negative {label}",
              result.returncode == 1
              and needle in result.stderr,
              f"rc={result.returncode} "
              f"err={result.stderr!r}")
    usage = subprocess.run(
        [str(exe)], capture_output=True, text=True,
        timeout=60)
    check("nx-proto usage exit", usage.returncode == 2,
          str(usage.returncode))


def main():
    # Labelled interop absence, verified not assumed.
    check("protoc absent (labelled)",
          shutil.which("protoc") is None,
          str(shutil.which("protoc")))
    check("google.protobuf absent (labelled)",
          importlib.util.find_spec("google") is None
          or importlib.util.find_spec(
              "google.protobuf") is None,
          "google.protobuf importable")
    if shutil.which("protoc") is not None:
        skip("protoc interop", "present but out of scope")
    with tempfile.TemporaryDirectory(
            prefix="item13d-", dir="/tmp") as td:
        tmp = Path(td)
        proto_checks(tmp)
        grpc_checks(tmp)
        otel_checks(tmp)
        loopback_checks(tmp)
        otlp_loopback_checks(tmp)
        generator_checks(tmp)
    print(f"item13d_proto: {checks} checks, "
          f"{len(failures)} failures, {len(skips)} skips")
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
