# `std/path.nx`

Import: `import "std/path.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 21 methods.

- `class Path` — `class Path {`
- `function path_parse` — `function path_parse(text:string):Path {`
- `function path_join_text` — `function path_join_text(a:string,b:string):Path {`

## Methods

- `parse(text:string):Path`
- `clone():Path`
- `to_string():String`
- `is_absolute():bool`
- `is_root():bool`
- `is_dot():bool`
- `equals(other:Path):bool`
- `components():Vector<String>`
- `depth():long long`
- `file_name():Option<String>`
- `stem():Option<String>`
- `extension():Option<String>`
- `parent():Path`
- `ancestors():Vector<Path>`
- `join(other:Path):Path`
- `join_text(other:string):Path`
- `with_file_name(name:string) :Result<Path,int>`
- `with_extension(ext:string) :Result<Path,int>`
- `normalize():Result<Path,int>`
- `is_relative_to(base:Path):bool`
- `relative_to(base:Path) :Result<Path,int>`
