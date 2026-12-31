# `std/proto_depth.nx`

Import: `import "std/proto_depth.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 40 top-level, 41 methods.

- `function pd_err_name` — `function pd_err_name(code:long long):string {`
- `function pd_bits_i64` — `function pd_bits_i64(value_bits:unsigned long long) :long long {`
- `function pd_field_reserved` — `function pd_field_reserved(field:long long):bool {`
- `function pd_varint_len` — `function pd_varint_len(value:unsigned long long):long long {`
- `class PdVarint` — `class PdVarint {`
- `function pd_decode_varint` — `function pd_decode_varint(data:String,pos:long long, strict_canonical:bool):Result<PdVarint,int> {`
- `function pd_is_canonical_varint` — `function pd_is_canonical_varint(data:String):bool {`
- `function pd_validate` — `function pd_validate(data:String,strict_canonical:bool, max_fields:long long):Result<long long,int> {`
- `function pd_is_canonical` — `function pd_is_canonical(data:String):bool {`
- `function pdi_clone_fields` — `function pdi_clone_fields(fields:Vector<PbField>) :Vector<PbField> {`
- `function pd_canonicalize` — `function pd_canonicalize(data:String) :Result<String,int> {`
- `function pd_utf8_valid` — `function pd_utf8_valid(data:String):bool {`
- `function pdi_in_list` — `function pdi_in_list(list:Vector<long long>, value:long long):bool {`
- `function pd_validate_typed` — `function pd_validate_typed(data:String, string_fields:Vector<long long>, message_fields:Vector<long long>, max_depth:long long):Result<long long,int> {`
- `function pd_validate_string_fields` — `function pd_validate_string_fields(data:String, string_fields:Vector<long long>) :Result<long long,int> {`
- `class PdSplit` — `class PdSplit {`
- `function pd_split_unknown` — `function pd_split_unknown(fields:Vector<PbField>, known_numbers:Vector<long long>):PdSplit {`
- `function pd_unknown_bytes` — `function pd_unknown_bytes(data:String, known_numbers:Vector<long long>) :Result<String,int> {`
- `function pd_count_field` — `function pd_count_field(fields:Vector<PbField>, number:long long):long long {`
- `function pd_last_field` — `function pd_last_field(fields:Vector<PbField>, number:long long):Option<PbField> {`
- `function pd_repeated_varints` — `function pd_repeated_varints(fields:Vector<PbField>, number:long long) :Result<Vector<unsigned long long>,int> {`
- `function pdi_packed_fixed` — `function pdi_packed_fixed(data:String,wire:long long) :Result<Vector<unsigned long long>,int> {`
- `function pd_repeated_fixed` — `function pd_repeated_fixed(fields:Vector<PbField>, number:long long,wire:long long) :Result<Vector<unsigned long long>,int> {`
- `function pd_repeated_fixed32` — `function pd_repeated_fixed32(fields:Vector<PbField>, number:long long) :Result<Vector<unsigned long long>,int> {`
- `function pd_repeated_fixed64` — `function pd_repeated_fixed64(fields:Vector<PbField>, number:long long) :Result<Vector<unsigned long long>,int> {`
- `function pd_encode_repeated_varints` — `function pd_encode_repeated_varints(field:long long, values:Vector<unsigned long long>, packed:bool):String {`
- `function pd_encode_repeated_fixed` — `function pd_encode_repeated_fixed(field:long long, values:Vector<unsigned long long>, wire:long long,packed:bool):String {`
- `class PdOneof` — `class PdOneof {`
- `function pd_oneof_last` — `function pd_oneof_last(fields:Vector<PbField>, members:Vector<long long>):long long {`
- `function pd_oneof_prune` — `function pd_oneof_prune(fields:Vector<PbField>, members:Vector<long long>):Vector<PbField> {`
- `function pd_map_key_string` — `function pd_map_key_string():long long {return 0;}`
- `function pd_map_key_int` — `function pd_map_key_int():long long {return 1;}`
- `function pd_map_key_uint` — `function pd_map_key_uint():long long {return 2;}`
- `function pd_map_key_bool` — `function pd_map_key_bool():long long {return 3;}`
- `function pdi_entry_fields` — `function pdi_entry_fields(entry:String) :Result<Vector<PbField>,int> {`
- `function pdi_entry_key_string` — `function pdi_entry_key_string(entry:String):String {`
- `function pdi_entry_key_varint` — `function pdi_entry_key_varint(entry:String) :unsigned long long {`
- `function pdi_bytes_compare` — `function pdi_bytes_compare(a:String,b:String):long long {`
- `function pdi_entry_compare` — `function pdi_entry_compare(kind:long long,a:String, b:String):long long {`
- `class PdMap` — `class PdMap {`

## Methods

- `clone():PdVarint`
- `unknown_clone():Vector<PbField>`
- `known_clone():Vector<PbField>`
- `clone():PdOneof`
- `set_case(field:long long):bool`
- `clear():void`
- `which():long long`
- `is_set():bool`
- `is_member( field:long long):bool`
- `length():long long`
- `clear():void`
- `clone():PdMap`
- `assign(other:PdMap):void`
- `set_entry(entry:String) :Result<long long,int>`
- `put_s_varint(key:String, value:unsigned long long):void`
- `put_s_len(key:String, value:String):void`
- `put_s_fixed32(key:String, value:unsigned long long):void`
- `put_s_fixed64(key:String, value:unsigned long long):void`
- `put_i_varint(key:long long, value:unsigned long long):void`
- `put_i_len(key:long long, value:String):void`
- `put_u_varint( key:unsigned long long, value:unsigned long long):void`
- `put_u_len(key:unsigned long long, value:String):void`
- `has_s(key:String):bool`
- `has_i(key:long long):bool`
- `has_u(key:unsigned long long):bool`
- `get_s_varint(key:String) :Option<unsigned long long>`
- `get_s_len(key:String) :Option<String>`
- `get_s_fixed32(key:String) :Option<unsigned long long>`
- `get_s_fixed64(key:String) :Option<unsigned long long>`
- `get_i_varint(key:long long) :Option<unsigned long long>`
- `get_i_len(key:long long) :Option<String>`
- `get_u_varint( key:unsigned long long) :Option<unsigned long long>`
- `get_u_len(key:unsigned long long) :Option<String>`
- `remove_s(key:String):bool`
- `remove_i(key:long long):bool`
- `remove_u( key:unsigned long long):bool`
- `keys_s():Vector<String>`
- `keys_i():Vector<long long>`
- `keys_u() :Vector<unsigned long long>`
- `encode(field:long long):String`
- `absorb_fields( fields:Vector<PbField>,field:long long) :Result<long long,int>`
