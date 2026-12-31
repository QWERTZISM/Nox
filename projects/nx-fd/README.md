# nx-fd — fd-subset finder (item 13 tranche D)

Dogfoods `std/walk.nx` (deterministic walk + `.gitignore`) and
`std/regex_linear.nx`.

```sh
(cd projects/nx-fd && ../../nx build)
./projects/nx-fd/build/nx-fd [-HIpFis] [-t f|d|l] [-d N]
    [PATTERN] [PATH...]
```

No PATTERN lists everything under PATH (default `.`). First
positional is the pattern, the rest are roots; flags may follow
the pattern. Smart case by default (no uppercase in pattern =
case-insensitive), `-i`/`-s` override, `-F` literal substring,
`-p` matches the displayed path instead of the name. Hidden
entries are skipped unless `-H`; `.gitignore` is respected
unless `-I` (with `-H -I`, `.git` is entered too). `-t` is
repeatable. Output is deterministic walk order (divergence from
fd's parallel order), directories with trailing `/`, leading
`./` stripped. Exit 0 search completed (matches or not, like
fd/find), 2 usage/regex/IO error.
Note: `std/walk.nx` cannot currently compose with `std:nx/*`
modules (duplicate host-seam extern declarations, verified);
this app uses the seam directly for writes/stat.
