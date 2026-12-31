#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Nox developer tooling package (0.85 split of nix_tool.py).

lex: tokenizer + shared tables; format: formatter; lint;
doc: declaration docs; lsp_analysis: textual analysis;
lsp_server: LSP protocol server. tools/nix_tool.py is the
facade/CLI and re-exports the public names.
"""
