#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cost model tables, tokenizer, cost tree, constant
evaluation and function extraction for tools/wcet.py
(split out under the 1,200-line structure cap; behaviour
identical, see that module for the cost-model doc)."""
import argparse
import json
import math
import re
import sys
from dataclasses import dataclass

SCHEMA = "nix-wcet/1"
DEFAULT_CLOCK_MHZ = 100.0

COSTS = {
    "literal": 1, "variable": 1,
    "add_sub": 1, "mul": 3, "div_mod": 20,
    "compare_equality_logical_bitwise_shift": 1,
    "unary": 1, "assignment": 1, "compound_assignment": 2,
    "inc_dec": 2, "member": 1, "index": 2, "ternary": 2,
    "allocation_new": 20, "construction": 2,
    "call_overhead": 5, "declaration": 1, "return": 2,
    "break_continue": 2, "defer": 1,
    "if_overhead": 2, "switch_overhead": 3,
    "for_setup": 2, "for_iteration": 3, "while_check_overhead": 2,
}
BUILTIN_COSTS = {"len": 5, "sizeof": 1, "alignof": 1,
                 "abs": 3, "min": 3, "max": 3}
BUILTIN_STACK_BYTES = 16
SLOT_BYTES = 8
FRAME_OVERHEAD_BYTES = 16

OP_COSTS = {
    "+": 1, "-": 1, "*": 3, "/": 20, "%": 20,
    "<": 1, ">": 1, "<=": 1, ">=": 1, "==": 1, "!=": 1,
    "&&": 1, "||": 1, "&": 1, "|": 1, "^": 1, "<<": 1, ">>": 1,
    "!": 1, "~": 1, "=": 1,
    "+=": 2, "-=": 2, "*=": 2, "/=": 2, "%=": 2,
    "&=": 2, "|=": 2, "^=": 2, "<<=": 2, ">>=": 2,
    "++": 2, "--": 2, ".": 1, "->": 1, "?": 2,
    "..": 1, "..=": 1, "=>": 1, ":=": 1,
}
# Unbounded-reason kinds that also destroy the stack bound.
STACK_TAINT_KINDS = {"unknown-call", "external-call", "closure",
                     "await", "recursion", "indirect-call"}
KEYWORDS = {
    "if", "else", "while", "for", "in", "switch", "case", "default",
    "return", "break", "continue", "let", "const", "var", "function",
    "struct", "enum", "class", "interface", "trait", "impl", "union",
    "import", "use", "from", "defer", "try", "catch", "finally",
    "throw", "panic", "goto", "loop", "do", "match", "unsafe",
    "async", "await", "yield", "new", "sizeof", "alignof", "as",
    "is", "and", "or", "not", "true", "false", "null", "none",
    "self", "super", "pub", "public", "private", "protected",
    "static", "extern", "inline", "final", "virtual", "override",
    "abstract", "export", "mut", "ref", "where", "type", "closure",
    "spawn", "select", "assert", "comptime", "sizeof",
}
MODIFIERS = {"pub", "public", "private", "protected", "static",
             "const", "async", "unsafe", "extern", "inline", "final",
             "virtual", "override", "abstract", "export"}


class ParseError(Exception):
    pass


@dataclass
class Tok:
    kind: str          # ident | number | string | sym
    text: str
    line: int
    col: int
    idx: int = 0


_SYMS = sorted(
    ["<<=", ">>=", "..=", "...", "==", "!=", "<=", ">=", "&&", "||",
     "++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
     "<<", ">>", "->", "=>", "::", "..", ":=",
     "+", "-", "*", "/", "%", "<", ">", "=", "!", "~", "&", "|",
     "^", ".", ",", ";", ":", "?", "(", ")", "[", "]", "{", "}",
     "@", "#", "$"],
    key=len, reverse=True)


def tokenize(src):
    toks, i, line, col, n = [], 0, 1, 1, len(src)

    def adv(k):
        nonlocal i, line, col
        for _ in range(k):
            if i < n and src[i] == "\n":
                line, col = line + 1, 1
            else:
                col += 1
            i += 1

    while i < n:
        c = src[i]
        if c in " \t\r\n":
            adv(1)
            continue
        if src.startswith("//", i):
            while i < n and src[i] != "\n":
                adv(1)
            continue
        if src.startswith("/*", i):
            start = line
            adv(2)
            while i < n and not src.startswith("*/", i):
                adv(1)
            if i >= n:
                raise ParseError(f"unterminated block comment at line {start}")
            adv(2)
            continue
        if c == "#" and (i == 0 or src[i - 1] == "\n"):
            while i < n and src[i] != "\n":
                adv(1)
            continue
        sl, sc = line, col
        if c == '"' or c == "'":
            q = c
            adv(1)
            while i < n and src[i] != q:
                adv(2 if src[i] == "\\" and i + 1 < n else 1)
            if i >= n:
                raise ParseError(f"unterminated string at line {sl}")
            adv(1)
            toks.append(Tok("string", q, sl, sc))
            continue
        if c.isdigit():
            j = i
            while j < n and (src[j].isalnum() or src[j] in "._"):
                # stop a range `1..5` from eating the dots
                if src[j] == "." and j + 1 < n and src[j + 1] == ".":
                    break
                j += 1
            text = src[i:j]
            adv(j - i)
            toks.append(Tok("number", text, sl, sc))
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            text = src[i:j]
            adv(j - i)
            toks.append(Tok("ident", text, sl, sc))
            continue
        for s in _SYMS:
            if src.startswith(s, i):
                adv(len(s))
                toks.append(Tok("sym", s, sl, sc))
                break
        else:
            raise ParseError(f"unexpected character {c!r} at {sl}:{sc}")
    for k, t in enumerate(toks):
        t.idx = k
    return toks


# ---------------------------------------------------------------- cost tree
# ('const', n) ('add', [..]) ('mul', k, node) ('max', [..])
# ('call', key, line, col, display) ('unbounded', [reason, ...])
def C(n):
    return ("const", int(n))


def add(*nodes):
    flat, total = [], 0
    for nd in nodes:
        if nd is None:
            continue
        if nd[0] == "const":
            total += nd[1]
        elif nd[0] == "add":
            for sub in nd[1]:
                if sub[0] == "const":
                    total += sub[1]
                else:
                    flat.append(sub)
        else:
            flat.append(nd)
    if total or not flat:
        flat.insert(0, C(total))
    return flat[0] if len(flat) == 1 else ("add", flat)


def reason(kind, message, tok, fname):
    return {"kind": kind, "message": message,
            "line": tok.line if tok else None,
            "column": tok.col if tok else None,
            "function": fname}


def tree_calls(node, out=None):
    out = [] if out is None else out
    if node[0] == "call":
        out.append(node)
    elif node[0] in ("add", "max"):
        for sub in node[1]:
            tree_calls(sub, out)
    elif node[0] == "mul":
        tree_calls(node[2], out)
    return out


def tree_reasons(node, out=None):
    out = [] if out is None else out
    if node[0] == "unbounded":
        out.extend(node[1])
    elif node[0] in ("add", "max"):
        for sub in node[1]:
            tree_reasons(sub, out)
    elif node[0] == "mul":
        tree_reasons(node[2], out)
    return out


def dedupe_reasons(reasons):
    seen, out = set(), []
    for r in reasons:
        k = (r["kind"], r["message"], r["line"], r["column"])
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


# ------------------------------------------------------------- const eval
def parse_number(text):
    t = text.replace("_", "")
    m = re.fullmatch(r"(0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+|\d+)"
                     r"[uUlL]*", t)
    if not m:
        return None
    s = m.group(1)
    try:
        return int(s, 0)
    except ValueError:
        return None


def const_eval(toks, env):
    """Integer constant expression over literals/env names, else None."""
    toks = [t for t in toks if t.text not in (";", ",")]
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def parse_expr():
        v = parse_term()
        while v is not None and peek() and peek().text in ("+", "-"):
            op = peek().text
            pos[0] += 1
            r = parse_term()
            if r is None:
                return None
            v = v + r if op == "+" else v - r
        return v

    def parse_term():
        v = parse_factor()
        while v is not None and peek() and peek().text in ("*", "/", "%"):
            op = peek().text
            pos[0] += 1
            r = parse_factor()
            if r is None or (op in "/%" and r == 0):
                return None
            if op == "*":
                v = v * r
            elif op == "/":
                v = int(v / r) if (v % r == 0 or (v < 0) == (r < 0)) \
                    else -(abs(v) // abs(r))
            else:
                v = v - int(v / r) * r if r else None
        return v

    def parse_factor():
        t = peek()
        if t is None:
            return None
        if t.text in ("-", "+", "~"):
            pos[0] += 1
            v = parse_factor()
            if v is None:
                return None
            return -v if t.text == "-" else (~v if t.text == "~" else v)
        if t.text == "(":
            pos[0] += 1
            v = parse_expr()
            if peek() is None or peek().text != ")":
                return None
            pos[0] += 1
            return v
        pos[0] += 1
        if t.kind == "number":
            return parse_number(t.text)
        if t.kind == "ident":
            if t.text == "true":
                return 1
            if t.text == "false":
                return 0
            return env.get(t.text)
        return None

    if not toks:
        return None
    v = parse_expr()
    return v if (v is not None and pos[0] == len(toks)) else None


def split_top(toks, sep=","):
    parts, depth, cur = [], 0, []
    for t in toks:
        if t.text in ("(", "[", "{"):
            depth += 1
        elif t.text in (")", "]", "}"):
            depth -= 1
        if t.text == sep and depth == 0:
            parts.append(cur)
            cur = []
        else:
            cur.append(t)
    parts.append(cur)
    return [p for p in parts if p]


def matching(toks, i):
    """Index of bracket matching toks[i] (an opener), or None."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    if i >= len(toks) or toks[i].text not in pairs:
        return None
    depth = 0
    for j in range(i, len(toks)):
        if toks[j].text == toks[i].text:
            depth += 1
        elif toks[j].text == pairs[toks[i].text]:
            depth -= 1
            if depth == 0:
                return j
    return None


# ------------------------------------------------------------- functions
@dataclass
class Func:
    name: str
    arity: int                 # callable arity (self excluded)
    params: list
    body: list                 # tokens inside { }
    line: int
    col: int
    extern: bool = False
    key: tuple = None
    tree: tuple = None
    locals: int = 0
    builtin_calls: int = 0


def extract_functions(toks):
    """Find every named function definition/declaration in the file.

    Returns (funcs, removed_idx_set, start_map) where removed_idx_set
    covers definition tokens (for building the top-level stream) and
    start_map maps a definition's first token idx -> last token idx
    (so a body parser can skip a nested definition)."""
    funcs, removed, start_map = [], set(), {}
    i = 0
    while i < len(toks):
        t = toks[i]
        if t.kind != "ident" or t.text != "function":
            i += 1
            continue
        prev = toks[i - 1] if i else None
        if prev and prev.text in ("=", "(", ",", "return", "=>", ":"):
            i += 1            # lambda/closure value, not a definition
            continue
        j = i + 1
        if j >= len(toks) or toks[j].kind != "ident":
            i += 1            # anonymous function value
            continue
        name_parts = [toks[j].text]
        j += 1
        while j + 1 < len(toks) and toks[j].text == "." \
                and toks[j + 1].kind == "ident":
            name_parts.append(toks[j + 1].text)
            j += 2
        if j < len(toks) and toks[j].text == "<":     # generics
            depth = 0
            while j < len(toks):
                if toks[j].text == "<":
                    depth += 1
                elif toks[j].text == ">":
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                j += 1
        if j >= len(toks) or toks[j].text != "(":
            i += 1
            continue
        close = matching(toks, j)
        if close is None:
            raise ParseError(f"unbalanced '(' at {toks[j].line}:{toks[j].col}")
        params = []
        for part in split_top(toks[j + 1:close]):
            idents = [x.text for x in part if x.kind == "ident"]
            if idents:
                params.append(idents[0])
        # modifiers immediately before `function`
        start = i
        while start > 0 and toks[start - 1].kind == "ident" \
                and toks[start - 1].text in MODIFIERS:
            start -= 1
        is_extern = any(toks[k].text == "extern"
                        for k in range(start, i))
        # scan return type / clauses to '{' (body) or ';' (declaration)
        k, depth = close + 1, 0
        body, end, extern = [], None, is_extern
        while k < len(toks):
            tx = toks[k].text
            if tx in ("(", "["):
                depth += 1
            elif tx in (")", "]"):
                depth -= 1
            elif depth == 0 and tx == "{":
                bclose = matching(toks, k)
                if bclose is None:
                    raise ParseError(
                        f"unbalanced '{{' at {toks[k].line}:{toks[k].col}")
                body, end = toks[k + 1:bclose], bclose
                break
            elif depth == 0 and tx == ";":
                end, extern = k, True
                break
            k += 1
        if end is None:
            raise ParseError(f"function {'.'.join(name_parts)} at line "
                             f"{t.line} has no body or ';'")
        arity = len(params) - (1 if params and params[0] == "self" else 0)
        funcs.append(Func(".".join(name_parts), arity, params, body,
                          toks[start].line, toks[start].col, extern))
        for k in range(start, end + 1):
            removed.add(k)
        start_map[toks[start].idx] = toks[end].idx
        i = (close + 1) if body else end + 1   # still find nested defs
        if body:
            # continue scanning inside the body for nested definitions,
            # but do not rescan this signature
            i = min(i, end)
            # jump to first body token
            body_start = end - len(body)
            i = body_start
    return funcs, removed, start_map


def count_locals(func):
    n = len(func.params)
    body = func.body
    for i, t in enumerate(body):
        if t.kind == "ident" and t.text in ("let", "var") \
                and i + 1 < len(body) and body[i + 1].kind == "ident":
            n += 1
        elif t.kind == "ident" and t.text == "const" \
                and i + 1 < len(body) and body[i + 1].kind == "ident" \
                and body[i + 1].text != "function":
            n += 1
        elif t.kind == "ident" and t.text == "for" \
                and i + 1 < len(body) and body[i + 1].kind == "ident":
            n += 1
    return n


