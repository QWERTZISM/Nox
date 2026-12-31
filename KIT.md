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

## Use nox from any directory

Run the installer once from the extracted kit. It copies files into your
own profile, so you can move or delete the download afterward.

- Linux or macOS with Bash or Zsh: `sh ./install.sh`. Start a new terminal
  or run `export PATH="$HOME/.local/bin:$PATH"` in the current shell.
  The launcher lives in ~/.local/bin and kits live in ~/.local/share/nox.
- Windows PowerShell: `.\install.ps1`. The user PATH gains
  %LOCALAPPDATA%\Programs\Nox. Restart the terminal application if needed.

Run `nox --version` and `nox --help`. To compile a source file, run
`nox build hello.nx -o hello.exe`. The driver checks local imports first
and looks for missing standard modules beside the installed executable.
LLVM and a linker are still required for native builds.
