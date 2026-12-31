# `std/tz.nx`

Import: `import "std/tz.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 27 top-level, 18 methods.

- `struct TzInfo` — `struct TzInfo {`
- `struct TzLocal` — `struct TzLocal {`
- `struct TzTransition` — `struct TzTransition {`
- `struct TzRulePair` — `struct TzRulePair { start_at:long long; end_at:long long; }`
- `struct TzCandidates` — `struct TzCandidates {`
- `class TzZone` — `class TzZone {`
- `function add_abbrev` — `public function add_abbrev(text:String):long long {`
- `function parse_footer` — `public function parse_footer(footer:String):bool {`
- `function tz_name_valid` — `function tz_name_valid(name:string):bool {`
- `struct TzHeader` — `struct TzHeader {`
- `class TzReader` — `class TzReader {`
- `function tz_block_size` — `function tz_block_size(h:TzHeader,wide:bool):long long {`
- `function tz_header_sane` — `function tz_header_sane(h:TzHeader):bool {`
- `class TzCursor` — `class TzCursor {`
- `function tz_parse` — `function tz_parse(name:string,data:String) :Result<TzZone,int> {`
- `function tz_floor_div` — `function tz_floor_div(a:long long,b:long long):long long {`
- `function tz_rule_days` — `function tz_rule_days(year:long long,form:long long, month:long long,week:long long,weekday:long long, day:long long):long long {`
- `function tz_format_offset` — `function tz_format_offset(offset:long long):String {`
- `function tz_local_naive` — `function tz_local_naive(year:long long,month:long long, day:long long,hour:long long,minute:long long, second:long long):Result<long long,int> {`
- `function tz_file_cap` — `function tz_file_cap():long long {return 4194304;}`
- `function tz_read_file` — `function tz_read_file(path:string):Result<String,int> {`
- `function tz_fixed` — `function tz_fixed(name:string,offset:long long, abbrev:String,is_dst:bool):TzZone {`
- `function tz_embedded` — `function tz_embedded(name:string):Option<TzZone> {`
- `function tz_embedded_names` — `function tz_embedded_names():Vector<string> {`
- `function tz_try_root` — `function tz_try_root(name:string,root:string) :Result<TzZone,int> {`
- `function tz_load_from` — `function tz_load_from(name:string,root:string) :Result<TzZone,int> {`
- `function tz_load` — `function tz_load(name:string):Result<TzZone,int> {`

## Methods

- `transition_count():long long`
- `type_count():long long`
- `abbrev(info:TzInfo):String`
- `abbrev_at(off:long long):String`
- `type_info(index:long long):TzInfo`
- `transition_at(index:long long) :Result<TzTransition,int>`
- `length():long long`
- `byte_at(off:long long):long long`
- `substring(lo:long long, hi:long long):String`
- `u32(off:long long):long long`
- `i32(off:long long):long long`
- `i64(off:long long):long long`
- `header(off:long long):TzHeader`
- `peek():long long`
- `parse_name():String`
- `parse_uint():long long`
- `parse_hms(max_hours:long long):long long`
- `parse_rule():Vector<long long>`
