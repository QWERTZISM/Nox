"""c2nix_pkg: tokens and lexer.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .common import Unsupported


# --------------------------------------------------------------------------
# Tokens and lexer
# --------------------------------------------------------------------------

class Tok:
    __slots__ = ("kind", "text", "line", "col", "value")

    def __init__(self, kind, text, line, col, value=None):
        self.kind = kind      # ident, number, string, char, punct, eof
        self.text = text
        self.line = line
        self.col = col
        self.value = value    # decoded bytes for string, int for char

    def __repr__(self):
        return f"Tok({self.kind},{self.text!r}@{self.line}:{self.col})"


PUNCTS = [
    "<<=", ">>=", "...", "->", "++", "--", "<<", ">>", "<=", ">=", "==",
    "!=", "&&", "||", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
    "##",
]
SINGLE_PUNCT = set("+-*/%<>=!~&|^?:;,.()[]{}#")

ESCAPES = {
    "n": 10, "t": 9, "r": 13, "0": 0, "\\": 92, "'": 39, '"': 34,
    "a": 7, "b": 8, "f": 12, "v": 11, "?": 63, "e": 27,
}


def decode_escape(src, i, line, col):
    """src[i] is the char after backslash. Return (bytes, next_index)."""
    c = src[i]
    if c in ESCAPES and c != "0":
        return bytes([ESCAPES[c]]), i + 1
    if c == "x":
        j = i + 1
        val = 0
        digits = 0
        while j < len(src) and src[j] in "0123456789abcdefABCDEF":
            val = val * 16 + int(src[j], 16)
            j += 1
            digits += 1
        if digits == 0:
            raise Unsupported(line, col, "\\x with no hex digits")
        return bytes([val & 0xFF]), j
    if c in "01234567":
        j = i
        val = 0
        while j < len(src) and j < i + 3 and src[j] in "01234567":
            val = val * 8 + int(src[j], 8)
            j += 1
        return bytes([val & 0xFF]), j
    if c in "uU":
        n = 4 if c == "u" else 8
        digits = src[i + 1:i + 1 + n]
        if len(digits) != n or any(d not in "0123456789abcdefABCDEF"
                                   for d in digits):
            raise Unsupported(line, col, "malformed universal character name")
        return chr(int(digits, 16)).encode("utf-8"), i + 1 + n
    raise Unsupported(line, col, f"unknown escape sequence \\{c}")


def lex(src):
    """Tokenize one logical line's worth is not enough: lex whole file,
    keeping directive lines marked.  Returns list of Tok; '#' at line
    start becomes punct '#' and the preprocessor consumes to newline
    via token line numbers."""
    toks = []
    i = 0
    line = 1
    col = 1
    n = len(src)

    def advance(k=1):
        nonlocal i, line, col
        for _ in range(k):
            if i < n and src[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < n:
        c = src[i]
        if c in " \t\r\v\f":
            advance()
            continue
        if c == "\n":
            toks.append(Tok("newline", "\n", line, col))
            advance()
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                advance()
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            sl, sc = line, col
            advance(2)
            while i < n and not (src[i] == "*" and i + 1 < n
                                 and src[i + 1] == "/"):
                advance()
            if i >= n:
                raise Unsupported(sl, sc, "unterminated comment")
            advance(2)
            continue
        sl, sc = line, col
        if c.isalpha() or c == "_" or c == "$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            text = src[i:j]
            # wide / unicode literal prefixes
            if text in ("L", "u", "U", "u8") and j < n and src[j] in "\"'":
                if text != "u8":
                    raise Unsupported(sl, sc,
                                      f"{text}-prefixed literals are not "
                                      "in the subset")
                advance(j - i)
                c = src[i]
                # fall through to string/char handling below
            else:
                advance(j - i)
                toks.append(Tok("ident", text, sl, sc))
                continue
        if c == '"' or c == "'":
            quote = c
            advance()
            data = bytearray()
            while True:
                if i >= n or src[i] == "\n":
                    raise Unsupported(sl, sc, "unterminated literal")
                if src[i] == quote:
                    advance()
                    break
                if src[i] == "\\":
                    if i + 1 >= n:
                        raise Unsupported(sl, sc, "unterminated literal")
                    b, ni = decode_escape(src, i + 1, line, col)
                    data += b
                    advance(ni - i)
                else:
                    data += src[i].encode("utf-8")
                    advance()
            if quote == '"':
                toks.append(Tok("string", None, sl, sc, bytes(data)))
            else:
                if len(data) == 0:
                    raise Unsupported(sl, sc, "empty character literal")
                val = 0
                for b in data:
                    val = (val << 8) | b
                toks.append(Tok("char", None, sl, sc, val))
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i
            if src[j:j + 2] in ("0x", "0X"):
                j += 2
                while j < n and (src[j] in "0123456789abcdefABCDEF.pP"
                                 or (src[j] in "+-" and src[j - 1] in "pP")):
                    j += 1
            elif src[j:j + 2] in ("0b", "0B"):
                j += 2
                while j < n and src[j] in "01":
                    j += 1
            else:
                while j < n and (src[j].isdigit() or src[j] in ".eE"
                                 or (src[j] in "+-" and src[j - 1] in "eE")):
                    j += 1
            while j < n and src[j] in "uUlLfF":
                j += 1
            text = src[i:j]
            advance(j - i)
            toks.append(Tok("number", text, sl, sc))
            continue
        matched = None
        for p in PUNCTS:
            if src.startswith(p, i):
                matched = p
                break
        if matched:
            advance(len(matched))
            toks.append(Tok("punct", matched, sl, sc))
            continue
        if c in SINGLE_PUNCT:
            advance()
            toks.append(Tok("punct", c, sl, sc))
            continue
        raise Unsupported(sl, sc, f"unexpected character {c!r}")
    toks.append(Tok("eof", "", line, col))
    return toks
