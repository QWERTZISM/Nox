#!/usr/bin/env bash
set -euo pipefail
# Use the freshly verified driver, never rebuild from a C frontend.
make -o nxc-self windows-driver macos-driver
mkdir -p dist
x86_64-w64-mingw32-strip dist-windows/nxc-self.exe
for target in windows-x86_64 macos-arm64 macos-x86_64; do
  dir="nox-$target"
  mkdir -p "$dir/std"
  cp LICENSE NOTICE "$dir/"
  git archive HEAD libc | tar -x -C "$dir"
  git archive HEAD std | tar -x -C "$dir"
  if [[ $target == windows-* ]]; then
    cp dist-windows/nxc-self.exe "$dir/"
    cp dist-windows/std/*.o "$dir/std/"
    zip -qr "dist/$dir.zip" "$dir"
  else
    cp "dist-macos/${target#macos-}/nxc-self" "$dir/"
    cp "dist-macos/${target#macos-}/std/"*.o "$dir/std/"
    tar -czf "dist/$dir.tar.gz" "$dir"
  fi
done
(cd dist && sha256sum nxc-linux-x86_64 nox-* > SHA256SUMS)
