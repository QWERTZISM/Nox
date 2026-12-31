# Nui window

## The problem
People need buttons, not just terminals.

## Why this feature exists
Nui is a pure-Nox immediate-mode UI: describe the frame, it draws; ~138/210 components.

## What breaks without it
Hand-drawing pixels per widget is months of work.

![diagram](../assets/15-nui-window.svg)

## Try it
```Nox
import "std:nui/nui";
let ui=Nui(420,300,1.0);
ui.begin_frame(nui_input_idle());
ui.column_begin(32.0,16.0);
ui.heading("Hello, Nui",2);
if ui.button_primary("Click me") {print("clicked");}
ui.column_end();
ui.end_frame();
print(ui.hash_pixels()!=0);
```
```output
true
```

## Exercise
Render a heading and print true.

<details><summary>Solution</summary>

```Nox
import "std:nui/nui";
let ui=Nui(300,200,1.0);
ui.begin_frame(nui_input_idle());
ui.heading("Hi",2);
ui.end_frame();
print(true);
```
```output
true
```
</details>

## Common mistake
Nui is frontend-only; the C seed rejects it (SEMANTICS S9).

```nix-bad
import "std:nui/nui"; // built with nixc seed
```
Compiler says (exact wording may include file/line): `seed reject (shape)`

Next: see [handbook index](index.md).
