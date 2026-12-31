# Pinned Coq provisioning (R6, reproducible)

The proofs are checked with exactly one pinned toolchain:
**Coq 8.18.0** (Ubuntu 24.04 noble packages
`8.18.0+dfsg-1build2`, compiled with OCaml 4.14.1), extracted
locally. No sudo, no system install. Coq is development-only:
the shipped Nox compiler builds and runs offline without it;
`check.sh` exits 3 (proofs NOT checked, never a pass) when no
coqc is found.

User decision 27 Dec 2026: Ubuntu Coq 8.18 extracted locally
(over pinned Rocq 9 via opam).

## Reproduce the toolchain

```
mkdir -p ~/workspace/toolchains/coq-8.18/debs
cd ~/workspace/toolchains/coq-8.18/debs
apt-get download coq=8.18.0+dfsg-1build2 \
  libcoq-core-ocaml=8.18.0+dfsg-1build2 \
  libcoq-stdlib=8.18.0+dfsg-1build2 \
  libfindlib-ocaml=1.9.6-1build4 \
  libstdlib-ocaml=4.14.1-1ubuntu1 \
  libzarith-ocaml=1.13-2build4 \
  ocaml-base=4.14.1-1ubuntu1
sha256sum *.deb   # must match the table below
cd ..
for d in debs/*.deb; do dpkg-deb -x "$d" root/; done
```

Wrapper `~/workspace/toolchains/coq-8.18/coqc` sets
`COQLIB=root/usr/lib/ocaml/coq` and
`OCAMLFIND_CONF=./ocamlfind.conf` (findlib paths rewritten to
the local root), then execs `root/usr/bin/coqc`.
`check.sh` lookup order: `$NIX_COQC`, `coqc`/`rocq` on PATH,
then that wrapper. A different Coq version on PATH is usable
for development but is not the pinned assurance toolchain;
the R6 gate evidence was produced with 8.18.0.

## Package hashes (SHA-256, as downloaded)

| Package | Version | SHA-256 |
|---|---|---|
| coq | 8.18.0+dfsg-1build2 | 22897a17a75d8930276f5eedd5cd29ac940f1ab4d4661b6a49ccc63577e54d3b |
| libcoq-core-ocaml | 8.18.0+dfsg-1build2 | 027c8fb39db20de4910f8a75e0b9a32c0fbc27c6f532375ed7604757f71c12a9 |
| libcoq-stdlib | 8.18.0+dfsg-1build2 | af139bb3af8c71b5e991944a61eef5bba28038a715f71146fa046241bb614b23 |
| libfindlib-ocaml | 1.9.6-1build4 | c22df5a71fc8c59ddcf5d3dd0d9f07eecb07440f7bb41f0681e4727dc1b76640 |
| libstdlib-ocaml | 4.14.1-1ubuntu1 | 0cfd085866f8b215b22bb47c5da9ff9a04fddb25b75e131ba76542d8e3027287 |
| libzarith-ocaml | 1.13-2build4 | b7319d0b5567916991fd2d76ad6e07eb41cba377f66c4979f5fbefbd90153861 |
| ocaml-base | 4.14.1-1ubuntu1 | 58efc8df3c84db7ca31a7b5312a60ec416ed417953882c0cbe108f69d1dd35d7 |

Verified: `The Coq Proof Assistant, version 8.18.0, compiled
with OCaml 4.14.1`; a trivial theorem compiles with
`Print Assumptions` "Closed under the global context".

## One-command assurance gate

```
bash formal/rocq/assurance.sh
```

Runs check.sh, tools/inventory.py, tools/traceability.py and
differential/vm_crosscheck.py in order with timings.
Exit 0 = all pass; 1 = a gate failed; 3 = coqc absent,
proofs NOT checked.
