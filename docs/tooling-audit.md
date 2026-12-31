# Tooling audit gate (tranche D)

`tools/tooling/audit.py` is a standalone, clean-room verification
layer. It changes no compiler, stdlib or driver behaviour, and it is
not wired into `nx` or the Makefile yet (that wiring is a separate,
owner-visible step). Run it directly:

```
python3 tools/tooling/audit.py gate --checks todo,ct,migrate bootstrap std/nx
python3 tools/tooling/audit.py caps --deny-cap net app.nx
python3 tools/tooling/audit.py pkg examples/packages30/app
python3 tools/tooling/audit.py semantics --min-cited-pct 50
python3 tools/tooling/audit.py fuzz --seed 7 --count 20
python3 tools/tooling/audit.py stats --driver ./nixc --entry app.nx std/nx
python3 tools/tooling/audit.py lint-codes
python3 tools/tooling/audit.py fix file.nx [--write]
```

Exit codes are the contract: `0` clean, `1` findings, `2` usage or
fail-closed input error. `--json` (before the subcommand) emits the
full report as JSON.

## Fail-closed rule (4.3)

A missing path, an empty file set, an unparseable manifest/lock, an
unknown check, capability or kill-switch name, and a driver that
cannot run are all failures — never silent skips. The only way to
turn a check off is naming it: `--disable todo,ct` or
`NIX_AUDIT_DISABLE=todo,ct` (4.8 kill switches). Disabled checks are
printed in every report, so a green run cannot hide them.

## What each check does, and its limits

- **todo (4.23)** — `TODO`/`FIXME`/`XXX`/`HACK` comments must be
  annotated `TODO(owner, expires=YYYY-MM-DD): reason`. Expired,
  malformed or unannotated markers and `panic("not implemented")`
  stubs are errors; live annotated markers stay visible as info.
  The shipped `bootstrap/` + `std/nx/` tree is currently clean.
- **ct (4.22)** — a file that claims constant time, or defines a
  `ct_*`/`compare_digest` function, must carry an honest qualifier
  in the same file (source-level, lengths public, not machine-level,
  …), and secret-named values must not be compared with `==`/`!=`.
  Lexical only: passing proves labelling, not machine-level timing.
  Current tree findings: `std/nx/chacha.nx` (claim + `pyi3c_ct_equal`
  unqualified) and `std/nx/secrets.nx` (`secrets_compare_digest`
  unqualified). Fixing those labels is a stdlib edit, out of this
  tranche's scope, so they are reported, not hidden.
- **migrate (4.7)** — 14 diagnostic hints for Rust/Go/C shapes
  (`fn`, `func`, `println!`, `let mut`, `:=`, `package`, `-> i32`,
  …). Hints only: `fn main()` / `func main()` / `int main()` point
  at top-level code. **No `main()` entry point is implemented** —
  that remains deferred by owner decision.
- **caps (4.20)** — transitive import-closure capability report
  (`net fs process env ffi thread random`) with the import chain
  that reaches each capability; `--deny-cap net` fails the gate if
  the capability is reachable. Inference is by module name plus
  `extern`/`getenv` use. It is a reporting/denial aid, not a
  sandbox: unresolved imports are reported as unknown, never
  assumed pure, and an unlisted OS seam would be missed.
- **pkg (4.21)** — frozen/offline hygiene: `nix.lock` present and
  parseable, lock root matches the package, `locked_by` recorded,
  every dependency pinned exactly (no `^`/`*` ranges) and present
  in the lock, non-path origins carry a sha256 pin, and no network
  URLs appear in manifest or lock.
- **semantics (4.10)** — maps the 54 `**Sx.y**` rules defined in
  `SEMANTICS.md` to test files citing them: 31 cited, 23 with no
  citing test, 0 orphan citations. "Uncovered" means no test cites
  the rule id; a rule may still be exercised without citing it.
  `--min-cited-pct` turns the report into a gate.
- **fuzz (4.9)** — seeded differential harness: deterministic small
  programs in the shared seed/frontend subset (bounded arithmetic,
  no overflow/div-zero by construction) built under two driver
  configurations and compared on outcome class + stdout. Default is
  `./nixc -O0` vs `./nixc -O2`; `--left/--right` select other
  drivers (e.g. seed vs `nxc-self`). `--dry-run` prints the corpus
  hash without running; `--keep-dir` saves mismatch repros. This
  complements the in-language `std/fuzz.nx` engine, which fuzzes
  library targets, not compiler configurations.
- **stats (4.8)** — per-file/total lines, functions and imports,
  plus optional whole-driver wall time and output size. Per-pass
  timings and driver pass kill switches do **not** exist yet; they
  need a bootstrap/driver change and are labelled as such in the
  report rather than approximated.
- **lint-codes / fix (4.17)** — registry of the 24 lint/vet codes
  actually emitted, numbering gaps (`L002`, `L004` are unassigned),
  the 35 audit codes, and an autofix table. Only two transforms are
  safe enough to apply automatically — `fn name(` → `function name(`
  (never `fn main`) and `x == true` → `x`; every other code is
  report-only with the reason stated. `fix` is a dry run unless
  `--write` is given.

## Verification

`tests/p5_tooling.py` — 51 checks, pure Python plus a real
seed `-O0` vs `-O2` differential run. The seed-vs-frontend
differential is labelled skipped when `nxc-self` cannot run on the
host (missing LLVM), never counted as passed.

## Tranche H(P6 tooling2)

### Resident checker JSONL (4.15/4.16)

`tools/tooling/checker_jsonl.py [--driver ./nxc-self]` stays resident on stdio only (no socket, no file writes): one JSON object per line in/out, schema v1 (`{"v":1,"id":…,"method":…,"params":{…}}` → `{"v":1,"id":…,"ok":true,"result":…}` or `ok:false` with `error.code/message`). Methods: `ping`, `check`, `hover`, `def`, `symbols`, `shutdown`. The target program is **never executed**: `check` runs only `<driver> check <file> --diag-json` (fixed argv, no shell) plus lint; hover/def/symbols are lexical (`lsp_analysis`, cached by content hash) and labelled `lexical:true`, with unknown words returning `null` contents rather than an invented type, and cross-file definition resolution not claimed. `params.text` is an unsaved-buffer overlay for hover/def/symbols; `check` refuses a buffer that differs from disk (checking it would need a temp file, and this tool writes nothing). Bad version/method/JSON, missing files and empty path lists are error responses, never crashes or silent empties.

### Doc semantic map (4.25)

`tools/tooling/docmap.py [--format json|md] [--out FILE] [--max-undocumented N] [paths…]` (defaults: LANGUAGE/STDLIB/ SEMANTICS/TOOLING, docs/handbook, std/nx) maps symbols ↔ doc sections ↔ `S<n>.<m>` semantics rules: per-symbol kind/file/line/ signature/doc-comment/mentioning sections, per-section rule citations, rules defined-but-uncited outside SEMANTICS.md itself, citations of undefined rules, and the undocumented list (no doc comment and no mention). Lexical and labelled: a mention is the name as a word in a section — common names (`get`, `first`) match prose, so counts are a floor for review, not proof of coverage. Current default tree: 4,066 symbols, 1,467 documented / 2,599 undocumented, 54 rules defined, 8 cited outside SEMANTICS.md.

### Generic-cap diagnostics (4.18)

`audit.py generics <paths>` / gate check `generics` estimates
distinct generic instantiations lexically against the driver cap
of 512 emitted generic function instances
(`bootstrap/frontend_types.nx`: `emitted_count>=512` rejects).
Over cap is `A1801` (error), ≥75% is `A1802`, nesting depth ≥4 is
`A1803`, and `A1804` (info) records the diagnostic gap: the driver
reject is the bare string `generic instance limit` — no instance
name, count, cap value or site. The estimate includes generic
types and does not follow imports, so it can over-count; it is an
early warning, not the driver's accounting. `std/nx` currently
estimates 143 distinct. Fixing the driver message is a bootstrap
change, out of scope here.

### Named size profile + PGO (6.2/6.5) — report only, labelled

`audit.py profile [--name debug|speed|size|pgo-generate|pgo-use]
[--driver ./nxc-self]` probes the flags the driver itself
advertises (`-O0/-O2/-g/--cpu/--libc/…`) and reports each named
profile as supported or missing its flags, with its kill switch
(`NIX_PROFILE=…`, `NIX_PGO=generate|use:<file>|off`). **The driver
has no `-Os` size profile and no PGO flags yet, and it does not
read those kill switches** — adding them is a bootstrap/driver
change, out of this tranche's scope. Requesting `size` or a PGO
profile exits 1; it is never silently mapped to `-O2` and called
size/PGO. `debug` (`-O0 -g`) and `speed` (`-O2`) are supported.

### Structured diagnostics (4.4)

`audit.py --diag-json <check> …` emits findings as JSON Lines in
the driver's diagnostic shape (`{file,line,col,severity,message}`
plus `code`, `source:"nix-audit"`, `v:1`). `audit.py diag-golden`
runs an 8-case golden corpus through the real driver
`check --diag-json`, validating the exact schema
(`file/line/col/severity/message`, severity error|note) and exact
line/col/message per case — including the known quirk that a
duplicate-variable error in a 2-line file reports line 4, captured
as-is so fixing it updates the corpus deliberately.

Verification: `tests/p6_tooling.py` — 45 checks, 0 labelled skips on this host (real `nxc-self` check/diag-golden/profile runs; a marker program proves check never executes the target). Note: audit codes grew 35 → 39 (`A1801`–`A1804`), so the count assertion in `tests/p5_tooling.py` needs its integration bump.