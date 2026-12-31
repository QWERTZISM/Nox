# `std/nx/email.nx`

Import: `import "std/nx/email.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 25 top-level, 30 methods.

- `class PyEmailAddress` — `class PyEmailAddress {`
- `function pyi_email_param` — `function pyi_email_param(value:string,name:string):Option<String> {`
- `function pyi_email_main_value` — `function pyi_email_main_value(value:string):string {`
- `class PyEmailMessage` — `class PyEmailMessage {`
- `function email_message` — `function email_message():PyEmailMessage {return PyEmailMessage();}`
- `function pyi_email_valid_header_name` — `function pyi_email_valid_header_name(text:string):bool {`
- `function email_message_from_string` — `function email_message_from_string(text:string):Result<PyEmailMessage,int> {`
- `function email_message_from_string_owned` — `function email_message_from_string_owned(data:String):Result<PyEmailMessage,int> {`
- `function email_base64_encode_body` — `function email_base64_encode_body(data:String):String {`
- `function email_base64_decode_body` — `function email_base64_decode_body(text:string):Result<String,int> {`
- `function email_quoted_printable_decode` — `function email_quoted_printable_decode(text:string):Result<String,int> {`
- `function email_quoted_printable_encode` — `function email_quoted_printable_encode(data:String):String {`
- `function pyi_email_valid_boundary` — `function pyi_email_valid_boundary(boundary:string):bool {`
- `function email_build_multipart_body` — `function email_build_multipart_body(boundary:string, parts:Vector<PyEmailMessage>):Result<String,int> {`
- `function email_make_multipart` — `function email_make_multipart(boundary:string, parts:Vector<PyEmailMessage>):Result<PyEmailMessage,int> {`
- `function email_utils_formataddr` — `function email_utils_formataddr(name:string,addr:string):String {`
- `function email_utils_parseaddr` — `function email_utils_parseaddr(text:string):PyEmailAddress {`
- `function pyi_email_split_words` — `function pyi_email_split_words(text:string):Vector<string> {`
- `function email_utils_make_msgid` — `function email_utils_make_msgid(idstring:string, domain:string):String {`
- `function pyi_email_floor_div` — `function pyi_email_floor_div(a:long long,b:long long):long long {`
- `function pyi_email_weekday_name` — `function pyi_email_weekday_name(day:long long):string {`
- `function pyi_email_month_name` — `function pyi_email_month_name(month:long long):string {`
- `function pyi_email_pad2` — `function pyi_email_pad2(value:long long):String {`
- `function email_utils_formatdate` — `function email_utils_formatdate(epoch:long long, offset_minutes:long long):String {`
- `function email_utils_formatdate_utc` — `function email_utils_formatdate_utc(epoch:long long):String {`

## Methods

- `name():String`
- `addr():String`
- `clone():PyEmailMessage`
- `add_header(name:string,value:string):void`
- `replace_header(name:string,value:string):void`
- `delete_header(name:string):void`
- `get_header(name:string):Option<String>`
- `get_header_or(name:string, fallback:string):String`
- `get_all_headers(name:string):Vector<String>`
- `set_header_value_at(i:long long, value:string):void`
- `header_count():long long`
- `header_name_at(i:long long):String`
- `header_value_at(i:long long):String`
- `set_payload(data:String):void`
- `set_payload_text(text:string):void`
- `get_payload():String`
- `get_content_type():String`
- `get_content_maintype():String`
- `get_content_subtype():String`
- `get_param(name:string):Option<String>`
- `get_boundary():Option<String>`
- `get_charset():Option<String>`
- `is_multipart():bool`
- `get_filename():Option<String>`
- `get_payload_decoded():Result<String,int>`
- `set_payload_base64(data:String):void`
- `set_payload_quoted_printable(data:String):void`
- `get_parts():Result<Vector<PyEmailMessage>,int>`
- `walk():Vector<PyEmailMessage>`
- `to_string():String`
