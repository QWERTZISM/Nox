# `std/tui_widget.nx`

Import: `import "std/tui_widget.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 5 methods.

- `function tui_kind_text` — `function tui_kind_text():long long {return 1;}`
- `function tui_kind_box` — `function tui_kind_box():long long {return 2;}`
- `function tui_kind_row` — `function tui_kind_row():long long {return 3;}`
- `function tui_kind_col` — `function tui_kind_col():long long {return 4;}`
- `function tui_kind_list` — `function tui_kind_list():long long {return 5;}`
- `function tui_kind_input` — `function tui_kind_input():long long {return 6;}`
- `function tui_kind_progress` — `function tui_kind_progress():long long {return 7;}`
- `class TuiWidget` — `class TuiWidget {`

## Methods

- `clone():TuiWidget`
- `style():AnsiStyle`
- `is_focusable():bool`
- `item_count():long long`
- `item_at(index:long long) :String`
