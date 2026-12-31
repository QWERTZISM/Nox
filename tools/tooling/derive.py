#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Simple derive code generation (item 14, Blood group B).

No language syntax change and no reflection (SEMANTICS
S6.16): a struct/class declaration marked with one comment
annotation gets ordinary, readable, checked-in Nox code
generated for it by this external tool, in the same file:

    // derive: eq, hash, clone, debug, json, cli
    struct Point { x: int; y: int; }

    // derive: eq, hash, clone, debug, json, cli
    class User {
        public let name: string;
        public let tags: Vector<string>;
        public let nick: Option<string>;
        public constructor(name: string,
                tags: Vector<string>,
                nick: Option<string>) { ... }
    }

Generated surface (only the requested names):
  struct T: free functions t_eq(value, other), t_hash(value),
    t_clone(value), t_debug(value): String,
    t_to_json(value): Result<String, int>,
    t_from_json(text): Result<T, int>,
    t_json_codec(): JsonCodec (with json),
    t_cli_app(prog, version, description): CliApp and
    t_from_cli(result): Result<T, int> (with cli).
  class T: const methods eq(other), hash(), clone(),
    debug(), to_json() inserted into the class body, plus
    the same free t_from_json / t_json_codec / t_cli_app /
    t_from_cli functions. Classes are move-only and have no
    borrow parameters, so eq(other) consumes other (pass
    other.clone() to keep it, the std equals_owned idiom);
    clone() is a const method, so it never consumes self.

Generated regions are delimited by derive:begin/derive:end
marker comments and are replaced wholesale on regeneration
(do not edit inside them); regeneration is byte-idempotent.
Missing imports for the generated code are added to the
file's top import block (sorted, formatter order). The
generated text itself is run through the real formatter
(tools/tooling/format.py), so it is formatter-clean.

Supported field types: bool, the C integer types and
fixed-width int8_t..uint64_t / size_t, float, double,
string, String (class fields only, as the language
requires), Vector<T> and Option<T> where T is copyable
(scalar, string, or a struct of copyable fields), and a
nested struct/class declared in the same file (expanded
fieldwise; it does not need its own annotation). Anything
else -- HashMap/Result/closure/pointer/array fields, enums,
generic declarations, private or property class fields,
Vector/Option of a move-only element (String, Vector,
Option, class: a const method cannot remove/take and
copy-out accessors reject move-only elements, S6.7),
recursive types -- is rejected with a located error, never
silently approximated. JSON uses std/json_codec.nx field
specs (strict unknown fields) and inherits its i64 integer
boundary: wider unsigned values are err 5, never wrapped.
CLI uses std/cli.nx: one --field option per leaf field
(nested fields flatten to --inner-field), bool is a flag,
Vector is a repeatable append option, Option is not
required, other leaves are required.

Rejected by design (labelled, item 14 guardrail): quote /
splice syntax, schema/meta reflection, a const-eval VM
running derive code, general trait-impl derivation, and
open attribute semantics. The annotation is a comment; the
compiler never sees it.
"""
import re
import sys
from pathlib import Path

try:
    from .derive_gen import HELPERS, Codegen
    from .derive_parse import (ANNOTATION_RE, BEGIN_MARK,
                               DERIVES, END_MARK, Source,
                               snake, strip_generated)
    from .format import format_text
    from .lex import ToolError
except ImportError:  # standalone script run
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tooling.derive_gen import HELPERS, Codegen
    from tooling.derive_parse import (ANNOTATION_RE, BEGIN_MARK,
                                      DERIVES, END_MARK, Source,
                                      snake, strip_generated)
    from tooling.format import format_text
    from tooling.lex import ToolError

def format_fragment(text, path, in_class=False):
    if not text.strip():
        return ""
    if in_class:
        wrapped = "class DeriveFormat {\n" + text + "\n}\n"
        formatted = format_text(wrapped, path)
        lines = formatted.split("\n")
        # Drop the wrapper class lines.
        inner = lines[1:]
        while inner and inner[-1].strip() == "":
            inner.pop()
        if inner and inner[-1] == "}":
            inner.pop()  # the wrapper class brace only
        return "\n".join(inner)
    return format_text(text + "\n", path).rstrip("\n")


def transform(text, path):
    """Return (new_text, stats) or raise ToolError."""
    stripped, top_insert = strip_generated(text, path)
    source = Source(stripped, path)
    if not source.annotated:
        return text, {"types": 0, "generated_lines": 0,
                      "annotation_lines": 0}
    gen = Codegen(source)
    prefixes = {}
    per_type = []
    for decl in source.annotated:
        names = decl.derives
        if not names:
            gen.error(decl.annot_line, 1,
                      "derive: empty derive list; name at "
                      "least one of " + ", ".join(DERIVES))
        for name in names:
            if name not in DERIVES:
                gen.error(decl.annot_line, 1,
                          f"derive: unknown derive {name!r}; "
                          f"supported: {', '.join(DERIVES)}")
            if names.count(name) > 1:
                gen.error(decl.annot_line, 1,
                          f"derive: duplicate derive {name!r} "
                          f"for {decl.name}")
        prefix = snake(decl.name)
        if prefix in prefixes:
            gen.error(decl.line, decl.col,
                      f"derive: {decl.name} and "
                      f"{prefixes[prefix]} generate the same "
                      f"function prefix {prefix}_")
        prefixes[prefix] = decl.name
        gen.validate_decl(decl, names)
        per_type.append((decl, names))
    # Generate, collecting method insertions and free code.
    method_blocks = {}   # decl name -> formatted text
    free_parts = []
    generated_lines = 0
    for decl, names in per_type:
        gen.counter = 0
        methods, free = gen.decl_functions(decl, names)
        if methods:
            for method in ("eq", "hash", "clone", "debug",
                           "to_json"):
                wanted = {"eq": "eq", "hash": "hash",
                          "clone": "clone", "debug": "debug",
                          "json": "to_json"}
                if any(wanted.get(n) == method for n in names) \
                        and method in decl.methods:
                    line, col = decl.methods[method]
                    gen.error(line, col,
                              f"derive: class {decl.name} "
                              f"already defines {method}(); "
                              f"remove it or drop the derive")
            formatted = format_fragment(methods, path,
                                        in_class=True)
            method_blocks[decl.name] = formatted
            generated_lines += formatted.count("\n") + 1
        if free:
            formatted = format_fragment(free, path)
            free_parts.append(formatted)
            generated_lines += formatted.count("\n") + 1
    # Helpers actually referenced by the generated code.
    joined = "\n".join(free_parts + list(method_blocks.values()))
    helper_parts = []
    for helper, code in HELPERS.items():
        if helper + "(" in joined:
            if helper in source.functions:
                tok = source.functions[helper]
                gen.error(tok[2], tok[3],
                          f"derive: {helper} is already defined "
                          f"in this file; rename it so generated "
                          f"code can use its helper")
            helper_parts.append(format_fragment(code, path))
            generated_lines += helper_parts[-1].count("\n") + 1
    # Free-function name collisions.
    for decl, names in per_type:
        prefix = snake(decl.name)
        generated = []
        if decl.kind == "struct":
            generated += [f"{prefix}_{n}" for n in names
                          if n in ("eq", "hash", "clone",
                                   "debug")]
            if "json" in names:
                generated.append(f"{prefix}_to_json")
        if "json" in names:
            generated += [f"{prefix}_json_codec",
                          f"{prefix}_from_json"]
        if "cli" in names:
            generated += [f"{prefix}_cli_app",
                          f"{prefix}_from_cli"]
        for fname in generated:
            if fname in source.functions:
                tok = source.functions[fname]
                gen.error(tok[2], tok[3],
                          f"derive: {fname} is already defined "
                          f"in this file; rename it or drop "
                          f"the derive")
    # Imports.
    needed = []
    if gen.needs_string:
        needed.append("std/string.nx")
    if gen.needs_json:
        needed.append("std/json_codec.nx")
    if gen.needs_cli:
        needed.append("std/cli.nx")
    if gen.needs_common and not gen.needs_json \
            and not gen.needs_cli:
        needed.append("std/nx/common.nx")
    have = set()
    for imp in source.imports:
        have.add(imp)
        have.add(imp.split("/")[-1])
    missing = [n for n in needed
               if n not in have and n.split("/")[-1] not in have]
    lines = stripped.split("\n")
    if missing:
        lines = add_imports(lines, missing)
    # Insert method blocks before each class closing brace
    # (bottom-up so line numbers stay valid; import insertion
    # may have shifted lines, so recompute decl positions by
    # searching from the original body_close_line offset).
    shift = len(lines) - len(stripped.split("\n"))
    # Free functions must sit with the declarations, before
    # any top-level statements (the language requires
    # declarations first), so a fresh block goes right after
    # the last annotated declaration; a regenerated block
    # keeps its previous position.
    if top_insert is not None:
        insert_at = top_insert
    else:
        insert_at = max(decl.body_close_line
                        for decl, _n in per_type)
    method_shift = 0
    for decl, _names in sorted(per_type,
                               key=lambda p: -p[0].body_close_line):
        block = method_blocks.get(decl.name)
        if not block:
            continue
        at = decl.body_close_line - 1 + shift
        indent = "    "
        region = [f"{indent}// {BEGIN_MARK} generated by "
                  f"nx derive; do not edit"]
        region += block.split("\n")
        region.append(f"{indent}// {END_MARK}")
        lines[at:at] = region
        if at <= insert_at + shift:
            method_shift += len(region)
    # Top-level free block.
    if helper_parts or free_parts:
        region = [f"// {BEGIN_MARK} generated by nx derive; "
                  f"do not edit"]
        region += "\n\n".join(helper_parts + free_parts) \
            .split("\n")
        region.append(f"// {END_MARK}")
        at = min(insert_at + shift + method_shift, len(lines))
        if top_insert is None:
            region = [""] + region + [""]
        lines[at:at] = region
    new_text = "\n".join(lines)
    if not new_text.endswith("\n"):
        new_text += "\n"
    stats = {"types": len(per_type),
             "generated_lines": generated_lines,
             "annotation_lines": len(per_type)}
    return new_text, stats


def add_imports(lines, missing):
    """Insert missing imports into the top import block."""
    import_re = re.compile(r'^\s*import\s+"([^"]+)"\s*;\s*$')
    first = None
    last = None
    for i, line in enumerate(lines):
        if import_re.match(line):
            if first is None:
                first = i
            last = i
        elif first is not None and line.strip() == "":
            continue
        elif first is not None:
            break
        elif line.strip() and not line.strip().startswith("//"):
            break
    new_imports = [f'import "{name}";' for name in missing]
    if first is None:
        at = 0
        while at < len(lines) and (
                lines[at].strip().startswith("//")
                or lines[at].strip() == ""):
            if ANNOTATION_RE.match(lines[at].strip()):
                break
            at += 1
        return lines[:at] + sorted(new_imports) + [""] \
            + lines[at:]
    block = [lines[i] for i in range(first, last + 1)
             if import_re.match(lines[i])]
    merged = sorted(set(block) | set(new_imports),
                    key=lambda s: import_re.match(s).group(1))
    return lines[:first] + merged + lines[last + 1:]


def main(argv):
    args = argv[1:]
    check = False
    stats_flag = False
    out = None
    files = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--check":
            check = True
        elif arg == "--stats":
            stats_flag = True
        elif arg == "-o" and i + 1 < len(args):
            out = args[i + 1]
            i += 1
        elif arg.startswith("-") and arg != "-":
            print(f"nx derive: unknown flag {arg}",
                  file=sys.stderr)
            return 2
        else:
            files.append(arg)
        i += 1
    if not files or (out is not None and len(files) != 1):
        print("usage: nx derive [--check] [--stats] "
              "[-o out.nx|-] file.nx...", file=sys.stderr)
        return 2
    status = 0
    for name in files:
        try:
            text = Path(name).read_text()
            new_text, stats = transform(text, name)
        except ToolError as exc:
            print(exc.render(), file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"nx derive: {exc}", file=sys.stderr)
            return 1
        if stats_flag:
            print(f"{name}: {stats['types']} type(s), "
                  f"{stats['annotation_lines']} annotation "
                  f"line(s), {stats['generated_lines']} "
                  f"generated line(s)", file=sys.stderr)
        if check:
            if new_text != text:
                print(f"{name}: derive output is stale; "
                      f"run nx derive {name}", file=sys.stderr)
                status = 1
        elif out == "-":
            sys.stdout.write(new_text)
        elif out is not None:
            Path(out).write_text(new_text)
        elif new_text != text:
            Path(name).write_text(new_text)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))
