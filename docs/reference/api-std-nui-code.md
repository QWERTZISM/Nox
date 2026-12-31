# `std/nui/code.nx`

Import: `import "std/nui/code.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 7 methods.

- `class NuiCode` — `class NuiCode extends NuiCharts {`

## Methods

- `code_block(code:string,height:double):void`
- `code_editor(id_label:string,code:string, height:double):String`
- `diff_viewer(old_text:string,new_text:string, height:double):void`
- `markdown_view(md:string,height:double):void`
- `json_viewer(json:string,height:double):void`
- `log_console(lines:string,height:double):void`
- `terminal(lines:string,input_text:string, height:double):NuiTextResult`
