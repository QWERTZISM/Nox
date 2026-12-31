# tui-demo

Interactive terminal app on `std/tui.nx` +
`std/terminal.nx` (item 13 tranche C). Every control
is wired; nothing is a mock.

- Up/Down or j/k: move in the list
- Enter on the list: select (status + progress update)
- Tab: switch list <-> input
- Type / Backspace: edit the input
- Enter in the input: add the text as a new list item
- Mouse click: focus, select a list row
- q from the list, or Ctrl+C anywhere: quit

Build (std: imports are staged, as with the other
`projects/` apps): copy `main.nx` to the repository
root, rewrite the import to `"std/tui.nx"`, then

    ./nxc-self build tui-demo.nx -O2 -o /tmp/tui-demo

Run it in a real terminal; it refuses non-tty
stdin/stdout. Raw mode is restored on exit, the
alternate screen is left, and a one-line summary is
printed. `tests/item13c_terminal.py` builds it this
way and drives it under a pty; the capture is in
`evidence/item13c-tui-capture.txt`.
