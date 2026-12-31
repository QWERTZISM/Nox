#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Nox developer tooling (P2 item 3; Go tooling depth in 0.98):
fmt, lint, vet, doc, lsp.

Implemented in Python and invoked through the `nx` launcher, which is
already the Python project/tool driver; the compiler itself
(nxc-self) stays Nox. Tooling is not part of the C seed.

Formatter contract: the token stream (including comments and string
literals, byte for byte) is preserved exactly; only indentation,
intra-line spacing, blank-line runs, trailing whitespace, trailing-
comment alignment, `} else {` joining and the order of contiguous
single-line imports (sorted by path, goimports shape) are
canonicalized. That makes formatting semantics-preserving and
idempotent: fmt(fmt(x)) == fmt(x) over the whole shipped corpus.

`nx fmt` follows gofmt flags: -l lists files whose formatting
differs, -d prints a unified diff, -w rewrites in place,
--check exits 1 listing unformatted files, `-` formats stdin.
File arguments may be files, directories (recursive *.nx), or
`./...` (recursive from cwd), for fmt, lint and vet alike.

`nx vet [--checks=a,b] [--json] files...` runs the Go-vet-shaped
analyzers in tooling/vet.py; exit 1 on any warning.

`nx effects [--json] [--warn-hidden] [--strict] files...` prints
the inferred effect row (fs/clock/network/env/random/process/
unsafe/ffi/io) and Result error set of every function, method
and closure, plus <toplevel> (tooling/effects.py; no syntax
change, nothing mandatory).  --warn-hidden also reports L012
hidden effects; --strict exits 1 on any hidden effect or
unknown (top) callee.  `nx lint` gains the same L012 check
opt-in via NIX_EFFECTS_LINT=warn|error (off by default).
"""
import difflib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tooling.derive import main as derive_main  # noqa: E402
from tooling.doc import DECL_RE, declarations, doc_markdown  # noqa: E402,F401
from tooling.effects import analyze_sources, analyze_text, format_report  # noqa: E402,F401
from tooling.format import format_text  # noqa: E402,F401
from tooling.lex import KEYWORDS, RESERVED, TOKEN_RE, ToolError, tokenize  # noqa: E402,F401
from tooling.lint import lint_text  # noqa: E402,F401
from tooling.lsp_server import LspServer  # noqa: E402,F401
from tooling.vet import ANALYZERS, vet_text  # noqa: E402,F401

# ----------------------------------------------------------------- cli
def _read(path):
    return Path(path).read_text()


def expand(args):
    """Files, directories (recursive *.nx) and ./... patterns."""
    files = []
    for arg in args:
        if arg in ("./...", "..."):
            files += [str(p) for p in
                      sorted(Path(".").rglob("*.nx"))]
        elif arg.endswith("/..."):
            base = Path(arg[:-4] or ".")
            files += [str(p) for p in sorted(base.rglob("*.nx"))]
        elif Path(arg).is_dir():
            files += [str(p) for p in
                      sorted(Path(arg).rglob("*.nx"))]
        else:
            files.append(arg)
    # de-duplicate, keep order
    seen, out = set(), []
    for name in files:
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _fmt(args):
    modes = set()
    files = []
    for arg in args:
        if arg in ("--write", "-w"):
            modes.add("write")
        elif arg == "--check":
            modes.add("check")
        elif arg == "-l":
            modes.add("list")
        elif arg == "-d":
            modes.add("diff")
        elif arg.startswith("-") and arg != "-":
            print(f"nx fmt: unknown flag {arg}", file=sys.stderr)
            return 2
        else:
            files.append(arg)
    if not files:
        print("nx fmt [-l] [-d] [-w|--check] file.nx...|dir|./...|-",
              file=sys.stderr)
        return 2
    if "write" in modes and "-" in files:
        print("nx fmt: -w cannot rewrite stdin", file=sys.stderr)
        return 2
    # Phase 4: precompute every file before emitting or writing
    # anything, so a malformed later file leaves no partial
    # stdout and no half-rewritten tree.
    jobs = []
    for name in expand([f for f in files if f != "-"]) + \
            (["-"] if "-" in files else []):
        text = sys.stdin.read() if name == "-" else _read(name)
        formatted = format_text(text,
                                "<stdin>" if name == "-" else name)
        jobs.append((name, text, formatted))
    status = 0
    for name, text, formatted in jobs:
        if not modes:
            sys.stdout.write(formatted)
            continue
        if "list" in modes and formatted != text:
            print(name)
            status = 1
        if "diff" in modes and formatted != text:
            sys.stdout.writelines(difflib.unified_diff(
                text.splitlines(keepends=True),
                formatted.splitlines(keepends=True),
                fromfile=name, tofile=name + " (formatted)"))
            status = 1
        if "check" in modes and formatted != text:
            changed = sum(1 for a, b in zip(text.split("\n"),
                                            formatted.split("\n"))
                          if a != b)
            print(f"{name}: not formatted "
                  f"({changed} line(s) differ)", file=sys.stderr)
            status = 1
        if "write" in modes and formatted != text:
            Path(name).write_text(formatted)
    return status


def _report(cmd, args):
    checks = None
    as_json = False
    files = []
    for arg in args:
        if arg.startswith("--checks="):
            checks = [c for c in arg[9:].split(",") if c]
        elif arg == "--json":
            as_json = True
        elif arg.startswith("-"):
            print(f"nx {cmd}: unknown flag {arg}",
                  file=sys.stderr)
            return 2
        else:
            files.append(arg)
    if checks is not None and cmd == "lint":
        print("nx lint: --checks is vet-only", file=sys.stderr)
        return 2
    if not files:
        print(f"nx {cmd} [--checks=a,b] [--json] "
              f"file.nx...|dir|./...", file=sys.stderr)
        return 2
    findings = []
    for name in expand(files):
        if cmd == "vet":
            found = vet_text(_read(name), name, checks)
        else:
            found = lint_text(_read(name), name)
        for line, col, code, severity, message in found:
            findings.append(dict(file=name, line=line, col=col,
                                 code=code, severity=severity,
                                 message=message))
    if as_json:
        # Versioned wrapper (Phase 4); was a bare list.
        print(json.dumps(
            {"schema": "nix-findings/1", "tool": cmd,
             "findings": findings}, indent=2, sort_keys=True))
    else:
        for f in findings:
            print(f"{f['file']}:{f['line']}:{f['col']}: "
                  f"{f['severity']}[{f['code']}]: {f['message']}")
    return 1 if any(f["severity"] in ("warning", "error")
                    for f in findings) else 0


def _effects(args):
    as_json = warn_hidden = strict = False
    files = []
    for arg in args:
        if arg == "--json":
            as_json = True
        elif arg == "--warn-hidden":
            warn_hidden = True
        elif arg == "--strict":
            strict = True
        elif arg.startswith("-"):
            print(f"nx effects: unknown flag {arg}", file=sys.stderr)
            return 2
        else:
            files.append(arg)
    if not files:
        print("nx effects [--json] [--warn-hidden] [--strict] "
              "file.nx...|dir|./...", file=sys.stderr)
        return 2
    names = expand(files)
    report = analyze_sources([(name, _read(name)) for name in names])
    if as_json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_report(report))
        if warn_hidden or strict:
            for w in report["warnings"]:
                print(f"{w['file']}:{w['line']}:{w['col']}: "
                      f"{w['severity']}[{w['code']}]: {w['message']}",
                      file=sys.stderr)
    if strict and (report["warnings"] or
                   any(f["unknown"] for f in report["functions"])):
        return 1
    return 0


def main(argv):
    if len(argv) < 2:
        print("usage: nix_tool.py fmt|lint|vet|effects|doc|lsp|derive ...",
              file=sys.stderr)
        return 2
    cmd, args = argv[1], argv[2:]
    try:
        if cmd == "fmt":
            return _fmt(args)
        if cmd in ("lint", "vet"):
            return _report(cmd, args)
        if cmd == "effects":
            return _effects(args)
        if cmd == "doc":
            out = None
            files = []
            i = 0
            while i < len(args):
                if args[i] == "-o" and i + 1 < len(args):
                    out = args[i + 1]
                    i += 2
                else:
                    files.append(args[i])
                    i += 1
            if not files:
                print("nx doc [-o out.md] file.nx...", file=sys.stderr)
                return 2
            markdown, _total = doc_markdown(files)
            if out:
                Path(out).write_text(markdown)
            else:
                sys.stdout.write(markdown)
            return 0
        if cmd == "derive":
            return derive_main(["nx derive", *args])
        if cmd == "lsp":
            driver = os.environ.get("NIX_DRIVER") or str(
                Path(__file__).resolve().parent.parent / "nxc-self")
            server = LspServer(driver, sys.stdin.buffer, sys.stdout.buffer)
            return server.serve()
    except ToolError as exc:
        print(exc.render(), file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"nx {cmd}: {exc}", file=sys.stderr)
        return 1
    print(f"unknown tool command {cmd!r}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
