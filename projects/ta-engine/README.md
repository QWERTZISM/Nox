# ta-engine — a real Nox systems project

Deterministic technical-analysis engine shipped in-tree as the P2
item 5 "real systems project" evidence. It is a two-package Nox
project: `indicators/` (library package: EMA, RSI, pin-bar scoring,
signal classification — pure scalar math) and `app/` (application
package depending on it by path, with a format-2 `nix.lock`).

The app exercises, in ordinary project code: package dependencies
with compiler constraints, `Vector<double>` series storage,
move-only `Report` values transferred into/out of a
`Vector<Report>`, `HashMap<string,int>` signal tallies, and
`parallel_run` checksum workers with a mutex. Output is scaled
integers so the golden result is exact on every target.

Run it (from the repository root, after `make nxc-self`):

    cd projects/ta-engine/app
    ../../../nx lock --locked
    ../../../nx run --locked
    ../../../nx test --locked
    ../../../nx fmt --check main.nx src/series.nx ../indicators/main.nx
    ../../../nx lint main.nx src/series.nx ../indicators/main.nx
    ../../../nx doc ../indicators/main.nx

`tests/release.py` in the repository root runs all of the above in
`make test` and compares stdout with the golden output recorded
there. The compute core (`app/src/series.nx`) is additionally built
with `--audit-heap` and must report zero live blocks.
