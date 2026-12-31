#!/usr/bin/env bash
# Differential tie-in (R1/R2 model vs compiled Nox).
# Programs are staged beside a copy of std/ because imports
# resolve relative to the entry directory.
#   sum55/arith/overflow/divzero/index_oob  (R1)
#   fact            -> 120        (factorial_120)
#   closure_str_vec -> 42/abcde/5/3/30
#                      (closure_capture_42, string_concat_len,
#                       vec_push_index_len)
#   defer_nested    -> 9 3 2 4 1 7 (nested_cleanup_order)
#   mustuse_two     -> true/true  (must_use_two_checked_*)
#   mustuse_reject  -> build rejected (one of two unchecked)
#   move_reject     -> build rejected (use after move)
set -u
cd "$(dirname "$0")"
ROOT="$(cd ../../.. && pwd)"
NX="$ROOT/nxc-self"
[ -x "$NX" ] || { echo "differential: $NX missing (build compiler first)"; exit 3; }
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp ./*.nx "$STAGE/"
cp -r "$ROOT/std" "$STAGE/std"
fail=0
check() { # name expected_stdout expected_exit
  local name="$1" want_out="$2" want_exit="$3"
  if ! (cd "$STAGE" && "$NX" build "$name.nx" -o "$STAGE/$name" >/dev/null 2>&1); then
    echo "FAIL $name build"; fail=1; return
  fi
  local out; out="$("$STAGE/$name" 2>/dev/null)"; local rc=$?
  if [ "$out" = "$want_out" ] && [ "$rc" -eq "$want_exit" ]; then
    echo "PASS $name stdout=[$out] exit=$rc"
  else
    echo "FAIL $name stdout=[$out] exit=$rc want [$want_out] $want_exit"
    fail=1
  fi
}
check_reject() { # name: build must fail
  local name="$1"
  if (cd "$STAGE" && "$NX" build "$name.nx" -o "$STAGE/$name" >/dev/null 2>&1); then
    echo "FAIL $name build unexpectedly succeeded"; fail=1
  else
    echo "PASS $name build rejected"
  fi
}
check sum55 "55" 0
check arith "42
-3
-1
20" 0
check overflow "" 101
check divzero "" 101
check index_oob "" 101
check fact "120" 0
check closure_str_vec "42
abcde
5
3
30" 0
check defer_nested "9
3
2
4
1
7" 0
check mustuse_two "true
true" 0
check_reject mustuse_reject
check_reject move_reject
exit $fail
