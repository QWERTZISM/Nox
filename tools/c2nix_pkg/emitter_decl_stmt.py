"""c2nix_pkg: emitter: declarations, initializers, statements, switch.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .common import Unsupported
from .emitter_core import (E, Place, Sym, indent_lines, lines,
                           strip_outer_parens, wrap_unsafe)
from .semantics import const_eval, const_eval_int, truncate_int
from .types import (BOOL, ULONG, c_type_name, is_float, is_integer,
                    is_scalar, node, promote, type_name)


class EmitterDeclStmtMixin:
    # -- declarations -----------------------------------------------------------
    def decl_lines(self, decl, is_global=False, forced_name=None):
        """Emit a variable declaration. Returns (lines, sym). For
        globals, lines are the static-let declarations and any setup
        statements are appended to self.init_lines."""
        t = decl["type"]
        name = forced_name or decl["name"]
        init = decl.get("init")
        if decl.get("extern"):
            raise Unsupported(decl["line"], decl["col"],
                              f"extern variable '{name}' is not in "
                              "the subset")
        # array with unknown size: infer from initializer
        if t[0] == "array" and t[2] is None:
            size = self.infer_array_size(t, init, decl)
            t = ("array", t[1], size)
        is_vla = t[0] == "vla"
        if is_vla or (decl.get("static") and not is_global
                      and not is_scalar(t)):
            # Nox static let only holds scalars/strings
            storage = "addr"
        else:
            storage = self.storage_for(t, is_global=is_global)
        if is_global:
            sym = self.globals.get(name)
            if sym is None:
                taken = set(self.user_names) | {
                    s.nix_name for s in self.globals.values()}
                nix_name = forced_name or self.nix_ident(name, taken)
                sym = Sym(name, nix_name, t, storage,
                          decl.get("const"), is_global=True,
                          pointee_const=decl.get("pointee_const",
                                                 False))
                self.globals[name] = sym
                self.scopes[0][name] = sym
            return self.global_decl_lines(decl, sym, t, init), sym
        # local (Nox blocks are inlined, so shadowed names must be
        # renamed uniquely across all active scopes)
        taken = self.active_names()
        nix_name = forced_name or self.nix_ident(name, taken)
        self.function_names.add(nix_name)
        sym = Sym(name, nix_name, t, storage, decl.get("const"),
                  pointee_const=decl.get("pointee_const", False))
        self.scopes[-1][name] = sym
        if decl.get("static"):
            return self.static_local_lines(decl, sym, t, init), sym
        return self.local_decl_lines(decl, sym, t, init), sym

    def infer_array_size(self, t, init, decl):
        if init is None:
            raise Unsupported(decl["line"], decl["col"],
                              "array with unknown size and no "
                              "initializer is not in the subset")
        if init["kind"] == "string_lit" and t[1][0] == "int" \
                and t[1][1] == 8:
            return len(init["data"]) + 1
        if init["kind"] == "init_list":
            size = 0
            pos = 0
            for designator, _ in init["items"]:
                if designator and designator[0] == "index":
                    pos = const_eval_int(designator[1], self.parser)
                    if pos is None:
                        raise Unsupported(decl["line"], decl["col"],
                                          "array designator must be "
                                          "constant")
                size = max(size, pos + 1)
                pos += 1
            return size
        raise Unsupported(decl["line"], decl["col"],
                          "cannot infer array size from initializer")

    def global_decl_lines(self, decl, sym, t, init):
        nix_t = self.nix_type_of(t, sym.storage)
        if sym.storage == "addr":
            self.needs_init = True
            self.init_lines += lines(
                f"{sym.nix_name} = {self.use_helper('calloc')}"
                f"(1, {self.sizeof(t, decl)});")
            if init is not None:
                place = Place("addr", sym.nix_name, t, [], True)
                self.init_lines += self.init_assign_lines(place, init,
                                                          decl)
            return lines(
                f"// global {c_type_name(t)} {sym.c_name}: "
                "malloc-backed storage (UNSAFE)",
                f"static let {sym.nix_name}: unsigned long long = 0;")
        # scalar global
        if init is None:
            return lines(f"static let {sym.nix_name}: {nix_t} = "
                         f"{self.zero_code(t)};")
        const = const_eval(init, self.parser)
        if const is not None and is_scalar(t) and t[0] != "ptr":
            if t[0] == "bool":
                code = "true" if const else "false"
            elif t[0] == "float":
                code = self.float_literal_code(float(const), t)
            elif t[0] == "enum":
                code = str(int(const))
            else:
                code = self.int_literal_code(
                    truncate_int(int(const), t), t)
            return lines(f"static let {sym.nix_name}: {nix_t} = {code};")
        # non-literal initializer: set up in init function
        self.needs_init = True
        value = self.emit_expr(init)
        value = self.convert_for_assign(value, t, decl)
        ls = value.prelude + lines(f"{sym.nix_name} = {value.code};")
        if value.unsafe:
            ls = wrap_unsafe(ls)
        self.init_lines += ls
        return lines(f"static let {sym.nix_name}: {nix_t} = "
                     f"{self.zero_code(t)};")

    def static_local_lines(self, decl, sym, t, init):
        if sym.storage == "addr":
            flag = sym.nix_name + "_c2nix_init"
            ls = lines(
                f"static let {sym.nix_name}: unsigned long long = 0;",
                f"static let {flag}: bool = false;",
                f"if !{flag} {{")
            body = lines(
                f"{sym.nix_name} = {self.use_helper('calloc')}"
                f"(1, {self.sizeof(t, decl)});")
            if init is not None:
                place = Place("addr", sym.nix_name, t, [], True)
                body += self.init_assign_lines(place, init, decl)
            body += lines(f"{flag} = true;")
            ls += indent_lines(body)
            ls += lines("}")
            return ls
        const = const_eval(init, self.parser) if init else None
        if init is None or const is not None:
            if init is None:
                code = self.zero_code(t)
            elif t[0] == "bool":
                code = "true" if const else "false"
            elif t[0] == "float":
                code = self.float_literal_code(float(const), t)
            elif t[0] == "ptr":
                code = str(int(const))
            else:
                code = self.int_literal_code(
                    truncate_int(int(const), t)
                    if t[0] == "int" else int(const), t)
            return lines(f"static let {sym.nix_name}: "
                         f"{self.nix_type_of(t)} = {code};")
        flag = sym.nix_name + "_c2nix_init"
        value = self.convert_for_assign(self.emit_expr(init), t, decl)
        ls = lines(
            f"static let {sym.nix_name}: {self.nix_type_of(t)} = "
            f"{self.zero_code(t)};",
            f"static let {flag}: bool = false;",
            f"if !{flag} {{")
        body = value.prelude + lines(f"{sym.nix_name} = {value.code};",
                                     f"{flag} = true;")
        if value.unsafe:
            body = wrap_unsafe(body)
        ls += indent_lines(body)
        ls += lines("}")
        return ls

    def local_decl_lines(self, decl, sym, t, init):
        if t[0] == "vla":
            elem, size_expr = t[1], t[2]
            count = self.convert(self.emit_expr(size_expr), ULONG, decl)
            size = self.sizeof(elem, decl)
            self.unsafe_site(decl, "VLA",
                             f"variable-length array of "
                             f"{c_type_name(elem)}")
            ls = count.prelude + lines(
                f"let {sym.nix_name}: unsigned long long = "
                f"{self.use_helper('calloc')}(1, wrapping_mul("
                f"{count.code}, {size}));")
            if count.unsafe:
                ls = wrap_unsafe(ls)
            # record element type for subscript: sym.type stays vla
            return ls
        if sym.storage == "addr":
            self.unsafe_site(decl, "aggregate storage",
                             f"{c_type_name(t)} {sym.c_name} is "
                             "malloc-backed (UNSAFE)")
            ls = lines(
                f"let {sym.nix_name}: unsigned long long = "
                f"{self.use_helper('calloc')}(1, "
                f"{self.sizeof(t, decl)});")
            if init is not None:
                place = Place("addr", sym.nix_name, t, [], True)
                ls += self.init_assign_lines(place, init, decl)
            else:
                self.divergence(decl, "zero-initialization",
                                f"uninitialized {c_type_name(t)} "
                                f"{sym.c_name} is zero-filled; C "
                                "leaves it indeterminate")
            return ls
        # value storage
        nix_t = self.nix_type_of(t)
        if init is None:
            self.divergence(decl, "zero-initialization",
                            f"uninitialized {c_type_name(t)} "
                            f"{sym.c_name} is zero-initialized; C "
                            "leaves it indeterminate")
            return lines(f"let {sym.nix_name}: {nix_t} = "
                         f"{self.zero_code(t)};")
        if t[0] == "struct" and init["kind"] == "init_list":
            return self.struct_init_lines(sym, t, init, decl)
        if t[0] == "array":
            return self.array_init_lines(sym, t, init, decl)
        value = self.convert_for_assign(self.emit_expr(init), t, decl)
        if not value.prelude and not value.unsafe:
            return lines(f"let {sym.nix_name}: {nix_t} = {value.code};")
        # declare outside the unsafe block so the variable stays in
        # scope; hoisted work and the assignment go inside it
        ls = lines(f"let {sym.nix_name}: {nix_t} = "
                   f"{self.zero_code(t)};")
        inner = value.prelude + lines(f"{sym.nix_name} = {value.code};")
        ls += wrap_unsafe(inner) if value.unsafe else inner
        return ls

    def struct_init_lines(self, sym, t, init, decl):
        info = self.struct_info(t, decl)
        field_inits = self.map_struct_init(info, init, decl)
        # try direct construction when all field values are simple
        parts = []
        pre = []
        unsafe = False
        simple = True
        for fname, ftype, _ in info.fields:
            finit = field_inits.get(fname)
            if finit is None:
                parts.append(self.zero_code(ftype))
            elif finit["kind"] == "init_list":
                simple = False
                break
            else:
                fe = self.convert_for_assign(self.emit_expr(finit),
                                             ftype, decl)
                pre.extend(fe.prelude)
                unsafe = unsafe or fe.unsafe
                parts.append(fe.code)
        if simple:
            if not pre and not unsafe:
                return lines(
                    f"let {sym.nix_name}: {info.nix_name} = "
                    f"{info.nix_name}({', '.join(parts)});")
            ls = lines(f"let {sym.nix_name}: {info.nix_name} = "
                       f"{self.zero_code(t)};")
            inner = pre + lines(
                f"{sym.nix_name} = "
                f"{info.nix_name}({', '.join(parts)});")
            ls += wrap_unsafe(inner) if unsafe else inner
            return ls
        ls = lines(f"let {sym.nix_name}: {info.nix_name} = "
                   f"{self.zero_code(t)};")
        place = Place("value", sym.nix_name, t, [], False)
        ls += self.init_assign_lines(place, init, decl)
        return ls

    def map_struct_init(self, info, init, decl):
        """Map init_list items to field names (designators + order)."""
        result = {}
        pos = 0
        field_names = [f[0] for f in info.fields]
        for designator, item in init["items"]:
            if designator and designator[0] == "field":
                if designator[1] not in field_names:
                    raise Unsupported(decl["line"], decl["col"],
                                      f"no field '{designator[1]}' in "
                                      f"struct {info.name}")
                pos = field_names.index(designator[1])
            elif designator:
                raise Unsupported(decl["line"], decl["col"],
                                  "array designator in struct "
                                  "initializer")
            if pos >= len(field_names):
                raise Unsupported(decl["line"], decl["col"],
                                  "too many initializers for struct "
                                  f"{info.name}")
            result[field_names[pos]] = item
            pos += 1
        return result

    def array_init_lines(self, sym, t, init, decl):
        elem, size = t[1], t[2]
        nix_t = self.nix_type_of(t)
        if init["kind"] == "string_lit":
            data = list(init["data"])
            if len(data) < size:
                data.append(0)
            data = data[:size]
            while len(data) < size:
                data.append(0)
            codes = [str(truncate_int(b, elem)) for b in data]
            return lines(f"let {sym.nix_name}: {nix_t} = "
                         f"[{', '.join(codes)}];")
        if init["kind"] != "init_list":
            raise Unsupported(decl["line"], decl["col"],
                              "array initializer must be a brace list "
                              "or string literal")
        elem_inits = self.map_array_init(t, init, decl)
        parts = []
        elem_exprs = {}
        pre = []
        unsafe = False
        simple = True
        for i in range(size):
            einit = elem_inits.get(i)
            if einit is None:
                parts.append(self.zero_code(elem))
            elif einit["kind"] == "init_list":
                simple = False
                break
            else:
                ee = self.convert_for_assign(self.emit_expr(einit),
                                             elem, decl)
                elem_exprs[i] = ee
                pre.extend(ee.prelude)
                unsafe = unsafe or ee.unsafe
                parts.append(ee.code)
        if simple and not pre and not unsafe:
            while len(parts) > 1 and parts[-1] in ("0", "0.0",
                                                   "false"):
                parts.pop()
            return lines(f"let {sym.nix_name}: {nix_t} = "
                         f"[{', '.join(parts)}];")
        if simple:
            # fixed arrays cannot be assigned whole in Nox: store
            # elements individually
            ls = lines(f"let {sym.nix_name}: {nix_t} = "
                       f"{self.zero_code(t)};")
            for i, ee in sorted(elem_exprs.items()):
                place = Place("value", f"{sym.nix_name}[{i}]", elem,
                              [], False)
                ls += self.store_place(place, ee, decl)
            return ls
        ls = lines(f"let {sym.nix_name}: {nix_t} = "
                   f"{self.zero_code(t)};")
        place = Place("value", sym.nix_name, t, [], False)
        ls += self.init_assign_lines(place, init, decl)
        return ls

    def map_array_init(self, t, init, decl):
        result = {}
        pos = 0
        for designator, item in init["items"]:
            if designator and designator[0] == "index":
                pos = const_eval_int(designator[1], self.parser)
                if pos is None:
                    raise Unsupported(decl["line"], decl["col"],
                                      "array designator must be constant")
            elif designator:
                raise Unsupported(decl["line"], decl["col"],
                                  "field designator in array initializer")
            result[pos] = item
            pos += 1
        return result

    def init_assign_lines(self, place, init, decl):
        """Store an initializer into an aggregate/scalar place,
        handling nested lists, designators and brace elision."""
        t = place.type
        if place.prelude:
            head = list(place.prelude)
            stripped = Place(place.kind, place.code, t, [],
                             place.unsafe)
            return head + self.init_assign_lines(stripped, init, decl)
        if t[0] in ("struct", "union"):
            if init["kind"] != "init_list":
                value = self.emit_expr(init)
                value = self.convert_for_assign(value, t, decl)
                return self.store_place(place, value, decl)
            info = self.struct_info(t, decl)
            if info.is_union:
                # initialize first named / first field
                items = init["items"]
                if not items:
                    return []
                designator, item = items[0]
                fname = designator[1] if designator else \
                    info.fields[0][0]
                ftype = self.field_type(info, fname, decl)
                fplace = self.sub_place(place, fname, ftype, info)
                return self.init_assign_lines(fplace, item, decl)
            field_inits = self.map_struct_init(info, init, decl)
            ls = []
            # brace elision: scalar items for aggregate fields are
            # handled because map_struct_init assigns in order; a
            # scalar item for an aggregate field initializes its
            # first sub-element via recursion below.
            for fname, ftype, _ in info.fields:
                if fname not in field_inits:
                    continue
                fplace = self.sub_place(place, fname, ftype, info)
                ls += self.init_assign_lines(fplace,
                                             field_inits[fname], decl)
            return ls
        if t[0] == "array":
            elem, size = t[1], t[2]
            if init["kind"] == "string_lit" and elem[0] == "int" \
                    and elem[1] == 8:
                data = list(init["data"])
                if len(data) < size:
                    data.append(0)
                ls = []
                for i, b in enumerate(data[:size]):
                    eplace = self.elem_place(place, i, elem, decl)
                    ls += self.store_place(
                        eplace, E(str(truncate_int(b, elem)), elem),
                        decl)
                return ls
            if init["kind"] != "init_list":
                raise Unsupported(decl["line"], decl["col"],
                                  "array initializer must be a brace "
                                  "list or string literal")
            elem_inits = self.map_array_init(t, init, decl)
            ls = []
            for i in sorted(elem_inits):
                if size is not None and i >= size:
                    raise Unsupported(decl["line"], decl["col"],
                                      "too many array initializers")
                eplace = self.elem_place(place, i, elem, decl)
                ls += self.init_assign_lines(eplace, elem_inits[i],
                                             decl)
            return ls
        # scalar place; init may be a braced scalar {5}
        if init["kind"] == "init_list":
            if len(init["items"]) != 1:
                raise Unsupported(decl["line"], decl["col"],
                                  "scalar initializer with multiple "
                                  "values")
            init = init["items"][0][1]
        value = self.convert_for_assign(self.emit_expr(init), t, decl)
        return self.store_place(place, value, decl)

    def sub_place(self, place, fname, ftype, info):
        if place.kind == "value":
            return Place("value",
                         f"{place.code}."
                         f"{self.field_nix_name(info, fname)}",
                         ftype, [], place.unsafe)
        off = info.offsets[fname]
        addr = f"({place.code} + {off})" if off else place.code
        return Place("addr", addr, ftype, [], True)

    def elem_place(self, place, index, elem, decl):
        if place.kind == "value":
            return Place("value", f"{place.code}[{index}]", elem,
                         [], place.unsafe)
        off = index * self.sizeof(elem, decl)
        addr = f"({place.code} + {off})" if off else place.code
        return Place("addr", addr, elem, [], True)

    # -- statements ---------------------------------------------------------------
    def emit_block(self, stmts, new_scope=True):
        if new_scope:
            self.scopes.append({})
        ls = []
        try:
            for stmt in stmts:
                ls += self.emit_stmt(stmt)
        finally:
            if new_scope:
                self.scopes.pop()
        return ls

    def emit_stmt(self, node):
        k = node["kind"]
        handler = getattr(self, "stmt_" + k, None)
        if handler is None:
            raise Unsupported(node["line"], node["col"],
                              f"statement form '{k}' is not in the subset")
        return handler(node)

    def stmt_block(self, node):
        return self.emit_block(node["stmts"])

    def stmt_empty(self, node):
        return []

    def stmt_decl(self, node):
        ls, _ = self.decl_lines(node)
        return ls

    def stmt_typedef(self, node):
        return []

    def stmt_func_decl(self, node):
        self.register_function(node)
        return []

    def stmt_static_assert(self, node):
        v = const_eval(node["cond"], self.parser)
        if v is None:
            raise Unsupported(node["line"], node["col"],
                              "_Static_assert condition must be constant")
        if not v:
            raise Unsupported(node["line"], node["col"],
                              "_Static_assert failed")
        return lines("// _Static_assert holds")

    def stmt_expr_stmt(self, node):
        return self.emit_expr_statement(node["expr"])

    def emit_expr_statement(self, expr):
        k = expr["kind"]
        if k == "assign":
            ls, _ = self.assign_lines(expr, want_result=False)
            return ls
        if k in ("preinc", "postinc"):
            place = self.emit_place(expr["operand"])
            if place.const:
                raise Unsupported(expr["line"], expr["col"],
                                  f"assignment to const "
                                  f"'{place.const_name}'")
            if place.kind == "value" and is_scalar(place.type) \
                    and not place.prelude:
                t = place.type
                delta = 1 if expr["op"] == "++" else -1
                if t[0] == "ptr":
                    size = self.sizeof(t[1], expr)
                    fn = "wrapping_add" if delta > 0 else "wrapping_sub"
                    return lines(f"{place.code} = {fn}({place.code}, "
                                 f"{size});")
                if is_float(t):
                    op = "+" if delta > 0 else "-"
                    return lines(f"{place.code} = ({place.code} {op} "
                                 "1.0);")
                if t[0] != "bool":
                    pt = promote(t)
                    wide = self.convert(
                        E(place.code, t, [], False), pt, expr)
                    if pt[2]:
                        self.ub_risk(expr, "signed increment",
                                     "signed ++ overflow is UB in C "
                                     "and traps in Nox")
                        op = "+" if delta > 0 else "-"
                        expr_e = E(f"({wide.code} {op} 1)", pt, [],
                                   False)
                    else:
                        fn = "wrapping_add" if delta > 0 else \
                            "wrapping_sub"
                        expr_e = E(f"{fn}({wide.code}, 1)", pt, [],
                                   False)
                    new = self.convert(expr_e, t, expr)
                    return lines(f"{place.code} = {new.code};")
            e = self.inc_dec(expr, prefix=(k == "preinc"))
            return wrap_unsafe(e.prelude) if e.unsafe else e.prelude
        if k == "comma":
            return (self.emit_expr_statement(expr["left"])
                    + self.emit_expr_statement(expr["right"]))
        self._discard = True
        try:
            e = self.emit_expr(expr)
        finally:
            self._discard = False
        if e.type[0] == "void":
            if not e.code:
                return wrap_unsafe(e.prelude) if e.unsafe else e.prelude
            ls = e.prelude + lines(f"{e.code};")
            return wrap_unsafe(ls) if e.unsafe else ls
        tmp = self.fresh_temp("t")
        nix_t = self.nix_type_of(
            e.type, "value" if is_scalar(e.type)
            or self.is_representable_struct(e.type) else "addr")
        ls = e.prelude + lines(f"let _{tmp}: {nix_t} = {e.code};")
        return wrap_unsafe(ls) if e.unsafe else ls

    def stmt_if(self, node):
        cond = self.convert(self.emit_expr(node["cond"]), BOOL, node)
        then_ls = self.emit_block(node["then"])
        ls = list(cond.prelude)
        ls.append((0, f"if {strip_outer_parens(cond.code)} {{"))
        ls += indent_lines(then_ls)
        if node["els"] is not None:
            els_ls = self.emit_block(node["els"])
            ls.append((0, "} else {"))
            ls += indent_lines(els_ls)
        ls.append((0, "}"))
        return wrap_unsafe(ls) if cond.unsafe else ls

    def loop_body_lines(self, body):
        return self.emit_block(body)

    def stmt_while(self, node):
        cond = self.convert(self.emit_expr(node["cond"]), BOOL, node)
        self.frames.append({"kind": "while", "break": ["break;"],
                            "continue": ["continue;"]})
        try:
            body_ls = self.loop_body_lines(node["body"])
        finally:
            self.frames.pop()
        if not cond.prelude and not cond.unsafe:
            ls = lines(f"while {strip_outer_parens(cond.code)} {{")
            ls += indent_lines(body_ls)
            ls += lines("}")
            return ls
        ls = lines("while true {")
        check = cond.prelude + lines(f"if !{cond.code} {{ break; }}")
        if cond.unsafe:
            check = wrap_unsafe(check)
        ls += indent_lines(check)
        ls += indent_lines(body_ls)
        ls += lines("}")
        return ls

    def contains_targeting(self, stmts, what):
        """Does this statement list contain break/continue targeting
        the enclosing construct (not a nested loop/switch)?"""
        for stmt in stmts:
            if self.stmt_contains_targeting(stmt, what):
                return True
        return False

    def stmt_contains_targeting(self, node, what):
        k = node["kind"]
        if k == what:
            return True
        if k in ("while", "do", "for"):
            return False
        if k == "switch":
            # break targets the switch; continue targets the loop
            if what == "break":
                return False
            return self.contains_targeting(node["body"], what)
        for key in ("then", "els", "body", "stmts"):
            sub = node.get(key)
            if isinstance(sub, list) and \
                    self.contains_targeting(sub, what):
                return True
        return False

    def stmt_do(self, node):
        body = node["body"]
        needs_wrapper = self.contains_targeting(body, "continue")
        flag = self.fresh_temp("break")
        if needs_wrapper:
            frame = {"kind": "do",
                     "break": [f"{flag} = true;", "break;"],
                     "continue": ["break;"]}
        else:
            frame = {"kind": "do", "break": ["break;"],
                     "continue": ["continue;"]}
        self.frames.append(frame)
        try:
            body_ls = self.loop_body_lines(body)
        finally:
            self.frames.pop()
        cond = self.convert(self.emit_expr(node["cond"]), BOOL, node)
        check = cond.prelude + lines(f"if !{cond.code} {{ break; }}")
        if cond.unsafe:
            check = wrap_unsafe(check)
        ls = lines("// do-while loop", "while true {")
        if needs_wrapper:
            inner = lines(f"let {flag}: bool = false;",
                          "while true {")
            inner += indent_lines(body_ls)
            if not self.always_exits(body):
                inner += lines("    break;")
            inner += lines("}", f"if {flag} {{ break; }}")
            ls += indent_lines(inner)
        else:
            ls += indent_lines(body_ls)
        ls += indent_lines(check)
        ls += lines("}")
        return ls

    def stmt_for(self, node):
        self.scopes.append({})
        try:
            ls = []
            if node["init"]:
                for stmt in node["init"]:
                    ls += self.emit_stmt(stmt)
            body = node["body"]
            needs_wrapper = self.contains_targeting(body, "continue")
            flag = self.fresh_temp("break")
            if needs_wrapper:
                frame = {"kind": "for",
                         "break": [f"{flag} = true;", "break;"],
                         "continue": ["break;"]}
            else:
                frame = {"kind": "for", "break": ["break;"],
                         "continue": ["continue;"]}
            self.frames.append(frame)
            try:
                body_ls = self.loop_body_lines(body)
            finally:
                self.frames.pop()
            step_ls = []
            if node["step"] is not None:
                step_ls = self.emit_expr_statement(node["step"])
            cond = None
            if node["cond"] is not None:
                cond = self.convert(self.emit_expr(node["cond"]), BOOL,
                                    node)
            loop_ls = []
            if cond is not None and not cond.prelude and not cond.unsafe:
                loop_ls.append((0, f"while {strip_outer_parens(cond.code)} {{"))
                inner = []
            else:
                loop_ls.append((0, "while true {"))
                inner = []
                if cond is not None:
                    check = cond.prelude + lines(
                        f"if !{cond.code} {{ break; }}")
                    if cond.unsafe:
                        check = wrap_unsafe(check)
                    inner += check
            if needs_wrapper:
                inner.append((0, f"let {flag}: bool = false;"))
                inner.append((0, "while true {"))
                inner += indent_lines(body_ls)
                if not self.always_exits(body):
                    inner.append((1, "break;"))
                inner.append((0, "}"))
                inner.append((0, f"if {flag} {{ break; }}"))
            else:
                inner += body_ls
            inner += step_ls
            loop_ls += indent_lines(inner)
            loop_ls.append((0, "}"))
            return ls + loop_ls
        finally:
            self.scopes.pop()

    def stmt_break(self, node):
        for frame in reversed(self.frames):
            if "break" in frame:
                return lines(*frame["break"])
        raise Unsupported(node["line"], node["col"],
                          "break outside a loop or switch")

    def stmt_continue(self, node):
        for frame in reversed(self.frames):
            if "continue" in frame:
                return lines(*frame["continue"])
        raise Unsupported(node["line"], node["col"],
                          "continue outside a loop")

    def stmt_return(self, node):
        ret = self.current_return
        if node["expr"] is None:
            if ret[0] != "void" and self.current_func != "main":
                self.divergence(node, "missing return value",
                                "return without a value in a non-void "
                                "function; returning zero")
                return lines(f"return {self.zero_code(ret)};")
            if self.current_func == "main":
                return lines("return 0;")
            return lines("return;")
        value = self.emit_expr(node["expr"])
        if ret[0] == "void":
            ls = self.emit_expr_statement(node["expr"])
            return ls + lines("return;")
        if ret[0] in ("struct", "union"):
            if self.is_representable_struct(ret):
                ls = value.prelude + lines(f"return {value.code};")
                return wrap_unsafe(ls) if value.unsafe else ls
            addr = self.struct_value_address(value, node)
            # copy to fresh storage so the caller owns it
            tmp = self.fresh_temp("s")
            ls = addr.prelude + lines(
                f"let {tmp}: unsigned long long = "
                f"{self.use_helper('calloc')}(1, "
                f"{self.sizeof(ret, node)});",
                f"let {self.fresh_temp('t')}: unsigned long long = "
                f"{self.use_helper('memcpy')}({tmp}, {addr.code}, "
                f"{self.sizeof(ret, node)});",
                f"return {tmp};")
            return wrap_unsafe(ls)
        value = self.convert(value, ret, node, "return")
        ls = value.prelude + lines(f"return {value.code};")
        return wrap_unsafe(ls) if value.unsafe else ls

    def stmt_label(self, node):
        name = self.label_nix_name(node["name"])
        self.labels_seen.add(node["name"])
        return lines(f"label {name};")

    def stmt_goto(self, node):
        if node["name"] not in self.labels_seen:
            raise Unsupported(node["line"], node["col"],
                              f"forward goto to '{node['name']}' is "
                              "not in the subset (Nox goto is "
                              "backward-only)")
        return lines(f"goto {self.label_nix_name(node['name'])};")

    def label_nix_name(self, name):
        if not hasattr(self, "_label_names"):
            self._label_names = {}
        if name not in self._label_names:
            self._label_names[name] = self.nix_ident(
                name, set(self.user_names))
        return self._label_names[name]

    def stmt_switch(self, node):
        subject = self.emit_expr(node["cond"])
        stype = promote(subject.type) if is_integer(subject.type) \
            else None
        if stype is None:
            raise Unsupported(node["line"], node["col"],
                              "switch subject must be an integer")
        subject = self.convert(subject, stype, node)
        body = node["body"]
        if len(body) == 1 and body[0]["kind"] == "block":
            body = body[0]["stmts"]
        segments = []  # (value_or_None_for_default, [stmts], node)
        current = None
        for stmt in body:
            if stmt["kind"] == "case":
                value = const_eval_int(stmt["value"], self.parser)
                if value is None:
                    raise Unsupported(stmt["line"], stmt["col"],
                                      "case value must be an integer "
                                      "constant")
                current = (value, [], stmt)
                segments.append(current)
            elif stmt["kind"] == "default":
                current = (None, [], stmt)
                segments.append(current)
            else:
                if current is None:
                    self.divergence(stmt, "dead code",
                                    "statements before the first case "
                                    "label never execute and are dropped")
                    continue
                current[1].append(stmt)
        values = [s[0] for s in segments if s[0] is not None]
        if len(values) != len(set(values)):
            raise Unsupported(node["line"], node["col"],
                              "duplicate case value")
        if sum(1 for s in segments if s[0] is None) > 1:
            raise Unsupported(node["line"], node["col"],
                              "multiple default labels")
        # fallthrough if a non-empty segment (ignoring trailing break)
        # is followed by another segment
        def seg_stmts(seg):
            stmts = [s for s in seg[1] if s["kind"] != "empty"]
            return stmts
        fallthrough = False
        for i, seg in enumerate(segments[:-1]):
            stmts = seg_stmts(seg)
            if stmts and stmts[-1]["kind"] not in (
                    "break", "continue", "return", "goto") and \
                    not self.always_returns(stmts):
                fallthrough = True
        if fallthrough:
            return self.switch_fallthrough(node, subject, stype,
                                           segments)
        return self.switch_plain(node, subject, stype, segments)

    def always_returns(self, stmts):
        for stmt in stmts:
            k = stmt["kind"]
            if k == "return":
                return True
            if k == "block" and self.always_returns(stmt["stmts"]):
                return True
            if k == "if" and stmt["els"] is not None and \
                    self.always_returns(stmt["then"]) and \
                    self.always_returns(stmt["els"]):
                return True
            if k == "while":
                cond = const_eval(stmt["cond"], self.parser)
                if cond and not self.contains_targeting(stmt["body"],
                                                        "break"):
                    return True
            if k == "switch":
                body = stmt["body"]
                if len(body) == 1 and body[0]["kind"] == "block":
                    body = body[0]["stmts"]
                segments = []
                current = None
                has_default = False
                for sub in body:
                    if sub["kind"] in ("case", "default"):
                        if sub["kind"] == "default":
                            has_default = True
                        current = []
                        segments.append(current)
                    elif current is not None:
                        current.append(sub)
                if has_default and segments and all(
                        not seg or self.always_returns(seg)
                        for seg in segments):
                    return True
        return False

    def always_exits(self, stmts):
        real = [st for st in stmts if st["kind"] != "empty"]
        if not real:
            return False
        if real[-1]["kind"] in ("return", "break", "continue"):
            return True
        return self.always_returns(stmts)

    def outer_continue_lines(self):
        for frame in reversed(self.frames):
            if "continue" in frame:
                return frame["continue"]
        return None

    def switch_plain(self, node, subject, stype, segments):
        # group empty segments with the following segment
        groups = []  # (values list or 'default', stmts)
        pending = []
        for value, stmts, seg_node in segments:
            real = [s for s in stmts if s["kind"] != "empty"]
            if not real:
                pending.append(value)
                continue
            groups.append((pending + [value], stmts))
            pending = []
        if pending:
            groups.append((pending, []))
        # does any case body need a one-shot wrapper (break not last)?
        def needs_wrap(stmts):
            real = [s for s in stmts if s["kind"] != "empty"]
            for i, s in enumerate(real):
                if s["kind"] == "break" and i != len(real) - 1:
                    return True
            return False
        wrapped = any(needs_wrap(stmts) for _, stmts in groups)
        cont_flag = None
        if wrapped and self.contains_targeting(
                [s for _, stmts in groups for s in stmts], "continue"):
            cont_flag = self.fresh_temp("cont")
        ls = list(subject.prelude)
        if cont_flag:
            ls.append((0, f"let {cont_flag}: bool = false;"))
        ls.append((0, f"switch {subject.code} {{"))
        for values, stmts in groups:
            real = [s for s in stmts if s["kind"] != "empty"]
            if real and real[-1]["kind"] == "break":
                stmts = [s for s in stmts
                         if s is not real[-1]]
            if values == [None] or None in values and len(values) == 1:
                ls.append((1, "default: {"))
            else:
                vals = [v for v in values if v is not None]
                codes = [self.int_literal_code(
                    truncate_int(v, stype), stype) for v in vals]
                if None in values:
                    # empty default grouped with cases: Nox switch
                    # cannot express; emit cases and a default with
                    # the same body by duplicating below
                    ls.append((1, f"case {', '.join(codes)}: {{"))
                else:
                    ls.append((1, f"case {', '.join(codes)}: {{"))
            frame = {"kind": "switch", "break": []}
            if needs_wrap(real):
                frame["break"] = ["break;"]
                if cont_flag:
                    frame["continue"] = [f"{cont_flag} = true;",
                                         "break;"]
            self.frames.append(frame)
            try:
                body_ls = self.emit_block(stmts)
            finally:
                self.frames.pop()
            if needs_wrap(real):
                inner = lines("while true {")
                inner += indent_lines(body_ls)
                if not self.always_exits(stmts):
                    inner += lines("    break;")
                inner += lines("}")
                ls += indent_lines(inner, 2)
            else:
                ls += indent_lines(body_ls, 2)
            ls.append((1, "}"))
            if None in values and len(values) > 1:
                # duplicate body for default
                ls.append((1, "default: {"))
                frame = {"kind": "switch", "break": []}
                self.frames.append(frame)
                try:
                    body_ls = self.emit_block(stmts)
                finally:
                    self.frames.pop()
                ls += indent_lines(body_ls, 2)
                ls.append((1, "}"))
        ls.append((0, "}"))
        if cont_flag:
            outer = self.outer_continue_lines()
            if outer:
                ls.append((0, f"if {cont_flag} {{"))
                ls += indent_lines(lines(*outer))
                ls.append((0, "}"))
        return wrap_unsafe(ls) if subject.unsafe else ls

    def switch_fallthrough(self, node, subject, stype, segments):
        self.divergence(node, "switch fallthrough",
                        "C switch fallthrough emulated with a state "
                        "flag (Nox switch does not fall through)")
        sw = self.fresh_temp("sw")
        fall = self.fresh_temp("fall")
        done = self.fresh_temp("done")
        has_continue = self.contains_targeting(
            [s for _, stmts, _ in segments for s in stmts], "continue")
        cont_flag = self.fresh_temp("cont") if has_continue else None
        ls = list(subject.prelude)
        ls.append((0, f"let {sw}: {type_name(stype)} = {subject.code};"))
        ls.append((0, f"let {fall}: bool = false;"))
        ls.append((0, f"let {done}: bool = false;"))
        if cont_flag:
            ls.append((0, f"let {cont_flag}: bool = false;"))
        case_values = [v for v, _, _ in segments if v is not None]
        for value, stmts, seg_node in segments:
            if value is None:
                if case_values:
                    no_match = " && ".join(
                        f"{sw} != {self.int_literal_code(truncate_int(v, stype), stype)}"
                        for v in case_values)
                    cond = f"!{done} && ({fall} || ({no_match}))"
                else:
                    cond = f"!{done}"
            else:
                code = self.int_literal_code(truncate_int(value, stype),
                                             stype)
                cond = f"!{done} && ({fall} || {sw} == {code})"
            frame = {"kind": "switch",
                     "break": [f"{done} = true;", "break;"]}
            if cont_flag:
                frame["continue"] = [f"{cont_flag} = true;",
                                     f"{done} = true;", "break;"]
            real = [st for st in stmts if st["kind"] != "empty"]
            ends_with_break = bool(real) and \
                real[-1]["kind"] == "break"
            emit_stmts = [st for st in stmts
                          if not (ends_with_break and st is real[-1])]
            self.frames.append(frame)
            try:
                body_ls = self.emit_block(emit_stmts)
            finally:
                self.frames.pop()
            ls.append((0, f"if {cond} {{"))
            inner = lines(f"{fall} = true;", "while true {")
            inner += indent_lines(body_ls)
            if not self.always_exits(emit_stmts):
                inner += lines("    break;")
            inner += lines("}")
            if ends_with_break:
                inner += lines(f"{done} = true;")
            ls += indent_lines(inner)
            ls.append((0, "}"))
        if cont_flag:
            outer = self.outer_continue_lines()
            if outer:
                ls.append((0, f"if {cont_flag} {{"))
                ls += indent_lines(lines(*outer))
                ls.append((0, "}"))
        return wrap_unsafe(ls) if subject.unsafe else ls
