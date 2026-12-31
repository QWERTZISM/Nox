# `std/nx/html.nx`

Import: `import "std/nx/html.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 25 top-level, 23 methods.

- `function html_escape` — `function html_escape(text:string,quote:bool):String {`
- `function pyi_html_escape_run` — `function pyi_html_escape_run(text:String,quote:bool, backtick:bool):String {`
- `function html_escape_owned` — `function html_escape_owned(text:String,quote:bool):String {`
- `function pyi_html_entity` — `function pyi_html_entity(name:string):long long {`
- `function pyi_html_entity_legacy` — `function pyi_html_entity_legacy(name:string):bool {`
- `function pyi_html_c1` — `function pyi_html_c1(value:long long):long long {`
- `function html_unescape` — `function html_unescape(text:string):String {`
- `function html_event_start` — `function html_event_start():long long {return 0;}`
- `function html_event_end` — `function html_event_end():long long {return 1;}`
- `function html_event_startend` — `function html_event_startend():long long {return 2;}`
- `function html_event_data` — `function html_event_data():long long {return 3;}`
- `function html_event_comment` — `function html_event_comment():long long {return 4;}`
- `function html_event_decl` — `function html_event_decl():long long {return 5;}`
- `function html_event_pi` — `function html_event_pi():long long {return 6;}`
- `function html_is_void_element` — `function html_is_void_element(tag:string):bool {`
- `class PyHtmlParser` — `class PyHtmlParser {`
- `function html_parse` — `function html_parse(text:string):PyHtmlParser {`
- `function html_strip_tags` — `function html_strip_tags(text:string):String {`
- `function html_escape_attr_owned` — `function html_escape_attr_owned(text:String):String {`
- `function html_escape_attr_unquoted` — `function html_escape_attr_unquoted(text:String):String {`
- `function js_escape_string` — `function js_escape_string(text:String):String {`
- `function pyi_hex2` — `function pyi_hex2(b:unsigned char):String {`
- `function css_escape_ident` — `function css_escape_ident(text:String):String {`
- `function shell_quote` — `function shell_quote(text:String):String {`
- `class SafeHtml` — `class SafeHtml {`

## Methods

- `reset():void`
- `event_count():long long`
- `event_kind_at(i:long long):long long`
- `event_tag_at(i:long long):String`
- `event_data_at(i:long long):String`
- `event_attr_count(event:long long):long long`
- `event_attr_name_at(event:long long, i:long long):String`
- `event_attr_value_at(event:long long, i:long long):String`
- `event_attr_has_value_at(event:long long, i:long long):bool`
- `feed(text:string):void`
- `feed_owned(text:String):void`
- `close():void`
- `empty():SafeHtml`
- `escape_text(text:String):SafeHtml`
- `escape_attr(text:String):SafeHtml`
- `from_trusted(markup:String):SafeHtml`
- `clone():SafeHtml`
- `as_string():String`
- `length():long long`
- `is_empty():bool`
- `append_text(text:String):void`
- `append_attr_text(text:String):void`
- `append_safe(other:SafeHtml):void`
