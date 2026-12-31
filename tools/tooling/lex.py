#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tokenizer and shared tables for Nox tooling."""
import re

TOKEN_RE = re.compile(r"""
    (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<string>f?"(?:\\.|[^"\\])*")
  | (?P<char>'(?:\\.|[^'\\])')
  | (?P<number>0[xX][0-9a-fA-F_]+|0[bB][01_]+|[0-9][0-9_]*(?:\.[0-9_]+)?(?:[eE][+-]?[0-9]+)?[fF]?)
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>::|==|!=|<=|>=|&&|\|\||<<|>>|\+=|-=|\*=|/=|%=|\.\.\.|\.\.|->|=>|\?\.|\+\+|--)
  | (?P<punct>[^\sA-Za-z0-9_])
""", re.VERBOSE | re.DOTALL)

KEYWORDS = {
    "function", "if", "else", "while", "for", "in", "return", "let",
    "const", "struct", "class", "interface", "enum", "switch", "case",
    "default", "break", "continue", "defer", "import", "extern",
    "unsafe", "scoped", "borrow", "borrow_mut", "move", "drop",
    "end_view", "static", "public", "private", "extends", "namespace",
    "thread_local", "packed", "constructor", "destructor", "as",
    "panic", "assert", "unreachable",
    "true", "false", "print", "len", "alloc", "slice",
}
RESERVED = ("text_byte", "text_part", "text_join",
            "storage_remove", "shift_remove", "swap")


class ToolError(Exception):
    def __init__(self, path, line, col, message):
        super().__init__(message)
        self.path, self.line, self.col, self.message = path, line, col, message

    def render(self):
        return f"{self.path}:{self.line}:{self.col}: error: {self.message}"


def tokenize(text, path="<input>"):
    """Return list of (kind, value, line, col); validate structure."""
    tokens = []
    pos, line, line_start = 0, 1, 0
    depth = {"{": 0, "(": 0, "[": 0}
    closer = {"}": "{", ")": "(", "]": "["}
    while pos < len(text):
        ch = text[pos]
        if ch == "\n":
            line += 1
            pos += 1
            line_start = pos
            continue
        if ch in " \t\r":
            pos += 1
            continue
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise ToolError(path, line, pos - line_start + 1,
                            f"unexpected byte {ch!r}")
        kind = m.lastgroup
        value = m.group()
        if kind == "punct" and value == '"':
            raise ToolError(path, line, pos - line_start + 1,
                            "unterminated string literal")
        if kind == "punct" and value == "/" and text[pos:pos+2] == "/*":
            raise ToolError(path, line, pos - line_start + 1,
                            "unterminated block comment")
        if kind == "punct" and value == "'":
            raise ToolError(path, line, pos - line_start + 1,
                            "unterminated character literal")
        if value in depth:
            depth[value] += 1
        elif value in closer:
            depth[closer[value]] -= 1
            if depth[closer[value]] < 0:
                raise ToolError(path, line, pos - line_start + 1,
                                f"unbalanced {value!r}")
        tokens.append((kind, value, line, pos - line_start + 1))
        pos = m.end()
        if "\n" in value:  # block comment spans lines
            line += value.count("\n")
            line_start = pos - (len(value) - value.rfind("\n") - 1)
    for opener, count in depth.items():
        if count:
            raise ToolError(path, line, 1, f"unbalanced {opener!r}: {count} unclosed")
    return tokens


