#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Regenerate docs/reference API pages, index counts and search index.

Added at 0.87: the generated reference previously had no generator in
tree and its counts had gone stale (e.g. the index listed 25 String
methods while the String page listed 78; async declarations added
after the last generation were missing). This script is the single
source of truth: run it after changing any std/ module, then commit
the regenerated pages. tests/docs_examples.py verifies coverage.

Extraction is deliberately line-based and matches the historical
page format: a declaration starting in column 0 is top-level, an
indented `public ... function` is a method. Multi-line signatures
are joined; bodies are stripped. Internal HTTP/2 layers (0.85
split) carry a pointer note to the facade page.

Search index schema "nix-search-index/1" (Phase 4; was a bare
list of {name,kind,module,page}): {"schema": ..., "entries":
[{name, kind, module, page, level, visibility, signature}]}.
level comes from PROFILE_CATALOG.md (supported/optional/
experimental/internal); visibility is public/private/protected
(top-level = public). Private/protected and internal entries
remain listed but are now labelled, so consumers can filter to
the supported public surface instead of guessing.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "reference"

TOP = re.compile(
    r"^(abstract |final |public )?"
    r"(class|struct|enum|interface|function|"
    r"closure(?: once| mut)?(?: send| sync)*)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)")
METH = re.compile(
    r"^\s+(public|private|protected) "
    r"(?:static |const |override |abstract |final )*function\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)(<[^>]*>)?(\(.*)$")

INTERNAL_NOTE = {
    "std/web/http2_types.nx": "types layer",
    "std/web/http2_connection.nx": "connection layer",
    "std/web/http2_frames.nx": "frames layer",
    "std/web/http2_client.nx": "client layer",
}


def join_signature(lines, i):
    """Join continuation lines until the body opens or `;` ends it."""
    sig = lines[i].strip()
    while "{" not in sig and not sig.rstrip().endswith(";") \
            and i + 1 < len(lines):
        i += 1
        sig += " " + lines[i].strip()
    return sig, i


def method_signature(lines, i, match):
    sig, _ = join_signature(lines, i)
    sig = sig[sig.index("function") + len("function"):].strip()
    # Strip the body: cut at the first top-level `{` or trailing `;`.
    depth = 0
    for pos, ch in enumerate(sig):
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth -= 1
        elif ch == "{" and depth == 0:
            sig = sig[:pos]
            break
    return sig.rstrip().rstrip(";").strip()


def catalog_levels():
    levels = {}
    catalog = ROOT / "PROFILE_CATALOG.md"
    if catalog.is_file():
        for line in catalog.read_text().splitlines():
            m = re.match(r"\| `(std/[^`]+)` \| (\w+) \|", line)
            if m:
                levels[m.group(1)] = m.group(2)
    return levels


def main():
    levels = catalog_levels()
    modules = []
    for base in ["std", "std/nx", "std/web", "std/nui"]:
        modules += sorted((ROOT / base).glob("*.nx"))
    index_rows = []
    search = []
    for mod in modules:
        rel = mod.relative_to(ROOT).as_posix()
        page = "api-" + rel.replace("/", "-").replace(".nx", "") + ".md"
        lines = mod.read_text(errors="replace").splitlines()
        decls = []
        methods = []
        i = 0
        while i < len(lines):
            line = lines[i]
            top = TOP.match(line)
            if top:
                kind, name = top.group(2), top.group(3)
                sig, i = join_signature(lines, i)
                decls.append((kind, name, sig))
                search.append({"name": name, "kind": kind.split()[0],
                               "module": rel, "page": page,
                               "level": levels.get(rel, "unknown"),
                               "visibility": "public",
                               "signature": sig})
            else:
                meth = METH.match(line)
                if meth:
                    name = meth.group(2)
                    search.append({
                        "name": name, "kind": "method",
                        "module": rel, "page": page,
                        "level": levels.get(rel, "unknown"),
                        "visibility": meth.group(1),
                        "signature": method_signature(
                            lines, i, meth)})
                    if meth.group(1) == "public":
                        methods.append(method_signature(lines, i, meth))
            i += 1
        body = [f"# `{rel}`", ""]
        if rel in INTERNAL_NOTE:
            body += [
                f"Internal {INTERNAL_NOTE[rel]} of the HTTP/2 module,",
                "split from `std/web/http2.nx` in 0.85. Import the",
                'facade instead: `import "std/web/http2.nx";`. The',
                "public declarations are also documented on the",
                "[http2 reference page](api-std-web-http2.md).",
                "",
            ]
        body += [
            f'Import: `import "{rel}";` (or the `std:` form where '
            "documented in STDLIB.md/NUI.md/WEB.md).",
            "",
            f"Declarations: {len(decls)} top-level, "
            f"{len(methods)} methods.",
            "",
        ]
        body += [f"- `{kind} {name}` — `{sig}`"
                 for kind, name, sig in decls]
        if methods:
            body += ["", "## Methods", ""]
            body += [f"- `{sig}`" for sig in methods]
        (OUT / page).write_text("\n".join(body) + "\n")
        index_rows.append((rel, page, len(decls), len(methods)))

    curated = [
        "platforms-limits", "nui", "web", "threads-packages-tooling",
        "ffi-abi", "generics-classes", "arithmetic-traps", "panic",
        "types-ownership", "grammar",
    ]
    index = [
        "# Nox reference",
        "",
        "Generated API pages are extracted from real exports in "
        "`std/` by `tools/gen_reference.py` (0.87) and re-verified "
        "by `tests/docs_examples.py` (every listed module exists; "
        "declaration count checked). Curated chapters explain "
        "semantics; [SEMANTICS.md](../../SEMANTICS.md) is normative.",
        "",
    ]
    index += [f"- [{name}]({name}.md)" for name in curated]
    index += [
        f"- [{rel}]({page}) — {decls} declarations, {methods} methods"
        for rel, page, decls, methods in index_rows
    ]
    (OUT / "index.md").write_text("\n".join(index) + "\n")
    (OUT / "search-index.json").write_text(json.dumps(
        {"schema": "nix-search-index/1", "entries": search},
        indent=1) + "\n")
    print(f"gen_reference: {len(modules)} modules, "
          f"{sum(r[2] for r in index_rows)} declarations, "
          f"{sum(r[3] for r in index_rows)} public methods, "
          f"{len(search)} search entries")


if __name__ == "__main__":
    main()
