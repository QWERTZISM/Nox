# Website and docs: claims you can check

## The problem

A language website is where honest numbers go to die. The
badge says one version, the gate count is three releases
old, a load number measured under a client ceiling reads
like a server ceiling, and the limits section quietly
shrinks. Nox's own site had exactly this drift: at 0.99 the
in-tree website still wore a 0.92 badge and a 0.90 gate
count, and the publish copy was older still (0.87).

## Why this feature exists

0.100 is a documentation release: no compiler or stdlib
change, only the public face brought to the 0.99 state.
The website (in-tree `website/`, mirrored to the local
publish copy) now states the Go-parity queue 0.91–0.99 as
complete *as scoped*, with the ecosystem numbers labelled
the way ECOSYSTEM.md labels them: 93% of Go throughput
under a Python-client ceiling on a contended box (not a
server ceiling), smaller binary, faster startup, and RSS
~4× Go as the recorded loss. The limits stay on the page:
not stable/1.0, native Windows/macOS smoke owed, zero
external users, no third-party module ecosystem.

The part that keeps it true is mechanical, not editorial:
`tests/docs_examples.py` now also extracts every tutorial
lesson solution from `website/tutorial.html`, compiles and
runs it with the real driver, and requires the real output
to match the expected output the page shows. It also checks
that the website badge matches the driver version and that
the honest-limit phrases are present. A stale badge or a
broken example fails `make test`.

```Nox
import "std/vector.nx";
let claims = ["checked", "labelled", "gated"];
print(claims[0]);
print(claims[-1]);
```

```output
checked
gated
```

## What breaks without it

Without the gate, the next nine releases drift again: the
badge lags, a number loses its caveat in a copy edit, and a
tutorial lesson stops compiling when the language moves.
Readers cannot tell which claims were measured and which
were remembered. The check turns "we should update the
site" into a failing test with a file and line.

## Exercise

Open `website/index.html` and find one number. Trace it to
its in-tree report (ECOSYSTEM.md for the load numbers,
the README release sections for gate counts). Then change
the badge to a wrong version and run
`python3 tests/docs_examples.py` — watch it fail, then
restore it.

## Common mistake

Quoting the 93% without its labels. The load generator was
Python threads and the box was contended (load average
4.7–6.3); both servers were client-capped. The honest claim
is "at least this close under that harness", and the owed
work — a native load generator on a quiet box — is named
on the page next to the number.
