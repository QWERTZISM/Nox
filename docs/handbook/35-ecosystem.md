# Ecosystem proof: one API in Go and Nox

## The problem

A language can have every library on a checklist and still
fail the only test that matters: write a real service with
them, all at once, and compare it against the incumbent.
Checklists hide composition bugs — auth that fights the
metrics endpoint, a database pool that breaks across worker
processes, error bodies that drift from the contract.

## Why this feature exists

0.91–0.98 built the Go backend surface piece by piece
(net/http, context, database/sql, encoding, TLS, observability,
testing, tooling). 0.99 is the proof item: the same items
API written in Go (`examples/ecosystem/go`) and in Nox
(`examples/ecosystem/nix`) — routing, middleware auth,
JSON CRUD over SQLite, Prometheus metrics, health probes —
with a contract test that runs the identical 27 requests
against both and compares the responses byte for byte, and
a serialized load comparison. The full report, numbers and
limits are in ECOSYSTEM.md at the tree root.

```Nox
function greet(name:string):string {
    return concat("hello ", name);
}
print(greet("ecosystem"));
```

```output
hello ecosystem
```

## What breaks without it

Without a composition proof, "Go parity" is nine separate
claims that were never true at the same time. The contract
test is what caught the real papercuts: framework error
bodies use Python JSON spacing where Go is compact, and a
`function main()` entry is silently never called. Both are
recorded in ECOSYSTEM.md; the first is worked around in the
sample, the second is an owed diagnostic.

## Exercise

Build both twins (commands in `examples/ecosystem/README.md`),
create an item with `curl` against each, and diff the
responses. Then run `python3 tests/ecosystem.py` and read
the contract sequence in the test — add a request of your
own (for example a name with a quote in it) and check both
sides still agree.

## Common mistake

Comparing only parsed JSON. Two services can agree on the
parsed value and still break clients that compare bytes,
cache on bodies, or sign payloads. The contract compares
status, body bytes and the service/request-id headers —
and where bytes legitimately differ (`/healthz`, `/metrics`
shape), the test says so and compares semantically instead
of pretending identity.
