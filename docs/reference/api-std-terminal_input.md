# `std/terminal_input.nx`

Import: `import "std/terminal_input.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 42 top-level, 9 methods.

- `function term_event_none` — `function term_event_none():long long {return 0;}`
- `function term_event_char` — `function term_event_char():long long {return 1;}`
- `function term_event_key` — `function term_event_key():long long {return 2;}`
- `function term_event_mouse` — `function term_event_mouse():long long {return 3;}`
- `function term_event_paste` — `function term_event_paste():long long {return 4;}`
- `function term_event_focus` — `function term_event_focus():long long {return 5;}`
- `function term_event_report` — `function term_event_report():long long {return 6;}`
- `function term_event_unknown` — `function term_event_unknown():long long {return 7;}`
- `function term_key_escape` — `function term_key_escape():long long {return 1;}`
- `function term_key_enter` — `function term_key_enter():long long {return 2;}`
- `function term_key_tab` — `function term_key_tab():long long {return 3;}`
- `function term_key_backspace` — `function term_key_backspace():long long {return 4;}`
- `function term_key_delete` — `function term_key_delete():long long {return 5;}`
- `function term_key_insert` — `function term_key_insert():long long {return 6;}`
- `function term_key_home` — `function term_key_home():long long {return 7;}`
- `function term_key_end` — `function term_key_end():long long {return 8;}`
- `function term_key_page_up` — `function term_key_page_up():long long {return 9;}`
- `function term_key_page_down` — `function term_key_page_down():long long {return 10;}`
- `function term_key_up` — `function term_key_up():long long {return 11;}`
- `function term_key_down` — `function term_key_down():long long {return 12;}`
- `function term_key_left` — `function term_key_left():long long {return 13;}`
- `function term_key_right` — `function term_key_right():long long {return 14;}`
- `function term_key_f` — `function term_key_f(n:long long):long long {`
- `function term_mod_shift` — `function term_mod_shift():long long {return 1;}`
- `function term_mod_alt` — `function term_mod_alt():long long {return 2;}`
- `function term_mod_ctrl` — `function term_mod_ctrl():long long {return 4;}`
- `function term_mod_super` — `function term_mod_super():long long {return 8;}`
- `function term_mod_hyper` — `function term_mod_hyper():long long {return 16;}`
- `function term_mod_meta` — `function term_mod_meta():long long {return 32;}`
- `function term_mouse_press` — `function term_mouse_press():long long {return 1;}`
- `function term_mouse_release` — `function term_mouse_release():long long {return 0;}`
- `function term_mouse_motion` — `function term_mouse_motion():long long {return 2;}`
- `function term_mouse_left` — `function term_mouse_left():long long {return 0;}`
- `function term_mouse_middle` — `function term_mouse_middle():long long {return 1;}`
- `function term_mouse_right` — `function term_mouse_right():long long {return 2;}`
- `function term_mouse_wheel_up` — `function term_mouse_wheel_up():long long {return 64;}`
- `function term_mouse_wheel_down` — `function term_mouse_wheel_down():long long {`
- `class TermEvent` — `class TermEvent {`
- `function term_event_make` — `function term_event_make(kind:long long, code:long long,mods:long long):TermEvent {`
- `class TermInputParser` — `class TermInputParser {`
- `function term_mod_release` — `function term_mod_release():long long {return 64;}`
- `function term_mod_repeat` — `function term_mod_repeat():long long {return 128;}`

## Methods

- `clone():TermEvent`
- `is_char(cp:long long):bool`
- `is_key(code:long long):bool`
- `has_mod(bit:long long):bool`
- `describe():String`
- `pending_bytes():long long`
- `is_pasting():bool`
- `feed(data:String) :Vector<TermEvent>`
- `flush():Vector<TermEvent>`
