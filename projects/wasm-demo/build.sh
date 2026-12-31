#!/bin/sh
# Build demo.wasm from demo.nx. Run from anywhere; paths are
# resolved relative to this script (tree root is ../..).
set -eu
cd "$(dirname "$0")"
# A wasm rebuild replaces the existing demo.wasm (bridge
# publish is an atomic rename for wasm executables).
../../nxc-self build demo.nx --target wasm32 -o demo.wasm
ls -l demo.wasm
