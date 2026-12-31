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
    from .format import format_text
    from .lex import ToolError, tokenize
except ImportError:  # standalone script run
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tooling.format import format_text
    from tooling.lex import ToolError, tokenize

DERIVES = ("eq", "hash", "clone", "debug", "json", "cli")
ANNOTATION_RE = re.compile(r"^//\s*derive\s*:\s*(.*?)\s*$")
BEGIN_MARK = "derive:begin"
END_MARK = "derive:end"

# name -> (signed, lo, hi); hi None means the u64 maximum.
INT_TYPES = {
    "char": (True, -128, 127),
    "signed char": (True, -128, 127),
    "unsigned char": (False, 0, 255),
    "short": (True, -32768, 32767),
    "unsigned short": (False, 0, 65535),
    "int": (True, -2147483648, 2147483647),
    "unsigned int": (False, 0, 4294967295),
    "long": (True, -9223372036854775808, 9223372036854775807),
    "unsigned long": (False, 0, None),
    "long long": (True, -9223372036854775808, 9223372036854775807),
    "unsigned long long": (False, 0, None),
    "int8_t": (True, -128, 127),
    "uint8_t": (False, 0, 255),
    "int16_t": (True, -32768, 32767),
    "uint16_t": (False, 0, 65535),
    "int32_t": (True, -2147483648, 2147483647),
    "uint32_t": (False, 0, 4294967295),
    "int64_t": (True, -9223372036854775808, 9223372036854775807),
    "uint64_t": (False, 0, None),
    "size_t": (False, 0, None),
}
I64_MAX = 9223372036854775807


class Type:
    def __init__(self, name, args, line, col):
        self.name = name          # e.g. "int", "Vector", "User"
        self.args = args          # list[Type] for generics
        self.line = line
        self.col = col

    def text(self):
        if self.args:
            inner = ", ".join(a.text() for a in self.args)
            return f"{self.name}<{inner}>"
        return self.name

    def __eq__(self, other):
        return (isinstance(other, Type) and self.name == other.name
                and self.args == other.args)

    def __hash__(self):
        return hash((self.name, tuple(self.args)))


class Field:
    def __init__(self, name, typ, line, col, public=True):
        self.name = name
        self.type = typ
        self.line = line
        self.col = col
        self.public = public


class Decl:
    def __init__(self, kind, name, line, col):
        self.kind = kind          # "struct" | "class" | "enum"
        self.name = name
        self.line = line
        self.col = col
        self.fields = []
        self.methods = {}         # name -> (line, col)
        self.ctor_params = None   # list[Type] or None
        self.ctor_line = 0
        self.generic = False
        self.derives = None       # list[str] when annotated
        self.annot_line = 0
        self.body_close_line = 0  # 1-based line of closing brace


def snake(name):
    out = []
    for i, ch in enumerate(name):
        if ch.isupper() and i > 0 and (
                name[i - 1].islower() or name[i - 1].isdigit()
                or (i + 1 < len(name) and name[i + 1].islower())):
            out.append("_")
        out.append(ch.lower())
    return "".join(out)


# ------------------------------------------------------------ parsing

class Parser:
    def __init__(self, tokens, path):
        self.toks = [t for t in tokens]
        self.i = 0
        self.path = path

    def peek(self, ahead=0):
        j = self.i + ahead
        return self.toks[j] if j < len(self.toks) else (
            "eof", "", self.toks[-1][2] if self.toks else 1, 1)

    def next(self):
        tok = self.peek()
        self.i += 1
        return tok

    def error(self, tok, message):
        raise ToolError(self.path, tok[2], tok[3], message)

    def expect(self, value):
        tok = self.next()
        if tok[1] != value:
            self.error(tok, f"derive: expected {value!r} in "
                            f"declaration, got {tok[1]!r}")
        return tok

    def skip_comments(self):
        while self.peek()[0] == "comment":
            self.i += 1

    def skip_balanced(self, opener, closer):
        self.expect(opener)
        depth = 1
        while depth:
            tok = self.next()
            if tok[0] == "eof":
                self.error(tok, "derive: unbalanced declaration")
            if tok[1] == opener:
                depth += 1
            elif tok[1] == closer:
                depth -= 1

    def parse_type(self):
        self.skip_comments()
        tok = self.next()
        if tok[0] != "ident":
            self.error(tok, f"derive: expected a field type, "
                            f"got {tok[1]!r}")
        name = tok[1]
        # Multi-word C scalar names.
        while True:
            nxt = self.peek()
            if nxt[0] == "ident" and (
                    f"{name} {nxt[1]}" in INT_TYPES
                    or (name == "unsigned"
                        and nxt[1] in ("char", "short", "int",
                                       "long"))
                    or (name == "signed" and nxt[1] == "char")
                    or (name in ("long", "unsigned long")
                        and nxt[1] == "long")):
                name = f"{name} {self.next()[1]}"
            else:
                break
        args = []
        if self.peek()[1] == "<":
            self.next()
            while True:
                args.append(self.parse_type())
                sep = self.next()
                if sep[1] == ">":
                    break
                if sep[1] == ">>":
                    # Nested generic close: push one > back.
                    self.i -= 1
                    self.toks[self.i] = (sep[0], ">", sep[2],
                                         sep[3] + 1)
                    break
                if sep[1] != ",":
                    self.error(sep, "derive: expected ',' or '>' "
                                    "in generic type")
        # Pointer / array suffixes parse but stay unsupported.
        suffix = ""
        while self.peek()[1] in ("*", "["):
            if self.peek()[1] == "*":
                suffix += "*"
                self.next()
            else:
                self.skip_balanced("[", "]")
                suffix += "[]"
        return Type(name + suffix, args, tok[2], tok[3])


def _parse_params(parser):
    parser.expect("(")
    params = []
    parser.skip_comments()
    if parser.peek()[1] == ")":
        parser.next()
        return params
    while True:
        parser.skip_comments()
        name_tok = parser.next()
        if name_tok[0] != "ident":
            parser.error(name_tok, "derive: expected parameter name")
        parser.expect(":")
        params.append(parser.parse_type())
        parser.skip_comments()
        sep = parser.next()
        if sep[1] == ")":
            return params
        if sep[1] != ",":
            parser.error(sep, "derive: expected ',' or ')' in "
                              "parameter list")


def _skip_member(parser):
    """Skip a method/property body or a ;-terminated member."""
    depth = 0
    while True:
        tok = parser.next()
        if tok[0] == "eof":
            parser.error(tok, "derive: unbalanced declaration")
        if tok[1] == "{":
            depth += 1
        elif tok[1] == "}":
            if depth == 0:
                parser.i -= 1
                return
            depth -= 1
            if depth == 0:
                return
        elif tok[1] == ";" and depth == 0:
            return


def parse_decl(parser, kind_tok):
    kind = kind_tok[1]
    name_tok = parser.next()
    if name_tok[0] != "ident":
        parser.error(name_tok, f"derive: expected {kind} name")
    decl = Decl(kind, name_tok[1], kind_tok[2], kind_tok[3])
    if parser.peek()[1] == "<":
        decl.generic = True
        depth = 0
        while True:
            tok = parser.next()
            if tok[1] == "<":
                depth += 1
            elif tok[1] in (">", ">>"):
                depth -= len(tok[1])
                if depth <= 0:
                    break
            elif tok[0] == "eof":
                parser.error(tok, "derive: unbalanced generic list")
    # extends / implements clauses up to the body.
    while parser.peek()[1] != "{":
        tok = parser.next()
        if tok[0] == "eof" or tok[1] == ";":
            parser.error(tok, f"derive: {kind} {decl.name} has "
                              f"no body to derive from")
        if kind == "class" and tok[1] in ("extends", "implements"):
            decl.methods.setdefault("__inheritance__",
                                    (tok[2], tok[3]))
    parser.expect("{")
    if kind == "enum":
        depth = 1
        while depth:
            tok = parser.next()
            if tok[1] == "{":
                depth += 1
            elif tok[1] == "}":
                depth -= 1
                if depth == 0:
                    decl.body_close_line = tok[2]
        return decl
    while True:
        parser.skip_comments()
        tok = parser.peek()
        if tok[1] == "}":
            decl.body_close_line = parser.next()[2]
            return decl
        if tok[0] == "eof":
            parser.error(tok, "derive: unbalanced declaration")
        public = True
        saw_access = False
        while parser.peek()[1] in ("public", "private", "static",
                                   "const"):
            word = parser.next()[1]
            if word == "private":
                public = False
                saw_access = True
            elif word == "public":
                saw_access = True
            parser.skip_comments()
        tok = parser.peek()
        if tok[1] == "constructor":
            ctor_tok = parser.next()
            decl.ctor_line = ctor_tok[2]
            decl.ctor_params = _parse_params(parser)
            parser.skip_comments()
            if parser.peek()[1] == "{":
                parser.skip_balanced("{", "}")
            else:
                parser.expect(";")
        elif tok[1] == "destructor":
            parser.next()
            if parser.peek()[1] == "(":
                parser.skip_balanced("(", ")")
            parser.skip_comments()
            if parser.peek()[1] == "{":
                parser.skip_balanced("{", "}")
        elif tok[1] == "function":
            parser.next()
            mname = parser.next()
            if mname[0] == "ident":
                decl.methods[mname[1]] = (mname[2], mname[3])
            _skip_member(parser)
        elif tok[1] == "property":
            prop = parser.next()
            pname = parser.next()
            decl.fields.append(Field(
                pname[1], Type("__property__", [], prop[2],
                               prop[3]), prop[2], prop[3], public))
            _skip_member(parser)
        elif tok[1] == "let":
            parser.next()
            fname = parser.next()
            if fname[0] != "ident":
                parser.error(fname, "derive: expected field name")
            parser.expect(":")
            ftype = parser.parse_type()
            decl.fields.append(Field(fname[1], ftype, fname[2],
                                     fname[3], public))
            parser.skip_comments()
            if parser.peek()[1] == "=":
                _skip_member(parser)
            else:
                parser.expect(";")
        elif tok[0] == "ident" and kind == "struct":
            fname = parser.next()
            if parser.peek()[1] == ":":
                parser.next()
                ftype = parser.parse_type()
                decl.fields.append(Field(fname[1], ftype,
                                         fname[2], fname[3], True))
                parser.skip_comments()
                parser.expect(";")
            else:
                # Struct method without the function keyword
                # shape we know; record and skip.
                decl.methods[fname[1]] = (fname[2], fname[3])
                _skip_member(parser)
        else:
            parser.error(tok, f"derive: unsupported member "
                              f"{tok[1]!r} in {kind} {decl.name}")


def strip_generated(text, path):
    """Remove old derive:begin..derive:end regions.

    Returns (text, top_insert_line) where top_insert_line is
    the 0-based line index in the stripped text at which a
    previous top-level generated block sat, or None.
    """
    lines = text.split("\n")
    out = []
    top_insert = None
    i = 0
    while i < len(lines):
        if BEGIN_MARK in lines[i] and "//" in lines[i]:
            indent = lines[i][:len(lines[i])
                              - len(lines[i].lstrip())]
            start = i
            while i < len(lines) and END_MARK not in lines[i]:
                i += 1
            if i >= len(lines):
                raise ToolError(path, start + 1, 1,
                                "derive: begin marker without "
                                "matching end marker")
            i += 1  # skip end marker line
            if indent == "" and top_insert is None:
                top_insert = len(out)
            continue
        if END_MARK in lines[i] and "//" in lines[i]:
            raise ToolError(path, i + 1, 1,
                            "derive: end marker without matching "
                            "begin marker")
        out.append(lines[i])
        i += 1
    return "\n".join(out), top_insert


class Source:
    def __init__(self, text, path):
        self.path = path
        self.text = text
        tokens = tokenize(text, path)
        self.decls = {}          # name -> Decl
        self.annotated = []      # Decls with derives, in order
        self.functions = {}      # top-level function name -> tok
        self.imports = []        # import path strings
        self._scan(tokens)

    def _scan(self, tokens):
        parser = Parser(tokens, self.path)
        depth = 0
        pending = None  # (names, line, col) annotation awaiting decl
        while parser.i < len(parser.toks):
            tok = parser.peek()
            if tok[0] == "comment":
                match = ANNOTATION_RE.match(tok[1].strip())
                if match and depth == 0:
                    if pending is not None:
                        raise ToolError(
                            self.path, tok[2], tok[3],
                            "derive: duplicate annotation; merge "
                            "the derive lists into one comment")
                    names = [n for n in re.split(
                        r"[,\s]+", match.group(1).strip()) if n]
                    pending = (names, tok[2], tok[3])
                elif match:
                    raise ToolError(
                        self.path, tok[2], tok[3],
                        "derive: annotation must precede a "
                        "top-level struct/class declaration")
                parser.next()
                continue
            if depth == 0 and tok[1] == "import":
                parser.next()
                path_tok = parser.next()
                if path_tok[0] == "string":
                    self.imports.append(path_tok[1][1:-1])
                continue
            if depth == 0 and tok[1] in ("struct", "class",
                                         "enum") or (
                    depth == 0 and tok[1] == "packed"
                    and parser.peek(1)[1] == "struct"):
                if tok[1] == "packed":
                    parser.next()
                    tok = parser.peek()
                kind_tok = parser.next()
                decl = parse_decl(parser, kind_tok)
                if decl.name in self.decls:
                    raise ToolError(
                        self.path, decl.line, decl.col,
                        f"derive: duplicate type declaration "
                        f"{decl.name}")
                self.decls[decl.name] = decl
                if pending is not None:
                    if decl.kind == "enum":
                        raise ToolError(
                            self.path, pending[1], pending[2],
                            "derive: enums are not supported "
                            "(labelled remainder); annotate a "
                            "struct or class")
                    decl.derives = pending[0]
                    decl.annot_line = pending[1]
                    self.annotated.append(decl)
                    pending = None
                continue
            if depth == 0 and tok[1] == "function":
                parser.next()
                name_tok = parser.peek()
                if name_tok[0] == "ident":
                    self.functions[name_tok[1]] = name_tok
                continue
            if pending is not None and tok[1] not in (";",):
                raise ToolError(
                    self.path, pending[1], pending[2],
                    "derive: annotation is not followed by a "
                    "struct/class declaration")
            if tok[1] == "{":
                depth += 1
            elif tok[1] == "}":
                depth -= 1
            parser.next()
        if pending is not None:
            raise ToolError(
                self.path, pending[1], pending[2],
                "derive: annotation is not followed by a "
                "struct/class declaration")


# --------------------------------------------------------- validation

class Generator:
    def __init__(self, source):
        self.src = source
        self.path = source.path
        self.counter = 0
        self.needs_string = False
        self.needs_common = False
        self.needs_json = False
        self.needs_cli = False

    def error(self, line, col, message):
        raise ToolError(self.path, line, col, message)

    def fresh(self, prefix):
        self.counter += 1
        return f"derive_{prefix}{self.counter}"

    # -- type classification --
    def classify(self, typ, stack):
        """Return a category string or raise a located error."""
        name = typ.name
        if name in INT_TYPES and not typ.args:
            return "int"
        if name == "bool" and not typ.args:
            return "bool"
        if name in ("float", "double") and not typ.args:
            return "float"
        if name == "string" and not typ.args:
            return "string"
        if name == "String" and not typ.args:
            self.needs_string = True
            return "String"
        if name in ("Vector", "Option"):
            if len(typ.args) != 1:
                self.error(typ.line, typ.col,
                           f"derive: {name} needs exactly one "
                           f"type argument")
            elem = typ.args[0]
            elem_cat = self.classify(elem, stack)
            if elem_cat in ("String", "Vector", "Option",
                            "class"):
                self.error(
                    elem.line, elem.col,
                    f"derive: {typ.text()} has a move-only "
                    f"element type; a const method cannot "
                    f"remove/take elements and copy-out "
                    f"accessors reject move-only elements "
                    f"(SEMANTICS S6.7) -- use Vector<string> "
                    f"or a struct element, or hand-write this "
                    f"impl (labelled remainder)")
            self.needs_string = True
            return name
        decl = self.src.decls.get(name)
        if decl is not None and not typ.args:
            if decl.kind == "enum":
                self.error(typ.line, typ.col,
                           f"derive: enum field type {name} is "
                           f"not supported (labelled remainder)")
            if name in stack:
                self.error(typ.line, typ.col,
                           f"derive: recursive type {name} "
                           f"cannot be expanded fieldwise")
            return decl.kind  # "struct" | "class"
        self.error(typ.line, typ.col,
                   f"derive: unsupported field type "
                   f"{typ.text()}; supported: bool, C integer "
                   f"types, float, double, string, String, "
                   f"Vector<T>/Option<T> of a copyable T, and "
                   f"a struct/class declared in this file")

    def validate_decl(self, decl, derives):
        if decl.generic:
            self.error(decl.line, decl.col,
                       f"derive: generic {decl.kind} "
                       f"{decl.name} is not supported "
                       f"(labelled remainder)")
        if "__inheritance__" in decl.methods:
            line, col = decl.methods["__inheritance__"]
            self.error(line, col,
                       f"derive: {decl.name} uses inheritance; "
                       f"derived fieldwise code would miss "
                       f"base fields (labelled remainder)")
        if not decl.fields:
            self.error(decl.line, decl.col,
                       f"derive: {decl.kind} {decl.name} has "
                       f"no fields; the language has no empty "
                       f"record type to derive for")
        seen = set()
        for field in decl.fields:
            if field.name in seen:
                self.error(field.line, field.col,
                           f"derive: duplicate field "
                           f"{field.name} in {decl.name}")
            seen.add(field.name)
            if field.type.name == "__property__":
                self.error(field.line, field.col,
                           f"derive: property field "
                           f"{field.name} is not supported; "
                           f"use a public let field")
            if decl.kind == "class" and not field.public:
                self.error(field.line, field.col,
                           f"derive: field {field.name} of "
                           f"{decl.name} is private; generated "
                           f"code needs public fields")
            self.validate_type(field.type, (decl.name,), derives,
                               decl)
        if decl.kind == "class" and any(
                d in derives for d in ("clone", "json", "cli")):
            self.validate_ctor(decl)

    def validate_ctor(self, decl):
        want = [f.type for f in decl.fields]
        if decl.ctor_params is None:
            if want:
                self.error(decl.line, decl.col,
                           f"derive: class {decl.name} needs a "
                           f"constructor taking its fields in "
                           f"order to derive clone/json/cli")
            return
        if decl.ctor_params != want:
            got = ", ".join(t.text() for t in decl.ctor_params)
            exp = ", ".join(t.text() for t in want)
            self.error(decl.ctor_line, decl.col,
                       f"derive: constructor of {decl.name} "
                       f"takes ({got}) but derive constructs "
                       f"it from its fields in order ({exp})")

    def validate_type(self, typ, stack, derives, owner):
        cat = self.classify(typ, stack)
        if cat in ("struct", "class"):
            nested = self.src.decls[typ.name]
            if nested.generic:
                self.error(typ.line, typ.col,
                           f"derive: generic nested type "
                           f"{typ.name} is not supported")
            if "__inheritance__" in nested.methods:
                self.error(typ.line, typ.col,
                           f"derive: nested type {typ.name} "
                           f"uses inheritance (labelled "
                           f"remainder)")
            for field in nested.fields:
                if field.type.name == "__property__":
                    self.error(field.line, field.col,
                               f"derive: property field "
                               f"{field.name} in nested "
                               f"{nested.name} is not supported")
                if nested.kind == "class" and not field.public:
                    self.error(field.line, field.col,
                               f"derive: field {field.name} of "
                               f"nested class {nested.name} is "
                               f"private; generated code needs "
                               f"public fields")
                self.validate_type(field.type,
                                   stack + (typ.name,), derives,
                                   owner)
            if nested.kind == "class" and any(
                    d in derives for d in ("clone", "json",
                                           "cli")):
                self.validate_ctor(nested)
        elif cat in ("Vector", "Option"):
            self.validate_type(typ.args[0], stack, derives, owner)
            if "cli" in derives and cat == "Vector" and \
                    self.classify(typ.args[0], stack) in (
                        "struct", "class"):
                self.error(typ.line, typ.col,
                           f"derive: cli cannot flatten "
                           f"{typ.text()}; a repeatable option "
                           f"of records has no simple spelling "
                           f"(labelled remainder)")
            if "cli" in derives and cat == "Option" and \
                    self.classify(typ.args[0], stack) in (
                        "struct", "class", "Vector"):
                self.error(typ.line, typ.col,
                           f"derive: cli cannot flatten "
                           f"{typ.text()} (labelled remainder)")
        if cat == "float" and any(d in derives for d in
                                  ("hash", "debug")):
            self.needs_common = True
        if "debug" in derives:
            self.needs_string = True
        if "json" in derives:
            self.needs_json = True
            self.needs_string = True
        if "cli" in derives:
            self.needs_cli = True
            self.needs_string = True


