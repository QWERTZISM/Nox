#!/usr/bin/env bash
# R6 assurance gate, one command:
#   bash formal/rocq/assurance.sh
# Runs, in order: check.sh (compile all theories, forbidden
# scan, headline assumptions), tools/inventory.py (every
# declaration's Print Assumptions -> INVENTORY.md/json),
# tools/traceability.py (67 clauses -> TRACEABILITY.md),
# differential/vm_crosscheck.py (vm/lazy/native agreement).
# Exit 3 = coqc absent, proofs NOT checked (never a pass).
# Exit 1 = a gate failed. Exit 0 = all gates pass.
# Provisioning: PROVISIONING.md (pinned Coq 8.18, local extract).
set -u
cd "$(dirname "$0")"
run() {
  echo "== $* =="
  local t0=$SECONDS
  "$@"
  local rc=$?
  echo "-- exit $rc, $((SECONDS - t0))s"
  if [ "$rc" -ne 0 ]; then exit "$rc"; fi
}
run bash check.sh
run python3 tools/inventory.py
run python3 tools/traceability.py
run python3 differential/vm_crosscheck.py
echo "assurance gate: ALL PASS"
