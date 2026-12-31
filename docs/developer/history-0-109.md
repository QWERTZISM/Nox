# 0.109 — BUILDING.md + README quickstart

Documentation tranche fixing the build friction hit with the
0.102 zip (plain `make` only builds the C seed `nixc`; no
`nxc-self`/`app.nx` guidance; missing `std/host.o`; `ld.lld`
not found). BUILDING.md exact verified chain
`make nxc-self std/host.o std/nx_host.o nx-tools`, hello app,
collections demo, selfhost-check, LLVM 19.1/17 requirement,
troubleshooting; README Quickstart above the release history;
website install snippet corrected to the same chain;
tests/building_docs.py gates the documented chain against the
Makefile. No language/stdlib change. Gates 12,378 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.108 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; upgrade+recovery from 0.108 verified (see release report).
