#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
seed=$(realpath "${1:?pass pinned nxc-linux-x86_64}")
checksum=$(realpath bootstrap.sha256)
[[ $(basename "$seed") == nxc-linux-x86_64 ]]
(cd "$(dirname "$seed")" && sha256sum --check --strict "$checksum")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
common=(--baseline "$tmp/baseline.json" --corpus tests/fixtures/consolidation
        --opt 2 --runs 11 --compile-runs 3 --no-receipt)
python3 tools/bench_gate.py save "${common[@]}" --compiler "$seed"
python3 tools/bench_gate.py compare "${common[@]}" --compiler "$PWD/nxc-self" \
    --threshold 0.15 --noise-ms 1 --gate-size --size-threshold 0.10
