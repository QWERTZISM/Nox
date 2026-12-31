# `std/nx/textwrap.nx`

Import: `import "std/nx/textwrap.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 3 methods.

- `class PyTextWrapper` — `class PyTextWrapper {`
- `function pyi_textwrap_expand_tabs` — `function pyi_textwrap_expand_tabs(text:string):String {`
- `function pyi_textwrap_is_space_byte` — `function pyi_textwrap_is_space_byte(b:unsigned char):bool {`
- `function pyi_textwrap_chunks` — `function pyi_textwrap_chunks(text:string,break_on_hyphens:bool):Vector<string> {`
- `function pyi_textwrap_all_space` — `function pyi_textwrap_all_space(text:string):bool {`
- `function pyi_textwrap_wrap` — `function pyi_textwrap_wrap(wrapper:PyTextWrapper,text:string):Result<Vector<String>,int> {`
- `function pyi_textwrap_join` — `function pyi_textwrap_join(cur:Vector<string>):String {`
- `function pyi_textwrap_flush` — `function pyi_textwrap_flush(cur:Vector<string>,drop_whitespace:bool):String {`
- `function textwrap_wrap` — `function textwrap_wrap(text:string,width:long long):Result<Vector<String>,int> {`
- `function textwrap_wrap_indent` — `function textwrap_wrap_indent(text:string,width:long long,initial_indent:string,subsequent_indent:string):Result<Vector<String>,int> {`
- `function textwrap_fill` — `function textwrap_fill(text:string,width:long long):Result<String,int> {`
- `function textwrap_dedent` — `function textwrap_dedent(text:string):String {`
- `function pyi_textwrap_indent` — `function pyi_textwrap_indent(text:string,prefix:string,all_lines:bool):String {`
- `function textwrap_indent` — `function textwrap_indent(text:string,prefix:string):String {`
- `function textwrap_indent_all` — `function textwrap_indent_all(text:string,prefix:string):String {`
- `function textwrap_shorten` — `function textwrap_shorten(text:string,width:long long,placeholder:string):Result<String,int> {`
- `function textwrap_shorten_default` — `function textwrap_shorten_default(text:string,width:long long):Result<String,int> {`

## Methods

- `clone():PyTextWrapper`
- `wrap(text:string):Result<Vector<String>,int>`
- `fill(text:string):Result<String,int>`
