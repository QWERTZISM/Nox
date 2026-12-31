# `std/nui/core.nx`

Import: `import "std/nui/core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 19 methods.

- `struct NuiInput` — `struct NuiInput {`
- `function nui_input_idle` — `function nui_input_idle():NuiInput {`
- `struct NuiRect` — `struct NuiRect {`
- `struct NuiDate` — `struct NuiDate {`
- `struct NuiTime` — `struct NuiTime {`
- `struct NuiPaletteResult` — `struct NuiPaletteResult {`
- `struct NuiTableResult` — `struct NuiTableResult {`
- `struct NuiTextResult` — `struct NuiTextResult {`
- `struct NuiLayoutFrame` — `struct NuiLayoutFrame {`
- `class NuiCore` — `class NuiCore {`

## Methods

- `set_dark(dark:bool,accent_index:int):void`
- `resize(w:int,h:int):void`
- `begin_frame(input:NuiInput):void`
- `save_png(path:string):bool`
- `copy_pixels():Vector<int>`
- `save_ppm(path:string):bool`
- `hash_pixels():long long`
- `alloc_rect(w:double,h:double):NuiRect`
- `alloc_intrinsic(w:double,h:double):NuiRect`
- `remaining_width():double`
- `column_begin(pad:double,gap:double):void`
- `column_begin_w(pad:double,gap:double,w:double):void`
- `column_end():void`
- `row_begin(gap:double):void`
- `row_end():void`
- `spacer(size:double):void`
- `flex_spacer():void`
- `tooltip(text:string):void`
- `animate(id:int,target:double):double`
