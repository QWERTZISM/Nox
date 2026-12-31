# Nox 0.122.0 split source snapshot

Extract both ZIPs into the same parent directory. They create sibling
directories. From that parent, use GNU Make, a C17 compiler and LLVM 19.1
or 17 on Linux x86-64.

```sh
make -C nox-c-seed nixc
make -C nox-self-hosted nxc-self
make -C nox-self-hosted selfhost-check
./nox-self-hosted/nxc-self --version
```

The first command builds the bootstrap compiler. The second can also
build the sibling seed automatically. With an existing C seed, use
`make -C nox-self-hosted C_SEED=/absolute/path/to/nixc nxc-self`.
With a compatible existing Nox driver you can skip the C frontend
entirely using `make -C nox-self-hosted upgrade SEED=/absolute/path/to/nxc-self`.
That route produces nxc-next.

The seed contains the C frontend. The self-hosted tree includes the
Nox frontend, runtime, native bridge, libraries, tools and tests.
Both trees use the same LLVM adapter (src/backend.c and src/backend.h).
No prebuilt compiler is included. The seed alone supports a subset of
the language. Use the self-hosted driver for application development.

The original build and release documents describe the combined tree.
For this split use the commands above. Full project tests and source
audits that inspect src/nix.c or seed headers require the combined
layout. To restore it, copy nox-c-seed/src into nox-self-hosted/src
(merge the contents) and restore the original build rules with
`cp nox-self-hosted/Makefile.combined nox-self-hosted/Makefile`.
See nox-self-hosted/docs/verification/SNAPSHOT.md for current limits.
This development snapshot is unsigned and has no full-suite pass.
