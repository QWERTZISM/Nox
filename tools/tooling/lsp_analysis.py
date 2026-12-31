#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Textual (token based) analysis for the LSP server."""
import re
from pathlib import Path

from .lex import KEYWORDS, TOKEN_RE

# ----------------------------------------------------------------- lsp
# LSP depth: incremental sync (UTF-16 positions per spec),
# completion, hover for locals/params/fields/keywords, exact-range
# definition/references/rename/highlight, exact diagnostic ranges,
# semantic tokens, workspace symbols, range formatting, signature
# help. Analysis is textual (token based) over the open document;
# diagnostics still come from the real checker + lint.
import bisect as _bisect

LSP_KEYWORDS = KEYWORDS | {
    "async", "await", "yield", "impl", "trait", "match", "where",
    "global", "self", "super", "new", "sizeof", "void", "int",
    "double", "float", "bool", "string", "char", "unsigned",
    "signed", "long", "short", "byte", "fn", "spawn", "channel",
    "select", "try", "catch", "throw", "is", "comptime", "mut",
    "ref", "own", "send", "sync", "implements", "for", "of",
}
KEYWORD_DOCS = {
    "function": "Declares a function: `function name(params): return { ... }`.",
    "let": "Mutable local binding; type may be annotated (`let x: int = 1;`) or inferred.",
    "const": "Immutable binding; reassignment is rejected.",
    "struct": "Value record type with named fields and methods.",
    "class": "Reference type with fields, constructor, destructor and methods.",
    "interface": "Method contract a class/struct can implement.",
    "trait": "Method contract (interface) a type can implement.",
    "enum": "Closed set of named variants.",
    "if": "Conditional branch; condition must be `bool`.",
    "else": "Alternative branch of an `if`.",
    "while": "Loop while the condition holds.",
    "for": "Loop over a range/collection or with init/condition/step.",
    "return": "Return from the enclosing function.",
    "defer": "Run the statement at scope exit (LIFO, snapshot semantics).",
    "import": "Import a module or package (`import \"pkg:name\" as m;`).",
    "extern": "Foreign (C) declaration; calls require `unsafe`.",
    "unsafe": "Marks code the compiler cannot verify (extern calls, Send/Sync impls).",
    "borrow": "Shared borrow of a value; no mutation through it.",
    "borrow_mut": "Exclusive mutable borrow of a value.",
    "move": "Move ownership of a value into the callee/binding.",
    "drop": "Explicitly destroy a value now.",
    "static": "Module-level storage or a type-level (non-instance) member.",
    "public": "Visible outside the declaring type/module.",
    "private": "Visible only inside the declaring type/module.",
    "extends": "Inherit from a base class.",
    "implements": "Claim an interface contract; all its methods must exist.",
    "namespace": "Namespacing declaration for the module's exports.",
    "constructor": "Initializes a new class/struct instance (`self` fields).",
    "destructor": "Cleanup run when an instance is destroyed.",
    "self": "The current instance inside a method/constructor.",
    "super": "The base-class instance inside a derived method.",
    "panic": "Abort with a message, location and stack trace.",
    "assert": "Abort with location if the condition is false.",
    "unreachable": "Marks a point that must never execute; reaching it traps.",
    "async": "Asynchronous function; runs on the fiber runtime.",
    "await": "Suspend until the awaited operation completes.",
    "match": "Pattern-match a value against arms.",
    "switch": "Branch on a value against `case` labels.",
    "print": "Builtin: print values (Python-style sep/end/file/flush).",
    "len": "Builtin: length of a string/collection.",
    "alloc": "Builtin: allocate raw storage (systems profile).",
    "slice": "Builtin: view over a contiguous range.",
}
BUILTIN_TYPES = {
    "int", "double", "float", "bool", "string", "char", "void",
    "byte", "unsigned", "signed", "long", "short", "String",
    "Vector", "Option", "Result", "Self",
}
SEMANTIC_TYPES = ["keyword", "type", "function", "parameter",
                  "variable", "property", "number", "string",
                  "comment", "enumMember", "operator"]
SEMANTIC_MODIFIERS = ["declaration", "readonly", "static"]
_MODIFIERS = {"public", "private", "static", "const", "extern",
              "packed", "unsafe", "async", "thread_local", "global",
              "scoped"}
_DECL_KINDS = {"function", "class", "struct", "interface", "enum",
               "trait"}
_SYMBOL_KINDS = {"function": 12, "method": 6, "class": 5,
                 "struct": 23, "interface": 11, "trait": 11,
                 "enum": 10, "field": 8, "enumMember": 22,
                 "variable": 13, "constructor": 9, "destructor": 6}
_COMPLETION_KINDS = {"function": 3, "method": 2, "class": 7,
                     "struct": 22, "interface": 8, "trait": 8,
                     "enum": 13, "field": 5, "enumMember": 20,
                     "variable": 6, "constructor": 2, "destructor": 2}
_SNIPPETS = [
    ("function", "function ${1:name}(${2:params}): ${3:int} {\n\t$0\n}"),
    ("if", "if ${1:condition} {\n\t$0\n}"),
    ("for", "for ${1:i} in range(0, ${2:n}) {\n\t$0\n}"),
    ("while", "while ${1:condition} {\n\t$0\n}"),
    ("struct", "struct ${1:Name} {\n\t${2:field}: ${3:int};\n}"),
    ("class", "class ${1:Name} {\n\tpublic constructor() {\n\t\t$0\n\t}\n}"),
    ("let", "let ${1:name} = ${2:value};"),
    ("match", "match(${1:value}, ${2:pattern}: $0, default: ${3:0})"),
    ("switch", "switch ${1:value} {\n\tcase ${2:pattern}: { $0 }\n\tdefault: { }\n}"),
]


def _uri_to_path(uri):
    if uri.startswith("file://"):
        from urllib.parse import unquote, urlparse
        return Path(unquote(urlparse(uri).path))
    return Path(uri)


def _u16_len(text):
    return sum(2 if ord(ch) > 0xFFFF else 1 for ch in text)


def _u16_to_index(line, units):
    """LSP character (UTF-16 code units) -> Python string index."""
    idx, used = 0, 0
    while idx < len(line) and used < units:
        used += 2 if ord(line[idx]) > 0xFFFF else 1
        idx += 1
    return idx


def _index_to_u16(line, idx):
    return _u16_len(line[:max(0, idx)])


class _Tok:
    __slots__ = ("kind", "value", "line", "col", "offset")

    def __init__(self, kind, value, line, col, offset):
        self.kind, self.value = kind, value
        self.line, self.col, self.offset = line, col, offset

    @property
    def end(self):
        return self.offset + len(self.value)


def _line_starts(text):
    starts = [0]
    for m in re.finditer("\n", text):
        starts.append(m.end())
    return starts


def _toks(text):
    """Tolerant tokenization: never raises (unbalanced/unterminated
    input still yields tokens, for analysis of broken buffers)."""
    starts = _line_starts(text)
    tokens, pos = [], 0
    while pos < len(text):
        if text[pos] in " \t\r\n":
            pos += 1
            continue
        m = TOKEN_RE.match(text, pos)
        if not m:
            pos += 1
            continue
        line = _bisect.bisect_right(starts, pos) - 1
        tokens.append(_Tok(m.lastgroup, m.group(), line,
                           pos - starts[line], pos))
        pos = m.end()
    return tokens


def _pos(text, starts, offset):
    offset = max(0, min(offset, len(text)))
    line = _bisect.bisect_right(starts, offset) - 1
    line_text = text[starts[line]:].split("\n", 1)[0]
    return {"line": line,
            "character": _index_to_u16(line_text, offset - starts[line])}


def _tok_range(text, starts, tok):
    lines = text.split("\n")
    line_text = lines[tok.line] if tok.line < len(lines) else ""
    end_col = min(tok.col + len(tok.value.split("\n", 1)[0]),
                  len(line_text))
    return {"start": {"line": tok.line,
                      "character": _index_to_u16(line_text, tok.col)},
            "end": {"line": tok.line,
                    "character": _index_to_u16(line_text, end_col)}}


def _span_range(text, starts, start_off, end_off):
    return {"start": _pos(text, starts, start_off),
            "end": _pos(text, starts, end_off)}


def _matching(toks, i, opener, closer):
    depth = 0
    for j in range(i, len(toks)):
        if toks[j].value == opener:
            depth += 1
        elif toks[j].value == closer:
            depth -= 1
            if depth == 0:
                return j
    return len(toks) - 1


def _slice(text, toks, i, j):
    if i >= len(toks) or j < i:
        return ""
    return re.sub(r"\s+", " ", text[toks[i].offset:toks[j].end]).strip()


def _parse_params(text, toks, open_i, close_i):
    """[(name, type_text, label, name_tok)] between the parens."""
    params, chunk, depth = [], [], 0
    chunks = []
    for tok in toks[open_i + 1:close_i]:
        if tok.value in ("(", "[", "<"):
            depth += 1
        elif tok.value in (")", "]", ">"):
            depth -= 1
        if tok.value == "," and depth == 0:
            chunks.append(chunk)
            chunk = []
        else:
            chunk.append(tok)
    if chunk:
        chunks.append(chunk)
    for chunk in chunks:
        idents = [t for t in chunk if t.kind == "ident"
                  and t.value not in ("borrow", "borrow_mut", "move",
                                      "mut", "ref", "own", "const")]
        if not idents:
            continue
        name_tok = idents[0]
        type_text = ""
        values = [t.value for t in chunk]
        if ":" in values:
            colon = values.index(":")
            rest = chunk[colon + 1:]
            eq = [t.value for t in rest]
            if "=" in eq:
                rest = rest[:eq.index("=")]
            if rest:
                type_text = _slice(text, rest, 0, len(rest) - 1)
        label = _slice(text, chunk, 0, len(chunk) - 1)
        params.append((name_tok.value, type_text, label, name_tok))
    return params


def _infer_type(toks, i):
    """Cheap literal/constructor inference for `let x = <init>`."""
    if i >= len(toks):
        return ""
    tok = toks[i]
    if tok.value == "-" and i + 1 < len(toks):
        tok = toks[i + 1]
    if tok.kind == "number":
        return "double" if re.search(r"[.eEfF]", tok.value) else "int"
    if tok.kind == "string":
        return "string"
    if tok.kind == "char":
        return "char"
    if tok.value in ("true", "false"):
        return "bool"
    if tok.kind == "ident" and tok.value[:1].isupper() \
            and i + 1 < len(toks) and toks[i + 1].value in ("(", "<"):
        return tok.value
    return ""


def _parse_members(text, toks, open_i, close_i, container_kind):
    """Fields/methods/enum members directly inside a body brace."""
    members, i = [], open_i + 1
    while i < close_i:
        tok = toks[i]
        if tok.value == "{":
            i = _matching(toks, i, "{", "}") + 1
            continue
        if container_kind == "enum":
            if tok.kind == "ident" and tok.value not in LSP_KEYWORDS:
                members.append({"kind": "enumMember", "name": tok.value,
                                "name_tok": tok, "start": i, "end": i,
                                "signature": tok.value, "params": [],
                                "type": "", "doc": ""})
            i += 1
            continue
        start = i
        mods = []
        while i < close_i and toks[i].value in _MODIFIERS:
            mods.append(toks[i].value)
            i += 1
        if i >= close_i:
            break
        tok = toks[i]
        if tok.value == "function" or tok.value in ("constructor",
                                                    "destructor"):
            kind = "method" if tok.value == "function" else tok.value
            name_i = i + 1 if kind == "method" else i
            if name_i >= close_i or toks[name_i].kind != "ident":
                i += 1
                continue
            j = name_i + 1
            if j < close_i and toks[j].value == "<":
                j = _matching(toks, j, "<", ">") + 1
            params, body = [], None
            if j < close_i and toks[j].value == "(":
                close_paren = _matching(toks, j, "(", ")")
                params = _parse_params(text, toks, j, close_paren)
                j = close_paren + 1
            ret = ""
            if j < close_i and toks[j].value == ":":
                k = j + 1
                while k < close_i and toks[k].value not in ("{", ";"):
                    k += 1
                ret = _slice(text, toks, j + 1, k - 1)
                j = k
            end = j
            if j < close_i and toks[j].value == "{":
                body = (j, _matching(toks, j, "{", "}"))
                end = body[1]
            members.append({
                "kind": kind, "name": toks[name_i].value,
                "name_tok": toks[name_i], "start": start, "end": end,
                "signature": _slice(text, toks, start,
                                    (body[0] - 1) if body else end),
                "params": params, "type": ret, "body": body,
                "mods": mods, "doc": ""})
            i = end + 1
            continue
        # field: [let|const] name [: type] [= init] ;
        name_i = i + 1 if tok.value in ("let", "const") else i
        if name_i < close_i and toks[name_i].kind == "ident" \
                and toks[name_i].value not in LSP_KEYWORDS:
            j = name_i + 1
            type_text = ""
            if j < close_i and toks[j].value == ":":
                k = j + 1
                while k < close_i and toks[k].value not in (";", "="):
                    k += 1
                type_text = _slice(text, toks, j + 1, k - 1)
                j = k
            inferred = ""
            if j < close_i and toks[j].value == "=":
                inferred = _infer_type(toks, j + 1)
                while j < close_i and toks[j].value != ";":
                    if toks[j].value == "{":
                        j = _matching(toks, j, "{", "}")
                    j += 1
            if j < close_i and toks[j].value in (";", "}"):
                members.append({
                    "kind": "field", "name": toks[name_i].value,
                    "name_tok": toks[name_i], "start": start, "end": j,
                    "signature": _slice(text, toks, start, j),
                    "params": [], "type": type_text or inferred,
                    "mods": mods, "doc": ""})
                i = j + 1
                continue
        i = start + 1
    return members


def _analyze(text):
    """Top-level declarations (+members), locals, doc comments."""
    toks = _toks(text)
    code = [t for t in toks if t.kind != "comment"]
    comments = {}
    for tok in toks:
        if tok.kind == "comment":
            comments[tok.line] = tok.value[2:].strip()
    decls, depth, i = [], 0, 0
    while i < len(code):
        tok = code[i]
        if tok.value == "{":
            depth += 1
            i += 1
            continue
        if tok.value == "}":
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth != 0:
            i += 1
            continue
        start, mods = i, []
        while i < len(code) and code[i].value in _MODIFIERS:
            mods.append(code[i].value)
            i += 1
        if i >= len(code):
            break
        tok = code[i]
        if tok.value in _DECL_KINDS and i + 1 < len(code) \
                and code[i + 1].kind == "ident":
            kind, name_tok = tok.value, code[i + 1]
            j = i + 2
            if j < len(code) and code[j].value == "<":
                j = _matching(code, j, "<", ">") + 1
            params, ret = [], ""
            if kind == "function" and j < len(code) \
                    and code[j].value == "(":
                close_paren = _matching(code, j, "(", ")")
                params = _parse_params(text, code, j, close_paren)
                j = close_paren + 1
                if j < len(code) and code[j].value == ":":
                    k = j + 1
                    while k < len(code) and code[k].value not in ("{", ";"):
                        k += 1
                    ret = _slice(text, code, j + 1, k - 1)
                    j = k
            # body: first { before any ; (extends/implements clause)
            body, end = None, j
            k = j
            while k < len(code) and code[k].value not in ("{", ";"):
                k += 1
            if k < len(code) and code[k].value == "{":
                body = (k, _matching(code, k, "{", "}"))
                end = body[1]
            elif k < len(code):
                end = k
            doc_lines, line = [], code[start].line - 1
            while line in comments:
                doc_lines.append(comments[line])
                line -= 1
            members = []
            if body and kind != "function":
                members = _parse_members(text, code, body[0], body[1],
                                         kind)
                for member in members:
                    member["container"] = name_tok.value
            decls.append({
                "kind": kind, "name": name_tok.value,
                "name_tok": name_tok, "start": start, "end": end,
                "signature": _slice(text, code, start,
                                    (body[0] - 1) if body else end),
                "params": params, "type": ret, "body": body,
                "members": members, "mods": mods,
                "doc": " ".join(reversed(doc_lines)).strip(),
                "line": code[start].line + 1})
            i = start + 1  # rescan body for depth bookkeeping
            continue
        if tok.value in ("let", "const") and i + 1 < len(code) \
                and code[i + 1].kind == "ident":
            name_tok = code[i + 1]
            j = i + 2
            type_text = ""
            if j < len(code) and code[j].value == ":":
                k = j + 1
                while k < len(code) and code[k].value not in (";", "="):
                    k += 1
                type_text = _slice(text, code, j + 1, k - 1)
                j = k
            inferred = ""
            if j < len(code) and code[j].value == "=":
                inferred = _infer_type(code, j + 1)
            end = j
            while end < len(code) and code[end].value != ";":
                if code[end].value == "{":
                    end = _matching(code, end, "{", "}")
                end += 1
            decls.append({
                "kind": "variable", "name": name_tok.value,
                "name_tok": name_tok, "start": start,
                "end": min(end, len(code) - 1),
                "signature": _slice(text, code, start,
                                    min(end, len(code) - 1)),
                "params": [], "type": type_text or inferred,
                "body": None, "members": [], "mods": mods, "doc": "",
                "line": code[start].line + 1})
            i = start + 1
            continue
        i = start + 1
    return {"toks": toks, "code": code, "decls": decls,
            "starts": _line_starts(text)}


def _locals_in(text, code, body, params):
    """Params + let/const/for bindings inside a function body."""
    found = [{"kind": "parameter", "name": name, "type": type_text,
              "name_tok": tok, "signature": label}
             for name, type_text, label, tok in params]
    if not body:
        return found
    i = body[0] + 1
    while i < body[1]:
        tok = code[i]
        if tok.value in ("let", "const") and i + 1 < len(code) \
                and code[i + 1].kind == "ident" \
                and code[i + 1].value not in LSP_KEYWORDS:
            name_tok, j, type_text = code[i + 1], i + 2, ""
            if j < len(code) and code[j].value == ":":
                k = j + 1
                while k < len(code) and code[k].value not in (";", "=", ")"):
                    k += 1
                type_text = _slice(text, code, j + 1, k - 1)
                j = k
            inferred = ""
            if j < len(code) and code[j].value == "=":
                inferred = _infer_type(code, j + 1)
            found.append({"kind": tok.value, "name": name_tok.value,
                          "type": type_text or inferred,
                          "name_tok": name_tok,
                          "signature": _slice(text, code, i, max(i, j - 1))})
            i = j
            continue
        if tok.value == "for":
            # for x in ... / for (x in ...) / for (let i = ...) is
            # covered by the let branch when the scan reaches it.
            j = i + 1
            if j < len(code) and code[j].value == "(":
                j += 1
            if j + 1 < len(code) and code[j].kind == "ident" \
                    and code[j].value not in LSP_KEYWORDS \
                    and code[j + 1].value == "in":
                found.append({"kind": "let", "name": code[j].value,
                              "type": "", "name_tok": code[j],
                              "signature": "for " + code[j].value + " in …"})
        i += 1
    return found


def _functions(analysis):
    """All callable scopes: top functions + methods, with container."""
    out = []
    for decl in analysis["decls"]:
        if decl["kind"] == "function":
            out.append((decl, None))
        for member in decl.get("members", []):
            if member["kind"] in ("method", "constructor", "destructor"):
                out.append((member, decl))
    return out


def _base_type(type_text):
    m = re.search(r"[A-Za-z_][A-Za-z0-9_]*", type_text or "")
    return m.group(0) if m else ""


