# 0.117 — Valen-inspired group borrowing

Spike order was diagnostics/noalias first, then the churn
checker, with kill criteria set before implementation:
reject no currently-accepted corpus program, no material
checker-time regression, formal model must state the
invalidation rule cleanly.

Diagnostics: `--diag-json` in `bootstrap/diag.nx`
(one JSON object per line; notes keep severity "note" and
their own file/line/col, fixing the LSP regex-scrape
misattribution path for consumers that switch). Noalias
audit found borrow_mut/slices/string/receiver unprovable as
parameters; only fresh call-site sret/indirect buffers got
`noalias`, frontend and seed, declaration sides plain.

Group borrowing is a small extension of `borrow_block`:
owner tag "#" (exclusive lock) plus a live alias sharing
root+descriptor means join the group instead of rejecting.
The shape tag comes from the live alias binding
(`group_alias_tag`), because record payloads do not carry
their kind byte. Existing lock/slice/shortening/closure
checks provide the churn rules unchanged.

Formal: `formal/group_borrow.smt2`, 8 theorems G1-G8,
69 total. Compat: examples parity vs 0.116 and Microdot
differential rebuild are in the release report. Based on
0.116; 0.115 concurrency contents are not claimed and a
rebase may be needed when it lands.
