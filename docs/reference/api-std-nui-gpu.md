# `std/nui/gpu.nx`

Import: `import "std/nui/gpu.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 0 methods.

- `function nui_gpu_open` — `function nui_gpu_open(w:int,h:int):bool {`
- `function nui_gpu_is_open` — `function nui_gpu_is_open():bool {return nui_gpu_open_flag;}`
- `function nui_gpu_close` — `function nui_gpu_close():void {`
- `function nui_gpu_renderer` — `function nui_gpu_renderer():String {`
- `function nui_gpu_version` — `function nui_gpu_version():String {`
- `function nui_gpu_present` — `function nui_gpu_present(pixels:Vector<int>,w:int,h:int):bool {`
- `function nui_gpu_swap` — `function nui_gpu_swap():void {`
- `function nui_gpu_last_frame_us` — `function nui_gpu_last_frame_us():long long {`
- `function nui_gpu_error` — `function nui_gpu_error():int {`
- `function nui_gpu_readback` — `function nui_gpu_readback(w:int,h:int):Vector<int> {`
