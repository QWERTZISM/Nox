# `std/otel_depth.nx`

Import: `import "std/otel_depth.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 35 top-level, 9 methods.

- `function od_err_name` — `function od_err_name(code:long long):string {`
- `class OdKv` — `class OdKv {`
- `function odi_is_lower_hex` — `function odi_is_lower_hex(b:unsigned char):bool {`
- `function odi_hex_value` — `function odi_hex_value(b:unsigned char):long long {`
- `function odi_valid_id` — `function odi_valid_id(text:string, length:long long):bool {`
- `class OdTraceContext` — `class OdTraceContext {`
- `function od_parse_traceparent_strict` — `function od_parse_traceparent_strict(text:string) :Result<OdTraceContext,int> {`
- `function odi_tracestate_key_char` — `function odi_tracestate_key_char(b:unsigned char):bool {`
- `function od_tracestate_key_valid` — `function od_tracestate_key_valid(key:string):bool {`
- `function od_tracestate_value_valid` — `function od_tracestate_value_valid(value:string):bool {`
- `function odi_trim_ows` — `function odi_trim_ows(text:string):string {`
- `function od_parse_tracestate` — `function od_parse_tracestate(text:string) :Result<Vector<OdKv>,int> {`
- `function od_tracestate_encode` — `function od_tracestate_encode(members:Vector<OdKv>) :String {`
- `function od_tracestate_get` — `function od_tracestate_get(members:Vector<OdKv>, key:string):Option<string> {`
- `function od_tracestate_set` — `function od_tracestate_set(members:Vector<OdKv>, key:string,value:string) :Result<Vector<OdKv>,int> {`
- `function od_tracestate_delete` — `function od_tracestate_delete(members:Vector<OdKv>, key:string) :Vector<OdKv> {`
- `class OdBaggageMember` — `class OdBaggageMember {`
- `function odi_token_valid` — `function odi_token_valid(text:string):bool {`
- `function odi_percent_decode_strict` — `function odi_percent_decode_strict(text:string) :Result<String,int> {`
- `function odi_percent_encode_baggage` — `function odi_percent_encode_baggage(text:string) :String {`
- `function od_parse_baggage_strict` — `function od_parse_baggage_strict(text:string) :Result<Vector<OdBaggageMember>,int> {`
- `function od_baggage_encode` — `function od_baggage_encode( members:Vector<OdBaggageMember>):String {`
- `function od_sampler_always_on` — `function od_sampler_always_on():long long {return 0;}`
- `function od_sampler_always_off` — `function od_sampler_always_off():long long {return 1;}`
- `function od_sampler_trace_id_ratio` — `function od_sampler_trace_id_ratio():long long {`
- `function od_sampler_parent_based_always_on` — `function od_sampler_parent_based_always_on() :long long {return 3;}`
- `function od_sampler_parent_based_always_off` — `function od_sampler_parent_based_always_off() :long long {return 4;}`
- `function od_sampler_parent_based_ratio` — `function od_sampler_parent_based_ratio():long long {`
- `function od_sampler_name` — `function od_sampler_name(kind:long long):string {`
- `class OdSamplerConfig` — `class OdSamplerConfig {`
- `function od_parse_sampler_config` — `function od_parse_sampler_config(name:string, arg_text:string):Result<OdSamplerConfig,int> {`
- `function od_ratio_sampled_ppm` — `function od_ratio_sampled_ppm(trace_id:string, ppm:long long):bool {`
- `function od_sampler_decide` — `function od_sampler_decide(config:OdSamplerConfig, trace_id:string,has_parent:bool, parent_sampled:bool):bool {`
- `function od_otlp_signal_endpoint` — `function od_otlp_signal_endpoint(generic:string, specific:string,signal:string):String {`
- `function od_parse_env_pairs` — `function od_parse_env_pairs(text:string) :Result<Vector<OdKv>,int> {`

## Methods

- `clone():OdKv`
- `clone():OdTraceContext`
- `sampled():bool`
- `reserved_flag_bits():long long`
- `is_valid():bool`
- `traceparent():String`
- `clone():OdBaggageMember`
- `clone():OdSamplerConfig`
- `description():String`
