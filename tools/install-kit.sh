#!/bin/sh
# Install an extracted Nox kit for this user. No root privileges.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
test -x "$src/nxc-self" && test -f "$src/std/nui/nui.nx" || {
  echo "Run install.sh from an extracted Nox kit." >&2; exit 1;
}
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
for item in nxc-self nx nx-native nx-pkg nx-imports ir-object std libc LICENSE NOTICE KIT.md NUI.md STDLIB.md LANGUAGE.md kit-demo.nx; do
  if [ -e "$src/$item" ]; then cp -R "$src/$item" "$dest/"; fi
done
cat > "$dest/nox" <<'SH'
#!/bin/sh
set -eu
path=$0
if [ -L "$path" ]; then path=$(readlink "$path"); fi
root=$(dirname "$path")
if [ "$(uname -s)" = Darwin ]; then export NIX_MACOS_CC="${NIX_MACOS_CC:-clang}"; fi
exec "$root/nxc-self" "$@"
SH
chmod +x "$dest/nox" "$dest/nxc-self"
"$dest/nox" --version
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
