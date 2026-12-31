# 0.100 — website/docs to the 0.99 Go-parity state

Why: the public face lagged the code by seven releases —
in-tree website badge 0.92 with a 0.90 gate count, publish
copy at 0.87, no mention of the completed 0.91–0.99
Go-parity queue. Claims that are not gated drift.

How: documentation-only release, compiler and stdlib
unchanged (version strings only). `website/index.html`
gains the Go-parity section (one card per item 0.91–0.99),
the ecosystem numbers with their labels (Python-client
ceiling, contended box, RSS loss), updated gate count and
limits (native Windows/macOS smoke owed, zero external
users, no third-party module ecosystem, not stable/1.0).
`website/tutorial.html` gains list/dict-literal and
checked-arithmetic lessons. Handbook ch36 and this page
record the tranche; the publish-local website copy is
mirrored byte-for-byte. Website render screenshots
(desktop + mobile) remain owed — no screenshot tooling on
the build box; the Nui images on the page are real program
output from earlier tranches.

Gate: `tests/docs_examples.py` now extracts every tutorial
lesson solution, compiles and runs it with the real driver,
and requires real output to match the page; it also checks
the website badge against the driver version and the
presence of the honest-limit phrases, so the site cannot
silently go stale again.
