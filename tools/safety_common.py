#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Shared tables, tokenizer fallback and per-file model for
tools/safety_profile.py (split out under the 1,200-line
structure cap; behaviour identical, see that module for
the rule documentation)."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from tooling.lex import ToolError, tokenize
except Exception:  # standalone copy: same token shapes
    _TOKEN_RE = re.compile(r"""
        (?P<comment>//[^\n]*|/\*.*?\*/)
      | (?P<string>f?"(?:\\.|[^"\\])*")
      | (?P<char>'(?:\\.|[^'\\])')
      | (?P<number>0[xX][0-9a-fA-F_]+|0[bB][01_]+|[0-9][0-9_]*
            (?:\.[0-9_]+)?(?:[eE][+-]?[0-9]+)?[fF]?)
      | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
      | (?P<op>::|==|!=|<=|>=|&&|\|\||<<|>>|\+=|-=|\*=|/=|%=|
            \.\.\.|\.\.|->|=>|\?\.|\+\+|--)
      | (?P<punct>[^\sA-Za-z0-9_])
    """, re.VERBOSE | re.DOTALL)

    class ToolError(Exception):
        def __init__(self, path, line, col, message):
            super().__init__(message)
            self.path, self.line, self.col, self.message = \
                path, line, col, message

        def render(self):
            return f"{self.path}:{self.line}:{self.col}: " \
                   f"error: {self.message}"

    def tokenize(text, path="<input>"):
        tokens, pos, line, line_start = [], 0, 1, 0
        depth = {"{": 0, "(": 0, "[": 0}
        closer = {"}": "{", ")": "(", "]": "["}
        while pos < len(text):
            ch = text[pos]
            if ch == "\n":
                line, pos, line_start = line + 1, pos + 1, pos + 1
                continue
            if ch in " \t\r":
                pos += 1
                continue
            m = _TOKEN_RE.match(text, pos)
            if not m:
                raise ToolError(path, line, pos - line_start + 1,
                                f"unexpected byte {ch!r}")
            kind, value = m.lastgroup, m.group()
            if kind == "punct" and value in "\"'":
                raise ToolError(path, line, pos - line_start + 1,
                                "unterminated literal")
            if value in depth:
                depth[value] += 1
            elif value in closer:
                depth[closer[value]] -= 1
                if depth[closer[value]] < 0:
                    raise ToolError(path, line,
                                    pos - line_start + 1,
                                    f"unbalanced {value!r}")
            tokens.append((kind, value, line,
                           pos - line_start + 1))
            pos = m.end()
            if "\n" in value:
                line += value.count("\n")
                line_start = pos - (len(value)
                                    - value.rfind("\n") - 1)
        for opener, count in depth.items():
            if count:
                raise ToolError(path, line, 1,
                                f"unbalanced {opener!r}: "
                                f"{count} unclosed")
        return tokens


SCHEMA = "nix-safety/1"

EXPLICIT_PANIC = {"panic", "panicf", "assert", "unreachable",
                  "todo"}
ALLOC_TYPES = {"Vector", "HashMap", "HashSet", "String", "List",
               "Dict", "Set", "Map", "Queue", "Stack", "Deque",
               "Box", "Arc", "Rc"}
ALLOC_CTOR_METHODS = {"new", "from", "with_capacity", "empty",
                      "create", "default"}
ALLOC_METHODS = {"push", "append", "insert", "reserve", "join",
                 "to_string", "concat", "split", "replace",
                 "clone"}
ALLOC_BARE = {"push", "append", "insert", "alloc", "box",
              "malloc", "calloc", "realloc", "strdup", "format",
              "sprintf", "errorf", "to_string", "concat"}
KEYWORDS = {
    "if", "else", "while", "for", "in", "return", "let", "const",
    "struct", "class", "interface", "enum", "switch", "case",
    "default", "break", "continue", "defer", "import", "extern",
    "unsafe", "scoped", "static", "public", "private", "extends",
    "namespace", "as", "true", "false", "self", "super",
    "constructor", "destructor", "function", "closure", "impl",
    "implements", "where", "mut", "once", "copy", "rec", "move",
    "global", "var", "borrow", "borrow_mut", "drop", "end_view",
    "thread_local", "packed", "send", "sync", "ref",
}
MODIFIERS = {"public", "private", "static", "extern", "unsafe",
             "scoped", "global", "thread_local", "packed"}
I64_MIN, I64_MAX = -(2 ** 63), 2 ** 63 - 1


class SafetyError(Exception):
    pass


def _int_literal(value):
    """int value of a number token, or None if not an integer."""
    v = value.replace("_", "")
    try:
        if v.lower().startswith("0x"):
            return int(v, 16)
        if v.lower().startswith("0b"):
            return int(v, 2)
        if any(c in v for c in ".eEfF"):
            return None
        return int(v, 10)
    except ValueError:
        return None


def _is_float_literal(value):
    return _int_literal(value) is None


class _Unit:
    __slots__ = ("file_idx", "file", "line", "col", "name", "bare",
                 "aliases", "kind", "arity", "body", "decl",
                 "def_names", "calls", "edges")

    def __init__(self, **kw):
        self.body = None
        self.decl = (0, 0)
        self.def_names = set()
        self.aliases = set()
        self.calls = []       # (name, arity, is_method, tok_idx)
        self.edges = set()
        for k, v in kw.items():
            setattr(self, k, v)


class _File:
    """One source file: tokens, units, consts, known arrays."""

    def __init__(self, path, text, file_idx, units):
        self.path, self.file_idx, self.units = path, file_idx, units
        try:
            self.code = [t for t in tokenize(text, path)
                         if t[0] != "comment"]
        except ToolError as e:
            raise SafetyError(e.render())
        self.def_name_idx = set()
        self.consts = {}      # name -> int value
        self.arrays = {}      # name -> known literal length
        self.type_ranges = []  # (start, end, owner name)
        self._scan_types()
        self._scan_units()
        self._scan_consts_and_arrays()

    def val(self, i):
        return self.code[i][1] if 0 <= i < len(self.code) else ""

    def kind(self, i):
        return self.code[i][0] if 0 <= i < len(self.code) else ""

    def loc(self, i):
        t = self.code[i]
        return t[2], t[3]

    def match(self, i, opener, closer):
        depth = 0
        for j in range(i, len(self.code)):
            v = self.val(j)
            if v == opener:
                depth += 1
            elif v == closer:
                depth -= 1
                if depth == 0:
                    return j
        return len(self.code) - 1

    def match_angle(self, i):
        depth = 0
        for j in range(i, len(self.code)):
            v = self.val(j)
            if v == "<":
                depth += 1
            elif v == ">":
                depth -= 1
                if depth == 0:
                    return j
            elif v == ">>":
                depth -= 2
                if depth <= 0:
                    return j
            elif v in (";", "{", "}"):
                return None
        return None

    def header_end(self, i, end=None):
        """First '{' or ';' at nesting depth 0 from i."""
        end = len(self.code) if end is None else end
        depth, j = 0, i
        while j < end:
            v = self.val(j)
            if v in ("(", "["):
                depth += 1
            elif v in (")", "]"):
                depth -= 1
            elif v == "<":
                close = self.match_angle(j)
                if close is not None:
                    j = close
            elif depth == 0 and v in ("{", ";"):
                return j
            j += 1
        return end

    def split_args(self, open_i):
        """(list of (start,end) arg ranges, close index)."""
        close = self.match(open_i, "(", ")")
        args, depth, seg = [], 0, open_i + 1
        j = open_i + 1
        while j < close:
            v = self.val(j)
            if v == "<":
                angle = self.match_angle(j)
                if angle is not None and angle < close and \
                        self.val(angle + 1) in (
                            "(", ".", ",", ")", ";", "=", "]"):
                    j = angle + 1
                    continue
            if v in ("(", "[", "{"):
                depth += 1
            elif v in (")", "]", "}"):
                depth -= 1
            elif v == "," and depth == 0:
                args.append((seg, j))
                seg = j + 1
            j += 1
        if seg < close:
            args.append((seg, close))
        return args, close

    def arity_at(self, open_i):
        args, _ = self.split_args(open_i)
        return len(args)

    # ------------------------------------------------------ units
    def _scan_types(self):
        i, n = 0, len(self.code)
        while i < n:
            v = self.val(i)
            if v in ("class", "struct", "interface", "enum") \
                    and self.kind(i + 1) == "ident":
                head = self.header_end(i + 2)
                if self.val(head) == "{":
                    close = self.match(head, "{", "}")
                    self.type_ranges.append(
                        (head, close, self.val(i + 1)))
                    i = head + 1
                    continue
            elif v == "impl" or (v == "unsafe"
                                 and self.val(i + 1) == "impl"):
                head = self.header_end(i)
                if self.val(head) == "{":
                    owner = "impl"
                    for j in range(i, head):
                        if self.val(j) == "for" \
                                and self.kind(j + 1) == "ident":
                            owner = self.val(j + 1)
                    close = self.match(head, "{", "}")
                    self.type_ranges.append((head, close, owner))
                    i = head + 1
                    continue
            i += 1

    def _owner_at(self, i):
        owner = None
        for start, end, name in self.type_ranges:
            if start < i < end:
                owner = name  # innermost wins (later, smaller)
        return owner

    def _params(self, open_i):
        """(param names in order, close index)."""
        close = self.match(open_i, "(", ")")
        names, depth, seg = [], 0, []
        segments = []
        for j in range(open_i + 1, close):
            v = self.val(j)
            if v in ("(", "[", "<"):
                depth += 1
            elif v in (")", "]", ">", ">>"):
                depth -= 1
            if v == "," and depth == 0:
                segments.append(seg)
                seg = []
            else:
                seg.append(j)
        segments.append(seg)
        for seg in segments:
            for j in seg:
                if self.val(j) == ":":
                    break
                if self.kind(j) == "ident" \
                        and self.val(j) not in KEYWORDS:
                    names.append(self.val(j))
                    break
        return names, close

    def _signature(self, i):
        """After a name: [<generics>] (params) ... -> (params,
        head index of '{' or ';')."""
        if self.val(i) == "<":
            close = self.match_angle(i)
            if close is not None:
                i = close + 1
        params = []
        if self.val(i) == "(":
            params, close = self._params(i)
            i = close + 1
        return params, self.header_end(i)

    def _add_unit(self, **kw):
        unit = _Unit(file_idx=self.file_idx, file=self.path, **kw)
        self.units.append(unit)
        return unit

    def _finish(self, unit, head):
        if self.val(head) == "{":
            close = self.match(head, "{", "}")
            unit.body = (head + 1, close)
            unit.decl = (unit.decl[0], close + 1)
            return close + 1
        unit.decl = (unit.decl[0], head + 1)
        return head + 1

    def _decl_start(self, i):
        j = i
        while j > 0 and self.val(j - 1) in MODIFIERS:
            j -= 1
        return j

    def _scan_units(self):
        i, n = 0, len(self.code)
        while i < n:
            v = self.val(i)
            # Register the unit, then keep scanning inside its
            # body so nested functions/closures are units too.
            if v == "function" and self.kind(i + 1) == "ident":
                self._scan_function(i)
            elif v in ("constructor", "destructor") \
                    and self.val(i + 1) == "(" \
                    and self._owner_at(i):
                self._scan_ctor(i)
            elif v == "closure":
                self._scan_closure(i)
            i += 1

    def _scan_function(self, i):
        start = self._decl_start(i)
        modifiers = {self.val(j) for j in range(start, i)}
        name_i = i + 1
        owner = None
        if self.val(i + 2) == "." and self.kind(i + 3) == "ident":
            owner, name_i = self.val(i + 1), i + 3
        name = self.val(name_i)
        params, head = self._signature(name_i + 1)
        if owner is None:
            owner = self._owner_at(i)
        if "extern" in modifiers:
            kind = "extern"
        elif owner:
            kind = "method"
        else:
            kind = "function"
        arity = len(params)
        if kind == "method" and params and params[0] == "self":
            arity -= 1
        line, col = self.loc(name_i)
        unit = self._add_unit(
            name=f"{owner}.{name}" if owner else name, bare=name,
            kind=kind, arity=arity, line=line, col=col)
        unit.decl = (start, start)
        unit.def_names = {i + 1, name_i}
        self.def_name_idx.update(unit.def_names)
        return self._finish(unit, head)

    def _scan_ctor(self, i):
        owner = self._owner_at(i)
        params, head = self._signature(i + 1)
        arity = len(params) - (1 if params
                               and params[0] == "self" else 0)
        line, col = self.loc(i)
        unit = self._add_unit(
            name=f"{owner}.{self.val(i)}", bare=self.val(i),
            kind=self.val(i), arity=arity, line=line, col=col)
        unit.aliases = {owner} if self.val(i) == "constructor" \
            else set()
        unit.decl = (self._decl_start(i), i)
        unit.def_names = {i}
        self.def_name_idx.add(i)
        return self._finish(unit, head)

    def _scan_closure(self, i):
        j = i + 1
        if self.val(j) in ("mut", "once"):
            j += 1
        if self.kind(j) == "ident":
            return i + 1  # closure type declaration, not a literal
        rec_name = None
        if self.val(j) == "[":
            close = self.match(j, "[", "]")
            for k in range(j + 1, close):
                if self.val(k) == "rec" \
                        and self.kind(k + 1) == "ident":
                    rec_name = self.val(k + 1)
            j = close + 1
        if self.val(j) == "<":
            close = self.match_angle(j)
            if close is not None:
                j = close + 1
        if self.val(j) != "(":
            return i + 1
        params, head = self._signature(j)
        if self.val(head) != "{":
            return i + 1
        bound = rec_name or self._bound_name(i)
        line, col = self.loc(i)
        unit = self._add_unit(
            name=bound or f"<closure@{line}>",
            bare=bound or "<closure>", kind="closure",
            arity=len(params), line=line, col=col)
        if bound:
            unit.aliases = {bound}
        unit.decl = (i, i)
        return self._finish(unit, head)

    def _bound_name(self, i):
        if self.val(i - 1) != "=":
            return None
        j = i - 2
        if self.kind(j) == "ident" and self.val(j - 1) != ":":
            return self.val(j)
        depth = 0
        while j >= 0:
            v = self.val(j)
            if v in (">", "]", ")"):
                depth += 1
            elif v in ("<", "[", "("):
                depth -= 1
            elif depth == 0 and v == ":" \
                    and self.kind(j - 1) == "ident":
                return self.val(j - 1)
            elif depth == 0 and v in (";", "{", "}"):
                return None
            j -= 1
        return None

    # ---------------------------------------------- consts/arrays
    def _literal_value(self, start, end):
        """Signed int literal/const in tokens [start,end)."""
        toks = [j for j in range(start, end)]
        if not toks:
            return None
        sign = 1
        if self.val(toks[0]) in ("-", "+") and len(toks) == 2:
            sign = -1 if self.val(toks[0]) == "-" else 1
            toks = toks[1:]
        if len(toks) != 1:
            return None
        j = toks[0]
        if self.kind(j) == "number":
            v = _int_literal(self.val(j))
            return None if v is None else sign * v
        if self.kind(j) == "ident" and sign == 1:
            return self.consts.get(self.val(j))
        return None

    def _scan_consts_and_arrays(self):
        n = len(self.code)
        # const NAME [: type] = literal ;
        for i in range(n):
            if self.val(i) != "const" \
                    or self.kind(i + 1) != "ident":
                continue
            head = self.header_end(i + 2)
            for j in range(i + 2, head):
                if self.val(j) == "=":
                    v = self._literal_value(j + 1, head)
                    if v is not None:
                        self.consts[self.val(i + 1)] = v
                    break
        # name [: type] = [elements]  with no later mutation
        mutated = set()
        for i in range(n):
            v = self.val(i)
            if v in ("push", "append", "insert") \
                    and self.val(i + 1) == "(" \
                    and self.kind(i + 2) == "ident":
                mutated.add(self.val(i + 2))
            if v == "." and self.val(i + 1) in (
                    "push", "append", "insert", "reserve") \
                    and self.kind(i - 1) == "ident":
                mutated.add(self.val(i - 1))
        for i in range(n):
            if self.kind(i) != "ident" or self.val(i) in KEYWORDS:
                continue
            j = i + 1
            if self.val(j) == ":":
                # skip a type up to '='
                depth = 0
                j += 1
                while j < n and not (depth == 0
                                     and self.val(j) in ("=", ";")):
                    if self.val(j) in ("<", "[", "("):
                        depth += 1
                    elif self.val(j) in (">", "]", ")"):
                        depth -= 1
                    j += 1
            if self.val(j) != "=" or self.val(j + 1) != "[":
                continue
            if self.val(i - 1) in ("let", "const", "var", "global",
                                   "static", ";", "{", "}", ","):
                close = self.match(j + 1, "[", "]")
                inner = [k for k in range(j + 2, close)]
                if not inner:
                    length = 0
                else:
                    depth, commas = 0, 0
                    for k in inner:
                        if self.val(k) in ("(", "[", "{", "<"):
                            depth += 1
                        elif self.val(k) in (")", "]", "}", ">"):
                            depth -= 1
                        elif self.val(k) == "," and depth == 0:
                            commas += 1
                    length = commas + 1
                    if self.val(close - 1) == ",":
                        length -= 1
                name = self.val(i)
                if name not in mutated:
                    if name in self.arrays \
                            and self.arrays[name] != length:
                        del self.arrays[name]
                        mutated.add(name)
                    else:
                        self.arrays[name] = length
        # a plain reassignment name = ... also invalidates
        for i in range(n):
            if self.kind(i) == "ident" and self.val(i + 1) == "=" \
                    and self.val(i - 1) not in ("let", "const",
                                                "var") \
                    and self.val(i) in self.arrays \
                    and self.val(i + 2) != "[":
                del self.arrays[self.val(i)]

    def unit_at(self, tok_i):
        """Innermost unit whose body contains tok_i, or None."""
        best = None
        for unit in self.units:
            if unit.file_idx != self.file_idx or unit.body is None:
                continue
            if unit.body[0] <= tok_i < unit.body[1]:
                if best is None or (unit.body[1] - unit.body[0]
                                    < best.body[1] - best.body[0]):
                    best = unit
        return best


