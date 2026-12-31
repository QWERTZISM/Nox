#!/usr/bin/env bash
set -euo pipefail
seed=$(realpath "${1:?pass path to nxc-linux-x86_64}")
[[ $(basename "$seed") == nxc-linux-x86_64 ]]
checksum=$(realpath bootstrap.sha256)
(cd "$(dirname "$seed")" && sha256sum --check --strict "$checksum")
chmod +x "$seed"
make upgrade SEED="$seed"
cp nxc-next nxc-self
./nxc-self --version
python3 tests/item9_bounds.py
mkdir -p dist
strip -o dist/nxc-linux-x86_64 nxc-next
dist/nxc-linux-x86_64 --version
(cd dist && sha256sum nxc-linux-x86_64 > SHA256SUMS)
