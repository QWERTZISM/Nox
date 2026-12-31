# `std/nui/platform_win.nx`

Import: `import "std/nui/platform_win.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 0 methods.

- `function nui_window_open_win` — `function nui_window_open_win(title:string,w:int,h:int):bool {`
- `function nui_window_close_win` — `function nui_window_close_win():void {`
- `function nui_platform_name_win` — `function nui_platform_name_win():string {return "windows (seam: clipboard/IME/drag-drop/a11y declared, not executed)";}`
