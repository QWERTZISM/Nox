# `std/nx/argparse.nx`

Import: `import "std/nx/argparse.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 27 methods.

- `class PyNamespace` — `class PyNamespace {`
- `class PyArgSpec` — `class PyArgSpec {`
- `function pyi2_arg_dest` — `function pyi2_arg_dest(name:string):string {`
- `class PyParsedArgs` — `class PyParsedArgs {`
- `class PyArgumentParser` — `class PyArgumentParser {`
- `function argparse_parser` — `function argparse_parser(prog:string,description:string):PyArgumentParser {`

## Methods

- `set_value(name:string,value:string):void`
- `append_value(name:string,value:string):void`
- `get_string(name:string):Option<String>`
- `get_string_or(name:string, fallback:string):String`
- `get_all(name:string):Vector<String>`
- `get_int(name:string):Result<long long,int>`
- `get_double(name:string):Result<double,int>`
- `get_bool(name:string):bool`
- `has(name:string):bool`
- `remove_value(name:string):long long`
- `clear():void`
- `clone():PyNamespace`
- `is_positional():bool`
- `clone():PyArgSpec`
- `last_error():String`
- `add_argument(name:string,help_text:string):void`
- `add_argument_typed(name:string,type_name:string, required:bool, default_value:string, help_text:string):void`
- `add_argument_short(name:string,short_name:string, type_name:string, default_value:string, help_text:string):void`
- `add_flag(name:string,short_name:string, help_text:string):void`
- `add_flag_false(name:string,help_text:string):void`
- `add_count(name:string,help_text:string):void`
- `add_append(name:string,help_text:string):void`
- `add_choice(name:string,choices:Vector<string>, default_value:string, help_text:string):void`
- `add_positional(name:string,type_name:string, help_text:string):void`
- `format_help():String`
- `parse_args(argv:Vector<String>):Result<PyNamespace,int>`
- `parse_known_args(argv:Vector<String>):Result<PyParsedArgs,int>`
