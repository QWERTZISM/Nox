# `std/nx/der.nx`

Import: `import "std/nx/der.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 38 top-level, 0 methods.

- `class DerNode` — `class DerNode {`
- `function der_parse` — `function der_parse(data:String,offset:long long) :Result<DerNode,int> {`
- `function der_parse_exact` — `function der_parse_exact(data:String):Result<DerNode,int> {`
- `function der_children` — `function der_children(content:String) :Result<Vector<String>,int> {`
- `function der_encode_length` — `function der_encode_length(length:long long):String {`
- `function der_tlv` — `function der_tlv(tag:long long,content:String):String {`
- `function der_sequence` — `function der_sequence(content:String):String {`
- `function der_set` — `function der_set(content:String):String {`
- `function der_octet_string` — `function der_octet_string(content:String):String {`
- `function der_bit_string` — `function der_bit_string(content:String):String {`
- `function der_null` — `function der_null():String {`
- `function der_boolean` — `function der_boolean(value:bool):String {`
- `function der_utf8` — `function der_utf8(text:String):String {`
- `function der_printable` — `function der_printable(text:String):String {`
- `function der_ia5` — `function der_ia5(text:String):String {`
- `function der_explicit` — `function der_explicit(number:long long,content:String):String {`
- `function der_context_primitive` — `function der_context_primitive(number:long long,content:String) :String {`
- `function der_integer_bn` — `function der_integer_bn(value:Vector<long long>):String {`
- `function der_integer_long` — `function der_integer_long(value:long long):String {`
- `function der_integer_value` — `function der_integer_value(content:String) :Result<Vector<long long>,int> {`
- `function deri_oid_arc` — `function deri_oid_arc(text:string,start:long long, stop:long long):long long {`
- `function der_oid` — `function der_oid(dotted:string):Result<String,int> {`
- `function der_oid_value` — `function der_oid_value(content:String):Result<String,int> {`
- `function deri_long_text` — `function deri_long_text(value:long long):String {`
- `function deri_days_from_civil` — `function deri_days_from_civil(y0:long long,m:long long, d:long long):long long {`
- `class DerCivil` — `class DerCivil {`
- `function der_civil_from_epoch` — `function der_civil_from_epoch(epoch:long long):DerCivil {`
- `function deri_two_digits` — `function deri_two_digits(text:String,pos:long long):long long {`
- `function der_time_value` — `function der_time_value(tag:long long,content:String) :Result<long long,int> {`
- `function deri_pad2` — `function deri_pad2(value:long long):String {`
- `function der_time` — `function der_time(epoch:long long):String {`
- `function deri_b64_char` — `function deri_b64_char(v:long long):unsigned char {`
- `function deri_b64_value` — `function deri_b64_value(b:unsigned char):long long {`
- `function pem_encode` — `function pem_encode(label:string,der:String):String {`
- `class PemBlock` — `class PemBlock {`
- `function deri_find` — `function deri_find(text:String,needle:string, from:long long):long long {`
- `function pem_decode_at` — `function pem_decode_at(text:String,offset:long long) :Result<PemBlock,int> {`
- `function pem_decode` — `function pem_decode(text:String):Result<PemBlock,int> {`
