"""c2nix_pkg: preprocessor.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

import re

from .common import Unsupported, err
from .lexer import Tok, lex


# --------------------------------------------------------------------------
# Preprocessor
# --------------------------------------------------------------------------

KNOWN_HEADERS = {
    "stdio.h", "stdlib.h", "string.h", "stdint.h", "stdbool.h", "math.h",
    "stddef.h", "limits.h", "ctype.h", "assert.h", "errno.h", "time.h",
    "inttypes.h",
}

LIMITS_MACROS = {
    "CHAR_BIT": "8", "SCHAR_MIN": "(-128)", "SCHAR_MAX": "127",
    "UCHAR_MAX": "255", "CHAR_MIN": "(-128)", "CHAR_MAX": "127",
    "SHRT_MIN": "(-32768)", "SHRT_MAX": "32767", "USHRT_MAX": "65535",
    "INT_MIN": "(-2147483647 - 1)", "INT_MAX": "2147483647",
    "UINT_MAX": "4294967295U", "LONG_MIN": "(-9223372036854775807L - 1L)",
    "LONG_MAX": "9223372036854775807L",
    "ULONG_MAX": "18446744073709551615UL",
    "LLONG_MIN": "(-9223372036854775807LL - 1LL)",
    "LLONG_MAX": "9223372036854775807LL",
    "ULLONG_MAX": "18446744073709551615ULL",
    "SIZE_MAX": "18446744073709551615UL",
    "INT8_MIN": "(-128)", "INT8_MAX": "127", "UINT8_MAX": "255",
    "INT16_MIN": "(-32768)", "INT16_MAX": "32767", "UINT16_MAX": "65535",
    "INT32_MIN": "(-2147483647 - 1)", "INT32_MAX": "2147483647",
    "UINT32_MAX": "4294967295U",
    "INT64_MIN": "(-9223372036854775807LL - 1LL)",
    "INT64_MAX": "9223372036854775807LL",
    "UINT64_MAX": "18446744073709551615ULL",
}

MATH_MACROS = {
    "M_PI": "3.14159265358979323846", "M_E": "2.71828182845904523536",
    "M_SQRT2": "1.41421356237309504880", "M_LN2": "0.69314718055994530942",
    "M_LN10": "2.30258509299404568402",
    "INFINITY": "(1.0 / 0.0)", "NAN": "(0.0 / 0.0)",
}


class Macro:
    __slots__ = ("params", "body")  # params None = object-like

    def __init__(self, params, body):
        self.params = params
        self.body = body  # list[Tok]


class Preprocessor:
    def __init__(self, toks, filename):
        self.toks = toks
        self.filename = filename
        self.macros = {}
        self.includes = []
        self._predefine("__STDC__", "1")
        self._predefine("__STDC_VERSION__", "201112L")
        self._predefine("__LP64__", "1")

    def _predefine(self, name, text):
        body = [t for t in lex(text) if t.kind != "newline"
                and t.kind != "eof"]
        self.macros[name] = Macro(None, body)

    def _define_from_text(self, name, text):
        self._predefine(name, text)

    def run(self):
        out = []
        i = 0
        toks = self.toks
        # conditional stack: [parent_active, branch_taken, active, seen_else]
        stack = []
        active = True
        at_line_start = True
        while i < len(toks):
            t = toks[i]
            if t.kind == "eof":
                break
            if t.kind == "newline":
                at_line_start = True
                i += 1
                continue
            if at_line_start and t.kind == "punct" and t.text == "#":
                # collect directive tokens to end of line
                j = i + 1
                dtoks = []
                while j < len(toks) and toks[j].kind not in ("newline", "eof"):
                    dtoks.append(toks[j])
                    j += 1
                active = self.directive(dtoks, stack, active, t)
                i = j
                at_line_start = True
                continue
            at_line_start = False
            if active:
                out.append(t)
            i += 1
        if stack:
            raise Unsupported(toks[-1].line, 1,
                              "unterminated conditional directive")
        out = self.expand(out, frozenset())
        out.append(Tok("eof", "", toks[-1].line, 1))
        return out

    def directive(self, dtoks, stack, active, hash_tok):
        if not dtoks:
            return active  # null directive
        name_tok = dtoks[0]
        if name_tok.kind == "number":
            err(name_tok, "#line directives are not in the subset")
        if name_tok.kind != "ident":
            err(name_tok, "malformed preprocessor directive")
        name = name_tok.text
        rest = dtoks[1:]
        if name in ("ifdef", "ifndef", "if"):
            if not rest:
                err(name_tok, f"#{name} without an argument")
            if not active:
                cond = False
            elif name == "if":
                cond = self.eval_pp_expr(rest, name_tok) != 0
            else:
                if rest[0].kind != "ident":
                    err(rest[0], f"#{name} needs an identifier")
                cond = rest[0].text in self.macros
                if name == "ifndef":
                    cond = not cond
            stack.append([active, cond, active and cond, False])
            return stack[-1][2]
        if name == "elif":
            if not stack:
                err(name_tok, "#elif without #if")
            top = stack[-1]
            if top[3]:
                err(name_tok, "#elif after #else")
            if top[1] or not top[0]:
                top[2] = False
            else:
                cond = self.eval_pp_expr(rest, name_tok) != 0
                top[2] = cond
                top[1] = cond
            return top[2]
        if name == "else":
            if not stack:
                err(name_tok, "#else without #if")
            top = stack[-1]
            if top[3]:
                err(name_tok, "duplicate #else")
            top[3] = True
            top[2] = top[0] and not top[1]
            top[1] = True
            return top[2]
        if name == "endif":
            if not stack:
                err(name_tok, "#endif without #if")
            stack.pop()
            return stack[-1][2] if stack else True
        if not active:
            return active
        if name == "include":
            self.do_include(rest, name_tok)
        elif name == "define":
            self.do_define(rest, name_tok)
        elif name == "undef":
            if rest and rest[0].kind == "ident":
                self.macros.pop(rest[0].text, None)
        elif name == "error":
            msg = " ".join(t.text or "" for t in rest)
            err(name_tok, f"#error {msg}".strip())
        elif name == "pragma":
            if rest and rest[0].kind == "ident" and rest[0].text == "once":
                pass
            else:
                err(name_tok, "#pragma (other than once) is not in the subset")
        elif name == "warning":
            pass
        else:
            err(name_tok, f"preprocessor directive #{name} is not in "
                          "the subset")
        return active

    def do_include(self, rest, name_tok):
        # <header.h> lexes as puncts/idents; "header.h" as string
        header = None
        if rest and rest[0].kind == "string":
            header = rest[0].value.decode("utf-8", "replace")
            err(name_tok, f'#include "{header}" (local headers) is not '
                          "in the subset")
        if rest and rest[0].text == "<":
            parts = []
            for t in rest[1:]:
                if t.text == ">":
                    break
                parts.append(t.text or "")
            header = "".join(parts)
        if header is None:
            # macro-computed include
            err(name_tok, "computed #include is not in the subset")
        if header not in KNOWN_HEADERS:
            err(name_tok, f"#include <{header}> is not in the subset")
        if header not in self.includes:
            self.includes.append(header)
        if header in ("stddef.h", "stdlib.h", "string.h", "stdio.h",
                      "time.h"):
            self._define_from_text("NULL", "((void*)0)")
        if header == "stdio.h":
            self._define_from_text("EOF", "(-1)")
            self._define_from_text("SEEK_SET", "0")
            self._define_from_text("SEEK_CUR", "1")
            self._define_from_text("SEEK_END", "2")
        if header == "stdlib.h":
            self._define_from_text("EXIT_SUCCESS", "0")
            self._define_from_text("EXIT_FAILURE", "1")
            self._define_from_text("RAND_MAX", "2147483647")
        if header == "limits.h":
            for k, v in LIMITS_MACROS.items():
                self._define_from_text(k, v)
        if header == "stdint.h":
            for k, v in LIMITS_MACROS.items():
                if k.startswith(("INT", "UINT", "SIZE")):
                    self._define_from_text(k, v)
        if header == "math.h":
            for k, v in MATH_MACROS.items():
                self._define_from_text(k, v)
        if header == "stdbool.h":
            self._define_from_text("true", "1")
            self._define_from_text("false", "0")
            self._define_from_text("bool", "_Bool")

    def do_define(self, rest, name_tok):
        if not rest or rest[0].kind != "ident":
            err(name_tok, "#define needs a macro name")
        mname = rest[0].text
        # function-like only if '(' immediately follows (same col adjacency)
        if (len(rest) > 1 and rest[1].text == "("
                and rest[1].col == rest[0].col + len(mname)
                and rest[1].line == rest[0].line):
            params = []
            j = 2
            if j < len(rest) and rest[j].text == ")":
                j += 1
            else:
                while True:
                    if j >= len(rest):
                        err(name_tok, "unterminated macro parameter list")
                    if rest[j].text == "...":
                        err(rest[j], "variadic macros are not in the subset")
                    if rest[j].kind != "ident":
                        err(rest[j], "macro parameter must be an identifier")
                    params.append(rest[j].text)
                    j += 1
                    if j < len(rest) and rest[j].text == ",":
                        j += 1
                        continue
                    if j < len(rest) and rest[j].text == ")":
                        j += 1
                        break
                    err(name_tok, "malformed macro parameter list")
            body = rest[j:]
            self.macros[mname] = Macro(params, body)
        else:
            self.macros[mname] = Macro(None, rest[1:])
        for t in self.macros[mname].body:
            if t.text in ("#", "##"):
                err(t, "macro # / ## operators are not in the subset")

    def eval_pp_expr(self, toks, name_tok):
        # expand defined(X) / defined X, then macros, then evaluate
        out = []
        i = 0
        while i < len(toks):
            t = toks[i]
            if t.kind == "ident" and t.text == "defined":
                if i + 1 < len(toks) and toks[i + 1].text == "(":
                    if i + 3 >= len(toks) or toks[i + 2].kind != "ident":
                        err(t, "malformed defined()")
                    val = toks[i + 2].text in self.macros
                    out.append(Tok("number", "1" if val else "0",
                                   t.line, t.col))
                    i += 4
                elif i + 1 < len(toks) and toks[i + 1].kind == "ident":
                    val = toks[i + 1].text in self.macros
                    out.append(Tok("number", "1" if val else "0",
                                   t.line, t.col))
                    i += 2
                else:
                    err(t, "malformed defined")
            else:
                out.append(t)
                i += 1
        out = self.expand(out, frozenset())
        # remaining identifiers evaluate to 0
        out = [Tok("number", "0", t.line, t.col)
               if t.kind == "ident" else t for t in out]
        parser = PPExprParser(out, name_tok)
        return parser.parse()

    def expand(self, toks, disabled):
        out = []
        i = 0
        while i < len(toks):
            t = toks[i]
            if (t.kind == "ident" and t.text in self.macros
                    and t.text not in disabled):
                macro = self.macros[t.text]
                if macro.params is None:
                    body = [Tok(b.kind, b.text, t.line, t.col, b.value)
                            for b in macro.body]
                    out.extend(self.expand(body, disabled | {t.text}))
                    i += 1
                    continue
                # function-like: needs '(' next
                if i + 1 < len(toks) and toks[i + 1].text == "(":
                    args, j = self.collect_args(toks, i + 1, t)
                    if len(args) != len(macro.params):
                        if not (len(macro.params) == 0 and args == [[]]):
                            err(t, f"macro {t.text} takes "
                                   f"{len(macro.params)} arguments, got "
                                   f"{len(args)}")
                            args = args[:len(macro.params)]
                    expanded_args = [self.expand(a, disabled) for a in args]
                    subst = []
                    for b in macro.body:
                        if b.kind == "ident" and b.text in macro.params:
                            idx = macro.params.index(b.text)
                            if idx < len(expanded_args):
                                subst.extend(
                                    Tok(a.kind, a.text, t.line, t.col,
                                        a.value)
                                    for a in expanded_args[idx])
                        else:
                            subst.append(Tok(b.kind, b.text, t.line,
                                             t.col, b.value))
                    out.extend(self.expand(subst, disabled | {t.text}))
                    i = j
                    continue
            out.append(t)
            i += 1
        return out

    def collect_args(self, toks, open_idx, name_tok):
        args = []
        cur = []
        depth = 0
        j = open_idx
        while j < len(toks):
            t = toks[j]
            if t.text in ("(", "[", "{"):
                depth += 1
                if depth > 1:
                    cur.append(t)
            elif t.text in (")", "]", "}"):
                depth -= 1
                if depth == 0:
                    args.append(cur)
                    return args, j + 1
                cur.append(t)
            elif t.text == "," and depth == 1:
                args.append(cur)
                cur = []
            else:
                cur.append(t)
            j += 1
        err(name_tok, "unterminated macro invocation")


class PPExprParser:
    """Integer constant expression evaluator for #if."""

    def __init__(self, toks, name_tok):
        self.toks = toks + [Tok("eof", "", name_tok.line, 1)]
        self.i = 0
        self.name_tok = name_tok

    def peek(self):
        return self.toks[self.i]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def parse(self):
        v = self.ternary()
        return v

    def ternary(self):
        v = self.binary(1)
        if self.peek().text == "?":
            self.next()
            a = self.ternary()
            if self.next().text != ":":
                err(self.name_tok, "malformed #if expression")
            b = self.ternary()
            return a if v else b
        return v

    PRECEDENCE = {
        "||": 1, "&&": 2, "|": 3, "^": 4, "&": 5, "==": 6, "!=": 6,
        "<": 7, ">": 7, "<=": 7, ">=": 7, "<<": 8, ">>": 8,
        "+": 9, "-": 9, "*": 10, "/": 10, "%": 10,
    }

    def binary(self, min_prec):
        left = self.unary()
        while True:
            op = self.peek().text
            prec = self.PRECEDENCE.get(op, 0)
            if prec < min_prec:
                return left
            self.next()
            right = self.binary(prec + 1)
            left = self.apply(op, left, right)

    def apply(self, op, a, b):
        if op == "||":
            return 1 if (a or b) else 0
        if op == "&&":
            return 1 if (a and b) else 0
        if op == "|":
            return a | b
        if op == "^":
            return a ^ b
        if op == "&":
            return a & b
        if op == "==":
            return 1 if a == b else 0
        if op == "!=":
            return 1 if a != b else 0
        if op == "<":
            return 1 if a < b else 0
        if op == ">":
            return 1 if a > b else 0
        if op == "<=":
            return 1 if a <= b else 0
        if op == ">=":
            return 1 if a >= b else 0
        if op == "<<":
            return a << b if 0 <= b < 64 else 0
        if op == ">>":
            return a >> b if 0 <= b < 64 else 0
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return int(a / b) if b else 0
        if op == "%":
            return a % b if b else 0
        err(self.name_tok, f"operator {op} in #if expression")

    def unary(self):
        t = self.next()
        if t.text == "!":
            return 0 if self.unary() else 1
        if t.text == "~":
            return ~self.unary()
        if t.text == "-":
            return -self.unary()
        if t.text == "+":
            return self.unary()
        if t.text == "(":
            v = self.ternary()
            if self.next().text != ")":
                err(self.name_tok, "malformed #if expression")
            return v
        if t.kind == "number":
            return parse_int_literal(t.text)[0]
        if t.kind == "char":
            return t.value
        err(t, "malformed #if expression")


def parse_int_literal(text):
    """Return (value, suffix) for an integer literal token text."""
    m = re.match(r"^(.*?)([uUlL]*)$", text)
    core, suffix = m.group(1), m.group(2).lower()
    if core.lower().startswith("0x"):
        return int(core, 16), suffix
    if core.lower().startswith("0b"):
        return int(core, 2), suffix
    if len(core) > 1 and core[0] == "0" and core[1:].isdigit():
        if any(d in "89" for d in core):
            raise Unsupported(1, 1, f"invalid octal literal {text}")
        return int(core, 8), suffix
    return int(core, 10), suffix
