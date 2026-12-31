# Nox compiler kit

Extract the complete archive. Run the compiler from the extracted directory.
The kit includes all 306 standard library modules, Nui, runtime objects,
libc stubs, docs and a headless drawing example. The separate Linux driver
is only for bootstrapping. Linux also includes project helper binaries.

Install an LLVM shared library and a native linker. Set NIX_LLVM_LIB to
the absolute path of the library if it is outside the loader search path.
Use LLVM 19.1 on Linux and macOS. Set NIX_MACOS_CC=clang on macOS.
On Windows use MSYS2 UCRT64 LLVM and GCC, put their bin directory on
PATH and set NIX_WINDOWS_CC=gcc. The nx launcher requires Python 3.11+.
Use the driver directly for the following commands.

```bash
./nxc-self build kit-demo.nx --libc system -o demo.exe
./demo.exe
```

On Windows use nxc-self.exe. The demo should print true twice and nui-ok.
See NUI.md for GUI backends and STDLIB.md for the library reference.

## Install with build dependencies

From the extracted directory use the command for your platform. The installer will compile and run the included Nui example as a final check. Package installation may require administrator approval and network access when packages are missing.

| System | Command | What it uses |
|---|---|---|
| Ubuntu 24.04 or Debian 13 | `sh ./install.sh` | apt and sudo to install LLVM 19, GCC and development libraries |
| macOS | `sh ./install.sh` | Apple Command Line Tools and Homebrew llvm@19, or an existing NIX_LLVM_LIB |
| Windows PowerShell | `.\install.ps1` | MSYS2 UCRT64 LLVM and GCC via pacman, winget if MSYS2 is absent |

On a new Mac, finish installing Apple Command Line Tools if prompted and rerun. Homebrew must already be installed unless you supply the library path. On Windows specify `-MsysRoot D:\msys64` for an existing non-default installation. The Windows installer saves NIX_LLVM_LIB and NIX_WINDOWS_CC in your user environment and adds the UCRT64 bin directory to the user PATH. Start a new terminal afterward.

## Install without changing system packages

Run the installer once from the extracted kit. It copies files into your
own profile, so you can move or delete the download afterward.

- Linux or macOS with Bash or Zsh: `sh ./install.sh --without-tools`. Start a new terminal
  or run `export PATH="$HOME/.local/bin:$PATH"` in the current shell.
  The launcher lives in ~/.local/bin and kits live in ~/.local/share/nox.
- Windows PowerShell: `.\install.ps1 -WithoutTools`. The user PATH gains
  %LOCALAPPDATA%\Programs\Nox. Restart the terminal application if needed.

Run `nox --version` and `nox --help`. To compile a source file, run
`nox build hello.nx -o hello.exe`. The driver checks local imports first
and looks for missing standard modules beside the installed executable.
LLVM and a linker are still required for native builds.

## Window examples

The desktop folder contains native preview examples tested by the release workflow.
On Linux, x11.nx uses Nui's X11 event loop. On Windows and macOS, window.nx
renders a canvas and passes it to window.c for native display. These preview
hosts close automatically. They do not implement a full interactive widget backend.
Run these commands in the extracted kit after installation.

```sh
# Linux with X11 and the development libraries
nox obj desktop/x11.nx -o frame.o
cc frame.o std/host.o std/nx_host.o -Wl,--gc-sections -pthread -lssl -lsqlite3 -lz -lbz2 -llzma -lX11 -lm -lcrypto -o window
./window "$DISPLAY"

# macOS
nox obj desktop/window.nx -o mac.o
clang mac.o std/host.o -x objective-c -fobjc-arc desktop/window.c -framework Cocoa -framework CoreGraphics -o preview
./preview

# Windows with UCRT64 GCC
nox obj desktop/window.nx -o win.o
gcc win.o desktop/window.c std/host.o -lbcrypt -lgdi32 -luser32 -lm -o preview.exe
./preview.exe
```
