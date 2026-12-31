# `std/dns.nx`

Import: `import "std/dns.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 18 top-level, 16 methods.

- `function dns_type_from_name` — `function dns_type_from_name(name:string):long long {`
- `function dns_type_name` — `function dns_type_name(code:long long):String {`
- `function dns_class_name` — `function dns_class_name(code:long long):String {`
- `function dnsi_escape_label` — `function dnsi_escape_label(data:String,from:long long, to:long long):String {`
- `class DnsLabels` — `class DnsLabels {`
- `function dnsi_split_name` — `function dnsi_split_name(name:String) :Result<DnsLabels,int> {`
- `function dnsi_join_labels` — `function dnsi_join_labels(labels:DnsLabels):String {`
- `class DnsRecord` — `class DnsRecord {`
- `class DnsMessage` — `class DnsMessage {`
- `class DnsEncoder` — `class DnsEncoder {`
- `function dnsi_split_fields` — `function dnsi_split_fields(text:String):Vector<string> {`
- `function dnsi_parse_ipv6` — `function dnsi_parse_ipv6(text:String) :Result<String,int> {`
- `function dnsi_ipv6_expand` — `function dnsi_ipv6_expand(head:String,tail:String, has_double:bool):Result<String,int> {`
- `function dnsi_ipv6_groups` — `function dnsi_ipv6_groups(text:String) :Result<Vector<long long>,int> {`
- `function dnsi_format_ipv6` — `function dnsi_format_ipv6(data:String,at:long long):String {`
- `class DnsDecoder` — `class DnsDecoder {`
- `function dns_parse_message` — `function dns_parse_message(data:String) :Result<DnsMessage,int> {`
- `function dns_build_query` — `function dns_build_query(id:long long,name:String, qtype:long long):Result<String,int> {`

## Methods

- `count():long long`
- `label_at(i:long long):String`
- `clone():DnsRecord`
- `question_count():long long`
- `add_question(name:String,qtype:long long, qclass:long long):void`
- `question_name(i:long long):String`
- `question_type(i:long long):long long`
- `question_class(i:long long) :long long`
- `add_record(section:long long, record:DnsRecord):void`
- `record_count(section:long long) :long long`
- `record_at(section:long long, index:long long):Option<DnsRecord>`
- `clone():DnsMessage`
- `to_text():String`
- `encode():Result<String,int>`
- `encode_message(message:DnsMessage) :Result<String,int>`
- `parse():Result<DnsMessage,int>`
