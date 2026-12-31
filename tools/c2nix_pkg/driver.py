"""c2nix_pkg: driver: transpile() and the CLI main().

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

import json
import os
import sys

from .common import SUBSET_VERSION, Unsupported
from .emitter import Emitter
from .emitter_core import render_lines
from .lexer import lex
from .parser import Parser
from .preprocessor import Preprocessor


# --------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------

def transpile(source, filename):
    # line splicing (backslash-newline) before lexing
    source = source.replace("\\\r\n", "").replace("\\\n", "")
    toks = lex(source)
    pp = Preprocessor(toks, filename)
    expanded = pp.run()
    parser = Parser(expanded, filename)
    items = parser.parse_program()
    emitter = Emitter(parser, items, filename, pp.includes)
    body = emitter.emit_program()
    lines_in = source.count("\n") + (0 if source.endswith("\n")
                                      or not source else 1)
    banner = [
        "// TRANSLATED FROM C BY c2nix — UNSAFE UNTIL CLEANED",
        f"// Source: {os.path.basename(filename)} ({lines_in} lines)"
        f" -> generated Nox, subset version {SUBSET_VERSION}",
        f"// Unsafe sites: {len(emitter.unsafe_sites)}; pointer "
        f"arithmetic: {len(emitter.pointer_arithmetic)}; UB risks: "
        f"{len(emitter.ub_risks)}; divergences: "
        f"{len(emitter.divergences)}; libc mapped: "
        f"{len(emitter.libc_mapped)}",
        "// C pointers are unsigned long long addresses; dereferences "
        "are unsafe.",
        "// Review every unsafe site before trusting this translation.",
        "",
    ]
    body_text = render_lines(body)
    out_lines = banner + body_text
    text = "\n".join(out_lines) + "\n"
    report = {
        "source": filename,
        "subset_version": SUBSET_VERSION,
        "unsafe_sites": emitter.unsafe_sites,
        "pointer_arithmetic": emitter.pointer_arithmetic,
        "ub_risks": emitter.ub_risks,
        "divergences": emitter.divergences,
        "libc_mapped": emitter.libc_mapped,
        "functions": [name for name, info in emitter.functions.items()
                      if info["defined"]],
        "lines_in": lines_in,
        "lines_out": len(out_lines),
        "includes": pp.includes,
    }
    return text, report


def main(argv, doc):
    args = argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(doc.split("THE DEFINED C SUBSET")[0].strip())
        return 0 if args else 1
    input_path = None
    output_path = None
    report_path = None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "-o":
            i += 1
            if i >= len(args):
                print("c2nix: -o needs an argument", file=sys.stderr)
                return 1
            output_path = args[i]
        elif arg == "--report":
            i += 1
            if i >= len(args):
                print("c2nix: --report needs an argument",
                      file=sys.stderr)
                return 1
            report_path = args[i]
        elif arg == "--main":
            pass
        elif arg.startswith("-"):
            print(f"c2nix: unknown option {arg}", file=sys.stderr)
            return 1
        elif input_path is None:
            input_path = arg
        else:
            print("c2nix: exactly one input file", file=sys.stderr)
            return 1
        i += 1
    if input_path is None:
        print("c2nix: no input file", file=sys.stderr)
        return 1
    if output_path is None:
        root, _ = os.path.splitext(input_path)
        output_path = root + ".nx"
    try:
        with open(input_path, "r", encoding="utf-8",
                  errors="surrogateescape") as f:
            source = f.read()
    except OSError as exc:
        print(f"c2nix: cannot read {input_path}: {exc}", file=sys.stderr)
        return 1
    try:
        text, report = transpile(source, input_path)
    except Unsupported as exc:
        print(f"{input_path}:{exc.line}:{exc.col}: unsupported: "
              f"{exc.message}", file=sys.stderr)
        return 2
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(text)
    if report_path is not None:
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
    return 0
