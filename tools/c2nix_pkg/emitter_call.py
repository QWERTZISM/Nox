"""c2nix_pkg: emitter: calls and printf/sprintf rendering.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .common import Unsupported
from .emitter_core import E, Place, indent_lines, lines
from .libc import LIBC, LIBC_EXTERN, LIBC_HELPERS, LIBC_SIGNATURES
from .types import (BOOL, CHAR, DOUBLE, INT, LONG, SHORT, UCHAR,
                    UINT, ULONG, USHORT, VOID, node, type_name)


class EmitterCallMixin:
    # -- calls --------------------------------------------------------------------
    def expr_call(self, node):
        func = node["func"]
        if func["kind"] != "ident":
            raise Unsupported(node["line"], node["col"],
                              "indirect calls (function pointers) are "
                              "not in the subset")
        name = func["name"]
        if name == "offsetof":
            return self.offsetof_call(node)
        if name in self.functions and \
                self.functions[name].get("defined"):
            return self.user_call(node, name)
        if name in LIBC or name in LIBC_SIGNATURES:
            return self.libc_call(node, name)
        if name in self.functions:
            raise Unsupported(node["line"], node["col"],
                              f"function '{name}' is declared but not "
                              "defined in this file and is not a mapped "
                              "libc function")
        raise Unsupported(node["line"], node["col"],
                          f"call to undeclared function '{name}' "
                          "(implicit declarations are not in the subset)")

    def offsetof_call(self, node):
        # offsetof(struct S, field) parses as call with ident args;
        # the parser cannot parse a type there, so this is only
        # reachable via macro forms we do not support.
        raise Unsupported(node["line"], node["col"],
                          "offsetof is supported only as "
                          "offsetof(struct Name, field) via the "
                          "preprocessor form")

    def user_call(self, node, name):
        info = self.functions[name]
        ftype = info["type"]
        ret, params, variadic = ftype[1], ftype[2], ftype[3]
        if variadic:
            raise Unsupported(node["line"], node["col"],
                              f"variadic function '{name}' is not in "
                              "the subset")
        if len(node["args"]) != len(params):
            raise Unsupported(node["line"], node["col"],
                              f"function '{name}' takes {len(params)} "
                              f"arguments, got {len(node['args'])}")
        pre = []
        unsafe = False
        arg_codes = []
        for arg_node, (pname, ptype, _pconst,
                       _pointee) in zip(node["args"], params):
            arg = self.emit_expr(arg_node)
            unsafe = unsafe or arg.unsafe
            if ptype[0] in ("struct", "union"):
                if arg.type != ptype:
                    raise Unsupported(node["line"], node["col"],
                                      "struct argument type mismatch")
                if self.is_representable_struct(ptype):
                    pre.extend(arg.prelude)
                    arg_codes.append(arg.code)
                else:
                    # pass a copy (C pass-by-value)
                    addr = self.struct_value_address(arg, node)
                    pre.extend(addr.prelude)
                    unsafe = True
                    tmp = self.fresh_temp("s")
                    pre.append((0, f"let {tmp}: unsigned long long = "
                                   f"{self.use_helper('calloc')}(1, "
                                   f"{self.sizeof(ptype, node)});"))
                    pre.append((0, f"let {self.fresh_temp('t')}: "
                                   "unsigned long long = "
                                   f"{self.use_helper('memcpy')}({tmp}, "
                                   f"{addr.code}, "
                                   f"{self.sizeof(ptype, node)});"))
                    arg_codes.append(tmp)
            else:
                conv = self.convert_for_assign(arg, ptype, node)
                pre.extend(conv.prelude)
                unsafe = unsafe or conv.unsafe
                arg_codes.append(conv.code)
        code = f"{info['nix_name']}({', '.join(arg_codes)})"
        if ret[0] in ("struct", "union") and \
                not self.is_representable_struct(ret):
            place = Place("addr", code, ret, pre, True)
            return E(code, ret, pre, True, place=place)
        return E(code, ret, pre, unsafe)

    # -- libc ---------------------------------------------------------------------
    def record_libc(self, node, name, mapping):
        self.libc_mapped.append({"line": node["line"], "name": name,
                                 "mapping": mapping})

    def emit_args(self, node, types):
        if len(node["args"]) != len(types):
            raise Unsupported(node["line"], node["col"],
                              f"wrong number of arguments "
                              f"({len(node['args'])}, expected "
                              f"{len(types)})")
        codes, pre, unsafe = [], [], False
        for arg_node, t in zip(node["args"], types):
            arg = self.emit_expr(arg_node)
            conv = self.convert_for_assign(arg, t, node)
            pre.extend(conv.prelude)
            unsafe = unsafe or conv.unsafe
            codes.append(conv.code)
        return codes, pre, unsafe

    def libc_call(self, node, name):
        handler = getattr(self, "libc_" + name, None)
        if handler is not None:
            return handler(node, name)
        if name in LIBC_EXTERN:
            ret, params, decl, mapping = LIBC_EXTERN[name]
            self.record_libc(node, name, mapping)
            self.use_extern(name, decl)
            codes, pre, unsafe = self.emit_args(node, params)
            return E(f"{name}({', '.join(codes)})", ret, pre, True)
        if name in LIBC_HELPERS:
            ret, params, helper, mapping = LIBC_HELPERS[name]
            self.record_libc(node, name, mapping)
            if name in ("strtok", "strtok_r"):
                self.unsafe_site(
                    node, name,
                    f"{name} modifies the buffer in place and keeps "
                    "scan state between calls ("
                    + ("static state" if name == "strtok"
                       else "caller's saveptr")
                    + "); a NULL first argument continues the "
                    "previous scan")
            codes, pre, unsafe = self.emit_args(node, params)
            return E(f"{self.use_helper(helper)}({', '.join(codes)})",
                     ret, pre, True)
        raise Unsupported(node["line"], node["col"],
                          f"libc function '{name}' is not mapped in "
                          "the subset")

    def libc_printf(self, node, name):
        self.record_libc(node, name, "print/f-string pieces")
        if not node["args"]:
            raise Unsupported(node["line"], node["col"],
                              "printf with no arguments")
        fmt = self.format_string_arg(node["args"][0], node, name)
        return self.render_printf(fmt, node["args"][1:], node,
                                  stream="stdout")

    def libc_fprintf(self, node, name):
        self.record_libc(node, name, "print(..., file=...) pieces")
        if len(node["args"]) < 2:
            raise Unsupported(node["line"], node["col"],
                              "fprintf needs a stream and format")
        stream = self.stream_arg(node["args"][0], node, name)
        fmt = self.format_string_arg(node["args"][1], node, name)
        return self.render_printf(fmt, node["args"][2:], node,
                                  stream=stream)

    def libc_sprintf(self, node, name):
        self.record_libc(node, name, "formatted writes to buffer "
                                     "(UNSAFE)")
        if len(node["args"]) < 2:
            raise Unsupported(node["line"], node["col"],
                              "sprintf needs a buffer and format")
        self.unsafe_site(node, "sprintf",
                         "unbounded formatted write to a raw buffer")
        fmt = self.format_string_arg(node["args"][1], node, name)
        return self.render_sprintf(fmt, node["args"][0], None,
                                   node["args"][2:], node)

    def libc_snprintf(self, node, name):
        self.record_libc(node, name, "bounded formatted writes to "
                                     "buffer (UNSAFE)")
        if len(node["args"]) < 3:
            raise Unsupported(node["line"], node["col"],
                              "snprintf needs buffer, size and format")
        self.unsafe_site(node, "snprintf",
                         "formatted write to a raw buffer")
        fmt = self.format_string_arg(node["args"][2], node, name)
        return self.render_sprintf(fmt, node["args"][0],
                                   node["args"][1], node["args"][3:],
                                   node)

    def stream_arg(self, arg_node, node, name):
        if arg_node["kind"] == "ident" and \
                arg_node["name"] in ("stdout", "stderr"):
            return arg_node["name"]
        raise Unsupported(node["line"], node["col"],
                          f"{name} with a FILE* stream other than "
                          "stdout/stderr is not in the subset")

    def format_string_arg(self, arg_node, node, name):
        if arg_node["kind"] != "string_lit":
            raise Unsupported(node["line"], node["col"],
                              f"{name} with a non-literal format "
                              "string is not in the subset")
        return arg_node["data"]

    def libc_puts(self, node, name):
        self.record_libc(node, name, "print_cstr helper + newline")
        codes, pre, unsafe = self.emit_args(node, [("ptr", CHAR)])
        tmp = self.fresh_temp("t")
        pre = pre + lines(
            f"let {tmp}: long long = "
            f"{self.use_helper('print_cstr')}({codes[0]}, 0, -1, false);",
            'print("");')
        return E(f"(int){tmp}", INT, pre, True)

    def libc_fputs(self, node, name):
        self.record_libc(node, name, "print_cstr helper")
        if len(node["args"]) != 2:
            raise Unsupported(node["line"], node["col"],
                              "fputs takes 2 arguments")
        stream = self.stream_arg(node["args"][1], node, name)
        codes, pre, unsafe = self.emit_args(
            {"args": node["args"][:1], "line": node["line"],
             "col": node["col"]}, [("ptr", CHAR)])
        helper = "print_cstr" if stream == "stdout" else \
            "print_cstr_err"
        tmp = self.fresh_temp("t")
        pre = pre + lines(
            f"let {tmp}: long long = {self.use_helper(helper)}"
            f"({codes[0]}, 0, -1, false);")
        return E(f"(int){tmp}", INT, pre, True)

    def libc_putchar(self, node, name):
        self.record_libc(node, name, "extern putchar")
        self.use_extern("putchar",
                        "extern function putchar(c: int): int;")
        codes, pre, unsafe = self.emit_args(node, [INT])
        return E(f"putchar({codes[0]})", INT, pre, True)

    def libc_fputc(self, node, name):
        self.record_libc(node, name, "print single char to stream")
        if len(node["args"]) != 2:
            raise Unsupported(node["line"], node["col"],
                              "fputc takes 2 arguments")
        stream = self.stream_arg(node["args"][1], node, name)
        codes, pre, unsafe = self.emit_args(
            {"args": node["args"][:1], "line": node["line"],
             "col": node["col"]}, [INT])
        if stream == "stdout":
            self.use_extern("putchar",
                            "extern function putchar(c: int): int;")
            return E(f"putchar({codes[0]})", INT, pre, True)
        tmp = self.fresh_temp("t")
        pre = pre + lines(
            f"let {tmp}: int = {codes[0]};",
            f'print(f"{{{tmp}:c}}", end="", file=stderr);')
        return E(tmp, INT, pre, True)

    def libc_getchar(self, node, name):
        self.record_libc(node, name, "extern getchar")
        self.use_extern("getchar",
                        "extern function getchar(): int;")
        if node["args"]:
            raise Unsupported(node["line"], node["col"],
                              "getchar takes no arguments")
        return E("getchar()", INT, [], True)

    def libc_assert(self, node, name):
        self.record_libc(node, name, "check + stderr message + abort")
        if len(node["args"]) != 1:
            raise Unsupported(node["line"], node["col"],
                              "assert takes 1 argument")
        cond = self.convert(self.emit_expr(node["args"][0]), BOOL, node)
        self.use_extern("abort", "extern function abort(): void;")
        pre = list(cond.prelude)
        pre.append((0, f"if !{cond.code} {{"))
        pre += indent_lines(lines(
            f'print("assertion failed at {self.filename}:'
            f'{node["line"]}", file=stderr);',
            "unsafe { abort(); }"))
        pre.append((0, "}"))
        return E("", VOID, pre, cond.unsafe)

    def libc_exit(self, node, name):
        self.record_libc(node, name, "extern exit (flushes stdio)")
        self.use_extern("exit", "extern function exit(code: int): void;")
        codes, pre, unsafe = self.emit_args(node, [INT])
        return E(f"exit({codes[0]})", VOID, pre, True)

    def libc_abort(self, node, name):
        self.record_libc(node, name, "extern abort")
        self.use_extern("abort", "extern function abort(): void;")
        return E("abort()", VOID, [], True)

    def libc_free(self, node, name):
        self.record_libc(node, name, "no-op helper (documented leak; "
                                     "the frontend reserves the free "
                                     "extern name)")
        self.unsafe_site(node, "free",
                         "free lowered to a no-op; memory leaks and "
                         "addresses are never reused")
        self.divergence(node, "free is a no-op",
                        "freed memory is leaked; use-after-free reads "
                        "still see the old contents")
        codes, pre, unsafe = self.emit_args(node, [("ptr", VOID)])
        return E(f"{self.use_helper('free')}({codes[0]})", VOID, pre,
                 True)

    def libc_time(self, node, name):
        self.record_libc(node, name, "extern time")
        self.use_extern("time",
                        "extern function time(t: unsigned long long)"
                        ": long long;")
        if len(node["args"]) != 1:
            raise Unsupported(node["line"], node["col"],
                              "time takes 1 argument")
        arg = self.emit_expr(node["args"][0])
        conv = self.convert(arg, ("ptr", LONG), node)
        tmp = self.fresh_temp("t")
        pre = conv.prelude + lines(
            f"let {tmp}: long long = time({conv.code});")
        if arg.const != 0:
            # store through the pointer as C does
            ptmp = self.fresh_temp("p")
            pre += lines(
                f"if {conv.code} != 0 {{",
                f"    let {ptmp}: long long* = "
                f"int_to_ptr({conv.code});",
                f"    *{ptmp} = {tmp};",
                "}")
        return E(tmp, LONG, pre, True)

    # -- printf format machinery ---------------------------------------------------
    def parse_format(self, fmt, arg_nodes, node):
        """Return list of pieces. Piece dicts:
        literal: {kind, data: bytes}
        text: {kind, code (f-string or string expr), prelude, unsafe}
        cstr: {kind, code (address), width, prec, left, prelude}
        char: {kind, code (int), prelude}
        intfmt: {kind, code (i64 bits value), params..., prelude}
        """
        pieces = []
        args = list(arg_nodes)
        arg_idx = 0
        i = 0
        literal = bytearray()

        def flush_literal():
            if literal:
                pieces.append({"kind": "literal",
                               "data": bytes(literal)})
                literal.clear()

        def next_arg(conv):
            nonlocal arg_idx
            if arg_idx >= len(args):
                raise Unsupported(node["line"], node["col"],
                                  f"not enough arguments for format "
                                  f"%{conv}")
            arg = args[arg_idx]
            arg_idx += 1
            return arg

        while i < len(fmt):
            if fmt[i:i + 1] != b"%":
                literal.append(fmt[i])
                i += 1
                continue
            if fmt[i + 1:i + 2] == b"%":
                literal.append(ord("%"))
                i += 2
                continue
            j = i + 1
            flags = ""
            while j < len(fmt) and chr(fmt[j]) in "-+ #0'":
                flags += chr(fmt[j])
                j += 1
            width = None
            if j < len(fmt) and chr(fmt[j]) == "*":
                raise Unsupported(node["line"], node["col"],
                                  "printf * width is not in the subset")
            start = j
            while j < len(fmt) and chr(fmt[j]).isdigit():
                j += 1
            if j > start:
                width = int(fmt[start:j])
            prec = None
            if j < len(fmt) and chr(fmt[j]) == ".":
                j += 1
                if j < len(fmt) and chr(fmt[j]) == "*":
                    raise Unsupported(node["line"], node["col"],
                                      "printf * precision is not in "
                                      "the subset")
                start = j
                while j < len(fmt) and chr(fmt[j]).isdigit():
                    j += 1
                prec = int(fmt[start:j]) if j > start else 0
            length = ""
            for cand in ("hh", "ll", "h", "l", "z", "t", "j", "q"):
                if fmt[j:j + len(cand)].decode("ascii", "ignore") == cand:
                    length = cand
                    j += len(cand)
                    break
            if j >= len(fmt):
                raise Unsupported(node["line"], node["col"],
                                  "incomplete printf conversion")
            conv = chr(fmt[j])
            j += 1
            if conv == "n":
                raise Unsupported(node["line"], node["col"],
                                  "printf %n is not in the subset")
            if conv not in "diuxXocspfFeEgGaA":
                raise Unsupported(node["line"], node["col"],
                                  f"printf conversion %{conv} is not "
                                  "in the subset")
            if conv in "aA":
                raise Unsupported(node["line"], node["col"],
                                  "printf %a is not in the subset")
            flush_literal()
            arg_node = next_arg(conv)
            piece = self.format_piece(conv, flags, width, prec, length,
                                      arg_node, node)
            pieces.append(piece)
            i = j
        flush_literal()
        if arg_idx < len(args):
            self.divergence(node, "extra printf arguments",
                            "extra arguments are evaluated and ignored, "
                            "as in C")
            for extra in args[arg_idx:]:
                e = self.emit_expr(extra)
                pieces.append({"kind": "discard", "code": e.code,
                               "type": e.type, "prelude": e.prelude,
                               "unsafe": e.unsafe})
        return pieces

    def format_piece(self, conv, flags, width, prec, length, arg_node,
                     node):
        left = "-" in flags
        if conv == "s":
            arg = self.emit_expr(arg_node)
            conv_e = self.convert(arg, ("ptr", CHAR), node)
            self.unsafe_site(node, "printf %s",
                             "string printed through a raw address")
            return {"kind": "cstr", "code": conv_e.code,
                    "width": width or 0, "prec": -1 if prec is None
                    else prec, "left": left, "prelude": conv_e.prelude,
                    "unsafe": True}
        if conv == "c":
            arg = self.convert(self.emit_expr(arg_node), INT, node)
            if width:
                spec = ("<" if left else ">") + str(width) + "c"
                return {"kind": "text",
                        "code": f'f"{{{arg.code}:{spec}}}"',
                        "prelude": arg.prelude, "unsafe": arg.unsafe}
            return {"kind": "char", "code": arg.code,
                    "prelude": arg.prelude, "unsafe": arg.unsafe}
        if conv == "p":
            arg = self.emit_expr(arg_node)
            conv_e = self.convert(arg, ULONG, node)
            self.divergence(node, "printf %p",
                            "%p prints 0x-prefixed hex; a null "
                            "pointer prints 0x0 here, (nil) in glibc")
            # format_int takes i64 bits; pass the address bit pattern
            return {"kind": "intfmt",
                    "code": f"{self.use_helper('u64_to_i64')}"
                            f"({conv_e.code})",
                    "unsigned": True, "base": 16, "upper": False,
                    "prec": -1, "width": width or 0, "left": left,
                    "zero": "0" in flags and not left, "plus": False,
                    "space": False, "alt": True,
                    "prelude": conv_e.prelude, "unsafe": conv_e.unsafe}
        if conv in "fFeEgG":
            arg = self.convert(self.emit_expr(arg_node), DOUBLE, node)
            spec = ""
            if left:
                spec += "<"
            if "+" in flags:
                spec += "+"
            elif " " in flags:
                spec += " "
            if "#" in flags:
                spec += "#"
            if "0" in flags and not left:
                spec += "0"
            if width:
                spec += str(width)
            if prec is not None:
                spec += f".{prec}"
            spec += conv
            return {"kind": "text",
                    "code": f'f"{{{arg.code}:{spec}}}"',
                    "prelude": arg.prelude, "unsafe": arg.unsafe}
        # integer conversions
        signed = conv in "di"
        if length in ("l", "ll", "z", "t", "j", "q"):
            expected = LONG if signed else ULONG
        else:
            expected = INT if signed else UINT
        arg = self.emit_expr(arg_node)
        if length == "hh":
            narrow = CHAR if signed else UCHAR
            arg = self.convert(self.convert(arg, narrow, node),
                               expected, node)
        elif length == "h":
            narrow = SHORT if signed else USHORT
            arg = self.convert(self.convert(arg, narrow, node),
                               expected, node)
        else:
            arg = self.convert(arg, expected, node)
        if arg.const is not None and isinstance(arg.const, int) and \
                not (-(1 << 63) <= arg.const < (1 << 63)):
            tmp = self.fresh_temp("t")
            pre = arg.prelude + lines(
                f"let {tmp}: {type_name(expected)} = {arg.code};")
            arg = E(tmp, expected, pre, arg.unsafe)
        # precision or # flag need the exact C formatter helper
        # (Python-style #x prints 0x0 for zero; C prints 0)
        if prec is not None or "#" in flags:
            bits = self.convert(arg, LONG, node) if signed else \
                self.convert(arg, ULONG, node)
            # format_int takes i64 bits; for unsigned pass bit pattern
            if not signed and expected == ULONG:
                code = f"{self.use_helper('u64_to_i64')}({bits.code})"
            elif not signed:
                code = f"(long long)({bits.code})"
            else:
                code = bits.code
            base = {"d": 10, "i": 10, "u": 10, "x": 16, "X": 16,
                    "o": 8}[conv]
            return {"kind": "intfmt", "code": code,
                    "unsigned": not signed, "base": base,
                    "upper": conv == "X",
                    "prec": -1 if prec is None else prec,
                    "width": width or 0, "left": left,
                    "zero": "0" in flags and not left,
                    "plus": "+" in flags, "space": " " in flags,
                    "alt": "#" in flags,
                    "prelude": bits.prelude, "unsafe": bits.unsafe}
        spec = ""
        if left:
            spec += "<"
        if "+" in flags and signed:
            spec += "+"
        elif " " in flags and signed:
            spec += " "
        if "#" in flags and conv in "xX":
            spec += "#"
        if "0" in flags and not left:
            spec += "0"
        if width:
            spec += str(width)
        spec += {"d": "d", "i": "d", "u": "d", "x": "x", "X": "X",
                 "o": "o"}[conv]
        if spec == "d":
            return {"kind": "text", "code": f'f"{{{arg.code}}}"',
                    "prelude": arg.prelude, "unsafe": arg.unsafe}
        return {"kind": "text", "code": f'f"{{{arg.code}:{spec}}}"',
                "prelude": arg.prelude, "unsafe": arg.unsafe}

    def literal_string_code(self, data):
        """Nox string literal for bytes, or None if not spellable."""
        if all(32 <= b < 127 or b in (10, 9, 13) for b in data):
            text = data.decode("ascii")
            esc = (text.replace("\\", "\\\\").replace('"', '\\"')
                   .replace("\n", "\\n").replace("\t", "\\t")
                   .replace("\r", "\\r"))
            return f'"{esc}"'
        return None

    def render_printf(self, fmt, arg_nodes, node, stream):
        pieces = self.parse_format(fmt, arg_nodes, node)
        discard = getattr(self, "_discard", False)
        if discard:
            combined = self.combine_printf_pieces(pieces, stream)
            if combined is not None:
                return combined
        total = self.fresh_temp("n")
        ls = [] if discard else lines(f"let {total}: long long = 0;")
        unsafe = False
        file_arg = "" if stream == "stdout" else ", file=stderr"
        for piece in pieces:
            ls += piece.get("prelude", [])
            unsafe = unsafe or piece.get("unsafe", False)
            k = piece["kind"]
            if k == "literal":
                data = piece["data"]
                code = self.literal_string_code(data)
                if code is not None:
                    ls.append((0, f'print({code}, end=""{file_arg});'))
                else:
                    for b in data:
                        ls.append((0, f'print(f"{{{b}:c}}", '
                                      f'end=""{file_arg});'))
                if not discard:
                    ls.append((0, f"{total} = {total} + {len(data)};"))
            elif k == "text":
                tmp = self.fresh_temp("s")
                ls.append((0, f"let {tmp}: string = {piece['code']};"))
                ls.append((0, f'print({tmp}, end=""{file_arg});'))
                if not discard:
                    ls.append((0, f"{total} = {total} + len({tmp});"))
            elif k == "cstr":
                helper = "print_cstr" if stream == "stdout" else \
                    "print_cstr_err"
                if discard:
                    ls.append((0, f"let _{self.fresh_temp('t')}: "
                                  "long long = "
                                  f"{self.use_helper(helper)}"
                                  f"({piece['code']}, {piece['width']}, "
                                  f"{piece['prec']}, "
                                  f"{'true' if piece['left'] else 'false'});"))
                else:
                    ls.append((0, f"{total} = {total} + "
                                  f"{self.use_helper(helper)}"
                                  f"({piece['code']}, {piece['width']}, "
                                  f"{piece['prec']}, "
                                  f"{'true' if piece['left'] else 'false'});"))
                unsafe = True
            elif k == "char":
                if stream == "stdout":
                    self.use_extern(
                        "putchar",
                        "extern function putchar(c: int): int;")
                    tmp = self.fresh_temp("t")
                    ls.append((0, f"let {tmp}: int = "
                                  f"putchar({piece['code']});"))
                    unsafe = True
                else:
                    ls.append((0, f'print(f"{{{piece["code"]}:c}}", '
                                  f'end="", file=stderr);'))
                if not discard:
                    ls.append((0, f"{total} = {total} + 1;"))
            elif k == "intfmt":
                if discard:
                    ls.append((0, f"let _{self.fresh_temp('t')}: "
                                  "long long = "
                                  f"{self.intfmt_call(piece, '0', '-1')};"))
                else:
                    ls.append((0, f"{total} = {total} + "
                                  f"{self.intfmt_call(piece, '0', '-1')};"))
                unsafe = True
            elif k == "discard":
                tmp = self.fresh_temp("t")
                if piece["type"][0] != "void":
                    ls.append((0, f"let _{tmp} = {piece['code']};"))
        if discard:
            return E("", VOID, ls, unsafe)
        return E(f"(int){total}", INT, ls, unsafe)

    def combine_printf_pieces(self, pieces, stream):
        """printf with discarded result and only literal / f-string
        pieces becomes a single print(f"...", end="") statement."""
        file_arg = "" if stream == "stdout" else ", file=stderr"
        ls = []
        unsafe = False
        buf = []
        buf_active = False

        def flush():
            nonlocal buf, buf_active
            if buf_active:
                text = "".join(buf)
                if text.endswith("\\n") and "\\n" not in text[:-2]:
                    ls.append((0, f'print(f"{text[:-2]}"{file_arg});'))
                else:
                    ls.append((0, f'print(f"{text}", end=""'
                                  f"{file_arg});"))
                buf = []
                buf_active = False

        for piece in pieces:
            # hoisted work must stay interleaved with the prints
            # (e.g. printf("%d %d", i++, i)); only combine when no
            # piece carries a prelude
            if piece.get("prelude"):
                return None
            k = piece["kind"]
            if k == "literal":
                code = self.literal_string_code(piece["data"])
                if code is None:
                    return None
                inner = code[1:-1].replace("{", "{{").replace(
                    "}", "}}")
                ls += piece.get("prelude", [])
                buf.append(inner)
                buf_active = True
            elif k == "text" and piece["code"].startswith('f"'):
                ls += piece.get("prelude", [])
                unsafe = unsafe or piece.get("unsafe", False)
                buf.append(piece["code"][2:-1])
                buf_active = True
            elif k == "discard":
                flush()
                ls += piece.get("prelude", [])
                unsafe = unsafe or piece.get("unsafe", False)
                if piece["type"][0] != "void":
                    ls.append((0, f"let _{self.fresh_temp('t')} = "
                                  f"{piece['code']};"))
            else:
                return None
        flush()
        return E("", VOID, ls, unsafe)

    def intfmt_call(self, piece, dst_code, limit_code):
        def b(v):
            return "true" if v else "false"
        return (f"{self.use_helper('format_int')}({dst_code}, "
                f"{piece['code']}, {b(piece['unsigned'])}, "
                f"{piece['base']}, {b(piece['upper'])}, {piece['prec']}, "
                f"{piece['width']}, {b(piece['left'])}, "
                f"{b(piece['zero'])}, {b(piece['plus'])}, "
                f"{b(piece['space'])}, {b(piece['alt'])}, {limit_code})")

    def render_sprintf(self, fmt, dst_node, size_node, arg_nodes, node):
        pieces = self.parse_format(fmt, arg_nodes, node)
        dst = self.convert(self.emit_expr(dst_node), ("ptr", CHAR),
                           node)
        dst_tmp = self.fresh_temp("dst")
        pos = self.fresh_temp("pos")
        total = self.fresh_temp("n")
        ls = list(dst.prelude)
        ls.append((0, f"let {dst_tmp}: unsigned long long = "
                      f"{dst.code};"))
        ls.append((0, f"let {pos}: long long = 0;"))
        ls.append((0, f"let {total}: long long = 0;"))
        limit_tmp = None
        if size_node is not None:
            size = self.convert(self.emit_expr(size_node), LONG, node)
            ls += size.prelude
            limit_tmp = self.fresh_temp("lim")
            ls.append((0, f"let {limit_tmp}: long long = {size.code};"))
        for piece in pieces:
            ls += piece.get("prelude", [])
            k = piece["kind"]
            if k == "discard":
                if piece["type"][0] != "void":
                    ls.append((0, f"let _{self.fresh_temp('t')} = "
                                  f"{piece['code']};"))
                continue
            # piece length expression and write action
            if k == "literal":
                data = piece["data"]
                code = self.literal_string_code(data)
                if code is not None:
                    src = f"string_addr({code})"
                    ls += self.sprintf_write(src, str(len(data)),
                                             dst_tmp, pos, total,
                                             limit_tmp)
                else:
                    for b in data:
                        ls += self.sprintf_write_byte(b, dst_tmp, pos,
                                                      total, limit_tmp)
            elif k == "text":
                tmp = self.fresh_temp("s")
                ls.append((0, f"let {tmp}: string = {piece['code']};"))
                ls += self.sprintf_write(f"string_addr({tmp})",
                                         f"len({tmp})", dst_tmp, pos,
                                         total, limit_tmp)
            elif k == "cstr":
                # write with width/precision via helper; length from
                # the same helper in count-only mode is not available,
                # so compute shown length first
                shown = self.fresh_temp("n")
                ls.append((0, f"let {shown}: long long = "
                              f"{self.use_helper('cstr_shown_len')}"
                              f"({piece['code']}, {piece['width']}, "
                              f"{piece['prec']});"))
                if limit_tmp is None:
                    ls.append((0, f"{pos} = {pos} + "
                                  f"{self.use_helper('write_cstr_prec')}"
                                  f"({dst_tmp} + (unsigned long long)"
                                  f"{pos}, {piece['code']}, "
                                  f"{piece['width']}, {piece['prec']}, "
                                  f"{'true' if piece['left'] else 'false'});"))
                else:
                    rem = self.fresh_temp("rem")
                    ls.append((0, f"let {rem}: long long = "
                                  f"{limit_tmp} - 1 - {pos};"))
                    ls.append((0, f"if {rem} < 0 {{ {rem} = 0; }}"))
                    ls.append((0, f"{pos} = {pos} + "
                                  f"{self.use_helper('write_cstr_prec_limit')}"
                                  f"({dst_tmp} + (unsigned long long)"
                                  f"{pos}, {piece['code']}, "
                                  f"{piece['width']}, {piece['prec']}, "
                                  f"{'true' if piece['left'] else 'false'}, "
                                  f"{rem});"))
                ls.append((0, f"{total} = {total} + {shown};"))
            elif k == "char":
                ls += self.sprintf_write_byte(piece["code"], dst_tmp,
                                              pos, total, limit_tmp,
                                              is_code=True)
            elif k == "intfmt":
                if limit_tmp is None:
                    ls.append((0, f"{pos} = {pos} + "
                                  f"{self.intfmt_call(piece, f'{dst_tmp} + (unsigned long long){pos}', '-1')};"))
                    ls.append((0, f"{total} = {pos};"))
                else:
                    rem = self.fresh_temp("rem")
                    ls.append((0, f"let {rem}: long long = "
                                  f"{limit_tmp} - 1 - {pos};"))
                    ls.append((0, f"if {rem} < 0 {{ {rem} = 0; }}"))
                    written = self.fresh_temp("n")
                    ls.append((0, f"let {written}: long long = "
                                  f"{self.intfmt_call(piece, f'{dst_tmp} + (unsigned long long){pos}', rem)};"))
                    ls.append((0, f"{total} = {total} + {written};"))
                    ls.append((0, f"if {written} < {rem} "
                                  f"{{ {pos} = {pos} + {written}; }} "
                                  f"else {{ {pos} = {pos} + {rem}; }}"))
        # terminator
        ptmp = self.fresh_temp("p")
        if limit_tmp is None:
            ls.append((0, f"let {ptmp}: char* = int_to_ptr({dst_tmp} + "
                          f"(unsigned long long){pos});"))
            ls.append((0, f"*{ptmp} = 0;"))
            return E(f"(int){pos}", INT, ls, True)
        ls.append((0, f"if {limit_tmp} > 0 {{"))
        ls.append((1, f"let {ptmp}: char* = int_to_ptr({dst_tmp} + "
                      f"(unsigned long long){pos});"))
        ls.append((1, f"*{ptmp} = 0;"))
        ls.append((0, "}"))
        return E(f"(int){total}", INT, ls, True)

    def sprintf_write(self, src_code, len_code, dst_tmp, pos, total,
                      limit_tmp):
        ls = []
        if limit_tmp is None:
            ls.append((0, f"{pos} = {pos} + "
                          f"{self.use_helper('write_cstr')}"
                          f"({dst_tmp} + (unsigned long long){pos}, "
                          f"{src_code});"))
            ls.append((0, f"{total} = {pos};"))
        else:
            rem = self.fresh_temp("rem")
            ls.append((0, f"let {rem}: long long = {limit_tmp} - 1 - "
                          f"{pos};"))
            ls.append((0, f"if {rem} < 0 {{ {rem} = 0; }}"))
            ls.append((0, f"{pos} = {pos} + "
                          f"{self.use_helper('write_cstr_limit')}"
                          f"({dst_tmp} + (unsigned long long){pos}, "
                          f"{src_code}, {rem});"))
            ls.append((0, f"{total} = {total} + {len_code};"))
        return ls

    def sprintf_write_byte(self, byte, dst_tmp, pos, total, limit_tmp,
                           is_code=False):
        ls = []
        code = byte if is_code else str(byte)
        store = lines(
            f"let {self.fresh_temp('p')}: char* = int_to_ptr("
            f"{dst_tmp} + (unsigned long long){pos});")
        ptmp = store[0][1].split(":")[0].replace("let ", "")
        store.append((0, f"*{ptmp} = (char)({code});"))
        if limit_tmp is None:
            ls += store
            ls.append((0, f"{pos} = {pos} + 1;"))
            ls.append((0, f"{total} = {pos};"))
        else:
            ls.append((0, f"if {pos} < {limit_tmp} - 1 {{"))
            ls += indent_lines(store)
            ls.append((1, f"{pos} = {pos} + 1;"))
            ls.append((0, "}"))
            ls.append((0, f"{total} = {total} + 1;"))
        return ls
