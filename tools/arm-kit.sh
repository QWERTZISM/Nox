#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Run in a target-architecture Debian container with the cross-generated object.
set -euo pipefail
dir=$1
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends gcc libc6-dev binutils libllvm19 libssl-dev libsqlite3-dev zlib1g-dev libbz2-dev liblzma-dev libbrotli-dev libzstd-dev
cc -O1 -std=c17 /tmp/compiler-arm.o bootstrap/bridge.c bootstrap/libc_link.c src/backend.c \
  -ldl -pthread -lm -latomic -s -o "$dir/nxc-self"
for file in threads audit host nx_host; do
  cc -O1 -std=c17 -ffunction-sections -fdata-sections -c "std/$file.c" -o "$dir/std/$file.o"
done
cd "$dir"
set -x
./nxc-self --version
printf 'let xs:long long[]=vector(32); for i in range(0,32){push(xs,i);} print(xs[31]+11);\n' >/tmp/check.nx
./nxc-self check /tmp/check.nx
./nxc-self build /tmp/check.nx -o /tmp/check
test "$(/tmp/check)" = 42
./nxc-self build kit-demo.nx -O0 -o /tmp/demo
/tmp/demo >/tmp/pixels
printf "true\ntrue\nnui-ok\n" | cmp - /tmp/pixels
