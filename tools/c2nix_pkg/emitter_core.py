"""c2nix_pkg: emitter core: symbols, places, conversion, member places.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

import math

from .common import Unsupported
from .semantics import (array_representable, compute_layout,
                        sizeof_type, truncate_int)
from .types import (BOOL, CHAR, FLOAT, INT, LONG, UINT, ULONG, VOID,
                    c_type_name, is_float, is_integer, is_scalar,
                    node, type_name)


# --------------------------------------------------------------------------
# Emitter
# --------------------------------------------------------------------------

NIX_RESERVED = {
    "function", "let", "const", "struct", "class", "enum", "union",
    "switch", "case", "default", "break", "continue", "return", "if",
    "else", "while", "for", "in", "unsafe", "static", "extern",
    "import", "true", "false", "void", "bool", "char", "short", "int",
    "long", "float", "double", "string", "size_t", "print", "len",
    "alloc", "slice", "push", "pop", "vector", "drop", "move", "match",
    "defer", "borrow", "borrow_mut", "closure", "callback", "invoke",
    "goto", "label", "packed", "public", "private", "property",
    "constructor", "destructor", "self", "super", "interface", "impl",
    "trait", "namespace", "module", "thread_local", "comptime",
    "sizeof", "alignof", "offsetof", "argc", "arg", "set_exit_code",
    "wrapping_add", "wrapping_sub", "wrapping_mul", "wrapping_neg",
    "wrapping_div", "wrapping_rem", "wrapping_shl", "wrapping_shr",
    "ptr_offset", "ptr_diff", "ptr_byte_offset", "ptr_to_int",
    "ptr_is_null", "int_to_ptr", "string_addr", "addr_of", "panic",
    "assert", "unreachable", "range", "select_type", "read_file",
    "write_file", "stdout", "stderr", "main",
}
# 'main' is only reserved for variables; a function may be named main.


class Sym:
    __slots__ = ("c_name", "nix_name", "type", "storage", "const",
                 "is_global", "pointee_const")

    def __init__(self, c_name, nix_name, typ, storage, const=False,
                 is_global=False, pointee_const=False):
        self.c_name = c_name
        self.nix_name = nix_name
        self.type = typ
        # storage: 'value' (Nox let/static let), 'addr' (u64 address of
        # malloc-backed aggregate), 'param_value', 'param_addr'
        self.storage = storage
        # const: the variable itself (or, for an array, its elements)
        # may not be assigned to.  pointee_const: for a pointer
        # variable, the pointed-to type is const, so a direct store
        # through it (*p, p[i], p->f) is rejected even though p
        # itself stays mutable.
        self.const = const
        self.is_global = is_global
        self.pointee_const = pointee_const


class Place:
    """An lvalue. kind 'value': code is a Nox lvalue. kind 'addr':
    code is a u64 address expression; load/store via deref temps."""
    __slots__ = ("kind", "code", "type", "prelude", "unsafe", "sym",
                 "const", "const_name")

    def __init__(self, kind, code, typ, prelude=None, unsafe=False,
                 sym=None, const=False, const_name=None):
        self.kind = kind
        self.code = code
        self.type = typ
        self.prelude = prelude or []
        self.unsafe = unsafe
        self.sym = sym
        self.const = const
        self.const_name = const_name


class E:
    """Emitted expression: code + C type + hoisted prelude statements."""
    __slots__ = ("code", "type", "prelude", "unsafe", "place", "const")

    def __init__(self, code, typ, prelude=None, unsafe=False, place=None,
                 const=None):
        self.code = code
        self.type = typ
        self.prelude = prelude or []
        self.unsafe = unsafe
        self.place = place
        self.const = const


def lines(*texts):
    return [(0, t) for t in texts]


def indent_lines(ls, delta=1):
    return [(i + delta, t) for i, t in ls]


def wrap_unsafe(ls):
    if not ls:
        return ls
    return [(0, "unsafe {")] + indent_lines(ls) + [(0, "}")]


def strip_outer_parens(code):
    while len(code) >= 2 and code[0] == "(" and code[-1] == ")":
        depth = 0
        wraps = True
        for i, ch in enumerate(code):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i != len(code) - 1:
                    wraps = False
                    break
        if not wraps:
            break
        code = code[1:-1]
    return code


def render_lines(ls, base=0):
    out = []
    for indent, text in ls:
        if text == "":
            out.append("")
        else:
            out.append("    " * (base + indent) + text)
    return out


class EmitterCoreMixin:
    def __init__(self, parser, items, filename, includes):
        self.parser = parser
        self.items = items
        self.filename = filename
        self.includes = includes
        self.unsafe_sites = []
        self.pointer_arithmetic = []
        self.ub_risks = []
        self.divergences = []
        self.libc_mapped = []
        self.helpers_used = set()
        self.externs_used = {}
        self.temp_counter = 0
        self.label_counter = 0
        self.scopes = [{}]          # global scope
        self.functions = {}         # c name -> dict
        self.globals = {}           # c name -> Sym
        self.init_lines = []        # c2nix_init_globals body
        self.current_return = VOID
        self.current_func = None
        self.frames = []            # control-flow frames
        self.user_names = set()
        self.prefix = "c2nix_"
        self.enum_consts = []       # (name, value)
        self.labels_seen = set()
        self.function_names = set()
        self._enum_names = {}
        self._label_names = {}
        self.needs_init = False

    # -- report helpers ------------------------------------------------------
    def site(self, lst, tok_or_node, kind, detail):
        lst.append({"line": tok_or_node["line"] if isinstance(
            tok_or_node, dict) else tok_or_node.line,
            "kind": kind, "detail": detail})

    def unsafe_site(self, node, kind, detail):
        self.site(self.unsafe_sites, node, kind, detail)

    def ub_risk(self, node, kind, detail):
        self.site(self.ub_risks, node, kind, detail)

    def divergence(self, node, kind, detail):
        self.site(self.divergences, node, kind, detail)

    # -- naming ---------------------------------------------------------------
    def fresh_temp(self, hint="t"):
        self.temp_counter += 1
        return f"{self.prefix}{hint}{self.temp_counter}"

    def nix_ident(self, c_name, taken):
        name = c_name
        if name in NIX_RESERVED or name.startswith(self.prefix):
            name = name + "_c"
        base = name
        k = 2
        while name in taken:
            name = f"{base}_{k}"
            k += 1
        return name

    # -- helpers / externs ------------------------------------------------------
    def use_helper(self, name):
        self.helpers_used.add(name)
        return self.prefix + name

    def use_extern(self, name, decl):
        self.externs_used[name] = decl
        return name

    # -- type utilities ---------------------------------------------------------
    def sizeof(self, t, node=None):
        s = sizeof_type(t, self.parser)
        if s is None:
            if node is not None:
                raise Unsupported(node["line"], node["col"],
                                  f"sizeof incomplete type "
                                  f"{c_type_name(t)} is not in the subset")
            return 8
        return s

    def struct_info(self, t, node=None):
        info = self.parser.structs.get(t[1])
        if info is None or not info.defined:
            if node is not None:
                raise Unsupported(node["line"], node["col"],
                                  f"incomplete type {c_type_name(t)} "
                                  "is not in the subset")
            return None
        compute_layout(info, self.parser)
        return info

    def is_representable_struct(self, t):
        if t[0] != "struct":
            return False
        info = self.parser.structs.get(t[1])
        if info is None or not info.defined:
            return False
        compute_layout(info, self.parser)
        return info.representable

    def storage_for(self, t, is_global=False, is_param=False):
        """'value' if Nox can hold it directly, else 'addr'."""
        if is_scalar(t):
            return "value"
        if t[0] == "struct" and self.is_representable_struct(t) \
                and not is_global:
            return "value"
        if array_representable(t, self.parser) and not is_global:
            return "value"
        return "addr"

    def nix_type_of(self, t, storage="value"):
        if storage == "addr":
            return "unsigned long long"
        if t[0] == "array":
            return f"{type_name(t[1])}[{t[2]}]"
        if t[0] == "struct":
            info = self.parser.structs[t[1]]
            return info.nix_name
        return type_name(t)

    def zero_code(self, t):
        if t[0] == "bool":
            return "false"
        if t[0] == "float":
            return "0.0"
        if t[0] == "ptr":
            return "0"
        if t[0] == "struct":
            info = self.struct_info(t)
            parts = [self.zero_code(ft) for _, ft, _ in info.fields]
            return f"{info.nix_name}({', '.join(parts)})"
        if t[0] == "array":
            # Nox pads short array literals with zeros
            return f"[{self.zero_code(t[1])}]"
        return "0"

    def int_literal_code(self, value, t):
        if t[0] == "int" and t[2] and value == -(1 << (t[1] - 1)):
            return f"(-{(1 << (t[1] - 1)) - 1} - 1)"
        return str(value)

    def float_literal_code(self, value, t):
        if math.isnan(value):
            code = "(0.0 / 0.0)"
        elif math.isinf(value):
            code = "(1.0 / 0.0)" if value > 0 else "(-1.0 / 0.0)"
        else:
            code = repr(value)
            if "." not in code and "e" not in code and "E" not in code:
                code += ".0"
        if t == FLOAT:
            return f"(float)({code})"
        return code

    # -- conversions ------------------------------------------------------------
    def cast_int_code(self, e, t):
        """Code for e explicitly typed as integer type t in Nox.

        A bare literal in Nox is a signed 64-bit value, so an
        unsigned expression built only from literals loses its
        unsignedness: wrapping_sub(0, 1) is the signed -1, not
        4294967295, and prints/compares/divides as signed.  Casting
        the operands to the C result type keeps wrapping_*, ~,
        comparisons and division in the unsigned type.  A u64
        constant above INT64_MAX cannot be spelled as a literal
        outside a typed context (literal out of range), so it is
        built with wrapping_add instead."""
        if e.const is not None and isinstance(e.const, int) \
                and t == ULONG:
            v = e.const & ((1 << 64) - 1)
            if v >= (1 << 63):
                return (f"wrapping_add((unsigned long long)"
                        f"({v - (1 << 63)}), 9223372036854775808)")
        return f"({type_name(t)})({e.code})"

    def convert(self, e, target, node, context="conversion"):
        """Convert emitted expression e to C type target, inserting
        explicit Nox casts / masking formulas.  Struct/array targets
        are handled by callers (assignment, argument, return)."""
        src = e.type
        if src == target:
            if target[0] == "int" and not target[2] \
                    and e.const is not None \
                    and isinstance(e.const, int):
                # unsigned literal: type it, or a following
                # operation / printf sees a signed 64-bit value
                return E(self.cast_int_code(e, target), target,
                         e.prelude, e.unsafe, const=e.const)
            return e
        # array decay to pointer
        if src[0] in ("array", "vla") and target[0] == "ptr":
            return self.decay_array(e, node)
        if target[0] == "void":
            return E(e.code, VOID, e.prelude, e.unsafe)
        if src[0] == "void":
            raise Unsupported(node["line"], node["col"],
                              "void value used where a value is required")
        # constant folding for integer targets: emit truncated literal
        if e.const is not None and target[0] == "int" \
                and isinstance(e.const, int):
            v = truncate_int(e.const, target)
            folded = E(self.int_literal_code(v, target), target,
                       e.prelude, e.unsafe, const=v)
            if not target[2]:
                # e.g. (unsigned)-1 / printf %u of -1: the folded
                # value must stay unsigned, not sign-extend
                folded = E(self.cast_int_code(folded, target), target,
                           e.prelude, e.unsafe, const=v)
            return folded
        if e.const is not None and target[0] == "ptr" \
                and isinstance(e.const, int):
            return E(str(e.const & ((1 << 64) - 1)), target,
                     e.prelude, e.unsafe, const=e.const)
        if e.const is not None and target[0] == "bool":
            return E("true" if e.const else "false", BOOL, e.prelude,
                     e.unsafe, const=1 if e.const else 0)
        if target[0] == "bool":
            if src[0] == "bool":
                return e
            return E(f"({e.code} != 0)", BOOL, e.prelude, e.unsafe)
        if src[0] == "bool":
            # bool -> numeric: cast through int if needed
            if target[0] == "int" and target[1] == 32 and target[2]:
                return E(f"(int)({e.code})", target, e.prelude, e.unsafe)
            inner = E(f"(int)({e.code})", INT, e.prelude, e.unsafe)
            return self.convert(inner, target, node, context)
        if target[0] == "ptr":
            if src[0] == "ptr":
                return E(e.code, target, e.prelude, e.unsafe)
            self.unsafe_site(node, "int-to-pointer cast",
                             f"{c_type_name(src)} converted to "
                             f"{c_type_name(target)}")
            inner = self.convert(e, ULONG, node, context)
            return E(inner.code, target, inner.prelude, inner.unsafe)
        if src[0] == "ptr":
            if target[0] == "int":
                self.unsafe_site(node, "pointer-to-int cast",
                                 f"{c_type_name(src)} converted to "
                                 f"{c_type_name(target)}")
                inner = E(e.code, ULONG, e.prelude, e.unsafe)
                return self.convert(inner, target, node, context)
            if target[0] == "float":
                inner = E(e.code, ULONG, e.prelude, e.unsafe)
                return self.convert(inner, target, node, context)
            raise Unsupported(node["line"], node["col"],
                              f"conversion from {c_type_name(src)} to "
                              f"{c_type_name(target)} is not in the subset")
        if src[0] == "enum":
            src = INT
            e = E(e.code, INT, e.prelude, e.unsafe, const=e.const)
            if target == INT:
                return e
        if target[0] == "enum":
            inner = self.convert(e, INT, node, context)
            return E(inner.code, target, inner.prelude, inner.unsafe)
        if is_float(src) or is_float(target):
            if is_float(src) and is_float(target):
                return E(f"({type_name(target)})({e.code})", target,
                         e.prelude, e.unsafe)
            if is_float(src):
                # float -> int: checked cast; C UB out of range
                self.ub_risk(node, "float-to-int conversion",
                             "out-of-range float-to-int conversion is "
                             "UB in C and traps in Nox")
                if target[1] < 32:
                    wide = INT if target[2] else UINT
                    inner = E(f"({type_name(wide)})({e.code})", wide,
                              e.prelude, e.unsafe)
                    return self.convert(inner, target, node, context)
                return E(f"({type_name(target)})({e.code})", target,
                         e.prelude, e.unsafe)
            # int -> float
            return E(f"({type_name(target)})({e.code})", target,
                     e.prelude, e.unsafe)
        # integer -> integer
        sbits, ssign = src[1], src[2]
        tbits, tsign = target[1], target[2]
        safe_cast = (
            (tbits > sbits and (tsign or not ssign)) or
            (tbits == sbits and ssign == tsign) or
            (tbits > sbits and tsign and not ssign))
        if safe_cast:
            if sbits == tbits and ssign == tsign:
                return E(e.code, target, e.prelude, e.unsafe)
            return E(f"({type_name(target)})({e.code})", target,
                     e.prelude, e.unsafe)
        # narrowing or sign-changing: C truncates modulo 2^tbits.
        # A plain Nox cast would trap, so mask through u64 bits.
        self.unsafe_site(node, "cast narrowing",
                         f"{c_type_name(src)} converted to "
                         f"{c_type_name(target)} (truncation modulo "
                         f"2^{tbits})")
        if ssign:
            wide = E(f"(long long)({e.code})" if sbits < 64 else e.code,
                     LONG, e.prelude, e.unsafe)
            bits = E(f"{self.use_helper('i64_to_u64')}({wide.code})",
                     ULONG, wide.prelude, wide.unsafe)
        else:
            bits = E(f"(unsigned long long)({e.code})"
                     if sbits < 64 else e.code,
                     ULONG, e.prelude, e.unsafe)
        if tbits < 64:
            mask = (1 << tbits) - 1
            bits = E(f"({bits.code} & {mask})", ULONG, bits.prelude,
                     bits.unsafe)
        if not tsign:
            if tbits == 64:
                return E(bits.code, target, bits.prelude, bits.unsafe)
            return E(f"({type_name(target)})({bits.code})", target,
                     bits.prelude, bits.unsafe)
        # signed target: reinterpret bits
        helper = {8: "u64_to_i8", 16: "u64_to_i16", 32: "u64_to_i32",
                  64: "u64_to_i64"}[tbits]
        return E(f"{self.use_helper(helper)}({bits.code})", target,
                 bits.prelude, bits.unsafe)

    def decay_array(self, e, node):
        """Array value -> pointer to first element (address)."""
        if e.place is not None:
            if e.place.kind == "addr":
                return E(e.place.code, ("ptr", e.type[1]),
                         e.prelude, e.unsafe)
            return self.address_of_place(e.place, node,
                                         decay=True)
        raise Unsupported(node["line"], node["col"],
                          "array value cannot decay here")

    def address_of_place(self, place, node, decay=False):
        t = place.type
        elem = t[1] if decay and t[0] == "array" else t
        self.unsafe_site(node, "address-of",
                         f"address of {c_type_name(t)} taken")
        if place.kind == "addr":
            return E(place.code, ("ptr", elem), place.prelude,
                     place.unsafe)
        # value place: need a pointer temporary for ptr_to_int
        if t[0] == "array":
            # &a[0]
            ptr_type = self.scalar_ptr_type(t[1], node)
            tmp = self.fresh_temp("p")
            pre = place.prelude + lines(
                f"let {tmp}: {ptr_type}* = &{place.code}[0];")
            return E(f"ptr_to_int({tmp})", ("ptr", elem), pre, True)
        ptr_type = self.scalar_ptr_type(t, node)
        tmp = self.fresh_temp("p")
        pre = place.prelude + lines(
            f"let {tmp}: {ptr_type}* = &{place.code};")
        return E(f"ptr_to_int({tmp})", ("ptr", elem), pre, True)

    def scalar_ptr_type(self, t, node):
        """Nox scalar type name usable in `let p: T* = ...`."""
        if t[0] in ("int", "float", "bool"):
            return type_name(t)
        if t[0] == "ptr":
            return "unsigned long long"
        if t[0] == "enum":
            return "int"
        if t[0] == "struct":
            # let q: Point* = &p; ptr_to_int(q) is accepted even
            # though int_to_ptr back to a struct pointer is not
            return self.parser.structs[t[1]].nix_name
        raise Unsupported(node["line"], node["col"],
                          f"address of {c_type_name(t)} cannot be "
                          "materialized as a Nox scalar pointer here")

    def load_place(self, place, node):
        t = place.type
        if place.kind == "value":
            return E(place.code, t, place.prelude, place.unsafe,
                     place=place)
        # addr place
        if t[0] in ("array", "vla"):
            return E(place.code, t, place.prelude, place.unsafe,
                     place=place)
        if t[0] in ("struct", "union"):
            if self.is_representable_struct(t):
                return self.load_struct_from_addr(place.code, t, node,
                                                  place)
            return E(place.code, t, place.prelude, place.unsafe,
                     place=place)
        # scalar deref load
        self.unsafe_site(node, "pointer dereference",
                         f"load through {c_type_name(('ptr', t))}")
        ptr_type = self.scalar_ptr_type(t, node)
        ptmp = self.fresh_temp("p")
        vtmp = self.fresh_temp("t")
        pre = place.prelude + lines(
            f"let {ptmp}: {ptr_type}* = int_to_ptr({place.code});",
            f"let {vtmp}: {type_name(t) if t[0] != 'ptr' else 'unsigned long long'} = *{ptmp};")
        return E(vtmp, t, pre, True, place=place)

    def load_struct_from_addr(self, addr_code, t, node, place=None):
        info = self.struct_info(t, node)
        pre = list(place.prelude) if place else []
        unsafe = place.unsafe if place else False
        parts = []
        for fname, ftype, _ in info.fields:
            off = info.offsets[fname]
            fplace = Place("addr", f"({addr_code} + {off})" if off
                           else addr_code, ftype, [], unsafe)
            fe = self.load_place(fplace, node)
            pre.extend(fe.prelude)
            unsafe = unsafe or fe.unsafe
            parts.append(fe.code)
        tmp = self.fresh_temp("s")
        pre.append((0, f"let {tmp}: {info.nix_name} = "
                       f"{info.nix_name}({', '.join(parts)});"))
        return E(tmp, t, pre, unsafe, place=place)

    def store_place(self, place, value, node):
        """Return statement lines storing value (E, already converted
        to place.type or struct/array type) into place."""
        t = place.type
        pre = list(place.prelude) + list(value.prelude)
        unsafe = place.unsafe or value.unsafe
        if t[0] in ("struct", "union"):
            if place.kind == "value" and value.place is None or \
                    (place.kind == "value"
                     and self.is_representable_struct(t)):
                ls = pre + lines(f"{place.code} = {value.code};")
                return wrap_unsafe(ls) if unsafe else ls
            # memcpy bytes
            src_addr = self.struct_value_address(value, node)
            pre.extend(src_addr.prelude)
            unsafe = unsafe or src_addr.unsafe
            dst_addr = place.code if place.kind == "addr" else None
            if dst_addr is None:
                a = self.address_of_place(place, node)
                pre.extend(a.prelude)
                unsafe = unsafe or a.unsafe
                dst_addr = a.code
            size = self.sizeof(t, node)
            ls = pre + lines(
                f"let {self.fresh_temp('t')}: unsigned long long = "
                f"{self.use_helper('memcpy')}({dst_addr}, "
                f"{src_addr.code}, {size});")
            return wrap_unsafe(ls) if unsafe else ls
        if t[0] == "array":
            raise Unsupported(node["line"], node["col"],
                              "assignment to an array is not valid C")
        if place.kind == "value":
            ls = pre + lines(f"{place.code} = {value.code};")
            return wrap_unsafe(ls) if unsafe else ls
        self.unsafe_site(node, "pointer dereference",
                         f"store through {c_type_name(('ptr', t))}")
        ptr_type = self.scalar_ptr_type(t, node)
        ptmp = self.fresh_temp("p")
        ls = pre + lines(
            f"let {ptmp}: {ptr_type}* = int_to_ptr({place.code});",
            f"*{ptmp} = {value.code};")
        return wrap_unsafe(ls)

    def struct_value_address(self, value, node):
        """Address of a struct value (for memcpy / pass-by-value copy)."""
        if value.place is not None:
            if value.place.kind == "addr":
                return E(value.place.code, ("ptr", value.type),
                         value.prelude, value.unsafe)
            return self.address_of_place(value.place, node)
        # rvalue struct: bind to a temp first
        tmp = self.fresh_temp("s")
        pre = list(value.prelude)
        if self.is_representable_struct(value.type):
            info = self.struct_info(value.type, node)
            pre.append((0, f"let {tmp}: {info.nix_name} = "
                           f"{value.code};"))
            place = Place("value", tmp, value.type, pre, value.unsafe)
            return self.address_of_place(place, node)
        # address-backed rvalue already is an address
        return E(value.code, ("ptr", value.type), pre, value.unsafe)

    # -- scopes ---------------------------------------------------------------
    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def active_names(self):
        # Nox declarations live in function scope once blocks are
        # inlined, so names must be unique across the whole function
        names = set(self.user_names) | set(self.function_names)
        for scope in self.scopes:
            for sym in scope.values():
                names.add(sym.nix_name)
        return names

    # -- expression emission ----------------------------------------------------
    def emit_expr(self, node):
        k = node["kind"]
        handler = getattr(self, "expr_" + k, None)
        if handler is None:
            raise Unsupported(node["line"], node["col"],
                              f"expression form '{k}' is not in the subset")
        return handler(node)

    def expr_int_lit(self, node):
        t = node["type"]
        return E(self.int_literal_code(node["value"], t), t,
                 const=node["value"])

    def expr_char_lit(self, node):
        return E(str(node["value"]), INT, const=node["value"])

    def expr_float_lit(self, node):
        return E(self.float_literal_code(node["value"], node["type"]),
                 node["type"], const=node["value"])

    def expr_string_lit(self, node):
        data = node["data"]
        self.unsafe_site(node, "string literal",
                         "string literal lowered to a raw address; "
                         "modifying it is UB in C")
        if all(32 <= b < 127 or b in (10, 9, 13) for b in data):
            text = data.decode("ascii")
            esc = (text.replace("\\", "\\\\").replace('"', '\\"')
                   .replace("\n", "\\n").replace("\t", "\\t")
                   .replace("\r", "\\r"))
            return E(f'string_addr("{esc}")', ("ptr", CHAR), [], True)
        # bytes Nox string literals cannot spell: build a buffer
        # build the byte buffer with explicit stores
        tmp = self.fresh_temp("s")
        pre = lines(
            f"let {tmp}: unsigned long long = "
            f"{self.use_helper('calloc')}(1, {len(data) + 1});")
        for i, b in enumerate(data):
            ptmp = self.fresh_temp("p")
            pre += lines(
                f"let {ptmp}: unsigned char* = int_to_ptr({tmp} + {i});",
                f"*{ptmp} = {b};")
        return E(tmp, ("ptr", CHAR), pre, True)

    def expr_ident(self, node):
        name = node["name"]
        sym = self.lookup(name)
        if sym is not None:
            if sym.storage == "addr":
                place = Place("addr", sym.nix_name, sym.type, [], False,
                              sym, const=sym.const,
                              const_name=sym.c_name)
            else:
                place = Place("value", sym.nix_name, sym.type, [],
                              False, sym, const=sym.const,
                              const_name=sym.c_name)
            return self.load_place(place, node)
        if name in self.parser.enumerators:
            value, _ = self.parser.enumerators[name]
            Nox = self.enum_nix_name(name)
            return E(Nox, INT, [], False, const=value)
        if name in ("true", "false"):
            return E(name, BOOL, [], False, const=1 if name == "true"
                     else 0)
        if name in ("stdin", "stdout", "stderr"):
            raise Unsupported(node["line"], node["col"],
                              f"{name} as a value is not in the subset "
                              "(only as a fprintf/fputs/fputc stream)")
        if name in self.functions:
            raise Unsupported(node["line"], node["col"],
                              f"function '{name}' used as a value "
                              "(function pointers are not in the subset)")
        raise Unsupported(node["line"], node["col"],
                          f"undeclared identifier '{name}'")

    def enum_nix_name(self, name):
        return getattr(self, "_enum_names", {}).get(name, name)

    def emit_place(self, node):
        k = node["kind"]
        if k == "ident":
            sym = self.lookup(node["name"])
            if sym is None:
                raise Unsupported(node["line"], node["col"],
                                  f"'{node['name']}' is not an lvalue")
            if sym.storage == "addr":
                return Place("addr", sym.nix_name, sym.type, [], False,
                             sym, const=sym.const,
                             const_name=sym.c_name)
            return Place("value", sym.nix_name, sym.type, [], False,
                         sym, const=sym.const, const_name=sym.c_name)
        if k == "deref":
            inner = node["operand"]
            if inner["kind"] == "addr":
                return self.emit_place(inner["operand"])
            ptr = self.emit_expr(inner)
            if ptr.type[0] != "ptr":
                raise Unsupported(node["line"], node["col"],
                                  "dereference of a non-pointer")
            if ptr.type[1][0] == "func":
                raise Unsupported(node["line"], node["col"],
                                  "function pointers are not in the subset")
            # direct store through a pointer-to-const variable
            pointee_const = False
            pointee_name = None
            if inner["kind"] == "ident":
                psym = self.lookup(inner["name"])
                if psym is not None and psym.pointee_const:
                    pointee_const = True
                    pointee_name = psym.c_name
            return Place("addr", ptr.code, ptr.type[1], ptr.prelude,
                         ptr.unsafe, const=pointee_const,
                         const_name=pointee_name)
        if k == "subscript":
            return self.subscript_place(node)
        if k == "member":
            return self.member_place(node)
        if k == "compound_literal":
            e = self.expr_compound_literal(node)
            return e.place
        raise Unsupported(node["line"], node["col"],
                          "expression is not an lvalue in the subset")

    def subscript_place(self, node):
        base_node, index_node = node["base"], node["index"]
        # i[a] form
        base = self.emit_expr(base_node)
        if base.type[0] not in ("array", "ptr", "vla"):
            # maybe index is the pointer
            idx = self.emit_expr(index_node)
            if idx.type[0] in ("array", "ptr"):
                base, index_node, base_node = idx, base_node, index_node
            else:
                raise Unsupported(node["line"], node["col"],
                                  "subscript of a non-array/non-pointer")
        elem = base.type[1]
        # element const: a const array's elements, or a direct
        # subscript of a pointer-to-const variable.  A const pointer
        # (`char * const p`) still has mutable elements.
        elem_const = False
        elem_const_name = None
        if base.type[0] in ("array", "vla"):
            if base.place is not None and base.place.const:
                elem_const = True
                elem_const_name = base.place.const_name
        elif base_node["kind"] == "ident":
            psym = self.lookup(base_node["name"])
            if psym is not None and psym.pointee_const:
                elem_const = True
                elem_const_name = psym.c_name
        index = self.emit_expr(index_node)
        pre = base.prelude + index.prelude
        unsafe = base.unsafe or index.unsafe
        if base.place is not None and base.place.kind == "value" \
                and base.type[0] == "array":
            if is_integer(index.type):
                return Place("value",
                             f"{base.place.code}[{index.code}]",
                             elem, pre, unsafe, const=elem_const,
                             const_name=elem_const_name)
            idx = self.convert(index, LONG, node)
            pre = base.prelude + idx.prelude
            return Place("value", f"{base.place.code}[{idx.code}]",
                         elem, pre, unsafe, const=elem_const,
                         const_name=elem_const_name)
        # address form
        if base.type[0] in ("array", "vla"):
            base_addr = self.decay_array(base, node)
            pre = base_addr.prelude + index.prelude
            unsafe = unsafe or base_addr.unsafe
            base_code = base_addr.code
        else:
            base_code = base.code
        addr_code = self.scaled_offset(base_code, index, elem, node)
        pre = pre + index.prelude if False else pre
        self.unsafe_site(node, "pointer subscript",
                         f"subscript through {c_type_name(base.type)}")
        self.site(self.pointer_arithmetic, node, "subscript",
                  f"element size {self.sizeof(elem, node)}")
        return Place("addr", addr_code, elem, pre, True,
                     const=elem_const, const_name=elem_const_name)

    def scaled_offset(self, base_code, index, elem, node, sign=1):
        size = self.sizeof(elem, node)
        if index.const is not None and isinstance(index.const, int):
            off = index.const * size * sign
            if off == 0:
                return base_code
            if off > 0:
                return f"({base_code} + {off})"
            return f"({base_code} - {-off})"
        idx = self.convert(index, LONG, node)
        bits = self.convert(idx, ULONG, node)
        # merge preludes into index.prelude by caller convention:
        index.prelude = bits.prelude
        index.unsafe = bits.unsafe
        if size == 1:
            scaled = bits.code
        else:
            scaled = f"wrapping_mul({bits.code}, {size})"
        op = "wrapping_add" if sign > 0 else "wrapping_sub"
        return f"{op}({base_code}, {scaled})"

    def member_place(self, node):
        base_node = node["base"]
        field = node["field"]
        if node["arrow"]:
            ptr = self.emit_expr(base_node)
            if ptr.type[0] != "ptr" or ptr.type[1][0] not in (
                    "struct", "union"):
                raise Unsupported(node["line"], node["col"],
                                  "-> applied to a non-struct pointer")
            stype = ptr.type[1]
            info = self.struct_info(stype, node)
            ftype = self.field_type(info, field, node)
            off = info.offsets[field]
            self.unsafe_site(node, "pointer member access",
                             f"{field} through {c_type_name(ptr.type)}")
            addr = f"({ptr.code} + {off})" if off else ptr.code
            # const field, or direct -> through a pointer-to-const
            # variable (`const struct Node *cur`); a const pointer
            # (`struct Node * const cur`) has mutable fields
            field_const = info.field_const.get(field, False)
            const_name = field if field_const else None
            if base_node["kind"] == "ident":
                psym = self.lookup(base_node["name"])
                if psym is not None and psym.pointee_const:
                    field_const = True
                    const_name = psym.c_name
            return Place("addr", addr, ftype, ptr.prelude, True,
                         const=field_const, const_name=const_name)
        # direct member
        base_place = None
        try:
            base_place = self.emit_place(base_node)
        except Unsupported:
            base_place = None
        if base_place is not None and base_place.type[0] in (
                "struct", "union"):
            info = self.struct_info(base_place.type, node)
            ftype = self.field_type(info, field, node)
            # const field, or a field of a const struct object
            field_const = info.field_const.get(field, False) \
                or base_place.const
            const_name = field if info.field_const.get(field, False) \
                else base_place.const_name
            if base_place.kind == "value":
                return Place("value",
                             f"{base_place.code}."
                             f"{self.field_nix_name(info, field)}",
                             ftype, base_place.prelude,
                             base_place.unsafe, const=field_const,
                             const_name=const_name)
            off = info.offsets[field]
            addr = f"({base_place.code} + {off})" if off \
                else base_place.code
            return Place("addr", addr, ftype, base_place.prelude,
                         base_place.unsafe, const=field_const,
                         const_name=const_name)
        # rvalue struct base: hoist a temp
        base = self.emit_expr(base_node)
        if base.type[0] not in ("struct", "union"):
            raise Unsupported(node["line"], node["col"],
                              ". applied to a non-struct value")
        info = self.struct_info(base.type, node)
        ftype = self.field_type(info, field, node)
        field_const = info.field_const.get(field, False)
        if self.is_representable_struct(base.type):
            tmp = self.fresh_temp("s")
            pre = base.prelude + lines(
                f"let {tmp}: {info.nix_name} = {base.code};")
            return Place("value",
                         f"{tmp}.{self.field_nix_name(info, field)}",
                         ftype, pre, base.unsafe, const=field_const,
                         const_name=field if field_const else None)
        off = info.offsets[field]
        addr = f"({base.code} + {off})" if off else base.code
        return Place("addr", addr, ftype, base.prelude, base.unsafe,
                     const=field_const,
                     const_name=field if field_const else None)
