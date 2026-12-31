# `std/nui/navigation.nx`

Import: `import "std/nui/navigation.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 6 methods.

- `class NuiNavigation` — `class NuiNavigation extends NuiInputs {`

## Methods

- `tabs(options_text:string,selected:int):int`
- `sidebar(options_text:string,selected:int, width:double,height:double):int`
- `breadcrumb(options_text:string):int`
- `pagination(page:int,total:int):int`
- `accordion(label:string,open:bool):bool`
- `tree_node(label:string,depth:int,expanded:bool, selected:bool,has_children:bool):int`
