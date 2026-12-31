# `std/encoding_text.nx`

Import: `import "std/encoding_text.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 11 top-level, 24 methods.

- `class CsvReader` — `class CsvReader {`
- `class CsvWriter` — `class CsvWriter {`
- `function xml_escape_go_text` — `function xml_escape_go_text(text:String):String {`
- `function xml_escape_go_attr` — `function xml_escape_go_attr(text:String):String {`
- `function enc_xml_marshal` — `function enc_xml_marshal(elem:PyXmlElement,prefix:string, indent:string,level:long long):String {`
- `function xml_marshal` — `function xml_marshal(elem:PyXmlElement):String {`
- `function xml_marshal_indent` — `function xml_marshal_indent(elem:PyXmlElement,prefix:string, indent:string):String {`
- `class XmlToken` — `class XmlToken {`
- `class XmlEncoder` — `class XmlEncoder {`
- `class XmlDecoder` — `class XmlDecoder {`
- `function xml_unmarshal` — `function xml_unmarshal(text:string):Result<PyXmlElement,int> {`

## Methods

- `read():Result<Option<Vector<String>>,int>`
- `read_all() :Result<Vector<Vector<String>>,int>`
- `write(record:Vector<String>):void`
- `write_all(records:Vector<Vector<String>>):void`
- `flush():String`
- `set_name(value:String):void`
- `set_text(value:String):void`
- `name_clone():String`
- `text_clone():String`
- `add_attr(name:String,value:String):void`
- `attr_count():long long`
- `attr_names_clone():Vector<String>`
- `attr_values_clone():Vector<String>`
- `clone():XmlToken`
- `indent_with(prefix:string,indent:string):void`
- `encode_element(elem:PyXmlElement):void`
- `encode_token(token:XmlToken):void`
- `flush():String`
- `feed(chunk:String):void`
- `finish():void`
- `set_entity(name:string,value:string):void`
- `input_offset():long long`
- `token():Result<Option<XmlToken>,int>`
- `skip():Result<bool,int>`
