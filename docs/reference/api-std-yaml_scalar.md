# `std/yaml_scalar.nx`

Import: `import "std/yaml_scalar.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 14 methods.

- `class YliScalar` — `class YliScalar {`

## Methods

- `flow_incomplete(text:String):bool`
- `quote_closed(text:String):bool`
- `parse_plain_block(body:String, line:long long,col:long long, parent_ind:long long):Result<PyJsonValue,int>`
- `parse_block_scalar(header:String, parent_ind:long long,line:long long, col:long long):Result<PyJsonValue,int>`
- `parse_quoted(text:String, start:long long,line:long long, col:long long):Result<PyJsonValue,int>`
- `flow_advance_to(target:long long):void`
- `flow_skip():void`
- `flow_peek():long long`
- `parse_flow_text(text:String, line:long long,col:long long) :Result<PyJsonValue,int>`
- `flow_token():String`
- `flow_node():Result<PyJsonValue,int>`
- `flow_plain():Result<PyJsonValue,int>`
- `flow_sequence():Result<PyJsonValue,int>`
- `flow_mapping():Result<PyJsonValue,int>`
