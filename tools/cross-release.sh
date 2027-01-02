#!/usr/bin/env bash
set -euo pipefail
# Use the freshly verified driver, never rebuild from a C frontend.
make -o nxc-self windows-driver macos-driver
mkdir -p dist
x86_64-w64-mingw32-strip dist-windows/nxc-self.exe
make -o nxc-self std/host.o std/nx_host.o nx-tools
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
for target in linux-x86_64 windows-x86_64 macos-arm64 macos-x86_64 linux-arm64 linux-armv7; do
  dir="$stage/nox-$target"
  ext=tar.gz
  mkdir -p "$dir/std" "$dir/tools/tooling"
  cp tools/tooling/{__init__,buildtags,compile_cache,defcache,incremental,units}.py "$dir/tools/tooling/"
  cp LICENSE NOTICE NUI.md STDLIB.md LANGUAGE.md nx KIT.md "$dir/"
  cp tests/fixtures/libc/nui_app.nx "$dir/kit-demo.nx"
  cp -R tools/desktop "$dir/"
  cp projects/nui-hello/window.nx "$dir/desktop/x11.nx"
  git archive HEAD libc | tar -x -C "$dir"
  git archive HEAD std | tar -x -C "$dir"
  if [[ $target == windows-* ]]; then cp tools/install-kit.ps1 "$dir/install.ps1"; else cp tools/install-kit.sh "$dir/install.sh"; chmod +x "$dir/install.sh"; fi
  if [[ $target == linux-arm* ]]; then
    arch=aarch64
    platform=linux/arm64
    if [[ $target == linux-armv7 ]]; then arch=armv7; platform=linux/arm/v7; fi
    ./nxc-self obj compiler.nx --target "$arch" -o "$stage/compiler-$arch.o"
    docker run --rm --platform "$platform" -v "$PWD:/src:ro" -w /src \
      -v "$stage/compiler-$arch.o:/tmp/compiler-arm.o:ro" -v "$dir:/kit" \
      debian:trixie-slim bash tools/arm-kit.sh /kit
  elif [[ $target == linux-* ]]; then
    cp dist/nxc-linux-x86_64 "$dir/nxc-self"
    cp nx-native nx-imports nx-pkg ir-object "$dir/"
    strip --strip-debug "$dir/ir-object" "$dir/nx-native"
    cp std/{threads,audit,host,nx_host}.o "$dir/std/"
  elif [[ $target == windows-* ]]; then
    printf '@python "%%~dp0nx" %%*\r\n' > "$dir/nx.cmd"
    cp dist-windows/nxc-self.exe "$dir/"
    cp dist-windows/std/{threads,audit,host,nx_host}.o "$dir/std/"
    ext=zip
  else
    cp "dist-macos/${target#macos-}/nxc-self" "$dir/"
    cp "dist-macos/${target#macos-}/std/"{threads,audit,host,nx_host}.o "$dir/std/"
  fi
  python3 tools/kit_archive.py "$dir" "dist/nox-$target.$ext"
done
(cd dist && sha256sum nxc-linux-x86_64 nox-* > SHA256SUMS)
