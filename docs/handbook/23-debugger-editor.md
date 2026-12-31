# Debugger and editor

## The problem

A program prints the wrong answer and you cannot see inside it.
`print` debugging changes the program you are trying to observe.

## Why this feature exists

A debugger stops the program at a line and shows parameter and
local values. An editor server (LSP) shows types, definitions and
errors while you type, before you run anything.

## What breaks without it

Without debug info, gdb can show machine code but not your
variable names or source lines. Without LSP, every typo is a
compile-run cycle and rename is manual search-and-replace.

## Try it

Build with debug info and run under gdb:

```sh
./nxc-self build main.nx -g -O0 -o main
gdb ./main
# (gdb) break main.nx:4
# (gdb) run
# (gdb) print a
# (gdb) next
# (gdb) print s
```

`-g` emits DWARF variable locations for parameters and locals,
and struct/class/closure-environment types with member offsets,
so `print p.x` and closure captures under `self` work where the
value is live. Without `-g`, the generated code is unchanged.

Editor support: run `nx lsp` from any LSP client. It provides
incremental sync, completion, hover types/docs, go-to-definition,
references, rename, semantic tokens, workspace symbols,
signature help, formatting and exact diagnostic ranges.
`editors/vscode/` contains a local VS Code manifest, grammar and
language configuration (no bundled JS client; its README shows
generic client setups).

The function you would breakpoint:

```Nox
function add(a:int,b:int):int {
    let s=a+b;
    return s;
}
print(add(20,1));
```
```output
21
```

## Exercise

Build the example with `-g -O0`, break on the `return s;` line,
and print `a`, `b` and `s`.

<details>
<summary>Solution</summary>

`a` is 20, `b` is 1, `s` is 21. If a value shows
`<optimized out>`, it is no longer live at that point; break
earlier, where it is still used.

</details>

## Common mistake

Expecting variable values without `-g`, or at `-O2` after the
value's last use. Debug builds are `-g -O0`; optimized builds may
legitimately report `<optimized out>`.

Next: see [handbook index](index.md).
