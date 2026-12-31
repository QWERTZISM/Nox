"""c2nix_pkg: emitter: expression emission.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .common import Unsupported
from .emitter_core import E, Place, indent_lines, lines, wrap_unsafe
from .libc import LIBC_SIGNATURES
from .semantics import alignof_type, truncate_int
from .types import (BOOL, CHAR, DOUBLE, INT, PTRDIFF, SIZE_T, ULONG,
                    VOID, c_type_name, is_float, is_scalar, node,
                    promote, usual_arith)


class EmitterExprMixin:
    def field_type(self, info, field, node):
        for fname, ftype, _ in info.fields:
            if fname == field:
                return ftype
        raise Unsupported(node["line"], node["col"],
                          f"struct {info.name} has no member '{field}'")

    def field_nix_name(self, info, field):
        return getattr(info, "field_nix", {}).get(field, field) \
            if hasattr(info, "field_nix") else field

    def expr_member(self, node):
        place = self.member_place(node)
        return self.load_place(place, node)

    def expr_subscript(self, node):
        place = self.subscript_place(node)
        return self.load_place(place, node)

    def expr_deref(self, node):
        place = self.emit_place(node)
        if place.type[0] == "array":
            # *array_ptr decays
            return E(place.code, place.type, place.prelude, place.unsafe,
                     place=place)
        return self.load_place(place, node)

    def expr_addr(self, node):
        inner = node["operand"]
        if inner["kind"] == "deref":
            return self.emit_expr(inner["operand"])
        if inner["kind"] == "subscript":
            place = self.subscript_place(inner)
            if place.kind == "addr":
                self.unsafe_site(node, "address-of",
                                 "address of subscript element")
                return E(place.code, ("ptr", place.type), place.prelude,
                         place.unsafe)
            return self.address_of_place(place, node)
        place = self.emit_place(inner)
        return self.address_of_place(place, node)

    def expr_cast(self, node):
        target = node["type"]
        if target[0] in ("struct", "union", "array"):
            raise Unsupported(node["line"], node["col"],
                              f"cast to {c_type_name(target)} is not "
                              "in the subset")
        operand = self.emit_expr(node["operand"])
        if target[0] == "void":
            return E(operand.code, VOID, operand.prelude, operand.unsafe)
        return self.convert(operand, target, node, "cast")

    def expr_sizeof_type(self, node):
        size = self.sizeof(node["type"], node)
        return E(str(size), SIZE_T, [], False, const=size)

    def expr_alignof_type(self, node):
        a = alignof_type(node["type"], self.parser)
        if a is None:
            raise Unsupported(node["line"], node["col"],
                              "alignof incomplete type")
        return E(str(a), SIZE_T, [], False, const=a)

    def expr_sizeof_expr(self, node):
        t = self.infer_type(node["operand"])
        if t[0] == "vla":
            # runtime size: element count was stored at declaration;
            # approximate with the size expression re-evaluated
            raise Unsupported(node["line"], node["col"],
                              "sizeof a VLA is not in the subset")
        size = self.sizeof(t, node)
        return E(str(size), SIZE_T, [], False, const=size)

    def expr_alignof_expr(self, node):
        t = self.infer_type(node["operand"])
        a = alignof_type(t, self.parser)
        return E(str(a), SIZE_T, [], False, const=a)

    def expr_offsetof(self, node):
        info = self.struct_info(node["type"], node)
        if node["field"] not in info.offsets:
            raise Unsupported(node["line"], node["col"],
                              f"offsetof: no field '{node['field']}'")
        off = info.offsets[node["field"]]
        return E(str(off), SIZE_T, [], False, const=off)

    def infer_type(self, node):
        k = node["kind"]
        if k == "ident":
            sym = self.lookup(node["name"])
            if sym is not None:
                return sym.type
            if node["name"] in self.parser.enumerators:
                return INT
            raise Unsupported(node["line"], node["col"],
                              f"undeclared identifier '{node['name']}'")
        if k in ("int_lit", "float_lit"):
            return node["type"]
        if k == "char_lit":
            return INT
        if k == "string_lit":
            return ("array", CHAR, len(node["data"]) + 1)
        if k == "member":
            bt = self.infer_type(node["base"])
            if node["arrow"]:
                bt = bt[1]
            info = self.struct_info(bt, node)
            return self.field_type(info, node["field"], node)
        if k == "subscript":
            bt = self.infer_type(node["base"])
            if bt[0] in ("array", "ptr", "vla"):
                return bt[1]
            it = self.infer_type(node["index"])
            return it[1]
        if k == "deref":
            return self.infer_type(node["operand"])[1]
        if k == "addr":
            return ("ptr", self.infer_type(node["operand"]))
        if k == "cast":
            return node["type"]
        if k == "call":
            if node["func"]["kind"] == "ident":
                name = node["func"]["name"]
                if name in self.functions:
                    return self.functions[name]["type"][1]
                if name in LIBC_SIGNATURES:
                    return LIBC_SIGNATURES[name][0]
            raise Unsupported(node["line"], node["col"],
                              "cannot determine type for sizeof")
        if k == "binary":
            lt = self.infer_type(node["left"])
            rt = self.infer_type(node["right"])
            if node["op"] in ("==", "!=", "<", ">", "<=", ">=",
                              "&&", "||"):
                return BOOL
            if lt[0] == "ptr" and rt[0] == "ptr":
                return PTRDIFF
            if lt[0] == "ptr":
                return lt
            if rt[0] == "ptr":
                return rt
            return usual_arith(lt, rt)
        if k in ("neg", "pos", "bitnot"):
            return promote(self.infer_type(node["operand"]))
        if k == "not":
            return BOOL
        if k in ("preinc", "postinc"):
            return self.infer_type(node["operand"])
        if k == "assign":
            return self.infer_type(node["left"])
        if k == "ternary":
            return usual_arith(self.infer_type(node["then"]),
                               self.infer_type(node["els"]))
        if k == "comma":
            return self.infer_type(node["right"])
        if k in ("sizeof_type", "sizeof_expr", "alignof_type",
                 "alignof_expr"):
            return SIZE_T
        if k == "compound_literal":
            return node["type"]
        raise Unsupported(node["line"], node["col"],
                          "cannot determine type for sizeof")

    def expr_neg(self, node):
        operand = self.emit_expr(node["operand"])
        if operand.const is not None and isinstance(operand.const, int):
            t = promote(operand.type)
            v = truncate_int(-operand.const, t) if t[0] == "int" \
                else -operand.const
            folded = E(self.int_literal_code(v, t), t, operand.prelude,
                       operand.unsafe, const=v)
            if t[0] == "int" and not t[2]:
                folded = E(self.cast_int_code(folded, t), t,
                           operand.prelude, operand.unsafe, const=v)
            return folded
        t = promote(operand.type)
        operand = self.convert(operand, t, node)
        if is_float(t):
            return E(f"(-{operand.code})", t, operand.prelude,
                     operand.unsafe)
        if not t[2]:
            return E(f"wrapping_neg({self.cast_int_code(operand, t)})",
                     t, operand.prelude, operand.unsafe)
        self.ub_risk(node, "signed negation",
                     "negating INT_MIN is UB in C and traps in Nox")
        return E(f"(-{operand.code})", t, operand.prelude,
                 operand.unsafe)

    def expr_pos(self, node):
        operand = self.emit_expr(node["operand"])
        return self.convert(operand, promote(operand.type), node)

    def expr_not(self, node):
        operand = self.emit_expr(node["operand"])
        b = self.convert(operand, BOOL, node)
        return E(f"(!{b.code})", BOOL, b.prelude, b.unsafe)

    def expr_bitnot(self, node):
        operand = self.emit_expr(node["operand"])
        t = promote(operand.type)
        operand = self.convert(operand, t, node)
        if t[0] == "int":
            # ~0u must be 4294967295, not the signed ~0 == -1
            return E(f"(~{self.cast_int_code(operand, t)})", t,
                     operand.prelude, operand.unsafe)
        return E(f"(~{operand.code})", t, operand.prelude,
                 operand.unsafe)

    def expr_preinc(self, node):
        return self.inc_dec(node, prefix=True)

    def expr_postinc(self, node):
        return self.inc_dec(node, prefix=False)

    def inc_dec(self, node, prefix):
        place = self.emit_place(node["operand"])
        if place.const:
            raise Unsupported(node["line"], node["col"],
                              f"assignment to const "
                              f"'{place.const_name}'")
        delta = 1 if node["op"] == "++" else -1
        old = self.load_place(place, node)
        pre = list(old.prelude)
        unsafe = old.unsafe
        t = place.type
        if t[0] == "ptr":
            size = self.sizeof(t[1], node)
            self.unsafe_site(node, "pointer arithmetic",
                             f"{node['op']} on {c_type_name(t)}")
            self.site(self.pointer_arithmetic, node, node["op"],
                      f"element size {size}")
            op = "wrapping_add" if delta > 0 else "wrapping_sub"
            new_code = f"{op}({old.code}, {size})"
            new = E(new_code, t, [], unsafe)
        elif is_float(t):
            new = E(f"({old.code} {'+' if delta > 0 else '-'} 1.0)", t,
                    [], unsafe)
        elif t[0] == "bool":
            raise Unsupported(node["line"], node["col"],
                              "++ on _Bool is not in the subset")
        else:
            # compute in promoted type, convert back (wraps for
            # unsigned narrow types, traps for signed overflow)
            pt = promote(t)
            wide = self.convert(E(old.code, t, [], unsafe), pt, node)
            if pt[2]:
                self.ub_risk(node, "signed increment",
                             "signed ++ overflow is UB in C and traps "
                             "in Nox")
                expr = E(f"({wide.code} {'+' if delta > 0 else '-'} 1)",
                         pt, [], unsafe)
            else:
                fn = "wrapping_add" if delta > 0 else "wrapping_sub"
                expr = E(f"{fn}({wide.code}, 1)", pt, [], unsafe)
            new = self.convert(expr, t, node)
            pre.extend(new.prelude)
            unsafe = unsafe or new.unsafe
        tmp_new = self.fresh_temp("t")
        nix_t = self.nix_type_of(t, "value")
        pre.append((0, f"let {tmp_new}: {nix_t} = {new.code};"))
        store = self.store_place(
            Place(place.kind, place.code, t, [], unsafe),
            E(tmp_new, t, [], unsafe), node)
        # store_place wraps unsafe itself; unwrap one level to merge
        pre.extend(store)
        if prefix:
            return E(tmp_new, t, pre, unsafe)
        tmp_old = self.fresh_temp("t")
        # old value must be captured before the store
        merged = (list(old.prelude)
                  + [(0, f"let {tmp_old}: {nix_t} = {old.code};")]
                  + pre[len(old.prelude):])
        return E(tmp_old, t, merged, unsafe)

    def expr_comma(self, node):
        left_lines = self.emit_expr_statement(node["left"])
        right = self.emit_expr(node["right"])
        return E(right.code, right.type, left_lines + right.prelude,
                 right.unsafe, place=right.place, const=right.const)

    def expr_ternary(self, node):
        cond = self.convert(self.emit_expr(node["cond"]), BOOL, node)
        then = self.emit_expr(node["then"])
        els = self.emit_expr(node["els"])
        # common type
        if then.type[0] == "void" or els.type[0] == "void":
            pre = list(cond.prelude)
            then_lines = then.prelude + (
                lines(f"{then.code};") if then.type[0] == "void"
                and then.code else [])
            els_lines = els.prelude + (
                lines(f"{els.code};") if els.type[0] == "void"
                and els.code else [])
            pre += lines(f"if {cond.code} {{")
            pre += indent_lines(then_lines)
            pre += lines("} else {")
            pre += indent_lines(els_lines)
            pre += lines("}")
            return E("", VOID, pre, cond.unsafe or then.unsafe
                     or els.unsafe)
        if then.type[0] in ("struct", "union") or \
                els.type[0] in ("struct", "union"):
            if then.type != els.type:
                raise Unsupported(node["line"], node["col"],
                                  "ternary with mismatched struct types")
            t = then.type
        elif then.type[0] == "ptr" or els.type[0] == "ptr" or \
                then.type[0] == "array" or els.type[0] == "array":
            # pointer ternary (NULL / array decay allowed)
            t = then.type if then.type[0] == "ptr" else els.type
            if t[0] == "array":
                t = ("ptr", t[1])
            then = self.convert(then, t, node)
            els = self.convert(els, t, node)
        else:
            t = usual_arith(then.type, els.type)
            then = self.convert(then, t, node)
            els = self.convert(els, t, node)
        tmp = self.fresh_temp("t")
        nix_t = self.nix_type_of(t, "value" if is_scalar(t) or
                                 self.is_representable_struct(t)
                                 else "addr")
        pre = list(cond.prelude)
        pre.append((0, f"let {tmp}: {nix_t} = {self.zero_code(t) if is_scalar(t) or self.is_representable_struct(t) else '0'};"))
        pre.append((0, f"if {cond.code} {{"))
        pre += indent_lines(then.prelude + lines(f"{tmp} = {then.code};"))
        pre.append((0, "} else {"))
        pre += indent_lines(els.prelude + lines(f"{tmp} = {els.code};"))
        pre.append((0, "}"))
        return E(tmp, t, pre, cond.unsafe or then.unsafe or els.unsafe)

    def expr_assign(self, node):
        ls, result = self.assign_lines(node, want_result=True)
        return E(result.code, result.type, ls, result.unsafe)

    def assign_lines(self, node, want_result):
        place = self.emit_place(node["left"])
        t = place.type
        if place.const:
            raise Unsupported(node["line"], node["col"],
                              f"assignment to const "
                              f"'{place.const_name}'")
        op = node["op"]
        right = self.emit_expr(node["right"])
        unsafe = place.unsafe or right.unsafe
        if op == "=":
            value = self.convert_for_assign(right, t, node)
            unsafe = unsafe or value.unsafe
            pre = list(place.prelude) + list(value.prelude)
        else:
            # compound assignment: load, operate, convert back
            old = self.load_place(
                Place(place.kind, place.code, t, [], unsafe), node)
            unsafe = unsafe or old.unsafe
            binop = op[:-1]
            fake = dict(node)
            fake["op"] = binop
            combined = self.binary_op(fake, old, right)
            unsafe = unsafe or combined.unsafe
            value = self.convert_for_assign(combined, t, node)
            unsafe = unsafe or value.unsafe
            pre = list(place.prelude) + list(value.prelude)
        if want_result and is_scalar(t):
            tmp = self.fresh_temp("t")
            store = self.store_place(
                Place(place.kind, place.code, t, [], unsafe),
                E(tmp, t, [], unsafe), node)
            inner = pre + lines(
                f"{tmp} = {value.code};") + store
            ls = lines(f"let {tmp}: {self.nix_type_of(t)} = "
                       f"{self.zero_code(t)};")
            ls += wrap_unsafe(inner) if unsafe else inner
            return ls, E(tmp, t, [], unsafe)
        store = self.store_place(
            Place(place.kind, place.code, t, [], unsafe),
            E(value.code, t, [], unsafe,
              place=value.place), node)
        ls = pre + store
        if unsafe:
            # store_place may already have wrapped its own lines;
            # wrapping again is harmless (nested unsafe is legal)
            ls = wrap_unsafe(ls)
        return ls, E(value.code, t, [], unsafe)

    def convert_for_assign(self, value, target, node):
        if target[0] in ("struct", "union"):
            if value.type != target:
                raise Unsupported(node["line"], node["col"],
                                  f"cannot assign {c_type_name(value.type)}"
                                  f" to {c_type_name(target)}")
            return value
        if target[0] == "array":
            raise Unsupported(node["line"], node["col"],
                              "assignment to an array is not valid C")
        return self.convert(value, target, node, "assignment")

    def expr_binary(self, node):
        op = node["op"]
        if op in ("&&", "||"):
            return self.logical_op(node)
        left = self.emit_expr(node["left"])
        right = self.emit_expr(node["right"])
        return self.binary_op(node, left, right)

    def logical_op(self, node):
        op = node["op"]
        left = self.convert(self.emit_expr(node["left"]), BOOL, node)
        right_raw = self.emit_expr(node["right"])
        right = self.convert(right_raw, BOOL, node)
        if not right.prelude and not right.unsafe:
            return E(f"({left.code} {op} {right.code})", BOOL,
                     left.prelude, left.unsafe)
        # RHS has hoisted work: guard it for short-circuit semantics
        tmp = self.fresh_temp("t")
        pre = list(left.prelude)
        pre.append((0, f"let {tmp}: bool = {left.code};"))
        guard = tmp if op == "&&" else f"!{tmp}"
        pre.append((0, f"if {guard} {{"))
        pre += indent_lines(right.prelude +
                            lines(f"{tmp} = {right.code};"))
        pre.append((0, "}"))
        return E(tmp, BOOL, pre, left.unsafe or right.unsafe)

    def binary_op(self, node, left, right):
        op = node["op"]
        pre = left.prelude + right.prelude
        unsafe = left.unsafe or right.unsafe
        lt, rt = left.type, right.type
        # pointer arithmetic / comparison
        if lt[0] in ("array", "vla"):
            left = self.decay_array(left, node)
            lt = left.type
            pre = left.prelude + right.prelude
            unsafe = unsafe or left.unsafe
        if rt[0] in ("array", "vla"):
            right = self.decay_array(right, node)
            rt = right.type
            pre = left.prelude + right.prelude
            unsafe = unsafe or right.unsafe
        if lt[0] == "ptr" or rt[0] == "ptr":
            return self.pointer_binary(node, left, right, pre, unsafe)
        if lt[0] in ("struct", "union") or rt[0] in ("struct", "union"):
            raise Unsupported(node["line"], node["col"],
                              "binary operator on a struct value is "
                              "not valid C")
        if op in ("<<", ">>"):
            t = promote(lt)
            l = self.convert(left, t, node)
            r = self.convert(right, t, node)
            pre = l.prelude + r.prelude
            self.ub_risk(node, "shift count",
                         "shift count outside [0, width) is UB in C; "
                         "wrapping shift masks the count")
            fn = "wrapping_shl" if op == "<<" else "wrapping_shr"
            if t[0] == "int":
                # typed operands: 1u << 31 and 255u << 28 wrap in
                # 32 bits, not in a signed 64-bit literal type
                return E(f"{fn}({self.cast_int_code(l, t)}, "
                         f"{self.cast_int_code(r, t)})", t, pre, unsafe)
            return E(f"{fn}({l.code}, {r.code})", t, pre, unsafe)
        t = usual_arith(lt, rt)
        l = self.convert(left, t, node)
        r = self.convert(right, t, node)
        pre = l.prelude + r.prelude
        unsafe = unsafe or l.unsafe or r.unsafe
        # Unsigned operands are cast to the common type so the
        # operation stays unsigned even when both sides are bare
        # literals (wrapping_sub(0, 1) alone is signed -1 in Nox;
        # wrapping_sub((unsigned int)(0), (unsigned int)(1)) is
        # 4294967295).  This covers wrapping arithmetic, unsigned
        # comparison, bitwise ops and unsigned division alike.
        if t[0] == "int" and not t[2]:
            lcode = self.cast_int_code(l, t)
            rcode = self.cast_int_code(r, t)
        else:
            lcode, rcode = l.code, r.code
        if op in ("==", "!=", "<", ">", "<=", ">="):
            return E(f"({lcode} {op} {rcode})", BOOL, pre, unsafe)
        if op in ("&", "|", "^"):
            if is_float(t):
                raise Unsupported(node["line"], node["col"],
                                  "bitwise operator on a float")
            return E(f"({lcode} {op} {rcode})", t, pre, unsafe)
        if op in ("+", "-", "*"):
            if is_float(t):
                return E(f"({l.code} {op} {r.code})", t, pre, unsafe)
            if not t[2]:
                fn = {"+" : "wrapping_add", "-": "wrapping_sub",
                      "*": "wrapping_mul"}[op]
                return E(f"{fn}({lcode}, {rcode})", t, pre, unsafe)
            self.ub_risk(node, "signed overflow",
                         f"signed {op} overflow is UB in C and traps "
                         "(exit 101) in Nox")
            self.divergence(node, "checked arithmetic",
                            f"signed {op} stays checked; C would have "
                            "undefined behaviour on overflow")
            return E(f"({l.code} {op} {r.code})", t, pre, unsafe)
        if op in ("/", "%"):
            if is_float(t):
                if op == "/":
                    return E(f"({l.code} / {r.code})", t, pre, unsafe)
                self.use_extern("fmod",
                                "extern function fmod(x: double, "
                                "y: double): double;")
                dl = self.convert(l, DOUBLE, node)
                dr = self.convert(r, DOUBLE, node)
                code = f"fmod({dl.code}, {dr.code})"
                res = E(code, DOUBLE, dl.prelude + dr.prelude, True)
                return self.convert(res, t, node)
            self.ub_risk(node, "division",
                         "division by zero (and INT_MIN / -1) is UB "
                         "in C and traps in Nox")
            return E(f"({lcode} {op} {rcode})", t, pre, unsafe)
        raise Unsupported(node["line"], node["col"],
                          f"operator {op} is not in the subset")

    def pointer_binary(self, node, left, right, pre, unsafe):
        op = node["op"]
        lt, rt = left.type, right.type
        if op in ("==", "!=", "<", ">", "<=", ">="):
            # NULL comparisons and address comparisons
            l = left if lt[0] == "ptr" else self.convert(left, ULONG, node)
            r = right if rt[0] == "ptr" else self.convert(right, ULONG,
                                                           node)
            return E(f"({l.code} {op} {r.code})", BOOL,
                     l.prelude + r.prelude, unsafe or l.unsafe or r.unsafe)
        if op in ("+", "-") and lt[0] == "ptr" and rt[0] != "ptr":
            elem = lt[1]
            size = self.sizeof(elem, node) if elem[0] != "void" else 1
            self.unsafe_site(node, "pointer arithmetic",
                             f"{c_type_name(lt)} {op} integer")
            self.site(self.pointer_arithmetic, node, op,
                      f"element size {size}")
            addr = self.scaled_offset(left.code, right, elem, node,
                                      sign=1 if op == "+" else -1)
            return E(addr, lt, left.prelude + right.prelude, unsafe)
        if op == "+" and rt[0] == "ptr" and lt[0] != "ptr":
            elem = rt[1]
            self.unsafe_site(node, "pointer arithmetic",
                             f"integer + {c_type_name(rt)}")
            self.site(self.pointer_arithmetic, node, op,
                      f"element size {self.sizeof(elem, node)}")
            addr = self.scaled_offset(right.code, left, elem, node)
            return E(addr, rt, left.prelude + right.prelude, unsafe)
        if op == "-" and lt[0] == "ptr" and rt[0] == "ptr":
            elem = lt[1]
            size = self.sizeof(elem, node) if elem[0] != "void" else 1
            self.unsafe_site(node, "pointer difference",
                             f"{c_type_name(lt)} - {c_type_name(rt)}")
            self.site(self.pointer_arithmetic, node, "difference",
                      f"element size {size}")
            diff = (f"({self.use_helper('u64_to_i64')}"
                    f"(wrapping_sub({left.code}, {right.code}))"
                    f" / {size})")
            return E(diff, PTRDIFF, pre, unsafe)
        raise Unsupported(node["line"], node["col"],
                          f"operator {op} on pointers is not in the "
                          "subset")

    def expr_compound_literal(self, node):
        t = node["type"]
        tmp = self.fresh_temp("cl")
        # declare a temp of type t and initialize it; reuse decl logic
        decl = {"kind": "decl", "line": node["line"], "col": node["col"],
                "name": tmp, "type": t, "init": node["init"],
                "static": False, "const": False, "extern": False,
                "_compound": True}
        ls, sym = self.decl_lines(decl, is_global=False,
                                  forced_name=tmp)
        if sym.storage == "addr":
            place = Place("addr", tmp, t, ls, True)
        else:
            place = Place("value", tmp, t, ls, False)
        return self.load_place(place, node)
