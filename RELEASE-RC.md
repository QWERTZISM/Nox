# Nox Bootstrap 0.122.0 — RC/dev snapshot release notes (mission Phase 6)

**Label: RC/dev snapshot, local only. Not Stable, not 1.0, not
published.** Stable is not declared because P0 evidence remains
open (see below); RC is the correct label while required
evidence is missing. This snapshot was packaged with
`release.py --allow-placeholder-security-contact` because the
security reporting channel is still github.com/QWERTZISM/Nox (N60); a
public release must not ship that way.

## Addendum (29 Dec 2026): item 28 full audit A–H

Supersedes the gate/criteria numbers in the addenda below
(kept as dated history). Gate 163 unique suites; B ran
158/158 on both LLVMs rerun-substituted (19.1.1 92,757/0/9,
17.0.6 92,789/0/9 checks) after fixing the Windows crt TLS
bug behind the old Wine failures; C–G added 5 suites, H
reran assurance (ALL PASS, Rocq 953/953, traceability
68: 7/37/12/9/3), selfhost byte-identical, hello 6,120 B,
structure/docs/item-28 suites — no single clean 163 run
claimed. Unsafe recount 1,567 (900/42/625), channel ×6
fixed, checkpoint ×2 contained/labelled. Security audit:
7 confirmed fixed / 4 needs-validation / 4 rejected,
secrets 0. Criteria re-scored **40 verified / 26 partial /
2 prior / 1 failed (N60) / 2 insufficient** (N17 moved).
Still RC/dev, not Stable, unsigned, N60 owner-blocked.
Full report: evidence/item28-final-audit.md.

## Addendum (28 Dec 2026): Rocq R1-R6 + F1 checked

Supersedes owner-input item 3 below ("Rocq provisioning
route/version pin (R1-R6 unchecked)"), kept as dated Phase 6
history: Coq 8.18.0 is provisioned locally
(formal/rocq/PROVISIONING.md) and R1-R6 plus F1
frontend-to-model-IR refinement are checked — 98 theorems +
109 lemmas + 67 examples = 274 declarations, 274/274
assumptions closed. F1 check_real_sound: 500/500 actual
frontend outputs accepted with equal outcomes, 1000/1000
textual mutants rejected, straight-line int fragment only.
N14 remains partial in the P0 list below (opt-in prototype,
not shipped-pipeline default); LLVM, C seed/bridge, runtime,
Python IR translator and frontend outside the F1 fragment
remain trusted. Still not Stable; N60 and the other owner
inputs below are unchanged.

## Addendum (28 Dec 2026): item 5 per-API unsafe/FFI audit

Every unsafe block, unsafe impl, and extern declaration
in shipped std/ + bootstrap/ .nx was audited and
classified (1,288 post-fix sites: 699 blocks, 36 impls,
553 externs; a/b/c/d = 1,111/110/10/57). Ten bug groups
were fixed with regression tests, including three
safe-code segfaults (forged Context.from_state, channel
payload-size confusion, c_format format mismatch), the
RwLock.get and Context.value races, POSIX seam
destroy-while-in-use races and double thread join, an
unbounded X11 buffer write, two wrong Win32
declarations, and signal-wait timeout truncation; two
proven-dead X11 externs were removed. Summary:
evidence/unsafe-audit-item5-20261228.md. N24 stays
partial in the P0 list below: the audit is complete,
but same-size channel type confusion, checkpoint
longjmp, the XCreateIC variadic declaration, public
raw-handle constructors, handle ABA, and the Windows
seam races need design changes. Still not Stable; N60
unchanged.

## Addendum (28 Dec 2026): items 3-4 full gate + benchmark

Item 3 full test gate, both backends, failures labelled
(Wine environment failures; no clean gate claimed):
LLVM 19.1: 96/100 suites, 21,923 pass / 12 fail / 7 skip.
LLVM 17: 97/100 suites, 21,925 pass / 10 fail / 7 skip.
Item 4 quiet-host benchmark vs clang C, 42 programs:
geomean runtime ratio Nox/C 0.9908 (0.9886 over the 41
comparable with the prior run's 0.985); binary median
14,384 B, hello 6,120 B; compile median 0.189 s,
session-labelled, Nox/C compile ratio 1.11x. Evidence:
evidence/benchmark-item4-20261228.md. The Blood half is
BLOCKED pending owner approval to execute the Blood
tree; it was not executed and no Blood number is claimed
here. Mission criteria unchanged: 39 verified / 27
partial / 2 prior / 1 failed (N60) / 2 insufficient of 71.
Still not Stable; N60 unchanged.

## Verified scope

- Linux x86-64 native, LLVM 19.1.1 primary; LLVM 17.0.6 build +
  full-suite attempt (Phase 5, labelled failures).
- Self-hosting byte-identical (stage2 == stage3), standalone,
  clean-extraction build + hello + profile applications.
- Mission criteria after Phase 6: see final report / BACKLOG.
  Verified-now only from fresh evidence; partial/prior/failed/
  insufficient are listed, not hidden.

## Observable changes in this mission (old -> new, migration)

| Change | Old | New | Migration |
|---|---|---|---|
| Argon2 absence (Phase 1) | binary hard-linked libargon2; absence = loader death before main | dlopen seam; absence = `available false`, hash err 38, exit 0 | none; hashing still requires libargon2 and fails closed |
| Security gate (Phase 1) | release.py packaged with placeholder contact | refuses unless dev-snapshot flag | owner supplies real channel (N60) |
| Diagnostics (Phase 4) | bare JSON lists | versioned `nix-diag/1`, `nix-findings/1`, `nix-test-results/1`, `nix-search-index/1` with char_col | machine consumers pin schema names |
| IR output (Phase 4) | no producer stamp | first line `Nox IR 0.122.0` | IR remains internal, no stability promise |
| LLVM 17 memmove (Phase 5) | `@llvm.memmove` used, only memcpy declared; LLVM 17 rejected module | memmove declared when copy used | none; bug fix |
| Docs/manifest (Phases 1-6) | stale manifest, SEMANTICS title 0.53, MIGRATION to 0.120, SECURITY/PACKAGES contradiction | regenerated manifest, titles current, MIGRATION to 0.122, trust boundaries reconciled, SBOM/provenance added | none |

No syntax change, no public API removal, must-use Result /
checked arithmetic / bounds / ownership / Send-Sync preserved.

## P0 still open (why not Stable)

N11/N12 previous-driver upgrade/recovery (prior pass only; no
previous driver supplied), N14 translation-validation subset,
N17/N53 clean full gate both backends (wine/profile/TSan
labelled failures), N19 limit-boundary completeness, N24
per-API unsafe audit (audit done 28 Dec, design
remainders open), N29 OS-failure depth, N47 quiet-host
performance rerun, N54 native non-Linux targets, N55 public CI
runs, N57 independent-environment reproducibility, N58 signing
(owner), N60 security channel (owner, failed).

## Owner inputs required before any public/Stable release

1. Real private security reporting channel (N60) — replace the
   SECURITY.md placeholder; remove the dev-snapshot flag.
2. Signing identity/keys + provenance publication route (N58);
   verify signature from a separate system.
3. Rocq provisioning route/version pin (R1-R6 unchecked).
4. Support owner, support window, advisory process, end-of-
   support date (N64); public repository/CI enablement (N55).
5. Native Windows/macOS smoke hardware/CI (N54/N42).
6. Independent consumers (N71), newcomer study (N09),
   quiet-host benchmark rerun (N47/N51) — item 4 rerun done
   28 Dec 2026 vs C only (42 programs, geomean Nox/C 0.991,
   binary median 14,384 B, compile absolute session-labelled;
   evidence in the mission tree, summary in the release
   bundle reports/BENCHMARK-ITEM4-20261228.md). Blood half
   still open: toolchain execution needs owner approval.
