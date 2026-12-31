# `std/encoding_multipart.nx`

Import: `import "std/encoding_multipart.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 18 methods.

- `function multipart_valid_boundary` — `function multipart_valid_boundary(boundary:string):bool {`
- `class MultipartWriter` — `class MultipartWriter {`
- `function enc_multipart_escape` — `function enc_multipart_escape(text:string):String {`
- `function enc_multipart_sorted_headers` — `function enc_multipart_sorted_headers(headers:Vector<String>) :Vector<String> {`
- `class MultipartPart` — `class MultipartPart {`
- `function enc_disposition_param` — `function enc_disposition_param(disposition:String, param:string):String {`
- `function multipart_parse_boundary` — `function multipart_parse_boundary(content_type:string):String {`
- `class MultipartReader` — `class MultipartReader {`

## Methods

- `boundary_text():String`
- `form_data_content_type():String`
- `create_part(headers:Vector<String>, body:String):Result<long long,int>`
- `write_field(name:string,value:string) :Result<long long,int>`
- `create_form_file(name:string, filename:string, content_type:string, data:String) :Result<long long,int>`
- `close():void`
- `take_output():String`
- `add_header(line:String):void`
- `set_body(value:String):void`
- `body_clone():String`
- `header(name:string):String`
- `form_name():String`
- `file_name():String`
- `content_type():String`
- `feed(chunk:String):void`
- `finish():void`
- `read_part() :Result<Option<MultipartPart>,int>`
- `read_form() :Result<Vector<MultipartPart>,int>`
