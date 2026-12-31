# `std/nui/theme.nx`

Import: `import "std/nui/theme.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 13 top-level, 0 methods.

- `function nui_channel` — `function nui_channel(v:int):int {`
- `function nui_rgb` — `function nui_rgb(r:int,g:int,b:int):int {`
- `function nui_rgba` — `function nui_rgba(r:int,g:int,b:int,a:int):int {`
- `function nui_alpha_of` — `function nui_alpha_of(c:int):int {return (c>>24)&255;}`
- `function nui_red_of` — `function nui_red_of(c:int):int {return (c>>16)&255;}`
- `function nui_green_of` — `function nui_green_of(c:int):int {return (c>>8)&255;}`
- `function nui_blue_of` — `function nui_blue_of(c:int):int {return c&255;}`
- `function nui_with_alpha` — `function nui_with_alpha(c:int,a:int):int {`
- `function nui_mix` — `function nui_mix(a:int,b:int,t:double):int {`
- `struct NuiTheme` — `struct NuiTheme {`
- `function nui_accent_color` — `function nui_accent_color(index:int):int {`
- `function nui_theme_light` — `function nui_theme_light(accent_index:int):NuiTheme {`
- `function nui_theme_dark` — `function nui_theme_dark(accent_index:int):NuiTheme {`
