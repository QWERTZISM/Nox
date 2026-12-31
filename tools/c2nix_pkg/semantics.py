"""c2nix_pkg: constant evaluation and layout.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .types import is_scalar


# --------------------------------------------------------------------------
# Constant evaluation + layout
# --------------------------------------------------------------------------

def const_eval_int(expr, parser):
    v = const_eval(expr, parser)
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    return None


def const_eval(expr, parser):
    """Evaluate an integer/float constant expression, or None."""
    if expr is None:
        return None
    k = expr["kind"]
    if k == "int_lit" or k == "char_lit":
        return expr["value"]
    if k == "float_lit":
        return expr["value"]
    if k == "ident":
        if expr["name"] in parser.enumerators:
            return parser.enumerators[expr["name"]][0]
        return None
    if k == "sizeof_type":
        return sizeof_type(expr["type"], parser)
    if k == "alignof_type":
        return alignof_type(expr["type"], parser)
    if k == "cast":
        v = const_eval(expr["operand"], parser)
        if v is None:
            return None
        t = expr["type"]
        if t[0] == "int":
            return truncate_int(int(v), t)
        if t[0] == "bool":
            return 1 if v else 0
        if t[0] == "float":
            return float(v)
        if t[0] == "ptr":
            return int(v)
        if t[0] == "enum":
            return int(v)
        return None
    if k in ("neg", "pos", "not", "bitnot"):
        v = const_eval(expr["operand"], parser)
        if v is None:
            return None
        return {"neg": -v, "pos": v, "not": 0 if v else 1,
                "bitnot": ~int(v)}[k]
    if k == "binary":
        a = const_eval(expr["left"], parser)
        b = const_eval(expr["right"], parser)
        if a is None or b is None:
            return None
        op = expr["op"]
        try:
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op == "/":
                if isinstance(a, float) or isinstance(b, float):
                    return a / b
                return int(a / b) if b else None
            if op == "%":
                return a % b if b else None
            if op == "<<":
                return a << b
            if op == ">>":
                return a >> b
            if op == "&":
                return int(a) & int(b)
            if op == "|":
                return int(a) | int(b)
            if op == "^":
                return int(a) ^ int(b)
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
            if op == "&&":
                return 1 if (a and b) else 0
            if op == "||":
                return 1 if (a or b) else 0
        except (OverflowError, ZeroDivisionError):
            return None
    if k == "ternary":
        c = const_eval(expr["cond"], parser)
        if c is None:
            return None
        return const_eval(expr["then"] if c else expr["els"], parser)
    return None


def truncate_int(value, t):
    bits, signed = t[1], t[2]
    value &= (1 << bits) - 1
    if signed and value >= (1 << (bits - 1)):
        value -= 1 << bits
    return value


def align_up(n, align):
    return (n + align - 1) // align * align


def sizeof_type(t, parser):
    k = t[0]
    if k == "void":
        return 1
    if k == "bool":
        return 1
    if k == "int":
        return t[1] // 8
    if k == "float":
        return t[1] // 8
    if k == "ptr":
        return 8
    if k == "enum":
        return 4
    if k == "array":
        if t[2] is None:
            return None
        elem = sizeof_type(t[1], parser)
        return None if elem is None else elem * t[2]
    if k in ("struct", "union"):
        info = parser.structs.get(t[1])
        if info is None or not info.defined:
            return None
        compute_layout(info, parser)
        return info.size
    return None


def alignof_type(t, parser):
    k = t[0]
    if k in ("void", "bool"):
        return 1
    if k == "int":
        return t[1] // 8
    if k == "float":
        return t[1] // 8
    if k == "ptr":
        return 8
    if k == "enum":
        return 4
    if k == "array":
        return alignof_type(t[1], parser)
    if k in ("struct", "union"):
        info = parser.structs.get(t[1])
        if info is None or not info.defined:
            return None
        compute_layout(info, parser)
        return info.align
    return None


def compute_layout(info, parser):
    if info.size is not None:
        return
    if info.is_union:
        size = 0
        align = 1
        for fname, ftype, _ in info.fields:
            info.offsets[fname] = 0
            fs = sizeof_type(ftype, parser)
            fa = alignof_type(ftype, parser)
            if fs is None:
                fs = 0
            size = max(size, fs)
            align = max(align, fa or 1)
        info.align = align
        info.size = align_up(size, align)
    else:
        offset = 0
        align = 1
        for fname, ftype, _ in info.fields:
            fa = alignof_type(ftype, parser) or 1
            align = max(align, fa)
            offset = align_up(offset, fa)
            info.offsets[fname] = offset
            fs = sizeof_type(ftype, parser)
            if fs is None:
                fs = 0  # flexible array member
            offset += fs
        info.align = align
        info.size = align_up(offset, align)
    info.representable = (not info.is_union) and all(
        field_representable(ftype, parser)
        for _, ftype, _ in info.fields)


def field_representable(t, parser):
    if is_scalar(t):
        return True
    if t[0] == "struct":
        info = parser.structs.get(t[1])
        if info is None or not info.defined:
            return False
        compute_layout(info, parser)
        return info.representable
    return False


def array_representable(t, parser):
    """Fixed array that Nox can spell: 1-D, scalar elements, known size."""
    return (t[0] == "array" and t[2] is not None and is_scalar(t[1]))
