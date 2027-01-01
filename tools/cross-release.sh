#!/usr/bin/env bash
set -euo pipefail
# Use the freshly verified driver, never rebuild from a C frontend.
make -o nxc-self windows-driver macos-driver
mkdir -p dist
x86_64-w64-mingw32-strip dist-windows/nxc-self.exe
make -o nxc-self std/host.o std/nx_host.o nx-tools
for target in linux-x86_64 windows-x86_64 macos-arm64 macos-x86_64; do
  dir="nox-$target"
  mkdir -p "$dir/std" "$dir/tools/tooling"
  cp tools/tooling/{__init__,buildtags,compile_cache,defcache,incremental,units}.py "$dir/tools/tooling/"
  cp LICENSE NOTICE NUI.md STDLIB.md LANGUAGE.md nx KIT.md "$dir/"
  cp tests/fixtures/libc/nui_app.nx "$dir/kit-demo.nx"
  cp -R tools/desktop "$dir/"
  cp projects/nui-hello/window.nx "$dir/desktop/x11.nx"
  git archive HEAD libc | tar -x -C "$dir"
  git archive HEAD std | tar -x -C "$dir"
  if [[ $target == windows-* ]]; then cp tools/install-kit.ps1 "$dir/install.ps1"; else cp tools/install-kit.sh "$dir/install.sh"; chmod +x "$dir/install.sh"; fi
  if [[ $target == linux-* ]]; then
    cp dist/nxc-linux-x86_64 "$dir/nxc-self"
    cp nx-native nx-imports nx-pkg ir-object "$dir/"
    cp std/{threads,audit,host,nx_host}.o "$dir/std/"
    tar -czf "dist/$dir.tar.gz" "$dir"
  elif [[ $target == windows-* ]]; then
    printf '@python "%%~dp0nx" %%*\r\n' > "$dir/nx.cmd"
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
