# `std/nx/xml.nx`

Import: `import "std/nx/xml.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 13 top-level, 37 methods.

- `function pyi_xml_is_name_start` — `function pyi_xml_is_name_start(b:unsigned char):bool {`
- `function pyi_xml_is_name_char` — `function pyi_xml_is_name_char(b:unsigned char):bool {`
- `function pyi_xml_valid_name` — `function pyi_xml_valid_name(text:string):bool {`
- `function xml_escape_text` — `function xml_escape_text(text:string):String {`
- `function xml_escape_attr` — `function xml_escape_attr(text:string):String {`
- `function pyi_xml_one_string` — `function pyi_xml_one_string(value:string):Vector<string> {`
- `function pyi_xml_one_i64` — `function pyi_xml_one_i64(value:long long):Vector<long long> {`
- `class PyXmlElement` — `class PyXmlElement {`
- `function xml_element` — `function xml_element(tag:string):PyXmlElement {`
- `function xml_tostring` — `function xml_tostring(elem:PyXmlElement):String {`
- `class PyXmlParser` — `class PyXmlParser {`
- `function xml_fromstring` — `function xml_fromstring(text:string):Result<PyXmlElement,int> {`
- `function xml_fromstring_owned` — `function xml_fromstring_owned(data:String):Result<PyXmlElement,int> {`

## Methods

- `clone():PyXmlElement`
- `tag():String`
- `set_tag(tag:string):void`
- `text():String`
- `text_option():Option<String>`
- `set_text(text:string):void`
- `clear_text():void`
- `tail():String`
- `tail_option():Option<String>`
- `set_tail(text:string):void`
- `attrib_count():long long`
- `attrib_name_at(i:long long):String`
- `attrib_value_at(i:long long):String`
- `get(name:string):Option<String>`
- `get_or(name:string,fallback:string):String`
- `set(name:string,value:string):void`
- `child_count():long long`
- `child_at(i:long long):Option<PyXmlElement>`
- `append(child:PyXmlElement):void`
- `remove_at(i:long long):bool`
- `clear():void`
- `iter():Vector<PyXmlElement>`
- `iter_tag(tag:string):Vector<PyXmlElement>`
- `itertext():String`
- `findall(path:string):Vector<PyXmlElement>`
- `find(path:string):Option<PyXmlElement>`
- `arena_node_count():long long`
- `arena_tag_at(at:long long):string`
- `arena_child_indices(at:long long):Vector<long long>`
- `arena_add_node(tag:string,parent:long long):long long`
- `arena_append_text(at:long long,chunk:string):void`
- `arena_append_tail(at:long long,chunk:string):void`
- `arena_has_attr(at:long long,name:string):bool`
- `arena_add_attr(at:long long,name:string, value:string):void`
- `arena_set_node(at:long long):void`
- `tostring():String`
- `parse():Result<PyXmlElement,int>`
