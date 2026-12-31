# `std/url.nx`

Import: `import "std/url.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 25 top-level, 9 methods.

- `function urli_is_alpha` — `function urli_is_alpha(b:unsigned char):bool {`
- `function urli_is_digit` — `function urli_is_digit(b:unsigned char):bool {`
- `function urli_is_alnum` — `function urli_is_alnum(b:unsigned char):bool {`
- `function urli_is_unreserved` — `function urli_is_unreserved(b:unsigned char):bool {`
- `function urli_is_sub_delim` — `function urli_is_sub_delim(b:unsigned char):bool {`
- `function urli_hex_value` — `function urli_hex_value(b:unsigned char):long long {`
- `function urli_hex_digit` — `function urli_hex_digit(v:long long):unsigned char {`
- `function urli_percent_ok` — `function urli_percent_ok(text:String,lo:long long, hi:long long):bool {`
- `function urli_lower` — `function urli_lower(text:String):String {`
- `function url_percent_encode` — `function url_percent_encode(text:string):String {`
- `function url_form_encode` — `function url_form_encode(text:string):String {`
- `function urli_decode` — `function urli_decode(text:string,plus_space:bool) :Result<String,int> {`
- `function url_percent_decode` — `function url_percent_decode(text:string) :Result<String,int> {`
- `function url_form_decode` — `function url_form_decode(text:string) :Result<String,int> {`
- `class UrlQueryPair` — `class UrlQueryPair {`
- `function url_query_parse` — `function url_query_parse(query:string) :Result<Vector<UrlQueryPair>,int> {`
- `function url_query_build` — `function url_query_build(pairs:Vector<UrlQueryPair>) :String {`
- `function url_remove_dot_segments` — `function url_remove_dot_segments(path:string):String {`
- `function urli_drop_last_segment` — `function urli_drop_last_segment(output:String):String {`
- `class Url` — `class Url {`
- `function urli_parse_port` — `function urli_parse_port(text:String):long long {`
- `function urli_path_ok` — `function urli_path_ok(text:String,query_like:bool):bool {`
- `function urli_merge_paths` — `function urli_merge_paths(base_has_authority:bool, base_path:String,ref_path:String):String {`
- `function url_parse` — `function url_parse(text:string):Result<Url,int> {`
- `function url_resolve_text` — `function url_resolve_text(base:string,ref:string) :Result<Url,int> {`

## Methods

- `clone():UrlQueryPair`
- `clone():Url`
- `parse(text:string) :Result<Url,int>`
- `is_absolute():bool`
- `to_string():String`
- `default_port():Option<long long>`
- `effective_port() :Option<long long>`
- `path_segments() :Result<Vector<String>,int>`
- `resolve(ref:Url):Url`
