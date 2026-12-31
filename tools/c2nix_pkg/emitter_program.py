"""c2nix_pkg: emitter: ctype/libc miscellany and whole-program emission.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .common import Unsupported
from .emitter_core import E, NIX_RESERVED, Sym, indent_lines, lines
from .helpers import HELPERS
from .semantics import compute_layout
from .types import (CHAR, DOUBLE, INT, VOID, c_type_name, is_scalar,
                    node, type_name)


class EmitterProgramMixin:
    # -- more libc handlers ---------------------------------------------------------
    def _ctype_test(self, node, name, cond_template, value=1):
        self.record_libc(node, name, "inline range test (glibc "
                                     "return value)")
        arg = self.convert(self.emit_expr(node["args"][0]), INT, node)
        tmp = self.fresh_temp("t")
        pre = arg.prelude + lines(f"let {tmp}: int = {arg.code};")
        cond = cond_template.format(t=tmp)
        return E(f"((int)({cond}) * {value})", INT, pre, arg.unsafe)

    def libc_isdigit(self, node, name):
        return self._ctype_test(node, name, "{t} >= 48 && {t} <= 57", 2048)

    def libc_isalpha(self, node, name):
        return self._ctype_test(
            node, name,
            "({t} >= 65 && {t} <= 90) || ({t} >= 97 && {t} <= 122)", 1024)

    def libc_isalnum(self, node, name):
        return self._ctype_test(
            node, name,
            "({t} >= 48 && {t} <= 57) || ({t} >= 65 && {t} <= 90) "
            "|| ({t} >= 97 && {t} <= 122)", 8)

    def libc_isspace(self, node, name):
        return self._ctype_test(
            node, name,
            "{t} == 32 || {t} == 9 || {t} == 10 || {t} == 11 "
            "|| {t} == 12 || {t} == 13", 8192)

    def libc_isupper(self, node, name):
        return self._ctype_test(node, name, "{t} >= 65 && {t} <= 90", 256)

    def libc_islower(self, node, name):
        return self._ctype_test(node, name, "{t} >= 97 && {t} <= 122", 512)

    def libc_isxdigit(self, node, name):
        return self._ctype_test(
            node, name,
            "({t} >= 48 && {t} <= 57) || ({t} >= 65 && {t} <= 70) "
            "|| ({t} >= 97 && {t} <= 102)", 4096)

    def libc_isprint(self, node, name):
        return self._ctype_test(node, name, "{t} >= 32 && {t} <= 126", 16384)

    def libc_isgraph(self, node, name):
        return self._ctype_test(node, name, "{t} >= 33 && {t} <= 126",
                                32768)

    def libc_isblank(self, node, name):
        return self._ctype_test(node, name, "{t} == 32 || {t} == 9", 1)

    def libc_iscntrl(self, node, name):
        return self._ctype_test(node, name,
                                "({t} >= 0 && {t} < 32) || {t} == 127",
                                2)

    def libc_ispunct(self, node, name):
        return self._ctype_test(
            node, name,
            "({t} >= 33 && {t} <= 47) || ({t} >= 58 && {t} <= 64) "
            "|| ({t} >= 91 && {t} <= 96) || ({t} >= 123 && {t} <= 126)",
            4)

    def libc_toupper(self, node, name):
        self.record_libc(node, name, "inline case conversion")
        arg = self.convert(self.emit_expr(node["args"][0]), INT, node)
        tmp = self.fresh_temp("t")
        pre = arg.prelude + lines(
            f"let {tmp}: int = {arg.code};",
            f"if {tmp} >= 97 && {tmp} <= 122 {{ {tmp} = {tmp} - 32; }}")
        return E(tmp, INT, pre, arg.unsafe)

    def libc_tolower(self, node, name):
        self.record_libc(node, name, "inline case conversion")
        arg = self.convert(self.emit_expr(node["args"][0]), INT, node)
        tmp = self.fresh_temp("t")
        pre = arg.prelude + lines(
            f"let {tmp}: int = {arg.code};",
            f"if {tmp} >= 65 && {tmp} <= 90 {{ {tmp} = {tmp} + 32; }}")
        return E(tmp, INT, pre, arg.unsafe)

    def libc_isnan(self, node, name):
        self.record_libc(node, name, "(x != x) test")
        arg = self.convert(self.emit_expr(node["args"][0]), DOUBLE, node)
        return E(f"(int)({arg.code} != {arg.code})", INT, arg.prelude,
                 arg.unsafe)

    def libc_isinf(self, node, name):
        self.record_libc(node, name, "magnitude test against infinity")
        arg = self.convert(self.emit_expr(node["args"][0]), DOUBLE, node)
        tmp = self.fresh_temp("t")
        pre = arg.prelude + lines(f"let {tmp}: double = {arg.code};")
        return E(f"(int)({tmp} == 1.0 / 0.0 || {tmp} == -1.0 / 0.0)",
                 INT, pre, arg.unsafe)

    def libc_isfinite(self, node, name):
        self.record_libc(node, name, "NaN/infinity test")
        arg = self.convert(self.emit_expr(node["args"][0]), DOUBLE, node)
        tmp = self.fresh_temp("t")
        pre = arg.prelude + lines(f"let {tmp}: double = {arg.code};")
        return E(f"(int)({tmp} == {tmp} && {tmp} != 1.0 / 0.0 "
                 f"&& {tmp} != -1.0 / 0.0)", INT, pre, arg.unsafe)

    def libc_perror(self, node, name):
        self.record_libc(node, name, "message to stderr (errno text "
                                     "not reproduced)")
        self.divergence(node, "perror",
                        "perror prints the message only; the errno "
                        "description is not reproduced")
        codes, pre, unsafe = self.emit_args(node, [("ptr", CHAR)])
        tmp = self.fresh_temp("t")
        pre = pre + lines(
            f"let {tmp}: long long = "
            f"{self.use_helper('print_cstr_err')}({codes[0]}, 0, -1, "
            "false);",
            'print("", file=stderr);')
        return E("", VOID, pre, True)

    # -- program assembly -------------------------------------------------------------
    def register_function(self, node):
        name = node["name"]
        existing = self.functions.get(name)
        if existing is not None:
            if node["kind"] == "func_def":
                if existing.get("defined"):
                    raise Unsupported(node["line"], node["col"],
                                      f"redefinition of function "
                                      f"'{name}'")
                existing["defined"] = True
                existing["type"] = node["type"]
                existing["body"] = node["body"]
            return existing
        if name == "main":
            nix_name = "main"
        else:
            nix_name = self.nix_ident(name, set(self.user_names))
        info = {"name": name, "nix_name": nix_name, "type": node["type"],
                "defined": node["kind"] == "func_def",
                "body": node.get("body")}
        self.functions[name] = info
        self.user_names.add(nix_name)
        return info

    def emit_program(self):
        parser = self.parser
        # struct naming
        for item in self.items:
            if item["kind"] == "typedef" and \
                    item["type"][0] in ("struct", "union"):
                info = parser.structs[item["type"][1]]
                if info.name.startswith("c2nix_anon"):
                    info.nix_name = item["name"]
        for info in parser.structs.values():
            if info.nix_name in NIX_RESERVED:
                info.nix_name = info.nix_name + "_c"
            self.user_names.add(info.nix_name)
            info.field_nix = {}
            for fname, _, _ in info.fields:
                if fname in NIX_RESERVED:
                    info.field_nix[fname] = fname + "_c"
                else:
                    info.field_nix[fname] = fname
            if info.defined:
                compute_layout(info, parser)
        # helper prefix avoiding user names
        all_names = [i.get("name", "") for i in self.items]
        while any(n.startswith(self.prefix) for n in all_names):
            self.prefix = self.prefix[:-1] + "x_"
        # register functions
        for item in self.items:
            if item["kind"] in ("func_decl", "func_def"):
                self.register_function(item)
        # enumerator constants
        self._enum_names = {}
        enum_lines = []
        for ename, (value, enum_name) in parser.enumerators.items():
            Nox = self.nix_ident(ename, set(self.user_names))
            self._enum_names[ename] = Nox
            self.user_names.add(Nox)
            enum_lines.append((0, f"static const {Nox}: int = {value};"
                               f"  // enum {enum_name}"))
        # pre-register globals so initializers can reference each other
        global_items = [i for i in self.items
                        if i["kind"] == "global_decl"]
        for item in global_items:
            t = item["type"]
            if t[0] == "array" and t[2] is None:
                t = ("array", t[1],
                     self.infer_array_size(t, item.get("init"), item))
                item["type"] = t
            storage = self.storage_for(t, is_global=True)
            nix_name = self.nix_ident(item["name"],
                                      set(self.user_names))
            sym = Sym(item["name"], nix_name, t, storage,
                      item.get("const"), is_global=True,
                      pointee_const=item.get("pointee_const", False))
            self.globals[item["name"]] = sym
            self.scopes[0][item["name"]] = sym
            self.user_names.add(nix_name)
        global_lines = []
        for item in global_items:
            ls, _ = self.decl_lines(item, is_global=True)
            global_lines += ls
        # function bodies
        function_lines = []
        for name, info in self.functions.items():
            if info["defined"]:
                function_lines += self.emit_function(info)
                function_lines.append((0, ""))
        # struct definitions (representable only), dependency order
        struct_lines = self.struct_definition_lines()
        # init + main top-level
        top_lines = []
        if self.needs_init:
            top_lines.append((0, f"{self.prefix}init_globals();"))
        main_info = self.functions.get("main")
        if main_info is not None and main_info["defined"]:
            top_lines += self.main_call_lines(main_info)
        # helpers + externs closure
        helper_lines, helper_externs = self.helper_lines()
        extern_lines = []
        all_externs = dict(helper_externs)
        all_externs.update(self.externs_used)
        for name in sorted(all_externs):
            extern_lines.append((0, all_externs[name]))
        body = []
        if extern_lines:
            body += lines("// extern libc bindings (calls are UNSAFE)")
            body += extern_lines
            body.append((0, ""))
        if helper_lines:
            body += lines("// c2nix runtime helpers (UNSAFE)")
            body += helper_lines
        if struct_lines:
            body += struct_lines
            body.append((0, ""))
        if enum_lines:
            body += enum_lines
            body.append((0, ""))
        if global_lines:
            body += lines("// globals")
            body += global_lines
            body.append((0, ""))
        if self.needs_init:
            body += lines(f"function {self.prefix}init_globals(): void {{")
            body += indent_lines(self.init_lines)
            body += lines("}", "")
        if function_lines:
            body += function_lines
        if top_lines:
            body += lines("// program entry")
            body += top_lines
        return body

    def struct_definition_lines(self):
        parser = self.parser
        emitted = set()
        ls = []

        def emit(info):
            if info.name in emitted or not info.defined:
                return
            emitted.add(info.name)
            if not info.representable:
                kind = "union" if info.is_union else "struct"
                field_desc = ", ".join(
                    f"{f}: {c_type_name(t)}" for f, t, _ in info.fields)
                ls.append((0, f"// {kind} {info.name} {{ {field_desc} }}"
                              f" -- {info.size} bytes, malloc-backed "
                              "(UNSAFE), no Nox struct type"))
                return
            for fname, ftype, _ in info.fields:
                if ftype[0] == "struct":
                    dep = parser.structs.get(ftype[1])
                    if dep is not None:
                        emit(dep)
            fields = []
            for fname, ftype, _ in info.fields:
                if ftype[0] == "struct":
                    ft = parser.structs[ftype[1]].nix_name
                elif ftype[0] == "ptr":
                    ft = "unsigned long long"
                elif ftype[0] == "enum":
                    ft = "int"
                else:
                    ft = type_name(ftype)
                fields.append(f"{info.field_nix[fname]}: {ft};")
            ls.append((0, f"struct {info.nix_name} "
                          f"{{ {' '.join(fields)} }}"))

        for info in parser.structs.values():
            emit(info)
        return ls

    def main_call_lines(self, info):
        ret, params, variadic = info["type"][1], info["type"][2], \
            info["type"][3]
        ls = []
        if len(params) == 0:
            call = "main()"
        elif len(params) == 2:
            ls.append((0, f"let {self.prefix}argv: unsigned long long = "
                          f"{self.use_helper('build_argv')}();"))
            call = f"main(argc(), {self.prefix}argv)"
        else:
            raise Unsupported(1, 1, "main with an unsupported signature "
                                    "(expected main(void) or "
                                    "main(int, char**))")
        if ret[0] == "void":
            ls.append((0, f"{call};"))
        else:
            ls.append((0, f"set_exit_code({call});"))
        return ls

    def emit_function(self, info):
        name = info["name"]
        ret, params, variadic = info["type"][1], info["type"][2], \
            info["type"][3]
        if variadic:
            raise Unsupported(1, 1, f"variadic function '{name}' is not "
                                    "in the subset")
        self.current_return = ret
        self.current_func = name
        self.function_names = set()
        self.frames = []
        self.labels_seen = set()
        self._label_names = {}
        self.scopes.append({})
        param_decls = []
        entry_lines = []
        try:
            for idx, (pname, ptype, pconst,
                      pointee_const) in enumerate(params):
                if pname is None:
                    pname = f"arg{idx}"
                if ptype[0] == "void":
                    continue
                storage = self.storage_for(ptype, is_param=True)
                nix_name = self.nix_ident(pname, self.active_names())
                self.function_names.add(nix_name)
                sym = Sym(pname, nix_name, ptype, storage, pconst,
                          pointee_const=pointee_const)
                self.scopes[-1][pname] = sym
                if storage == "addr":
                    # caller passes a copy address; copy again so the
                    # parameter is a distinct object (C pass-by-value)
                    param_decls.append(
                        f"{nix_name}_in: unsigned long long")
                    entry_lines.append((0,
                        f"let {nix_name}: unsigned long long = "
                        f"{self.use_helper('calloc')}(1, "
                        f"{self.sizeof(ptype)});"))
                    entry_lines.append((0,
                        f"let {self.fresh_temp('t')}: "
                        "unsigned long long = "
                        f"{self.use_helper('memcpy')}({nix_name}, "
                        f"{nix_name}_in, {self.sizeof(ptype)});"))
                else:
                    param_decls.append(
                        f"{nix_name}: {self.nix_type_of(ptype)}")
            body_ls = entry_lines + self.emit_block(
                info["body"]["stmts"])
        finally:
            self.scopes.pop()
        if ret[0] == "void":
            ret_name = "void"
        elif ret[0] in ("struct", "union"):
            ret_name = self.nix_type_of(
                ret, "value" if self.is_representable_struct(ret)
                else "addr")
        else:
            ret_name = type_name(ret)
        ls = lines(f"function {info['nix_name']}"
                   f"({', '.join(param_decls)}): {ret_name} {{")
        ls += indent_lines(body_ls)
        if not self.always_returns(info["body"]["stmts"]):
            if ret[0] == "void":
                pass
            elif name == "main":
                ls.append((1, "return 0;"))
            else:
                self.divergence({"line": 1, "col": 1},
                                "missing return",
                                f"function {name} may fall off the "
                                "end; returning zero (UB in C for "
                                "non-void functions)")
                zero = self.zero_code(ret) if is_scalar(ret) or \
                    self.is_representable_struct(ret) else "0"
                ls.append((1, f"return {zero};"))
        ls.append((0, "}"))
        return ls

    def helper_lines(self):
        # closure over dependencies
        needed = []
        seen = set()

        def visit(name):
            if name in seen:
                return
            seen.add(name)
            deps, externs, body = HELPERS[name]
            for dep in deps:
                visit(dep)
            needed.append(name)

        for name in sorted(self.helpers_used):
            visit(name)
        ls = []
        externs = {}
        for name in needed:
            deps, hexterns, body = HELPERS[name]
            externs.update(hexterns)
            for text_line in body.strip("\n").split("\n"):
                text_line = text_line.replace("{P}", self.prefix)
                indent = (len(text_line) - len(text_line.lstrip(" "))) // 4
                ls.append((indent, text_line.strip()))
            ls.append((0, ""))
        return ls, externs
