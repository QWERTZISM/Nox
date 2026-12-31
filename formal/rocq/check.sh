#!/usr/bin/env bash
# Rocq assurance gate. Exit 3 = coqc absent, proof NOT checked
# (never a pass). Exit 1 = check failure. Exit 0 = all .v files
# compiled by pinned Coq 8.18, no Admitted/Axiom, headline
# Print Assumptions all "Closed under the global context".
#
# Toolchain lookup order:
#   1. $NIX_COQC (explicit path to coqc or wrapper)
#   2. coqc / rocq on PATH
#   3. ~/workspace/toolchains/coq-8.18/coqc
#      (Ubuntu noble Coq 8.18.0 debs extracted locally, no
#       system install; wrapper sets COQLIB/OCAMLFIND_CONF)
set -u
cd "$(dirname "$0")"
COQC=""
if [ -n "${NIX_COQC:-}" ] && [ -x "${NIX_COQC}" ]; then
  COQC="${NIX_COQC}"
elif command -v coqc >/dev/null 2>&1; then COQC=coqc
elif command -v rocq >/dev/null 2>&1; then COQC="rocq compile"
elif [ -x "$HOME/workspace/toolchains/coq-8.18/coqc" ]; then
  COQC="$HOME/workspace/toolchains/coq-8.18/coqc"
fi
if [ -z "$COQC" ]; then
  echo "rocq check: coqc not found -- Rocq proofs NOT checked." >&2
  echo "Provision Coq 8.18 locally (see README.md) or set" >&2
  echo "NIX_COQC=/path/to/coqc." >&2
  exit 3
fi
echo "rocq check: using $COQC"
$COQC --version || exit 1
fail=0
for f in theories/*.v; do
  if grep -Eq '(^|[[:space:].])(Admitted|Axiom|Parameter|Hypothesis)([[:space:].]|$)' "$f"; then
    echo "FAIL $f: Admitted/Axiom/Parameter/Hypothesis forbidden (TRUSTED_BASE.md)"
    fail=1
  fi
done
[ "$fail" -ne 0 ] && exit 1
out="$(mktemp)"
trap 'rm -f "$out"' EXIT
# Dependency order: Core <- Soundness <- Correspondence
# <- TranslationValidation, Soundness <- Concurrency,
# then any remaining theories/*.v.
ordered=""
for f in theories/Core.v theories/Soundness.v theories/Correspondence.v theories/TranslationValidation.v theories/Concurrency.v theories/RealIR.v theories/F2.v theories/Checker.v theories/Cache.v theories/Codegen.v theories/Targets.v theories/StdTools.v theories/Expansion28.v; do
  [ -f "$f" ] && ordered="$ordered $f"
done
for f in theories/*.v; do
  case " $ordered " in *" $f "*) ;; *) ordered="$ordered $f";; esac
done
for f in $ordered; do
  echo "coqc $f"
  $COQC -Q theories Nox "$f" >>"$out" 2>&1 || { cat "$out"; exit 1; }
done
cat "$out"
closed="$(grep -c 'Closed under the global context' "$out" || true)"
echo "rocq check: Print Assumptions closed count = $closed"
if [ "$closed" -lt 1 ]; then
  echo "FAIL: no closed-assumptions headline theorem found" >&2
  exit 1
fi
if grep -Eq '^(Axioms:|Variables:)' "$out"; then
  echo "FAIL: unclosed assumptions present" >&2
  exit 1
fi
echo "rocq check: all .v files compiled, no Admitted/Axiom, assumptions closed"
