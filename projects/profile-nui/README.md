# profile-nui — N42 native window evidence (Linux)

Native X11 window from pure-Nox Nui: DPI scale 2.0, Persian
RTL text (`rtl_text("سلام دنیا — می‌خواهم")`, incl. ZWNJ),
interactive toggle and button with click counter.

## Build (from repository root)

```bash
mkdir -p /tmp/p3nui && ln -sfn "$PWD/std" /tmp/p3nui/std
sed 's|import "std:nui/platform_x11";|import "std/nui/platform_x11.nx";|' \
  projects/profile-nui/main.nx > /tmp/p3nui/main.nx
./nxc-self obj /tmp/p3nui/main.nx -O2 -o /tmp/profile-nui.o
cc /tmp/profile-nui.o std/host.c -lX11 -lm -lcrypto -o /tmp/profile-nui
```

(Staging is needed because `std:` imports resolve against the
entry file's directory and the X11 seam needs `-lX11` at link
time; same route as tests/nui.py.)

## Run

```bash
/tmp/profile-nui :0        # or your $DISPLAY value
# headless check under Xvfb:
Xvfb :98 -screen 0 1000x800x24 &
/tmp/profile-nui :98
```

Expected: a 480x300 logical (960x600 at scale 2.0) window titled "Nox profile-nui — سلام"
with heading, Persian RTL line, toggle, and a working
"Click me" button incrementing the counter. With no X
display it prints `no X display` and exits 1.

Phase 3 evidence: screenshot from the running app under Xvfb
in `evidence/phase3/nui-window.png` (mission workspace);
headless deterministic render + Arabic shaping + X11-alive
checks in `tests/nui.py`. Native Windows/macOS loops are
**not run** and not claimed (N42 remains partial for those
targets).
