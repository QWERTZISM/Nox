# Nox language support for VS Code

Editor support for Nox (`.nx`) source files, shipped with the
Nox Bootstrap tree. This directory contains:

- `package.json` — extension manifest: registers the `Nox`
  language for `.nx` files, activates on `onLanguage:Nox`, and
  declares the `nix.server.path` / `nix.server.args` settings
  (default launch command: `nx lsp`).
- `language-configuration.json` — `//` line comments, brackets,
  auto-closing pairs, word pattern, and indentation rules.
- `syntaxes/nix.tmLanguage.json` — TextMate grammar (keywords,
  declarations, types, strings including `f"..."` interpolation,
  numbers, properties, operators).

## Honest scope: no bundled LSP client

This is a **manifest + grammar + language configuration only**.
It does not bundle a JavaScript LSP client: VS Code has no
built-in generic LSP client, and the usual
`vscode-languageclient` package is not vendored in this tree
(no offline dependency), so no `extension.js` is included and
the manifest has no `main` entry. Syntax highlighting, bracket
matching, and commenting work from this extension alone.

The language server itself is real and editor-agnostic:
`nx lsp` speaks LSP over stdio (Content-Length framing) with
incremental text sync (UTF-16 positions), diagnostics from the
real checker plus lint (exact token ranges), completion
(keywords, declarations, in-scope locals/params, members after
`.`, snippets), hover (declarations, locals/params, fields,
keywords), go-to-definition, references, rename with
prepare-rename validation, document highlight, document and
workspace symbols, semantic tokens, signature help, and full /
range formatting. Point any generic LSP client at it:

```jsonc
// generic VS Code-style LSP client configuration
"Nox": {
  "command": ["/path/to/nix-bootstrap/nx", "lsp"],
  "filetypes": ["Nox"],
  "rootPatterns": ["nix.toml"]
}
```

```lua
-- Neovim (nvim-lspconfig style)
vim.lsp.start({
  name = "nix-lsp",
  cmd = { "/path/to/nix-bootstrap/nx", "lsp" },
  filetypes = { "Nox" },
  root_dir = vim.fs.dirname(vim.fs.find({ "nix.toml" },
                                         { upward = true })[1]),
})
```

```toml
# Helix (languages.toml)
[language-server.nix-lsp]
command = "/path/to/nix-bootstrap/nx"
args = ["lsp"]

[[language]]
name = "Nox"
scope = "source.nix"
file-types = ["nx"]
language-servers = ["nix-lsp"]
```

```elisp
;; Emacs Eglot
(add-to-list 'eglot-server-programs
             '(nix-mode "/path/to/nix-bootstrap/nx" "lsp"))
```

Set `NIX_DRIVER` if `nxc-self` is not next to the tree root;
by default the server uses the `nxc-self` beside `tools/`.

## Installing the grammar extension locally

With `vsce` available:

```sh
cd editors/vscode
vsce package
code --install-extension nix-language-0.83.0.vsix
```

Or copy/symlink this directory into `~/.vscode/extensions/`
and restart VS Code. It is not published to the Marketplace.

## Limits

Server analysis is textual (token-based) over the open
document: cross-file go-to-definition/references/rename are
not resolved (workspace symbols do search `.nx` files under
the workspace root), member completion covers struct/class
fields and methods declared in the same file, and local type
inference is limited to annotations, literals, and constructor
calls. Diagnostics are not textual: they come from
`nxc-self check` (or `nx check` staging for package files)
plus the linter.
