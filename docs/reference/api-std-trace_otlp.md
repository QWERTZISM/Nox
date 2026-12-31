# `std/trace_otlp.nx`

Import: `import "std/trace_otlp.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 7 methods.

- `function otlpi_attr_value_json` — `function otlpi_attr_value_json(attr:TraceAttr):String {`
- `function otlpi_attrs_json` — `function otlpi_attrs_json(attrs:Vector<TraceAttr>):String {`
- `function otlpi_span_json` — `function otlpi_span_json(span:TraceSpan):String {`
- `function otlp_encode_json` — `function otlp_encode_json(spans:Vector<TraceSpan>):String {`
- `class OtlpExporter` — `class OtlpExporter {`
- `function otlpi_rejected_spans` — `function otlpi_rejected_spans(body:String):long long {`
- `function otlp_flush` — `function otlp_flush(provider:TracerProvider, exporter:OtlpExporter):Result<long long,int> {`
- `function otlp_flush_retry` — `function otlp_flush_retry(provider:TracerProvider, exporter:OtlpExporter,attempts:long long, base_delay_ms:long long):Result<long long,int> {`
- `function otlp_exporter_from_env` — `function otlp_exporter_from_env():OtlpExporter {`
- `class TraceMemoryExporter` — `class TraceMemoryExporter {`

## Methods

- `clone():OtlpExporter`
- `set_header(name:string, value:string):void`
- `traces_url():string`
- `export_spans( spans:Vector<TraceSpan>):Result<long long,int>`
- `export_from( provider:TracerProvider):long long`
- `length():long long`
- `clear():void`
