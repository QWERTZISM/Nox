# 0.105 — Nui OS depth (clipboard/IME/drag-drop/a11y)

Why: 0.104 made text real; the OS boundary was still a
labelled subset (in-app clipboard, drawn IME/a11y/drag).

What changed: new std/nui/osdepth.nx (pure Nox: a11y tree
with focus traversal, dead-key IME composition machine,
text/uri-list format/parse, clipboard target negotiation,
file:// percent-decoding). platform_x11.nx executes it:
ICCCM CLIPBOARD selection owner/requestor with TARGETS,
XDND v5 target (Enter/Position/Drop, XdndStatus/Finished)
and source helper, XIM open + Xutf8LookupString committed
text with dead-key fallback, a11y tree as _NUI_A11Y_TREE
window property with readback. Foreign property buffers are
read through checked raw pointers (memcpy is a reserved
extern name); event buffers are zero-filled through raw
pointers because bytes_text rejects embedded NUL.
Windows/macOS seams declare clipboard/IME/drag-drop/a11y
externs, cross-compile checked, native execution not
claimed. Limits labelled: a11y is a property dump, not
AT-SPI/DBus; XIM preedit rendering is the app's job.

Gates 12,007 PASS, 3 skipped (real-gRPC interop, live MySQL x2; LLVM 19.1.1); selfhost byte-identical; parity vs 0.104 and upgrade+recovery from 0.104 verified (see release report).
