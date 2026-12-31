> Historical summary. See [snapshot checks](SNAPSHOT.md) for current evidence and missing records.

# Nox 0.122.0 — Verification and Audit Index

This page indexes the proof, audit, and gate evidence for the first public
release of **Nox 0.122.0** (the language formerly presented as NIX; see
[`../../MIGRATION-NOX.md`](../../MIGRATION-NOX.md) — the rename is branding
only, and the `nx` CLI, `.nx` source files, `std:nx` imports, and existing
environment-variable names are unchanged).

Read this page with its limits, not instead of them:

- **Nox 0.122.0 is not Stable.** It is a first public release, not a 1.0 /
  stability commitment. Interfaces may still change.
- **Nox is not a verified compiler.** Rocq proofs cover modelled subsets and
  selected translation-validation paths. The translator/frontend outside the
  proved fragments, the LLVM backend, and the C seed/runtime boundary remain
  trusted. Nothing here should be read as an end-to-end verified-compiler
  claim.

Consolidated report: [REPORT.md](REPORT.md).

## Headline counts

| Evidence | Result |
| --- | --- |
| Full gate, both LLVM configurations | item 29 single clean gate (30 Dec 2026, serialised quiet host, no rerun substitution): LLVM 19.1.1 **169/169 suites, 93,907 checks pass / 0 fail / 16 skip**; LLVM 17.0.6 **169/169 suites, 93,940 / 0 / 14**; hello 6,120 B, selfhost byte-identical both. (Item 28 gate was 158/158 each, rerun-substituted.) |
| Rocq declarations closed | **983/983** (item 29 closure; 953 at item 28) |
| Rocq traceability (69 clauses) | **7** PROVED-SUBSET / **39** PARTIAL / **14** TEST-ONLY / **9** TRUSTED / **0** OPEN |
| Release criteria (71 items) | **40** verified / **26** partial / **2** prior pass / **1** failed / **2** insufficient |
| `unsafe` sites in tree (audit inventory) | **1,567** |

The one failed release criterion is **N60 (security reporting channel)**:
it remains pending enablement of **GitHub private vulnerability reporting**
for the public repository. Until that is enabled and confirmed, do not treat
the security-reporting path as established. See the security summary below.

Partial, test-only, trusted, and insufficient items above are real
remaining gaps, not rounding. The linked reports name them clause by clause
and item by item; this index does not upgrade any of them. Release claims
are scoped to the verified surface; payload enums, LSP rename/cross-file,
DWARF column detail, warm-compile floor, and named performance gaps are
roadmap items, not release claims.

## Final audit

- Item 29 campaigns (original unavailable) — fuzz
  **1,000,000 inputs** both frontends, 0 crash/hang; differential
  **100,000 programs** IR-compared, 5,000 x 2 executed, 0 mismatches;
  reference model **50,000 evaluated**, 2,500 executed exact (subset
  labelled). Two frontend bugs found and fixed with regressions.
- Item 29 formal closure (original unavailable) —
  module-private visibility, checkpoint contract, traceability open
  clauses closed as scoped claims (0 OPEN), Rocq 983/983.
- Item 29 security closure (original unavailable) —
  the 4 needs-validation findings resolved (below).
- Item 28 final audit (original unavailable)
  (`evidence/item28-final-audit.md`) — the consolidated final-audit evidence
  for this release: gate counts, audit findings and their disposition, and
  the remaining labelled gaps behind the headline numbers above.

## Rocq formal evidence

All under [`../../formal/rocq/`](../../formal/rocq/):

- [ASSURANCE.md](../../formal/rocq/ASSURANCE.md) — what the formal work does
  and does not assure, in plain terms, including the boundary between proved
  subsets and trusted components.
- [THEOREMS.md](../../formal/rocq/THEOREMS.md) — the theorem inventory:
  983/983 declarations closed, stated per theory.
- [TRACEABILITY.md](../../formal/rocq/TRACEABILITY.md) — clause-by-clause
  mapping from language semantics to proof status:
  7 PROVED-SUBSET / 39 PARTIAL / 14 TEST-ONLY / 9 TRUSTED / 0 OPEN
  (69 clauses). This is the authoritative place to check whether any given
  language guarantee is proved, partially proved, only tested, trusted, or
  still open.
- [TRUSTED_BASE.md](../../formal/rocq/TRUSTED_BASE.md) — the trusted base:
  everything a proof result still depends on (including the LLVM backend and
  the C seed/runtime boundary) and therefore everything that keeps this from
  being a verified-compiler claim.

## Security summary

Summary only; no exploitable detail is published here.

- The final audit confirmed **7 security findings, all 7 fixed** in this
  release.
- **The 4 needs-validation items were resolved in item 29**: static-file
  symlink escape confirmed and fixed (canonical containment, escape 403);
  JWT caller duties confirmed and fixed (timed verify requires `exp`,
  strict verify requires `exp`+`iss`+`aud`); checkpoint same-stack
  runtime-tested (migrated tasks rejected -22, no crash) plus a checker
  gate against jumping over live cleanup; CI actions SHA-pinned with
  https apt and fingerprint-checked signing key. Regression suite
  `tests/item29_security_closure.py` 7/7.
- **OSV dependency scan run** (user-approved, public package names
  only, 16 packages): runtime/system libraries 0 known
  vulnerabilities at queried Ubuntu 24.04 versions; build-host
  gcc-13 (8 IDs) and python3.12 (31 IDs) have findings - host
  tools, not shipped; fix is host/CI package updates. System
  libraries are dynamically linked/unpinned, so this describes
  the queried versions, not every deployment.
- **N60 remains failed/pending**: the security reporting channel depends on
  enabling GitHub private vulnerability reporting on the public repository,
  which had not been enabled/confirmed at release time. Do not send sensitive
  reports through public issues in the meantime; wait for the private channel
  to be announced as enabled.
- The tree contains **1,567 `unsafe` sites** by audit inventory. `unsafe`
  code is outside the safe-language guarantees; its presence is inventoried
  and audited, not proved. Cryptographic code in the tree is unaudited and
  should not be relied on as audited cryptography.

## How to read these results

1. Start with [ASSURANCE.md](../../formal/rocq/ASSURANCE.md) for the honest
   scope of the proofs.
2. Use [TRACEABILITY.md](../../formal/rocq/TRACEABILITY.md) before citing any
   specific guarantee as "proved" — most clauses are PARTIAL, TEST-ONLY, or
   TRUSTED; 0 clauses are OPEN, but PARTIAL/TEST-ONLY/TRUSTED is not
   PROVED.
3. Use the item 28 final audit (original unavailable) for the
   gate and audit evidence behind the item-28 gate and the 40/26/2/1/2
   criteria outcome; item-29 results are summarized above.
4. Keep the labels attached: **not Stable**, **not a verified compiler**,
   N60 pending enablement.
