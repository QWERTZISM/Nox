#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Declaration documentation extraction."""
import re
from pathlib import Path

from .lex import ToolError, tokenize


DECL_RE = re.compile(
    r"^\s*(?:public\s+|private\s+|static\s+|const\s+|extern\s+|packed\s+)*"
    r"(function|class|struct|interface|enum)\s+([A-Za-z_][A-Za-z0-9_]*)")


def declarations(text):
    """Top-level (brace depth 0) declarations with doc comments."""
    lines = text.split("\n")
    decls = []
    depth = 0
    pending_doc = []
    for idx, raw in enumerate(lines):
        stripped = raw.strip()
        if depth == 0 and stripped.startswith("//"):
            pending_doc.append(stripped[2:].strip())
            continue
        m = DECL_RE.match(raw) if depth == 0 else None
        if m:
            sig = stripped
            sig = sig[:sig.index("{")].strip() if "{" in sig else sig.rstrip(";")
            decls.append({
                "kind": m.group(1), "name": m.group(2),
                "signature": sig, "doc": " ".join(pending_doc).strip(),
                "line": idx + 1,
            })
            pending_doc = []
        elif stripped:
            pending_doc = []
        # brace depth, ignoring strings/comments approximately via tokens
        try:
            for kind, value, _l, _c in tokenize(raw):
                if kind != "comment":
                    if value == "{":
                        depth += 1
                    elif value == "}":
                        depth -= 1
        except ToolError:
            pass
    return decls


def doc_markdown(paths):
    out = ["# Nox API documentation", ""]
    total = 0
    for path in sorted(paths, key=lambda p: str(p)):
        text = Path(path).read_text()
        decls = declarations(text)
        total += len(decls)
        out.append(f"## `{Path(path).name}`")
        out.append("")
        if not decls:
            out.append("_No top-level declarations._")
            out.append("")
        for decl in sorted(decls, key=lambda d: (d["name"], d["line"])):
            out.append(f"### {decl['kind']} `{decl['name']}`")
            out.append("")
            out.append("```Nox")
            out.append(decl["signature"])
            out.append("```")
            out.append("")
            if decl["doc"]:
                out.append(decl["doc"])
                out.append("")
    return "\n".join(out).rstrip() + "\n", total


