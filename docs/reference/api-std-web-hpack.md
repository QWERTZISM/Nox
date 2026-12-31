# `std/web/hpack.nx`

Import: `import "std/web/hpack.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 22 top-level, 26 methods.

- `function h2_blob_u32` — `function h2_blob_u32(data:String,at:long long):long long {`
- `function h2_blob_entry` — `function h2_blob_entry(name:String,value:String):String {`
- `function h2_blob_offset` — `function h2_blob_offset(blob:String,i:long long):long long {`
- `function h2_blob_name_at` — `function h2_blob_name_at(blob:String,i:long long):String {`
- `function h2_blob_value_at` — `function h2_blob_value_at(blob:String,i:long long):String {`
- `function h2_blob_truncate` — `function h2_blob_truncate(blob:String,count:long long):String {`
- `class H2HeaderList` — `class H2HeaderList {`
- `function h2_huff_table_text` — `function h2_huff_table_text():String {`
- `function h2_hex_digit` — `function h2_hex_digit(b:unsigned char):long long {`
- `function h2_huff_codes` — `function h2_huff_codes():Vector<long long> {`
- `function h2_huff_lengths` — `function h2_huff_lengths():Vector<long long> {`
- `class H2Huffman` — `class H2Huffman {`
- `function h2_huffman_encode` — `function h2_huffman_encode(data:String):String {`
- `function h2_huffman_decode` — `function h2_huffman_decode(data:String):Result<String,int> {`
- `function h2_static_names` — `function h2_static_names():String {`
- `function h2_static_values` — `function h2_static_values():String {`
- `function h2_static_line` — `function h2_static_line(owned:String,index:long long):String {`
- `function h2_static_name` — `function h2_static_name(index:long long):String {`
- `function h2_static_value` — `function h2_static_value(index:long long):String {`
- `class HpackTable` — `class HpackTable {`
- `class HpackEncoder` — `class HpackEncoder {`
- `class HpackDecoder` — `class HpackDecoder {`

## Methods

- `length():long long`
- `add(name:string,value:string):void`
- `add_owned(name:String,value:String):void`
- `name_at(i:long long):String`
- `value_at(i:long long):String`
- `get(name:string):String`
- `has(name:string):bool`
- `assign(other:H2HeaderList):void`
- `clone():H2HeaderList`
- `wire_size():long long`
- `encoded_length(data:String):long long`
- `encode(data:String):String`
- `decode(data:String) :Result<String,int>`
- `count():long long`
- `set_capacity(capacity:long long):void`
- `evict():void`
- `add(name:String,value:String):void`
- `has_index(index:long long):bool`
- `name_of(index:long long):String`
- `value_of(index:long long):String`
- `find_exact(name:String, value:String):long long`
- `find_name(name:String):long long`
- `set_capacity(capacity:long long):void`
- `encode(headers:H2HeaderList):String`
- `set_max_capacity(capacity:long long):void`
- `decode(block:String) :Result<H2HeaderList,int>`
