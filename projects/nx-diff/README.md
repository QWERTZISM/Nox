# nx-diff — unified diff (item 13 tranche D)

Dogfoods `std/nx/difflib.nx` (SequenceMatcher + unified_diff),
with `std:nx/sys` and `std:stream` for binary-safe reads.

```sh
(cd projects/nx-diff && ../../nx build)
./projects/nx-diff/build/nx-diff [-u] [-U N] [--label NAME]
    [--label NAME] [-q] FILE1 FILE2
```

FILE may be `-` for stdin (read once). Headers carry no
timestamp (divergence from GNU; with `--label` the output
matches GNU `diff -u` byte-for-byte on the test corpus).
Missing final newline gets the GNU `\ No newline at end of
file` note. Binary input (NUL byte) prints
`Binary files X and Y differ`. No `-a/--text` force and no
recursive directory diff (labelled remainders); files over
64 MiB or with a line-count product over 16M error instead of
running the difflib DP unbounded. Hunk choices are difflib's
longest-match algorithm and can differ from GNU Myers on
ambiguous inputs. Exit 0 same / 1 differ / 2 error, like GNU.
