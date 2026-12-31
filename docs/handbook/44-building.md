# Building Nox from source: the exact chain

## The problem

The release zip is source only, but nothing at the top of the
tree said so. Building the 0.102 zip, the owner ran plain
`make`, got only `nixc`, and reasonably asked where `nxc-self`
and `app.nx` were. The README opened with the changelog; the
build instructions were effectively folklore. Two more traps
waited behind that one: programs using host services failed
with a missing `std/host.o`, and cross-linking failed with
`ld.lld` not found, which reads like a missing Windows DLL.

## Why this feature exists

0.109 adds BUILDING.md and a README Quickstart above the
release history, naming the one verified chain:

```bash
make nxc-self std/host.o std/nx_host.o nx-tools
./nxc-self --version
```

Plain `make` builds only the C seed because `nixc` is the
first Makefile target — BUILDING.md says that out loud instead
of leaving it to be discovered. The chain also builds
`std/host.o`, `std/nx_host.o` and the `nx-tools` up front, so
host-service programs link first try. Requirements are stated
exactly: a C compiler, `make`, LLVM 19.1 or 17 (20.1 is the
measured fallback, never a silently-picked newer LLVM), and
`clang`/`ld.lld` only for cross-compiling. A hello program is
three lines:

```Nox
print("hello from Nox");
```

```output
hello from Nox
```

`tests/building_docs.py` gates the documentation against the
Makefile: every target BUILDING.md tells users to run must
exist, the first target really is `nixc`, and the Quickstart
stays above the release history. Each release is also
extraction-smoked by following BUILDING.md literally from a
clean unzip.

## What breaks without it

Without it, every new user re-derives the bootstrap chain from
Makefile archaeology, and the first three errors they hit
(`nixc`-only build, missing `std/host.o`, `ld.lld` not found)
look like a broken release instead of three one-line fixes.
Documentation that is not gated rots: the website install
snippet named a `hello.nx` the zip does not ship, corrected in
this tranche to create `app.nx` explicitly.

## Exercise

Extract the release zip somewhere clean, follow BUILDING.md
literally — build, hello app, collections demo,
`make selfhost-check` — and note any step whose output differs
from the page. That difference is a bug in the page.

## Common mistake

Running plain `make` and concluding the compiler is missing,
or treating `ld.lld` as a DLL to download. `make` alone builds
the seed by design; `ld.lld` is the LLVM linker, needed only
for cross-linking, installed with `sudo apt install clang lld`
on Debian/Ubuntu. Native builds need neither it nor a DLL.
