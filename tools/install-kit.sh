#!/bin/sh
# Nox installs per user. System packages may require sudo.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
test -x "$src/nxc-self" && test -f "$src/std/nui/nui.nx" || {
  echo "Run install.sh from an extracted Nox kit." >&2; exit 1;
}
[ "$#" -le 1 ] || { echo "Expected at most one installer option." >&2; exit 2; }
case "${1:-}" in
  --without-tools) ;;
  ""|--with-tools)
    case "$(uname -s)" in
      Linux)
        command -v apt-get >/dev/null || { echo "Install LLVM 19 and GCC using your distribution's package manager." >&2; exit 1; }
        as_root() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi; }
        as_root apt-get update
        as_root apt-get install -y build-essential libllvm19 libssl-dev libsqlite3-dev \
          zlib1g-dev libbz2-dev liblzma-dev libbrotli-dev libzstd-dev libargon2-dev libx11-dev
        ;;
      Darwin)
        if ! xcrun --find clang >/dev/null 2>&1; then
          xcode-select --install
          echo "Finish installing Command Line Tools, then run this installer again." >&2
          exit 1
        fi
        if [ -z "${NIX_LLVM_LIB:-}" ]; then
          command -v brew >/dev/null || { echo "Install Homebrew or set NIX_LLVM_LIB first." >&2; exit 1; }
          brew install llvm@19
          NIX_LLVM_LIB="$(brew --prefix llvm@19)/lib/libLLVM.dylib"
          export NIX_LLVM_LIB
        fi
        ;;
      *) echo "Unsupported system for automatic dependency installation." >&2; exit 1 ;;
    esac ;;
  *) echo "Usage: sh install.sh [--without-tools|--with-tools]" >&2; exit 2 ;;
esac
base="$HOME/.local/share/nox"
bin="$HOME/.local/bin"
mkdir -p "$base" "$bin"
if [ -e "$bin/nox" ] || [ -L "$bin/nox" ]; then
  case "$(readlink "$bin/nox" || true)" in
    "$base"/kit.*/nox) ;;
    *) echo "Refusing to overwrite $bin/nox" >&2; exit 1 ;;
  esac
fi
dest=$(mktemp -d "$base/kit.XXXXXXXX")
for item in nxc-self nx nx-native nx-pkg nx-imports ir-object tools std libc LICENSE NOTICE KIT.md NUI.md STDLIB.md LANGUAGE.md kit-demo.nx desktop; do
  if [ -e "$src/$item" ]; then cp -R "$src/$item" "$dest/"; fi
done
cat > "$dest/nox" <<'SH'
#!/bin/sh
set -eu
path=$0
if [ -L "$path" ]; then path=$(readlink "$path"); fi
root=$(dirname "$path")
if [ "$(uname -s)" = Darwin ]; then export NIX_MACOS_CC="${NIX_MACOS_CC:-clang}"; fi
if [ -z "${NIX_LLVM_LIB:-}" ] && [ -f "$root/llvm.path" ]; then
  NIX_LLVM_LIB=$(cat "$root/llvm.path")
  export NIX_LLVM_LIB
fi
exec "$root/nxc-self" "$@"
SH
chmod +x "$dest/nox" "$dest/nxc-self"
if [ -n "${NIX_LLVM_LIB:-}" ]; then printf '%s\n' "$NIX_LLVM_LIB" > "$dest/llvm.path"; fi
"$dest/nox" --version
if [ "${1:-}" != --without-tools ]; then
  (
    testdir=$(mktemp -d)
    trap 'rm -f "$testdir/kit-demo.nx" "$testdir/verify"; rmdir "$testdir"' EXIT
    cp "$dest/kit-demo.nx" "$testdir/"
    cd "$testdir"
    "$dest/nox" build kit-demo.nx -o verify
    test "$(./verify)" = "$(printf 'true\ntrue\nnui-ok')"
  )
fi
ln -sfn "$dest/nox" "$bin/nox"
case ":${PATH}:" in
  *":$bin:"*) ;;
  *)
    case "${SHELL:-}" in
      */zsh) profile="$HOME/.zshrc" ;;
      */bash) profile="$HOME/.bashrc"
        if [ "$(uname -s)" = Darwin ] || [ -f "$HOME/.bash_profile" ]; then
          for login in .bash_profile .bash_login .profile; do
            if [ -f "$HOME/$login" ]; then profile2="$HOME/$login"; break; fi
          done
          profile2=${profile2:-$HOME/.profile}
        fi ;;
      */fish) mkdir -p "$HOME/.config/fish/conf.d"
        profile="$HOME/.config/fish/conf.d/nox.fish" ;;
      *) profile="$HOME/.profile" ;;
    esac
    line='export PATH="$HOME/.local/bin:$PATH"'
    case "$profile" in *.fish) line='fish_add_path "$HOME/.local/bin"' ;; esac
    for f in "$profile" "${profile2:-$profile}"; do
      grep -Fqx "$line" "$f" 2>/dev/null || printf '\n%s\n' "$line" >> "$f"
    done ;;
esac
echo "Installed $bin/nox. Open a new terminal or run $bin/nox --help."
