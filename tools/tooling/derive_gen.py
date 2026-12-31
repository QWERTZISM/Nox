#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Derive validation and code generation (item 14).

Split from derive.py for file size: derive_parse.py parses
declarations, this module validates field shapes and emits
ordinary Nox source lines, derive.py assembles files.
"""
try:
    from .derive_parse import (Generator, I64_MAX, INT_TYPES,
                               Type, snake)
    from .lex import ToolError
except ImportError:  # standalone script run
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tooling.derive_parse import (Generator, I64_MAX,
                                      INT_TYPES, Type, snake)
    from tooling.lex import ToolError

# --------------------------------------------------------- generation
# Generated bodies are (indent_level, text) line lists; the
# formatter canonicalizes spacing/indentation afterwards.

def render(lines, base=0):
    return "\n".join("    " * (base + level) + text
                     for level, text in lines if text != "")


class Body:
    def __init__(self):
        self.lines = []

    def add(self, level, text):
        self.lines.append((level, text))


def fnv_seed(name):
    h = 14695981039346656037
    for byte in name.encode():
        h = ((h ^ byte) * 1099511628211) % (1 << 64)
    return h


class Codegen(Generator):
    # ---- eq ----
    def eq_stmts(self, body, level, typ, a, b, stack):
        cat = self.classify(typ, stack)
        if cat in ("int", "bool", "float", "string"):
            body.add(level, f"if {a} != {b} {{ return false; }}")
        elif cat == "String":
            body.add(level, f"if !{a}.equals_owned({b}.clone()) "
                            f"{{ return false; }}")
        elif cat in ("struct", "class"):
            nested = self.src.decls[typ.name]
            for field in nested.fields:
                self.eq_stmts(body, level, field.type,
                              f"{a}.{field.name}",
                              f"{b}.{field.name}",
                              stack + (typ.name,))
        elif cat == "Vector":
            body.add(level, f"if {a}.length() != {b}.length() "
                            f"{{ return false; }}")
            idx = self.fresh("i")
            ea, eb = self.fresh("a"), self.fresh("b")
            body.add(level, f"for {idx} in range(0, "
                            f"{a}.length()) {{")
            body.add(level + 1, f"let {ea} = {a}.at({idx});")
            body.add(level + 1, f"let {eb} = {b}.at({idx});")
            self.eq_stmts(body, level + 1, typ.args[0], ea, eb,
                          stack)
            body.add(level, "}")
        elif cat == "Option":
            body.add(level, f"if {a}.is_some() != {b}.is_some() "
                            f"{{ return false; }}")
            ea, eb = self.fresh("a"), self.fresh("b")
            body.add(level, f"if {a}.is_some() {{")
            body.add(level + 1, f"let {ea} = {a}.unwrap();")
            body.add(level + 1, f"let {eb} = {b}.unwrap();")
            self.eq_stmts(body, level + 1, typ.args[0], ea, eb,
                          stack)
            body.add(level, "}")

    # ---- hash ----
    def hash_stmts(self, body, level, typ, expr, stack):
        cat = self.classify(typ, stack)
        if cat == "int":
            signed = INT_TYPES[typ.name][0]
            if signed:
                body.add(level, f"h = derive_mix(h, "
                                f"derive_bits_i64("
                                f"(long long){expr}));")
            else:
                body.add(level, f"h = derive_mix(h, "
                                f"(unsigned long long){expr});")
        elif cat == "bool":
            body.add(level, f"if {expr} {{ h = derive_mix(h, 1); }}"
                            f" else {{ h = derive_mix(h, 0); }}")
        elif cat == "float":
            text = self.fresh("text")
            idx = self.fresh("i")
            norm = self.fresh("norm")
            body.add(level, f"let {norm}: double = "
                            f"(double){expr};")
            body.add(level, f"if {norm} == 0.0 "
                            f"{{ {norm} = 0.0; }}")
            body.add(level, f"let {text} = pyi_double_text("
                            f"{norm});")
            body.add(level, f"h = derive_mix(h, (unsigned long "
                            f"long){text}.length());")
            body.add(level, f"for {idx} in range(0, "
                            f"{text}.length()) {{")
            body.add(level + 1, f"h = derive_mix(h, (unsigned "
                                f"long long){text}.byte_at("
                                f"{idx}));")
            body.add(level, "}")
        elif cat == "string":
            idx = self.fresh("i")
            text = self.fresh("text")
            body.add(level, f"let {text} = String.from({expr});")
            body.add(level, f"h = derive_mix(h, (unsigned long "
                            f"long){text}.length());")
            body.add(level, f"for {idx} in range(0, "
                            f"{text}.length()) {{")
            body.add(level + 1, f"h = derive_mix(h, (unsigned "
                                f"long long){text}.byte_at("
                                f"{idx}));")
            body.add(level, "}")
        elif cat == "String":
            idx = self.fresh("i")
            body.add(level, f"h = derive_mix(h, (unsigned long "
                            f"long){expr}.length());")
            body.add(level, f"for {idx} in range(0, "
                            f"{expr}.length()) {{")
            body.add(level + 1, f"h = derive_mix(h, (unsigned "
                                f"long long){expr}.byte_at("
                                f"{idx}));")
            body.add(level, "}")
        elif cat in ("struct", "class"):
            nested = self.src.decls[typ.name]
            for field in nested.fields:
                self.hash_stmts(body, level, field.type,
                                f"{expr}.{field.name}",
                                stack + (typ.name,))
        elif cat == "Vector":
            idx, elem = self.fresh("i"), self.fresh("e")
            body.add(level, f"h = derive_mix(h, (unsigned long "
                            f"long){expr}.length());")
            body.add(level, f"for {idx} in range(0, "
                            f"{expr}.length()) {{")
            body.add(level + 1, f"let {elem} = {expr}.at({idx});")
            self.hash_stmts(body, level + 1, typ.args[0], elem,
                            stack)
            body.add(level, "}")
        elif cat == "Option":
            elem = self.fresh("e")
            body.add(level, f"if {expr}.is_none() {{")
            body.add(level + 1, "h = derive_mix(h, 0);")
            body.add(level, "} else {")
            body.add(level + 1, "h = derive_mix(h, 1);")
            body.add(level + 1, f"let {elem} = {expr}.unwrap();")
            self.hash_stmts(body, level + 1, typ.args[0], elem,
                            stack)
            body.add(level, "}")

    # ---- clone ----
    def clone_expr(self, body, level, typ, expr, stack):
        cat = self.classify(typ, stack)
        if cat in ("int", "bool", "float", "string"):
            return expr
        if cat == "String":
            return f"{expr}.clone()"
        if cat == "Vector":
            return f"{expr}.clone()"
        if cat in ("struct", "class"):
            nested = self.src.decls[typ.name]
            args = [self.clone_expr(body, level, field.type,
                                    f"{expr}.{field.name}",
                                    stack + (typ.name,))
                    for field in nested.fields]
            return f"{typ.name}({', '.join(args)})"
        if cat == "Option":
            out = self.fresh("opt")
            elem = self.fresh("e")
            body.add(level, f"let {out} = {typ.text()}();")
            body.add(level, f"if {expr}.is_some() {{")
            body.add(level + 1, f"let {elem} = {expr}.unwrap();")
            inner = self.clone_expr(body, level + 1,
                                    typ.args[0], elem, stack)
            body.add(level + 1, f"{out}.replace({inner});")
            body.add(level, "}")
            return f"move {out}"
        raise AssertionError(cat)

    # ---- debug ----
    def debug_stmts(self, body, level, typ, expr, stack):
        cat = self.classify(typ, stack)
        if cat == "int":
            if INT_TYPES[typ.name][0]:
                body.add(level, f"out.append_i64((long long)"
                                f"{expr});")
            else:
                body.add(level, f"out.append_u64((unsigned long "
                                f"long){expr});")
        elif cat == "bool":
            body.add(level, f"if {expr} {{ out.append(\"true\"); }}"
                            f" else {{ out.append(\"false\"); }}")
        elif cat == "float":
            text = self.fresh("text")
            body.add(level, f"let {text} = pyi_double_text("
                            f"(double){expr});")
            body.add(level, f"out.append_owned(move {text});")
        elif cat == "string":
            esc = self.fresh("esc")
            body.add(level, 'out.append("\\"");')
            body.add(level, f"let {esc} = derive_escape("
                            f"String.from({expr}));")
            body.add(level, f"out.append_owned(move {esc});")
            body.add(level, 'out.append("\\"");')
        elif cat == "String":
            esc = self.fresh("esc")
            body.add(level, 'out.append("\\"");')
            body.add(level, f"let {esc} = derive_escape("
                            f"{expr}.clone());")
            body.add(level, f"out.append_owned(move {esc});")
            body.add(level, 'out.append("\\"");')
        elif cat in ("struct", "class"):
            nested = self.src.decls[typ.name]
            if not nested.fields:
                body.add(level, f'out.append("{typ.name} {{ }}");')
                return
            body.add(level, f'out.append("{typ.name} {{ ");')
            for pos, field in enumerate(nested.fields):
                if pos:
                    body.add(level, 'out.append(", ");')
                body.add(level, f'out.append("{field.name}: ");')
                self.debug_stmts(body, level, field.type,
                                 f"{expr}.{field.name}",
                                 stack + (typ.name,))
            body.add(level, 'out.append(" }");')
        elif cat == "Vector":
            idx, elem = self.fresh("i"), self.fresh("e")
            body.add(level, 'out.append("[");')
            body.add(level, f"for {idx} in range(0, "
                            f"{expr}.length()) {{")
            body.add(level + 1, f"if {idx} > 0 "
                                f"{{ out.append(\", \"); }}")
            body.add(level + 1, f"let {elem} = {expr}.at({idx});")
            self.debug_stmts(body, level + 1, typ.args[0], elem,
                             stack)
            body.add(level, "}")
            body.add(level, 'out.append("]");')
        elif cat == "Option":
            elem = self.fresh("e")
            body.add(level, f"if {expr}.is_none() {{")
            body.add(level + 1, 'out.append("None");')
            body.add(level, "} else {")
            body.add(level + 1, 'out.append("Some(");')
            body.add(level + 1, f"let {elem} = {expr}.unwrap();")
            self.debug_stmts(body, level + 1, typ.args[0], elem,
                             stack)
            body.add(level + 1, 'out.append(")");')
            body.add(level, "}")

    # ---- json ----
    def json_kind(self, typ, stack):
        cat = self.classify(typ, stack)
        return {"int": "int", "float": "float", "bool": "bool",
                "string": "string", "String": "string",
                "struct": "object", "class": "object",
                "Vector": "array"}[cat]

    def json_spec_stmts(self, body, level, decl, spec_var, stack):
        for field in decl.fields:
            self.json_spec_field(body, level, field, spec_var,
                                 stack)

    def json_spec_field(self, body, level, field, spec_var,
                        stack):
        typ = field.type
        cat = self.classify(typ, stack)
        name = field.name
        idx = self.fresh("f")
        if cat == "Option":
            inner = typ.args[0]
            inner_cat = self.classify(inner, stack)
            kind = self.json_kind(inner, stack)
            body.add(level, f"let {idx} = codec.optional_field("
                            f"{spec_var}, \"{name}\", "
                            f"\"{kind}\");")
            if inner_cat in ("struct", "class"):
                child = self.fresh("spec")
                body.add(level, f"let {child} = codec.add_spec("
                                f"\"{inner.name}\");")
                self.json_spec_stmts(
                    body, level, self.src.decls[inner.name],
                    child, stack + (inner.name,))
                ok = self.fresh("ok")
                body.add(level, f"let {ok} = codec.field_elem("
                                f"{idx}, \"object\", {child});")
            elif inner_cat == "Vector":
                elem = inner.args[0]
                elem_cat = self.classify(elem, stack)
                if elem_cat in ("struct", "class"):
                    child = self.fresh("spec")
                    body.add(level, f"let {child} = "
                                    f"codec.add_spec("
                                    f"\"{elem.name}\");")
                    self.json_spec_stmts(
                        body, level, self.src.decls[elem.name],
                        child, stack + (elem.name,))
                    ok = self.fresh("ok")
                    body.add(level, f"let {ok} = "
                                    f"codec.field_elem({idx}, "
                                    f"\"object\", {child});")
                else:
                    ok = self.fresh("ok")
                    body.add(level, f"let {ok} = "
                                    f"codec.field_elem({idx}, "
                                    f"\"{self.json_kind(elem, stack)}\", -1);")
            return
        if cat in ("struct", "class"):
            child = self.fresh("spec")
            body.add(level, f"let {child} = codec.add_spec("
                            f"\"{typ.name}\");")
            self.json_spec_stmts(body, level,
                                 self.src.decls[typ.name], child,
                                 stack + (typ.name,))
            body.add(level, f"let {idx} = codec.object_field("
                            f"{spec_var}, \"{name}\", {child});")
        elif cat == "Vector":
            elem = typ.args[0]
            elem_cat = self.classify(elem, stack)
            if elem_cat in ("struct", "class"):
                child = self.fresh("spec")
                body.add(level, f"let {child} = codec.add_spec("
                                f"\"{elem.name}\");")
                self.json_spec_stmts(
                    body, level, self.src.decls[elem.name],
                    child, stack + (elem.name,))
                body.add(level, f"let {idx} = "
                                f"codec.array_object_field("
                                f"{spec_var}, \"{name}\", "
                                f"{child});")
            else:
                body.add(level, f"let {idx} = codec.array_field("
                                f"{spec_var}, \"{name}\", "
                                f"\"{self.json_kind(elem, stack)}\");")
        else:
            body.add(level, f"let {idx} = codec.field("
                            f"{spec_var}, \"{name}\", "
                            f"\"{self.json_kind(typ, stack)}\");")

    def json_build_value(self, body, level, typ, expr, stack,
                         err_type):
        """Statements + PyJsonValue temp var name for expr."""
        cat = self.classify(typ, stack)
        out = self.fresh("json")
        if cat == "int":
            self.json_int_guard(body, level, typ, expr, err_type)
            body.add(level, f"let {out} = json_int((long long)"
                            f"{expr});")
        elif cat == "float":
            body.add(level, f"let {out} = json_double((double)"
                            f"{expr});")
        elif cat == "bool":
            body.add(level, f"let {out} = json_bool({expr});")
        elif cat == "string":
            body.add(level, f"let {out} = json_string("
                            f"String.from({expr}));")
        elif cat == "String":
            body.add(level, f"let {out} = json_string("
                            f"{expr}.clone());")
        elif cat in ("struct", "class"):
            builder = self.fresh("builder")
            body.add(level, f"let {builder} = "
                            f"json_object_builder();")
            nested = self.src.decls[typ.name]
            for field in nested.fields:
                self.json_build_field(
                    body, level, builder, field,
                    f"{expr}.{field.name}",
                    stack + (typ.name,), err_type)
            body.add(level, f"let {out} = {builder}.build();")
        elif cat == "Vector":
            idx, elem = self.fresh("i"), self.fresh("e")
            body.add(level, f"let {out} = json_array();")
            body.add(level, f"for {idx} in range(0, "
                            f"{expr}.length()) {{")
            body.add(level + 1, f"let {elem} = {expr}.at({idx});")
            value = self.json_build_value(
                body, level + 1, typ.args[0], elem, stack,
                err_type)
            body.add(level + 1, f"{out}.append(move {value});")
            body.add(level, "}")
        elif cat == "Option":
            # Only reached for vector elements / nested spots
            # where absence is JSON null; field-level options
            # omit the key instead (json_build_field).
            elem = self.fresh("e")
            body.add(level, f"let {out} = json_null();")
            body.add(level, f"if {expr}.is_some() {{")
            body.add(level + 1, f"let {elem} = {expr}.unwrap();")
            value = self.json_build_value(
                body, level + 1, typ.args[0], elem, stack,
                err_type)
            body.add(level + 1, f"{out} = move {value};")
            body.add(level, "}")
        return out

    def json_int_guard(self, body, level, typ, expr, err_type):
        signed, _lo, hi = INT_TYPES[typ.name]
        if not signed and hi is None:
            body.add(level, f"if {expr} > {I64_MAX} {{ return "
                            f"Result<{err_type}, int>.err(5); }}")

    def json_build_field(self, body, level, builder, field,
                         expr, stack, err_type):
        typ = field.type
        cat = self.classify(typ, stack)
        name = field.name
        if cat == "Option":
            elem = self.fresh("e")
            body.add(level, f"if {expr}.is_some() {{")
            body.add(level + 1, f"let {elem} = {expr}.unwrap();")
            value = self.json_build_value(
                body, level + 1, typ.args[0], elem, stack,
                err_type)
            body.add(level + 1, f"{builder}.set_value("
                                f"\"{name}\", move {value});")
            body.add(level, "}")
            return
        if cat == "int":
            self.json_int_guard(body, level, typ, expr, err_type)
            body.add(level, f"{builder}.set_int(\"{name}\", "
                            f"(long long){expr});")
        elif cat == "float":
            body.add(level, f"{builder}.set_float(\"{name}\", "
                            f"(double){expr});")
        elif cat == "bool":
            body.add(level, f"{builder}.set_bool(\"{name}\", "
                            f"{expr});")
        elif cat == "string":
            body.add(level, f"{builder}.set_string(\"{name}\", "
                            f"{expr});")
        elif cat == "String":
            body.add(level, f"{builder}.set_string_owned("
                            f"\"{name}\", {expr}.clone());")
        else:
            value = self.json_build_value(body, level, typ, expr,
                                          stack, err_type)
            body.add(level, f"{builder}.set_value(\"{name}\", "
                            f"move {value});")

    def json_parse_value(self, body, level, typ, value_var,
                         stack, err_type):
        """Extract typ from a PyJsonValue temp; returns expr."""
        cat = self.classify(typ, stack)
        raw = self.fresh("v")
        if cat == "int":
            body.add(level, f"if {value_var}.kind != 2 {{ return "
                            f"Result<{err_type}, int>.err(2); }}")
            return self.int_from_i64(body, level, typ,
                                     f"{value_var}.int_value",
                                     err_type, 5)
        if cat == "float":
            body.add(level, f"let {raw} = {value_var}.as_double();")
            body.add(level, f"if {raw}.is_err() {{ return "
                            f"Result<{err_type}, int>.err("
                            f"{raw}.unwrap_err()); }}")
            return self.float_from_double(
                body, level, typ, f"{raw}.take()", err_type, 5)
        if cat == "bool":
            body.add(level, f"if {value_var}.kind != 1 {{ return "
                            f"Result<{err_type}, int>.err(2); }}")
            return f"{value_var}.bool_value"
        if cat in ("string", "String"):
            body.add(level, f"let {raw} = {value_var}.as_string();")
            body.add(level, f"if {raw}.is_err() {{ return "
                            f"Result<{err_type}, int>.err("
                            f"{raw}.unwrap_err()); }}")
            text = self.fresh("text")
            body.add(level, f"let {text} = {raw}.take();")
            if cat == "String":
                return f"move {text}"
            return f"{text}.to_string()"
        if cat in ("struct", "class"):
            body.add(level, f"if {value_var}.kind != 6 {{ return "
                            f"Result<{err_type}, int>.err(2); }}")
            nested = self.src.decls[typ.name]
            args = []
            for field in nested.fields:
                args.append(self.json_parse_field(
                    body, level, field, value_var,
                    stack + (typ.name,), err_type))
            return f"{typ.name}({', '.join(args)})"
        if cat == "Vector":
            arr = value_var
            body.add(level, f"if {arr}.kind != 5 {{ return "
                            f"Result<{err_type}, int>.err(2); }}")
            out = self.fresh("vec")
            idx = self.fresh("i")
            opt = self.fresh("opt")
            elem = self.fresh("e")
            body.add(level, f"let {out} = {typ.text()}();")
            body.add(level, f"for {idx} in range(0, "
                            f"{arr}.length()) {{")
            body.add(level + 1, f"let {opt} = {arr}.at({idx});")
            body.add(level + 1, f"if {opt}.is_none() {{ return "
                                f"Result<{err_type}, int>"
                                f".err(2); }}")
            body.add(level + 1, f"let {elem} = {opt}.take();")
            value = self.json_parse_value(
                body, level + 1, typ.args[0], elem, stack,
                err_type)
            body.add(level + 1, f"{out}.push({value});")
            body.add(level, "}")
            return f"move {out}"
        if cat == "Option":
            out = self.fresh("opt")
            body.add(level, f"let {out} = {typ.text()}();")
            body.add(level, f"if {value_var}.kind != 0 {{")
            value = self.json_parse_value(
                body, level + 1, typ.args[0], value_var, stack,
                err_type)
            body.add(level + 1, f"{out}.replace({value});")
            body.add(level, "}")
            return f"move {out}"
        raise AssertionError(cat)

    def json_parse_field(self, body, level, field, value_var,
                         stack, err_type):
        typ = field.type
        cat = self.classify(typ, stack)
        name = field.name
        raw = self.fresh("v")
        if cat == "Option":
            out = self.fresh("opt")
            body.add(level, f"let {out} = {typ.text()}();")
            body.add(level, f"if jc_has({value_var}.clone(), "
                            f"\"{name}\") {{")
            body.add(level + 1, f"let {raw} = jc_get("
                                f"{value_var}.clone(), "
                                f"\"{name}\");")
            body.add(level + 1, f"if {raw}.is_err() {{ return "
                                f"Result<{err_type}, int>.err("
                                f"{raw}.unwrap_err()); }}")
            elem = self.fresh("e")
            body.add(level + 1, f"let {elem} = {raw}.take();")
            value = self.json_parse_value(
                body, level + 1, typ.args[0], elem, stack,
                err_type)
            body.add(level + 1, f"{out}.replace({value});")
            body.add(level, "}")
            return f"move {out}"
        getters = {"int": "jc_get_int", "float": "jc_get_float",
                   "bool": "jc_get_bool",
                   "string": "jc_get_string",
                   "String": "jc_get_string",
                   "Vector": "jc_get_array",
                   "struct": "jc_get_object",
                   "class": "jc_get_object"}
        body.add(level, f"let {raw} = {getters[cat]}("
                        f"{value_var}.clone(), \"{name}\");")
        body.add(level, f"if {raw}.is_err() {{ return "
                        f"Result<{err_type}, int>.err("
                        f"{raw}.unwrap_err()); }}")
        taken = self.fresh("t")
        body.add(level, f"let {taken} = {raw}.take();")
        if cat == "int":
            return self.int_from_i64(body, level, typ, taken,
                                     err_type, 5)
        if cat == "float":
            return self.float_from_double(body, level, typ,
                                          taken, err_type, 5)
        if cat == "string":
            return f"{taken}.to_string()"
        if cat == "String":
            return f"move {taken}"
        if cat == "bool":
            return taken
        # Vector / nested record: taken is a PyJsonValue.
        return self.json_parse_value(body, level, typ, taken,
                                     stack, err_type)

    def int_from_i64(self, body, level, typ, expr, err_type,
                     code):
        signed, lo, hi = INT_TYPES[typ.name]
        if typ.name in ("long long", "int64_t", "long"):
            return expr
        var = self.fresh("n")
        body.add(level, f"let {var} = {expr};")
        if signed:
            body.add(level, f"if {var} < {lo} || {var} > {hi} "
                            f"{{ return Result<{err_type}, int>"
                            f".err({code}); }}")
        elif hi is None:
            body.add(level, f"if {var} < 0 {{ return "
                            f"Result<{err_type}, int>"
                            f".err({code}); }}")
        else:
            body.add(level, f"if {var} < 0 || {var} > {hi} "
                            f"{{ return Result<{err_type}, int>"
                            f".err({code}); }}")
        return f"({typ.name}){var}"

    def float_from_double(self, body, level, typ, expr,
                          err_type, code):
        if typ.name == "double":
            return expr
        var = self.fresh("n")
        body.add(level, f"let {var} = {expr};")
        body.add(level, f"if {var} > 3.4028235e38 || {var} < "
                        f"-3.4028235e38 {{ return "
                        f"Result<{err_type}, int>.err({code}); }}")
        return f"(float){var}"

    # ---- cli ----
    def cli_leaves(self, decl, prefix, stack):
        """Flatten fields to (path, dest, field, stack) leaves."""
        leaves = []
        for field in decl.fields:
            path = prefix + [field.name]
            cat = self.classify(field.type, stack)
            if cat in ("struct", "class"):
                nested = self.src.decls[field.type.name]
                leaves.extend(self.cli_leaves(
                    nested, path, stack + (field.type.name,)))
            else:
                leaves.append((path, "_".join(path), field,
                               stack))
        return leaves

    def cli_option_name(self, path):
        return "--" + "-".join(p.replace("_", "-") for p in path)

    def cli_app_stmts(self, body, level, decl):
        leaves = self.cli_leaves(decl, [], (decl.name,))
        dests = {}
        for path, dest, field, stack in leaves:
            if dest in dests:
                self.error(field.line, field.col,
                           f"derive: cli destination {dest} "
                           f"collides with field "
                           f"{dests[dest]} after flattening")
            dests[dest] = ".".join(path)
            typ = field.type
            cat = self.classify(typ, stack)
            opt = self.cli_option_name(path)
            label = ".".join(path)
            idx = self.fresh("a")
            if cat == "bool":
                body.add(level, f"let {idx} = app.add_flag(0, "
                                f"\"{opt}\", \"\", \"{label} "
                                f"(bool)\");")
            elif cat == "Vector":
                elem = typ.args[0]
                elem_cat = self.classify(elem, stack)
                vtype = {"int": "int", "float": "double"}.get(
                    elem_cat, "string")
                body.add(level, f"let {idx} = app.add_append(0, "
                                f"\"{opt}\", \"\", \"{vtype}\", "
                                f"\"{label} (repeatable "
                                f"{elem.text()})\");")
            elif cat == "Option" and \
                    self.classify(typ.args[0], stack) == "bool":
                body.add(level, f"let {idx} = app.add_option(0, "
                                f"\"{opt}\", \"\", \"string\", "
                                f"\"{label} (true/false)\");")
                choices = self.fresh("choices")
                body.add(level, f"let {choices} = "
                                f"Vector<string>();")
                body.add(level, f"{choices}.push(\"true\");")
                body.add(level, f"{choices}.push(\"false\");")
                ok = self.fresh("ok")
                body.add(level, f"let {ok} = app.arg_choices(0, "
                                f"{idx}, move {choices});")
            else:
                inner = typ.args[0] if cat == "Option" else typ
                inner_cat = self.classify(inner, stack)
                vtype = {"int": "int", "float": "double"}.get(
                    inner_cat, "string")
                body.add(level, f"let {idx} = app.add_option(0, "
                                f"\"{opt}\", \"\", \"{vtype}\", "
                                f"\"{label} ({inner.text()})\");")
                if cat != "Option":
                    req = self.fresh("r")
                    body.add(level, f"let {req} = "
                                    f"app.arg_required(0, "
                                    f"{idx}, true);")

    def cli_parse_decl(self, body, level, decl, prefix, stack,
                       err_type):
        args = []
        for field in decl.fields:
            path = prefix + [field.name]
            cat = self.classify(field.type, stack)
            if cat in ("struct", "class"):
                nested = self.src.decls[field.type.name]
                args.append(self.cli_parse_decl(
                    body, level, nested, path,
                    stack + (field.type.name,), err_type))
            else:
                args.append(self.cli_parse_leaf(
                    body, level, field, "_".join(path), stack,
                    err_type))
        return f"{decl.name}({', '.join(args)})"

    def cli_scalar(self, body, level, typ, dest, stack,
                   err_type):
        """Extract a present scalar/string leaf from result."""
        cat = self.classify(typ, stack)
        raw = self.fresh("v")
        if cat == "int":
            body.add(level, f"let {raw} = result.get_int("
                            f"\"{dest}\");")
            body.add(level, f"if {raw}.is_err() {{ return "
                            f"Result<{err_type}, int>.err(2); }}")
            taken = self.fresh("t")
            body.add(level, f"let {taken} = {raw}.take();")
            return self.int_from_i64(body, level, typ, taken,
                                     err_type, 2)
        if cat == "float":
            body.add(level, f"let {raw} = result.get_double("
                            f"\"{dest}\");")
            body.add(level, f"if {raw}.is_err() {{ return "
                            f"Result<{err_type}, int>.err(2); }}")
            taken = self.fresh("t")
            body.add(level, f"let {taken} = {raw}.take();")
            return self.float_from_double(body, level, typ,
                                          taken, err_type, 2)
        if cat == "bool":
            return f"result.get_bool(\"{dest}\")"
        if cat in ("string", "String"):
            text = self.fresh("text")
            body.add(level, f"let {text} = "
                            f"result.get_string_or(\"{dest}\", "
                            f"\"\");")
            if cat == "String":
                return f"move {text}"
            return f"{text}.to_string()"
        raise AssertionError(cat)

    def cli_parse_leaf(self, body, level, field, dest, stack,
                       err_type):
        typ = field.type
        cat = self.classify(typ, stack)
        if cat == "bool":
            return f"result.get_bool(\"{dest}\")"
        if cat == "Option":
            inner = typ.args[0]
            inner_cat = self.classify(inner, stack)
            out = self.fresh("opt")
            body.add(level, f"let {out} = {typ.text()}();")
            body.add(level, f"if result.has(\"{dest}\") {{")
            if inner_cat == "bool":
                text = self.fresh("text")
                body.add(level + 1, f"let {text} = "
                                    f"result.get_string_or("
                                    f"\"{dest}\", \"\");")
                body.add(level + 1, f"{out}.replace("
                                    f"{text}.equals_text("
                                    f"\"true\"));")
            else:
                value = self.cli_scalar(body, level + 1, inner,
                                        dest, stack, err_type)
                body.add(level + 1, f"{out}.replace({value});")
            body.add(level, "}")
            return f"move {out}"
        if cat == "Vector":
            elem = typ.args[0]
            elem_cat = self.classify(elem, stack)
            allv = self.fresh("all")
            out = self.fresh("vec")
            item = self.fresh("item")
            body.add(level, f"let {allv} = result.get_all("
                            f"\"{dest}\");")
            body.add(level, f"let {out} = {typ.text()}();")
            body.add(level, f"while {allv}.length() > 0 {{")
            body.add(level + 1, f"let {item} = {allv}.remove(0);")
            if elem_cat == "string":
                body.add(level + 1, f"{out}.push("
                                    f"{item}.to_string());")
            elif elem_cat == "bool":
                body.add(level + 1, f"if {item}.equals_text("
                                    f"\"true\") {{ {out}.push("
                                    f"true); }} else {{ if "
                                    f"{item}.equals_text("
                                    f"\"false\") {{ {out}.push("
                                    f"false); }} else {{ return "
                                    f"Result<{err_type}, int>"
                                    f".err(2); }} }}")
            elif elem_cat == "int":
                parsed = self.fresh("p")
                body.add(level + 1, f"let {parsed} = "
                                    f"pyi_parse_i64({item}"
                                    f".to_string());")
                body.add(level + 1, f"if {parsed}.is_err() "
                                    f"{{ return Result<"
                                    f"{err_type}, int>"
                                    f".err(2); }}")
                taken = self.fresh("t")
                body.add(level + 1, f"let {taken} = "
                                    f"{parsed}.take();")
                value = self.int_from_i64(body, level + 1, elem,
                                          taken, err_type, 2)
                body.add(level + 1, f"{out}.push({value});")
            elif elem_cat == "float":
                parsed = self.fresh("p")
                body.add(level + 1, f"let {parsed} = "
                                    f"pyi_parse_double({item}"
                                    f".to_string());")
                body.add(level + 1, f"if {parsed}.is_err() "
                                    f"{{ return Result<"
                                    f"{err_type}, int>"
                                    f".err(2); }}")
                taken = self.fresh("t")
                body.add(level + 1, f"let {taken} = "
                                    f"{parsed}.take();")
                value = self.float_from_double(
                    body, level + 1, elem, taken, err_type, 2)
                body.add(level + 1, f"{out}.push({value});")
            body.add(level, "}")
            return f"move {out}"
        body.add(level, f"if !result.has(\"{dest}\") {{ return "
                        f"Result<{err_type}, int>.err(2); }}")
        return self.cli_scalar(body, level, typ, dest, stack,
                               err_type)


    # ---- per-declaration assembly ----
    def decl_functions(self, decl, derives):
        """Return (method_lines, free_lines) as rendered text."""
        name = decl.name
        prefix = snake(name)
        methods = Body()
        free = Body()
        is_class = decl.kind == "class"
        self_expr = "self" if is_class else "value"
        stack = (name,)

        def header(body, level, text):
            body.add(level, text)

        if "eq" in derives:
            body = methods if is_class else free
            level = 1 if is_class else 0
            if is_class:
                header(body, level, f"public const function "
                                    f"eq(other: {name}): bool {{")
            else:
                header(body, level, f"function {prefix}_eq("
                                    f"value: {name}, other: "
                                    f"{name}): bool {{")
            for field in decl.fields:
                self.eq_stmts(body, level + 1, field.type,
                              f"{self_expr}.{field.name}",
                              f"other.{field.name}", stack)
            body.add(level + 1, "return true;")
            body.add(level, "}")
        if "hash" in derives:
            body = methods if is_class else free
            level = 1 if is_class else 0
            if is_class:
                header(body, level, "public const function "
                                    "hash(): unsigned long "
                                    "long {")
            else:
                header(body, level, f"function {prefix}_hash("
                                    f"value: {name}): unsigned "
                                    f"long long {{")
            body.add(level + 1, f"let h: unsigned long long = "
                                f"{fnv_seed(name)};")
            for field in decl.fields:
                self.hash_stmts(body, level + 1, field.type,
                                f"{self_expr}.{field.name}",
                                stack)
            body.add(level + 1, "return h;")
            body.add(level, "}")
        if "clone" in derives:
            body = methods if is_class else free
            level = 1 if is_class else 0
            if is_class:
                header(body, level, f"public const function "
                                    f"clone(): {name} {{")
            else:
                header(body, level, f"function {prefix}_clone("
                                    f"value: {name}): {name} {{")
            args = [self.clone_expr(body, level + 1, field.type,
                                    f"{self_expr}.{field.name}",
                                    stack)
                    for field in decl.fields]
            body.add(level + 1, f"return {name}("
                                f"{', '.join(args)});")
            body.add(level, "}")
        if "debug" in derives:
            body = methods if is_class else free
            level = 1 if is_class else 0
            if is_class:
                header(body, level, "public const function "
                                    "debug(): String {")
            else:
                header(body, level, f"function {prefix}_debug("
                                    f"value: {name}): String {{")
            body.add(level + 1, "let out = String();")
            self.debug_stmts(body, level + 1,
                             Type(name, [], decl.line, decl.col),
                             self_expr, ())
            body.add(level + 1, "return move out;")
            body.add(level, "}")
        if "json" in derives:
            # Codec builder (free function for both kinds).
            free.add(0, f"function {prefix}_json_codec(): "
                        f"JsonCodec {{")
            free.add(1, f"let codec = json_codec(\"{name}\");")
            free.add(1, "let root = codec.root_spec();")
            self.json_spec_stmts(free, 1, decl, "root", stack)
            free.add(1, "codec.set_strict_unknown(true);")
            free.add(1, "return move codec;")
            free.add(0, "}")
            # to_json
            body = methods if is_class else free
            level = 1 if is_class else 0
            if is_class:
                header(body, level, "public const function "
                                    "to_json(): Result<String, "
                                    "int> {")
            else:
                header(body, level, f"function {prefix}_to_json("
                                    f"value: {name}): "
                                    f"Result<String, int> {{")
            body.add(level + 1, f"let codec = "
                                f"{prefix}_json_codec();")
            body.add(level + 1, "let builder = "
                                "json_object_builder();")
            for field in decl.fields:
                self.json_build_field(
                    body, level + 1, "builder", field,
                    f"{self_expr}.{field.name}", stack, "String")
            body.add(level + 1, "let built = builder.build();")
            body.add(level + 1, "return codec.encode_utf8("
                                "move built);")
            body.add(level, "}")
            # from_json
            free.add(0, f"function {prefix}_from_json("
                        f"text: string): Result<{name}, int> {{")
            free.add(1, f"let codec = {prefix}_json_codec();")
            free.add(1, "let decoded = codec.decode(text);")
            free.add(1, f"if decoded.is_err() {{ return "
                        f"Result<{name}, int>.err("
                        f"decoded.unwrap_err()); }}")
            free.add(1, "let value = decoded.take();")
            args = []
            for field in decl.fields:
                args.append(self.json_parse_field(
                    free, 1, field, "value", stack, name))
            free.add(1, f"return Result<{name}, int>.ok("
                        f"{name}({', '.join(args)}));")
            free.add(0, "}")
        if "cli" in derives:
            free.add(0, f"function {prefix}_cli_app(prog: "
                        f"string, version: string, description: "
                        f"string): CliApp {{")
            free.add(1, "let app = cli_app(prog, version, "
                        "description);")
            self.cli_app_stmts(free, 1, decl)
            free.add(1, "return move app;")
            free.add(0, "}")
            free.add(0, f"function {prefix}_from_cli(result: "
                        f"CliResult): Result<{name}, int> {{")
            value = self.cli_parse_decl(free, 1, decl, [],
                                        stack, name)
            free.add(1, f"return Result<{name}, int>.ok("
                        f"{value});")
            free.add(0, "}")
        method_text = render(methods.lines) if methods.lines \
            else ""
        free_text = render(free.lines) if free.lines else ""
        return method_text, free_text


HELPERS = {
    "derive_mix": """function derive_mix(h: unsigned long long,
        value: unsigned long long): unsigned long long {
    let mixed = h ^ value;
    return wrapping_mul(mixed, 1099511628211);
}""",
    "derive_bits_i64": """function derive_bits_i64(value: long long):
        unsigned long long {
    if value >= 0 { return (unsigned long long)value; }
    let limit: unsigned long long = 18446744073709551615;
    return limit - (unsigned long long)(-(value + 1));
}""",
    "derive_escape": r"""function derive_escape(text: String): String {
    let out = String();
    for i in range(0, text.length()) {
        let b = text.byte_at(i);
        if b == 34 { out.append("\\\""); }
        else {
            if b == 92 { out.append("\\\\"); }
            else {
                if b == 10 { out.append("\\n"); }
                else {
                    if b == 13 { out.append("\\r"); }
                    else {
                        if b == 9 { out.append("\\t"); }
                        else {
                            if b < 32 {
                                out.append("\\u00");
                                let hi = (long long)(b / 16);
                                let lo = (long long)(b % 16);
                                if hi < 10 {
                                    out.append_byte((unsigned char)(48 + hi));
                                } else {
                                    out.append_byte((unsigned char)(87 + hi));
                                }
                                if lo < 10 {
                                    out.append_byte((unsigned char)(48 + lo));
                                } else {
                                    out.append_byte((unsigned char)(87 + lo));
                                }
                            } else { out.append_byte(b); }
                        }
                    }
                }
            }
        }
    }
    return move out;
}""",
}


