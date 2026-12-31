# `std/trace_propagation.nx`

Import: `import "std/trace_propagation.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 27 top-level, 11 methods.

- `class TraceAttr` — `class TraceAttr {`
- `function trace_string` — `function trace_string(key:string,value:string):TraceAttr {`
- `function trace_int` — `function trace_int(key:string,value:long long):TraceAttr {`
- `function trace_float` — `function trace_float(key:string,value:double):TraceAttr {`
- `function trace_bool` — `function trace_bool(key:string,value:bool):TraceAttr {`
- `function trace_string_array` — `function trace_string_array(key:string, values:Vector<string>):TraceAttr {`
- `function trace_no_attrs` — `function trace_no_attrs():Vector<TraceAttr> {`
- `function tracei_attrs_encode` — `function tracei_attrs_encode(attrs:Vector<TraceAttr>):string {`
- `function tracei_attrs_decode` — `function tracei_attrs_decode(encoded:string):Vector<TraceAttr> {`
- `class TraceiAttrResult` — `class TraceiAttrResult {`
- `function tracei_attrs_set` — `function tracei_attrs_set(encoded:string,attr:TraceAttr, limit:long long):TraceiAttrResult {`
- `class TraceSpanContext` — `class TraceSpanContext {`
- `function trace_invalid_context` — `function trace_invalid_context():TraceSpanContext {`
- `function trace_valid_id` — `function trace_valid_id(text:string, expected:long long):bool {`
- `function trace_format_traceparent` — `function trace_format_traceparent( context:TraceSpanContext):String {`
- `function trace_parse_traceparent` — `function trace_parse_traceparent( text:string):Result<TraceSpanContext,int> {`
- `function trace_valid_tracestate` — `function trace_valid_tracestate(text:string):bool {`
- `class TraceBaggage` — `class TraceBaggage {`
- `function tracei_baggage_pairs` — `function tracei_baggage_pairs(encoded:string):Vector<string> {`
- `function tracei_baggage_join` — `function tracei_baggage_join(pairs:Vector<string>):string {`
- `function tracei_percent_encode` — `function tracei_percent_encode(text:string):String {`
- `function tracei_percent_decode` — `function tracei_percent_decode(text:string):String {`
- `function trace_parse_baggage` — `function trace_parse_baggage( text:string):Result<TraceBaggage,int> {`
- `class TraceCarrier` — `class TraceCarrier {`
- `class TraceExtracted` — `class TraceExtracted {`
- `function trace_inject` — `function trace_inject(context:TraceSpanContext, baggage:TraceBaggage):TraceCarrier {`
- `function trace_extract` — `function trace_extract( carrier:TraceCarrier):Result<TraceExtracted,int> {`

## Methods

- `clone():TraceAttr`
- `clone():TraceSpanContext`
- `is_valid():bool`
- `sampled():bool`
- `traceparent():String`
- `clone():TraceBaggage`
- `get(key:string):Option<String>`
- `set(key:string, value:string):TraceBaggage`
- `remove(key:string):TraceBaggage`
- `header_text():String`
- `clone():TraceCarrier`
