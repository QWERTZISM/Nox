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
