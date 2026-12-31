#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Formatter (0.57; depth in 0.98, see nix_tool facade docstring).

0.98 depth, all idempotent and token-preserving except import
order: contiguous single-line imports sorted by path (goimports
shape), `case`/`default` dedented one level inside `switch`
(gofmt shape), trailing comments aligned within a contiguous
block, `} else {` joined onto one line, ternary `? :` spacing,
`->`/`=>`/`...`/`?.`/`++`/`--` operator spacing, nested generic
`>>` kept tight, block comments preserved verbatim. The whole
shipped .nx corpus is a fixed point of format∘format (checked
in tests/tooling_parity.py).
"""
from .lex import KEYWORDS, ToolError, tokenize

# Operators that require a following operand. A formatter must not
# silently "format" malformed source (Phase 4): `let x = ;` used to
# exit 0. This is a conservative token-level check, not a parser:
# type errors and unknown names still format fine (gofmt shape).
# <, >, >> are excluded: they close generic argument lists
# (Result<T, int>;) far more often than they dangle; * and &
# are excluded as pointer/reference type syntax.
_NEEDS_OPERAND = {
    "=", "==", "!=", "<=", ">=", "+", "-", "/",
    "%", "&&", "||", "|", "^", "+=", "-=", "*=",
    "/=", "%=", ".", "::", "?.",
}
_NOT_OPERAND = {";", ")", "]", "}", ","}


def _validate(tokens, path):
    for tok in tokens:
        if tok[0] == "punct" and any(ord(c) > 127
                                     for c in tok[1]):
            raise ToolError(
                path, tok[2], tok[3],
                "non-ASCII outside string/comment "
                "(identifiers are ASCII; not formatted)")
    code = [t for t in tokens if t[0] != "comment"]
    for i, tok in enumerate(code):
        if tok[1] in _NEEDS_OPERAND:
            nxt = code[i + 1] if i + 1 < len(code) else None
            # `->`/`=>` may precede a type/block; `...`/`..` may
            # end a range/slice. Only flag clear missing operands.
            if tok[1] in ("...", ".."):
                continue
            if nxt is None or nxt[1] in _NOT_OPERAND:
                at = nxt or tok
                raise ToolError(
                    path, at[2], at[3],
                    f"missing operand after {tok[1]!r} "
                    f"(malformed source, not formatted)")
    return tokens


def _is_unary_context(prev):
    if prev is None:
        return True
    kind, value = prev[0], prev[1]
    if kind == "ident":
        return value in KEYWORDS and value not in ("true", "false")
    if kind in ("number", "string", "char"):
        return False
    return value not in (")", "]", "}", "++", "--")


def _in_generic(toks, i):
    """True when token i sits inside a generic argument list opened
    by a capitalized name, e.g. Vector<int> or Option<Vector<int>>."""
    depth = 0
    j = i - 1
    while j >= 0:
        value = toks[j][1]
        if value in (">", ">>"):
            depth += len(value)
        elif value == "<":
            if depth == 0:
                return j > 0 and toks[j - 1][0] == "ident" \
                    and toks[j - 1][1][:1].isupper()
            depth -= 1
        elif value in (";", "{", "}"):
            return False
        j -= 1
    return False


def _space_between(prev, cur, prevprev, toks=None, i=0):
    """Canonical single-space decision between adjacent tokens."""
    pk, pv = prev[0], prev[1]
    ck, cv = cur[0], cur[1]
    if ck == "comment":
        return True
    if cv in (";", ",", ")", "]", ".", "::", "?.", "..."):
        return False
    if pv in ("(", "[", ".", "::", "?."):
        return False
    if cv in ("++", "--"):
        return _is_unary_context(prev)
    if pv in ("++", "--"):
        return not _is_unary_context(prevprev)
    if cv == "(":
        # call/index binds tight; control keywords take a space
        return pk == "ident" and pv in ("if", "while", "for", "switch",
                                        "return", "sizeof")
    if cv == "[":
        return pk == "ident" and pv in KEYWORDS
    if cv == "{":
        return pv not in ("(", "[", "=", ",")
    if pv == "{":
        return True
    if cv == "}":
        return pv != "{"
    if cv == ":":
        # Ternary colon takes spaces; type/case/label colon binds.
        if toks is not None:
            depth = 0
            for tok in reversed(toks[:i]):
                if tok[1] in (")", "]", "}"):
                    depth += 1
                elif tok[1] in ("(", "[", "{"):
                    if depth == 0:
                        break
                    depth -= 1
                elif depth == 0 and tok[1] == "?":
                    return True
                elif depth == 0 and tok[1] in (";", "="):
                    break
        return False
    if pv == ":":
        return True
    if cv in ("<", ">", ">>"):
        # generic argument lists bind tight: Vector<T>, none<T>()
        if cv == "<" and pk == "ident" and pv[:1].isupper():
            return False
        if cv in (">", ">>") and toks is not None \
                and _in_generic(toks, i):
            return False
        return True
    if pv == "<":
        return not (toks is not None and _in_generic(toks, i))
    if pv in (">", ">>") and toks is not None \
            and _in_generic(toks, i - 1):
        return cv not in (";", ",", ")", "]", ".")
    if pv == ")" and prevprev is not None and prevprev[1] in (
            "double", "float", "int", "long", "char", "bool", "string",
            "unsigned", "signed", "short", "void"):
        return False  # cast: (double)total
    if cv in ("!", "~"):
        return _is_unary_context(prev) is False
    if pv in ("!", "~"):
        return False
    if cv in ("&", "*", "-", "+") and _is_unary_context(prev):
        return pv not in ("(", "[", ",", "=") and pk == "ident"
    if pv in ("&", "*", "-", "+") and _is_unary_context(prevprev):
        return False
    return True


def _import_key(toks):
    """Sort key for a single-line import, or None if not one."""
    if not toks or toks[0][1] != "import" or toks[-1][1] != ";":
        return None
    for tok in toks:
        if tok[0] == "string":
            return tok[1]
    return None


def format_text(text, path="<input>"):
    tokens = _validate(tokenize(text, path), path)
    by_line = {}
    covered = set()  # lines inside a multi-line block comment
    for tok in tokens:
        by_line.setdefault(tok[2], []).append(tok)
        for extra in range(1, tok[1].count("\n") + 1):
            covered.add(tok[2] + extra)
    # Logical lines: (indent, code_text, trailing_comment|None,
    # import_key|None). Blank lines are ("",) markers.
    logical = []
    brace_depth = 0
    paren_depth = 0
    switch_depths = []  # brace depths that are switch bodies
    pending_switch = False
    blank_run = 0
    total_lines = text.count("\n") + \
        (1 if text and not text.endswith("\n") else 0)
    for lineno in range(1, total_lines + 1):
        if lineno in covered and lineno not in by_line:
            continue
        toks = by_line.get(lineno, [])
        if not toks:
            blank_run += 1
            if logical and blank_run == 1:
                logical.append(("",))
            continue
        blank_run = 0
        lead_closers = 0
        for tok in toks:
            if tok[1] == "}":
                lead_closers += 1
            else:
                break
        indent = 4 * max(brace_depth - lead_closers, 0)
        # gofmt shape: case/default sit one level below the
        # switch body they belong to.
        if toks[0][1] in ("case", "default") and switch_depths \
                and brace_depth == switch_depths[-1]:
            indent = max(indent - 4, 0)
        if paren_depth > 0 and toks[0][1] not in (")", "]"):
            indent += 4
        # Split a trailing line comment for alignment; a comment
        # that is the whole line, or follows only closers, stays.
        trailing = None
        body = toks
        if len(toks) > 1 and toks[-1][0] == "comment" \
                and toks[-1][1].startswith("//") \
                and any(t[0] != "comment" for t in toks[:-1]):
            trailing = toks[-1][1].rstrip()
            body = toks[:-1]
        parts = []
        for i, tok in enumerate(body):
            if i and _space_between(body[i - 1], tok,
                                    body[i - 2] if i >= 2 else None,
                                    body, i):
                parts.append(" ")
            parts.append(tok[1])
        for tok in toks:
            if tok[1] == "switch":
                pending_switch = True
            elif tok[1] == "{":
                brace_depth += 1
                if pending_switch:
                    switch_depths.append(brace_depth)
                    pending_switch = False
            elif tok[1] == "}":
                if switch_depths and \
                        switch_depths[-1] == brace_depth:
                    switch_depths.pop()
                brace_depth -= 1
            elif tok[1] in ("(", "["):
                paren_depth += 1
            elif tok[1] in (")", "]"):
                paren_depth -= 1
            elif tok[1] == ";":
                pending_switch = False
        logical.append((indent, "".join(parts), trailing,
                        _import_key(body)))
    while logical and logical[-1] == ("",):
        logical.pop()
    # Join `}` + `else ...` split across lines (gofmt shape).
    joined = []
    for entry in logical:
        if len(entry) == 4 and entry[1].startswith("else") \
                and joined and len(joined[-1]) == 4 \
                and joined[-1][1].endswith("}") \
                and joined[-1][2] is None:
            prev = joined[-1]
            joined[-1] = (prev[0], prev[1] + " " + entry[1],
                          entry[2], None)
        else:
            joined.append(entry)
    logical = joined
    # Sort contiguous import blocks by path (stable; blank line
    # or any other line ends a block, like goimports groups).
    i = 0
    while i < len(logical):
        if len(logical[i]) == 4 and logical[i][3] is not None:
            j = i
            while j < len(logical) and len(logical[j]) == 4 \
                    and logical[j][3] is not None:
                j += 1
            logical[i:j] = sorted(logical[i:j],
                                  key=lambda e: e[3])
            i = j
        else:
            i += 1
    # Align trailing comments within contiguous commented lines.
    out = []
    i = 0
    while i < len(logical):
        entry = logical[i]
        if len(entry) == 1:
            out.append("")
            i += 1
            continue
        if entry[2] is not None:
            j = i
            width = 0
            while j < len(logical) and len(logical[j]) == 4 \
                    and logical[j][2] is not None:
                width = max(width,
                            logical[j][0] + len(logical[j][1]))
                j += 1
            for k in range(i, j):
                indent, code, comment, _ = logical[k]
                pad = width - (indent + len(code)) + 2
                out.append(" " * indent + code + " " * pad
                           + comment)
            i = j
            continue
        out.append(" " * entry[0] + entry[1])
        i += 1
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n" if out else ""
