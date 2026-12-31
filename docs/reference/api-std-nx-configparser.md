# `std/nx/configparser.nx`

Import: `import "std/nx/configparser.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 19 methods.

- `class PyConfigParser` — `class PyConfigParser {`
- `function configparser_parser` — `function configparser_parser():PyConfigParser {`

## Methods

- `last_error():String`
- `add_section(name:string):void`
- `has_section(name:string):bool`
- `sections():Vector<String>`
- `set(section:string,key:string,value:string):void`
- `set_default(key:string,value:string):void`
- `has_option(section:string,key:string):bool`
- `options(section:string):Vector<String>`
- `get_raw(section:string, key:string):Result<String,int>`
- `get(section:string, key:string):Result<String,int>`
- `getint(section:string, key:string):Result<long long,int>`
- `getfloat(section:string, key:string):Result<double,int>`
- `getboolean(section:string, key:string):Result<bool,int>`
- `remove_option(section:string,key:string):bool`
- `remove_section(name:string):bool`
- `read_string(text:string):Result<long long,int>`
- `read(path:string):Result<long long,int>`
- `write_string():String`
- `write(path:string):Result<long long,int>`
