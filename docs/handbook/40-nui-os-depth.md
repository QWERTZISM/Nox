# Nui OS depth: clipboard, IME, drag-and-drop, accessibility

## The problem

A UI toolkit that cannot copy to the system clipboard, compose
accented text, accept dropped files, or describe itself to
assistive technology is a demo, not a desktop citizen.

## Why this feature exists

Since 0.105 the X11 seam executes all four against a real X
server: ICCCM clipboard selections (UTF8_STRING, TARGETS
negotiation), XDND drag-and-drop (text/uri-list), IME via XIM
with a pure-Nox dead-key composition fallback, and an
accessibility tree published as a window property. The pure
logic — a11y tree, composition state machine, uri-list
parsing — lives in `std/nui/osdepth.nx` with no externs; only
`platform_x11.nx` touches the OS. Windows/macOS seams declare
the same surface; native execution there is not claimed.

## What breaks without it

Copy/paste stays inside the app, dropped files are invisible,
dead keys produce nothing, and screen readers see a blank
window. Honest limits: the a11y tree is a property dump, not
AT-SPI/DBus; XIM preedit display is the app's job (committed
text is delivered); XDND is version 5 text/uri-list.

```Nox
import "std/nui/nui.nx";
let t1=nui_a11y_add("",0,"window","Main","",false);
let tree=nui_a11y_add(t1.to_string(),1,"button","Save","",true);
print(nui_a11y_count(tree.to_string()));
print(nui_a11y_focus_next(tree.to_string(),0));
let r=nui_ime_feed("'",101);
print(nui_ime_committed(r.to_string()));
```

```output
2
1
é
```

## Exercise

Open a window with `nui_window_open_display`, call
`nui_os_announce()`, set the clipboard with
`nui_clipboard_set_os`, and paste into another X application.
Then drop a file from a file manager and read
`nui_dnd_take_uris()`.

## Common mistake

Calling `nui_clipboard_get_os` before opening a window, or
forgetting to pump `nui_window_poll` in the owner: selection
requests are served from the poll loop, so an owner that
stops polling cannot answer paste requests.
