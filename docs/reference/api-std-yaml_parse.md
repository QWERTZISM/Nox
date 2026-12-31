# `std/yaml_parse.nx`

Import: `import "std/yaml_parse.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 12 methods.

- `class YliParser` — `class YliParser {`

## Methods

- `load(text:string):Result<PyJsonValue,int>`
- `load_all(text:string) :Result<PyJsonValue,int>`
- `load_owned(text:String) :Result<PyJsonValue,int>`
- `load_all_owned(text:String) :Result<PyJsonValue,int>`
- `parse_stream(single:bool) :Result<PyJsonValue,int>`
- `parse_block(min_ind:long long, parent_ind:long long):Result<PyJsonValue,int>`
- `parse_mapping(ind:long long) :Result<PyJsonValue,int>`
- `parse_sequence(ind:long long) :Result<PyJsonValue,int>`
- `parse_mapping_value(rest:String, parent_ind:long long,line:long long, col:long long,explicit_key:bool, value_line:long long):Result<PyJsonValue,int>`
- `parse_value_rest(rest:String, parent_ind:long long,line:long long, col:long long):Result<PyJsonValue,int>`
- `parse_key(text:String,line:long long, col:long long):Result<PyJsonValue,int>`
- `parse_inline_node(text:String, line:long long,col:long long, parent_ind:long long):Result<PyJsonValue,int>`
