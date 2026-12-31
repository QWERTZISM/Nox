# nx-term

Terminal emulator (bterm) on `std/vt.nx` +
`std/tui.nx` chrome + `std/pty.nx`, item 13
tranche D. Every control is wired; nothing is a
mock.

    nx-term [--] [command [args...]]

Default command is `/bin/sh`. The child runs on a
real pty at `cols x (rows-2)` with
`TERM=xterm-256color` and `NX_TERM=1` set; the
header row shows the command, the status row shows
pid, inner size, scrollback/exited state and the
child's OSC title.

- Typing, arrows, F-keys, bracketed paste, SGR
  mouse and focus events are forwarded to the
  child, following the modes the child itself
  enabled (app cursor keys, bracketed paste, mouse
  reporting).
- Shift+PageUp/PageDown and Shift+Up/Down open the
  scrollback view (1000 lines captured as they
  scroll off on line feed; plain text, styles not
  kept). Any other key returns to the live screen
  and is forwarded. The mouse wheel scrolls when
  the child has not enabled mouse reporting.
- Ctrl+] quits. A running child gets SIGTERM, then
  SIGKILL after 500 ms. If the child already
  exited, its final screen stays up until Ctrl+]
  and nx-term exits with the child's code.
- Resizing the outer terminal resizes the emulator
  and the pty winsize (polled; no SIGWINCH in the
  stack yet).

Labelled remainders: scrollback capture hooks
line-feed scrolling only (wrap/CSI S/T scrolls are
not captured), no text selection or clipboard
integration (child OSC 52 is counted by `std/vt.nx`,
not applied), outer SGR mouse is always on (takes
over native selection), vt remainders apply
(kitty graphics, sixel, bidi/shaping, reflow).

Build (std: imports are staged, as with the other
`projects/` apps): copy `main.nx` to the repository
root, rewrite the imports to `"std/vt.nx"`,
`"std/tui.nx"`, `"std/pty.nx"`, then

    ./nxc-self build nx-term.nx -O2 -o /tmp/nx-term

Run it in a real terminal; it refuses non-tty
stdin/stdout. `tests/item13d_ui_pty.py` builds it
this way and drives it under a pty (shell echo,
`stty size`, scrollback, resize, exit code); the
capture is in `evidence/item13d-term-capture.txt`.
