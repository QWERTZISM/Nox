# `std/yaml_core.nx`

Import: `import "std/yaml_core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 16 methods.

- `function yl_is_digit` — `function yl_is_digit(b:unsigned char):bool {`
- `function yl_trim` — `function yl_trim(text:String):String {`
- `function yl_rtrim` — `function yl_rtrim(text:String):String {`
- `function yl_starts` — `function yl_starts(text:String,prefix:string):bool {`
- `function yl_strip_comment` — `function yl_strip_comment(text:String):String {`
- `function yl_indent` — `function yl_indent(text:String):long long {`
- `function yl_append_utf8` — `function yl_append_utf8(out:String,cp:long long):String {`
- `function yl_hex_digit` — `function yl_hex_digit(b:unsigned char):long long {`
- `function yl_resolve_plain` — `function yl_resolve_plain(text:String):PyJsonValue {`
- `function yl_key_text` — `function yl_key_text(value:PyJsonValue):String {`
- `function yl_node_count` — `function yl_node_count(value:PyJsonValue):long long {`
- `function yl_find_key_colon` — `function yl_find_key_colon(text:String):long long {`
- `function yl_prefix_only` — `function yl_prefix_only(text:String):bool {`
- `function yl_anchor_name_ok` — `function yl_anchor_name_ok(name:String):bool {`
- `function yl_has_nonfinite` — `function yl_has_nonfinite(text:String):bool {`
- `function yl_replace_nonfinite` — `function yl_replace_nonfinite(text:String, inf_sentinel:string,neg_sentinel:string, nan_sentinel:string):String {`
- `class YliState` — `class YliState {`

## Methods

- `fail(code:long long,line:long long, col:long long, message:string):long long`
- `errv(code:long long) :Result<PyJsonValue,int>`
- `line_raw(index:long long):String`
- `set_line(index:long long, text:String):void`
- `line_content(index:long long):String`
- `line_indent(index:long long):long long`
- `significant(from:long long):long long`
- `doc_marker(content:String):long long`
- `setup(text:String):void`
- `check_printable():long long`
- `split_prefixes(text:String):long long`
- `apply_prefixes(header:String, value:PyJsonValue,raw:string,line:long long, col:long long):Result<PyJsonValue,int>`
- `apply_tag(tag:String,value:PyJsonValue, raw:string,line:long long, col:long long):Result<PyJsonValue,int>`
- `register_anchor(name:String, value:PyJsonValue,line:long long, col:long long):long long`
- `expand_alias(name:String,line:long long, col:long long):Result<PyJsonValue,int>`
- `merge_insert(obj:PyJsonValue, source:PyJsonValue,line:long long, col:long long):Result<PyJsonValue,int>`
