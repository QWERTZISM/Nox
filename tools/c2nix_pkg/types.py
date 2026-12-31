"""c2nix_pkg: C types and AST nodes.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""


# --------------------------------------------------------------------------
# Types
# --------------------------------------------------------------------------
# Type tuples:
#   ('void',) ('bool',) ('int', width_bits, signed) ('float', 32|64)
#   ('ptr', elem) ('array', elem, size_or_None) ('struct', name)
#   ('union', name) ('enum', name) ('func', ret, [params], variadic)

VOID = ("void",)
BOOL = ("bool",)
CHAR = ("int", 8, True)
UCHAR = ("int", 8, False)
SHORT = ("int", 16, True)
USHORT = ("int", 16, False)
INT = ("int", 32, True)
UINT = ("int", 32, False)
LONG = ("int", 64, True)
ULONG = ("int", 64, False)
LLONG = LONG
ULLONG = ULONG
FLOAT = ("float", 32)
DOUBLE = ("float", 64)
SIZE_T = ULONG
PTRDIFF = LONG
ADDR = ULONG  # every C pointer lowers to an unsigned long long address

INT_TYPE_NAMES = {
    (8, True): "char", (8, False): "unsigned char",
    (16, True): "short", (16, False): "unsigned short",
    (32, True): "int", (32, False): "unsigned int",
    (64, True): "long long", (64, False): "unsigned long long",
}

TYPE_KEYWORDS = {
    "void", "_Bool", "bool", "char", "short", "int", "long", "float",
    "double", "signed", "unsigned", "struct", "union", "enum",
    "size_t", "ptrdiff_t", "int8_t", "int16_t", "int32_t", "int64_t",
    "uint8_t", "uint16_t", "uint32_t", "uint64_t", "intptr_t",
    "uintptr_t", "ssize_t", "wchar_t",
}

FIXED_WIDTH = {
    "int8_t": CHAR, "uint8_t": UCHAR, "int16_t": SHORT,
    "uint16_t": USHORT, "int32_t": INT, "uint32_t": UINT,
    "int64_t": LONG, "uint64_t": ULONG, "intptr_t": LONG,
    "uintptr_t": ULONG, "size_t": SIZE_T, "ptrdiff_t": PTRDIFF,
    "ssize_t": LONG, "wchar_t": INT,
}


def is_integer(t):
    return t[0] in ("int", "bool", "enum")


def is_float(t):
    return t[0] == "float"


def is_scalar(t):
    return t[0] in ("int", "bool", "enum", "float", "ptr")


def is_pointer(t):
    return t[0] == "ptr"


def int_rank(t):
    # rank for promotions: bool/char/short < int < long long
    if t[0] == "bool":
        return 1
    if t[0] == "enum":
        return 4
    return {8: 2, 16: 3, 32: 4, 64: 5}[t[1]]


def promote(t):
    """C integer promotions."""
    if t[0] == "bool" or t[0] == "enum":
        return INT
    if t[0] == "int" and t[1] < 32:
        return INT
    return t


def usual_arith(a, b):
    """C usual arithmetic conversions -> common type."""
    if a[0] == "float" or b[0] == "float":
        if a == DOUBLE or b == DOUBLE:
            return DOUBLE
        return FLOAT
    a = promote(a)
    b = promote(b)
    if a == b:
        return a
    # both int kinds now
    a_signed, b_signed = a[2], b[2]
    if a_signed == b_signed:
        return a if int_rank(a) >= int_rank(b) else b
    # mixed signedness
    unsigned_t = a if not a_signed else b
    signed_t = b if not a_signed else a
    if int_rank(unsigned_t) >= int_rank(signed_t):
        return unsigned_t
    # signed type has greater rank; on LP64 a 64-bit signed cannot
    # represent all 32-bit unsigned? It can. 64 signed vs 32 unsigned
    # -> signed.  (64 unsigned vs 64 signed handled above.)
    return signed_t


def type_name(t, structs=None):
    """Nox type spelling for a lowered type."""
    k = t[0]
    if k == "void":
        return "void"
    if k == "bool":
        return "bool"
    if k == "int":
        return INT_TYPE_NAMES[(t[1], t[2])]
    if k == "float":
        return "float" if t[1] == 32 else "double"
    if k == "ptr":
        return "unsigned long long"
    if k == "enum":
        return "int"
    if k in ("struct", "union"):
        return t[1]
    if k == "array":
        return type_name(t[1], structs) + f"[{t[2]}]"
    return "int"


def c_type_name(t):
    k = t[0]
    if k == "ptr":
        return c_type_name(t[1]) + "*"
    if k == "array":
        return c_type_name(t[1]) + f"[{'' if t[2] is None else t[2]}]"
    if k in ("struct", "union", "enum"):
        return f"{k} {t[1]}"
    return type_name(t)


class StructInfo:
    __slots__ = ("name", "fields", "is_union", "defined", "nix_name",
                 "size", "align", "offsets", "representable", "field_nix",
                 "field_const")

    def __init__(self, name, is_union=False):
        self.name = name
        self.fields = []       # [(field_name, type, tok)]
        self.field_const = {}  # field_name -> declared const (top level)
        self.is_union = is_union
        self.defined = False
        self.nix_name = name
        self.size = None
        self.align = None
        self.offsets = {}
        self.representable = False
        self.field_nix = {}


# Nodes are dicts: {'kind':..., 'line':..., 'col':..., ...}

def node(kind, tok, **kw):
    d = {"kind": kind, "line": tok.line, "col": tok.col}
    d.update(kw)
    return d
