# nx-grep — ripgrep-subset search (item 13 tranche C)

Dogfoods `std/walk.nx` (deterministic walk + `.gitignore`) and
`std/regex_linear.nx` (linear-time regex).

```sh
(cd projects/nx-grep && ../../nx build)
./projects/nx-grep/build/nx-grep [-iFclvna] [--no-ignore]
    [--no-line-number] [--max-depth N] PATTERN [PATH...]
```

No PATH searches `.` respecting `.gitignore`; file PATHs are
searched directly. Output `path:line:content` in deterministic
walk order (divergence from rg's parallel order). Binary files
are skipped unless `-a` (printed line stops at the first NUL).
Files over 64 MiB error per file; reads stream in 64 KiB chunks.
Flags must precede PATTERN. Exit 0 match / 1 none / 2 error.
Note: `std/walk.nx` cannot currently compose with `std:nx/*`
modules (duplicate host-seam extern declarations, verified);
this app uses the seam directly for writes/stat.
