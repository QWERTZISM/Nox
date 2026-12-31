# `std/otel_otlp.nx`

Import: `import "std/otel_otlp.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 23 top-level, 18 methods.

- `function od_any_value_json` — `function od_any_value_json(attr:TraceAttr):String {`
- `function odi_double_json` — `function odi_double_json(value:double):String {`
- `function od_attrs_json` — `function od_attrs_json(attrs:Vector<TraceAttr>) :String {`
- `class OdSpanEvent` — `class OdSpanEvent {`
- `class OdSpanLink` — `class OdSpanLink {`
- `class OdSpan` — `class OdSpan {`
- `function od_otlp_traces_json` — `function od_otlp_traces_json( resource_attrs:Vector<TraceAttr>, scope_name:string,scope_version:string, spans:Vector<OdSpan>):Result<String,int> {`
- `function od_metric_gauge` — `function od_metric_gauge():long long {return 0;}`
- `function od_metric_sum` — `function od_metric_sum():long long {return 1;}`
- `function od_metric_histogram` — `function od_metric_histogram():long long {return 2;}`
- `function od_temporality_delta` — `function od_temporality_delta():long long {return 1;}`
- `function od_temporality_cumulative` — `function od_temporality_cumulative():long long {`
- `class OdNumberPoint` — `class OdNumberPoint {`
- `class OdHistogramPoint` — `class OdHistogramPoint {`
- `class OdMetric` — `class OdMetric {`
- `function od_otlp_metrics_json` — `function od_otlp_metrics_json( resource_attrs:Vector<TraceAttr>, scope_name:string,scope_version:string, metrics:Vector<OdMetric>):Result<String,int> {`
- `function od_severity_name` — `function od_severity_name(number:long long):string {`
- `function od_severity_number` — `function od_severity_number(name:string):long long {`
- `class OdLogRecord` — `class OdLogRecord {`
- `function od_otlp_logs_json` — `function od_otlp_logs_json( resource_attrs:Vector<TraceAttr>, scope_name:string,scope_version:string, records:Vector<OdLogRecord>) :Result<String,int> {`
- `class OdPartialSuccess` — `class OdPartialSuccess {`
- `function odi_scan_json_string` — `function odi_scan_json_string(body:String, key:string):Option<String> {`
- `function od_parse_partial_success` — `function od_parse_partial_success(body:String, signal:string):OdPartialSuccess {`

## Methods

- `clone():OdSpanEvent`
- `clone():OdSpanLink`
- `clone():OdSpan`
- `valid():bool`
- `flags():long long`
- `encode_json() :Result<String,int>`
- `clone():OdNumberPoint`
- `encode_json():String`
- `clone():OdHistogramPoint`
- `valid():bool`
- `encode_json():String`
- `clone():OdMetric`
- `valid():bool`
- `encode_json() :Result<String,int>`
- `clone():OdLogRecord`
- `valid():bool`
- `encode_json() :Result<String,int>`
- `clone():OdPartialSuccess`
