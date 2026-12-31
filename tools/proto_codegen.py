#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""proto_codegen.py - .proto subset -> Nox (0.81 completeness).

Generates Nox message classes with encode()/decode() over
std/web/protobuf, plus gRPC client stubs and a service base
class over std/web/grpc, for the subset:

  syntax = "proto3";            (proto2 labels also accepted)
  package a.b;
  import "...";                 (ignored: single-file only)
  message M { ... }             (nested messages supported)
  enum E { A = 0; ... }
  fields: double float int32 int64 uint32 uint64 sint32
          sint64 fixed32 fixed64 sfixed32 sfixed64 bool
          string bytes, message/enum types, repeated,
          optional (presence tracked), required (proto2)
  reserved ...;                 (skipped)
  service S { rpc M (Req) returns (Resp);
              rpc M (stream Req) returns (stream Resp); }

Not supported (clear error, never silently dropped): map<>,
oneof, groups, extensions, custom options, imports of other
files' types, well-known types. Field options in [brackets]
are accepted and ignored except [packed=true/false], which
is honoured for repeated numeric fields.

Proto3 semantics: scalar fields equal to the default are
omitted on encode unless declared optional (presence bit);
repeated numeric fields are packed by default; decoding
accepts packed and unpacked forms; unknown fields are
preserved in `unknown` and re-encoded. Enum fields are
int32; unknown enum values are preserved as integers.

Usage: proto_codegen.py input.proto -o output.nx
       [--import-prefix std:web/]
"""
import argparse
import re
import sys

SCALARS = {
    # proto type: (Nox type, writer method, wire, packed kind)
    "double": ("double", "double_field", 1, "double"),
    "float": ("double", "float_field", 5, "float"),
    "int32": ("long long", "int32_field", 0, "int64"),
    "int64": ("long long", "int64_field", 0, "int64"),
    "uint32": ("unsigned long long", "uint32_field", 0, "varint"),
    "uint64": ("unsigned long long", "uint64_field", 0, "varint"),
    "sint32": ("long long", "sint32_field", 0, "sint32"),
    "sint64": ("long long", "sint64_field", 0, "sint64"),
    "fixed32": ("unsigned long long", "fixed32_field", 5, "fixed32"),
    "fixed64": ("unsigned long long", "fixed64_field", 1, "fixed64"),
    "sfixed32": ("long long", "sfixed32_field", 5, "sfixed32"),
    "sfixed64": ("long long", "sfixed64_field", 1, "sfixed64"),
    "bool": ("bool", "bool_field", 0, "bool"),
    "string": ("String", "string_field", 2, None),
    "bytes": ("String", "bytes_field", 2, None),
}
RESERVED_NIX = {"len", "type", "match", "bits", "string", "move",
                "copy", "borrow", "closure", "function", "class",
                "struct", "enum", "import", "return", "if", "else",
                "while", "for", "in", "range", "let", "const",
                "public", "private", "static", "virtual",
                "override", "super", "self", "new", "drop",
                "defer", "unsafe", "extern", "true", "false",
                "print", "panic", "assert"}


class ProtoError(Exception):
    pass


def tokenize(text):
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    tokens = re.findall(
        r'"(?:[^"\\]|\\.)*"|[A-Za-z_][A-Za-z0-9_.]*|-?\d+|[{}()=;<>\[\],.]',
        text)
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ""

    def next(self):
        tok = self.peek()
        self.pos += 1
        return tok

    def expect(self, tok):
        got = self.next()
        if got != tok:
            raise ProtoError(f"expected {tok!r}, got {got!r}")

    def skip_to_semicolon(self):
        while self.peek() and self.peek() != ";":
            if self.peek() == "{":
                self.skip_block()
            else:
                self.next()
        self.expect(";")

    def skip_block(self):
        self.expect("{")
        depth = 1
        while depth:
            tok = self.next()
            if not tok:
                raise ProtoError("unterminated block")
            if tok == "{":
                depth += 1
            elif tok == "}":
                depth -= 1


class Field:
    def __init__(self, label, typ, name, number, packed):
        self.label = label      # '', 'optional', 'repeated', 'required'
        self.type = typ
        self.name = name
        self.number = number
        self.packed = packed    # None = default


class Message:
    def __init__(self, name, prefix):
        self.name = name
        self.nix_name = prefix + name
        self.fields = []
        self.nested = []


class Enum:
    def __init__(self, name, prefix):
        self.name = name
        self.nix_name = prefix + name
        self.values = []        # (name, number)


class Rpc:
    def __init__(self, name, req, resp, req_stream, resp_stream):
        self.name = name
        self.req = req
        self.resp = resp
        self.req_stream = req_stream
        self.resp_stream = resp_stream


class Service:
    def __init__(self, name):
        self.name = name
        self.rpcs = []


def parse_enum(p, prefix):
    name = p.next()
    enum = Enum(name, prefix)
    p.expect("{")
    while p.peek() != "}":
        tok = p.peek()
        if tok in ("option", "reserved"):
            p.skip_to_semicolon()
            continue
        value_name = p.next()
        p.expect("=")
        number = int(p.next())
        if p.peek() == "[":
            while p.peek() != "]":
                p.next()
            p.next()
        p.expect(";")
        enum.values.append((value_name, number))
    p.expect("}")
    if p.peek() == ";":
        p.next()
    return enum


def parse_message(p, prefix, messages, enums):
    name = p.next()
    msg = Message(name, prefix)
    messages.append(msg)
    p.expect("{")
    while p.peek() != "}":
        tok = p.peek()
        if tok == "message":
            p.next()
            nested = parse_message(p, msg.nix_name + "_",
                                   messages, enums)
            msg.nested.append(nested)
            continue
        if tok == "enum":
            p.next()
            enums.append(parse_enum(p, msg.nix_name + "_"))
            continue
        if tok in ("reserved", "option", "extensions"):
            p.skip_to_semicolon()
            continue
        if tok in ("oneof", "group", "extend", "map"):
            raise ProtoError(f"{tok} is not supported by "
                             "proto_codegen (see module docstring)")
        label = ""
        if tok in ("optional", "repeated", "required"):
            label = p.next()
            tok = p.peek()
        if tok == "map":
            raise ProtoError("map fields are not supported by "
                             "proto_codegen (see module docstring)")
        typ = p.next().lstrip(".")
        field_name = p.next()
        p.expect("=")
        number = int(p.next())
        packed = None
        if p.peek() == "[":
            opts = []
            while p.peek() != "]":
                opts.append(p.next())
            p.next()
            joined = "".join(opts)
            if "packed=true" in joined:
                packed = True
            elif "packed=false" in joined:
                packed = False
        p.expect(";")
        if number <= 0 or number > 536870911 or 19000 <= number <= 19999:
            raise ProtoError(f"invalid field number {number}")
        msg.fields.append(Field(label, typ, field_name, number,
                                packed))
    p.expect("}")
    if p.peek() == ";":
        p.next()
    return msg


def parse_service(p):
    name = p.next()
    service = Service(name)
    p.expect("{")
    while p.peek() != "}":
        tok = p.peek()
        if tok == "option":
            p.skip_to_semicolon()
            continue
        if tok != "rpc":
            raise ProtoError(f"expected rpc, got {tok!r}")
        p.next()
        rpc_name = p.next()
        p.expect("(")
        req_stream = False
        if p.peek() == "stream":
            p.next()
            req_stream = True
        req = p.next().lstrip(".")
        p.expect(")")
        if p.next() != "returns":
            raise ProtoError("expected returns")
        p.expect("(")
        resp_stream = False
        if p.peek() == "stream":
            p.next()
            resp_stream = True
        resp = p.next().lstrip(".")
        p.expect(")")
        if p.peek() == "{":
            p.skip_block()
        else:
            p.expect(";")
        service.rpcs.append(Rpc(rpc_name, req, resp,
                                req_stream, resp_stream))
    p.expect("}")
    if p.peek() == ";":
        p.next()
    return service


def parse_proto(text):
    p = Parser(tokenize(text))
    package = ""
    messages, enums, services = [], [], []
    while p.peek():
        tok = p.peek()
        if tok == "syntax":
            p.skip_to_semicolon()
        elif tok == "package":
            p.next()
            package = p.next()
            p.expect(";")
        elif tok == "import":
            p.skip_to_semicolon()
        elif tok == "option":
            p.skip_to_semicolon()
        elif tok == "message":
            p.next()
            parse_message(p, "", messages, enums)
        elif tok == "enum":
            p.next()
            enums.append(parse_enum(p, ""))
        elif tok == "service":
            p.next()
            services.append(parse_service(p))
        elif tok == ";":
            p.next()
        else:
            raise ProtoError(f"unexpected token {tok!r}")
    return package, messages, enums, services


def nix_field_name(name):
    if name in RESERVED_NIX:
        return name + "_value"
    return name


class Generator:
    def __init__(self, package, messages, enums, services,
                 import_prefix):
        self.package = package
        self.messages = messages
        self.enums = enums
        self.services = services
        self.import_prefix = import_prefix
        self.msg_by_proto = {}
        for msg in messages:
            self.msg_by_proto[msg.name] = msg
            # Nested: also register dotted and flattened names.
            self.msg_by_proto[msg.nix_name] = msg
        self.enum_by_proto = {e.name: e for e in enums}
        for e in enums:
            self.enum_by_proto[e.nix_name] = e

    def resolve(self, typ):
        """Return ('scalar'|'message'|'enum', info)."""
        short = typ.split(".")[-1]
        if typ in SCALARS:
            return "scalar", typ
        if typ in self.msg_by_proto:
            return "message", self.msg_by_proto[typ]
        if short in self.msg_by_proto and "." in typ:
            return "message", self.msg_by_proto[short]
        flat = typ.replace(".", "_")
        if flat in self.msg_by_proto:
            return "message", self.msg_by_proto[flat]
        if typ in self.enum_by_proto:
            return "enum", self.enum_by_proto[typ]
        if flat in self.enum_by_proto:
            return "enum", self.enum_by_proto[flat]
        raise ProtoError(f"unknown type {typ!r} (imports and "
                         "well-known types are not supported)")

    def nix_type(self, field):
        kind, info = self.resolve(field.type)
        if kind == "scalar":
            base = SCALARS[info][0]
        elif kind == "message":
            base = info.nix_name
        else:
            base = "long long"
        if field.label == "repeated":
            return f"Vector<{base}>"
        return base

    def default_expr(self, field):
        kind, info = self.resolve(field.type)
        if field.label == "repeated":
            return f"Vector<{self.nix_type(field)[7:-1]}>()"
        if kind == "message":
            return f"{info.nix_name}()"
        if kind == "enum":
            return "0"
        base = SCALARS[info][0]
        if base == "String":
            return "String()"
        if base == "bool":
            return "false"
        if base == "double":
            return "0.0"
        return "0"

    def is_packed(self, field):
        if field.label != "repeated":
            return False
        kind, info = self.resolve(field.type)
        if kind == "message":
            return False
        if kind == "scalar" and SCALARS[info][3] is None:
            return False
        if field.packed is not None:
            return field.packed
        return True

    def generate(self):
        out = []
        out.append("// Generated by tools/proto_codegen.py; "
                   "do not edit by hand.")
        if self.package:
            out.append(f"// package {self.package}")
        out.append(f'import "{self.import_prefix}grpc";')
        out.append(f'import "{self.import_prefix}protobuf";')
        out.append("")
        for enum in self.enums:
            for value_name, number in enum.values:
                fname = (f"{enum.nix_name}_"
                         f"{nix_field_name(value_name)}")
                out.append(f"function {fname}():long long "
                           f"{{return {number};}}")
            out.append("")
        for msg in self.messages:
            out.extend(self.gen_message(msg))
        for service in self.services:
            out.extend(self.gen_service(service))
        return "\n".join(out) + "\n"

    def gen_message(self, msg):
        lines = [f"class {msg.nix_name} {{"]
        for field in msg.fields:
            name = nix_field_name(field.name)
            lines.append(f"    public let {name}:"
                         f"{self.nix_type(field)};")
            if field.label == "optional" or (
                    field.label != "repeated"
                    and self.resolve(field.type)[0] == "message"):
                lines.append(f"    public let has_{name}:bool;")
        lines.append("    public let unknown:"
                     "Vector<PbField>;")
        lines.append("    public constructor() {")
        for field in msg.fields:
            name = nix_field_name(field.name)
            lines.append(f"        self.{name}="
                         f"{self.default_expr(field)};")
            if field.label == "optional" or (
                    field.label != "repeated"
                    and self.resolve(field.type)[0] == "message"):
                lines.append(f"        self.has_{name}=false;")
        lines.append("        self.unknown=Vector<PbField>();")
        lines.append("    }")
        lines.extend(self.gen_clone_assign(msg))
        lines.extend(self.gen_encode(msg))
        lines.extend(self.gen_decode(msg))
        lines.append("}")
        lines.append("")
        return lines

    def encode_one(self, field, expr, writer="writer"):
        """Statements encoding a single (non-repeated) value."""
        kind, info = self.resolve(field.type)
        n = field.number
        if kind == "message":
            return [f"{writer}.message_field({n},"
                    f"{expr}.encode());"]
        if kind == "enum":
            return [f"{writer}.int32_field({n},{expr});"]
        method = SCALARS[info][1]
        if SCALARS[info][0] == "String":
            return [f"{writer}.{method}({n},{expr}.clone());"]
        return [f"{writer}.{method}({n},{expr});"]

    def is_default_cond(self, field, expr):
        kind, info = self.resolve(field.type)
        if kind == "message":
            return None  # always encode (presence by presence)
        if kind == "enum":
            return f"{expr}!=0"
        base = SCALARS[info][0]
        if base == "String":
            return f"{expr}.length()>0"
        if base == "bool":
            return expr
        if base == "double":
            return f"{expr}!=0.0"
        return f"{expr}!=0"


    def gen_clone_assign(self, msg):
        lines = [f"    public function clone():{msg.nix_name} {{",
                 f"        let out={msg.nix_name}();",
                 "        out.assign_from(self.clone_shallow());",
                 "        return move out;",
                 "    }",
                 # clone_shallow is not used; see assign_from.
                 ]
        # Simpler: clone builds via assign_from on a copy made
        # field by field below (no shallow helper).
        lines = [f"    public function clone():{msg.nix_name} {{",
                 f"        let out={msg.nix_name}();"]
        for field in msg.fields:
            lines.extend(self.copy_field(msg, field, "self", "out"))
        lines.append("        for i in range(0,"
                     "self.unknown.length()) {")
        lines.append("            let item=self.unknown.remove(0);")
        lines.append("            out.unknown.push(item.clone());")
        lines.append("            self.unknown.push(move item);")
        lines.append("        }")
        lines.append("        return move out;")
        lines.append("    }")
        lines.append(f"    public function assign_from"
                     f"(other:{msg.nix_name}):void {{")
        for field in msg.fields:
            lines.extend(self.copy_field(msg, field, "other",
                                         "self"))
        lines.append("        self.unknown.clear();")
        lines.append("        while other.unknown.length()>0 {")
        lines.append("            let item="
                     "other.unknown.remove(0);")
        lines.append("            self.unknown.push(item.clone());")
        lines.append("        }")
        lines.append("    }")
        return lines

    def copy_field(self, msg, field, src, dst):
        name = nix_field_name(field.name)
        kind, info = self.resolve(field.type)
        lines = []
        has = (field.label == "optional" or
               (field.label != "repeated" and kind == "message"))
        if field.label == "repeated":
            lines.append(f"        {dst}.{name}.clear();")
            if kind == "message":
                lines.append(f"        for i in range(0,"
                             f"{src}.{name}.length()) {{")
                lines.append(f"            let item="
                             f"{src}.{name}.remove(0);")
                lines.append(f"            {dst}.{name}.push("
                             "item.clone());")
                lines.append(f"            {src}.{name}.push("
                             "move item);")
                lines.append("        }")
            elif SCALARS.get(info, (None,))[0] == "String":
                lines.append(f"        for i in range(0,"
                             f"{src}.{name}.length()) {{")
                lines.append(f"            let item="
                             f"{src}.{name}.remove(0);")
                lines.append(f"            {dst}.{name}.push("
                             "item.clone());")
                lines.append(f"            {src}.{name}.push("
                             "move item);")
                lines.append("        }")
            else:
                lines.append(f"        for i in range(0,"
                             f"{src}.{name}.length()) {{")
                lines.append(f"            {dst}.{name}.push("
                             f"{src}.{name}.at(i));")
                lines.append("        }")
            return lines
        if kind == "message":
            lines.append(f"        {dst}.{name}.assign_from("
                         f"{src}.{name}.clone());")
        elif SCALARS.get(info, (None,))[0] == "String":
            lines.append(f"        {dst}.{name}.clear();")
            lines.append(f"        {dst}.{name}.append_owned("
                         f"{src}.{name}.clone());")
        else:
            lines.append(f"        {dst}.{name}={src}.{name};")
        if has:
            lines.append(f"        {dst}.has_{name}="
                         f"{src}.has_{name};")
        return lines

    def gen_encode(self, msg):
        lines = ["    public function encode():String {",
                 "        let writer=PbWriter();"]
        for field in msg.fields:
            name = nix_field_name(field.name)
            expr = f"self.{name}"
            if field.label == "repeated":
                lines.extend(self.encode_repeated(field, expr))
                continue
            stmts = self.encode_one(field, expr)
            if field.label == "optional":
                lines.append(f"        if self.has_{name} {{")
                lines.extend("            " + s for s in stmts)
                lines.append("        }")
                continue
            kind, _ = self.resolve(field.type)
            if kind == "message":
                # Message fields have presence (has_<name>,
                # set by decode or by the caller on assign).
                lines.append(f"        if self.has_{name} {{")
                lines.extend("            " + s for s in stmts)
                lines.append("        }")
                continue
            cond = self.is_default_cond(field, expr)
            lines.append(f"        if {cond} {{")
            lines.extend("            " + s for s in stmts)
            lines.append("        }")
        lines.append("        let unknown_copy="
                     "Vector<PbField>();")
        lines.append("        for i in range(0,"
                     "self.unknown.length()) {")
        lines.append("            let item="
                     "self.unknown.remove(0);")
        lines.append("            unknown_copy.push(item.clone());")
        lines.append("            self.unknown.push(move item);")
        lines.append("        }")
        lines.append("        let unknown_bytes="
                     "pb_encode_fields(move unknown_copy);")
        lines.append("        writer.raw(move unknown_bytes);")
        lines.append("        return writer.finish();")
        lines.append("    }")
        return lines

    def encode_repeated(self, field, expr):
        kind, info = self.resolve(field.type)
        n = field.number
        if self.is_packed(field):
            packed_kind = ("int64" if kind == "enum"
                           else SCALARS[info][3])
            if packed_kind == "varint":
                return [f"        writer.packed_varints({n},"
                        f"{expr}.clone());"]
            if packed_kind == "bool":
                return [
                    f"        let raw_values_{n}="
                    "Vector<unsigned long long>();",
                    f"        for i in range(0,{expr}.length()) {{",
                    f"            if {expr}.at(i) "
                    f"{{raw_values_{n}.push(1);}}",
                    f"            else {{raw_values_{n}.push(0);}}",
                    "        }",
                    f"        writer.packed_varints({n},"
                    f"move raw_values_{n});"]
            if packed_kind in ("sfixed32", "sfixed64"):
                size = 4 if packed_kind == "sfixed32" else 8
                return [
                    f"        let raw_values_{n}="
                    "Vector<unsigned long long>();",
                    f"        for i in range(0,{expr}.length()) {{",
                    f"            raw_values_{n}.push("
                    f"pb_i64_bits({expr}.at(i))"
                    + ("" if size == 8 else "%4294967296")
                    + ");",
                    "        }",
                    f"        writer.packed_fixed{size * 8}({n},"
                    f"move raw_values_{n});"]
            method = {"int64": "packed_int64",
                      "sint32": "packed_sint32",
                      "sint64": "packed_sint64",
                      "fixed32": "packed_fixed32",
                      "fixed64": "packed_fixed64",
                      "float": "packed_float",
                      "double": "packed_double"}[packed_kind]
            return [f"        writer.{method}({n},"
                    f"{expr}.clone());"]
        # Unpacked / length-delimited repeated.
        lines = [f"        for i in range(0,{expr}.length()) {{"]
        if kind == "message":
            lines.append(f"            let item={expr}.remove(0);")
            lines.append(f"            writer.message_field({n},"
                         "item.encode());")
            lines.append(f"            {expr}.push(move item);")
        elif SCALARS.get(info, (None,))[0] == "String":
            lines.append(f"            let item={expr}.remove(0);")
            method = SCALARS[info][1]
            lines.append(f"            writer.{method}({n},"
                         "item.clone());")
            lines.append(f"            {expr}.push(move item);")
        else:
            for stmt in self.encode_one(field, f"{expr}.at(i)"):
                lines.append("            " + stmt)
        lines.append("        }")
        return lines

    def gen_decode(self, msg):
        lines = [
            f"    public static function decode(data:String)"
            f":Result<{msg.nix_name},int> {{",
            f"        let out={msg.nix_name}();",
            "        let all_fields=pb_decode_all(data.clone());",
            "        if all_fields.is_ok() {",
            "            let field_list=all_fields.take();",
            "            while field_list.length()>0 {",
            "                let known_field=field_list.remove(0);",
            "                if " + " && ".join(
                f"known_field.field!={f.number}"
                for f in msg.fields) + " {"
            if msg.fields else
            "                if true {",
            "                    out.unknown.push("
            "known_field.clone());",
            "                }",
            "            }",
            "        }",
            "        let reader=PbReader(move data);",
            "        while !reader.eof() {",
            "            let tag_r=reader.tag();",
            "            if tag_r.is_err() {",
            f"                return Result<{msg.nix_name},"
            "int>.err(tag_r.unwrap_err());",
            "            }",
            "            let tag=tag_r.take();",
        ]
        first = True
        for field in msg.fields:
            keyword = "if" if first else "else { if"
            first = False
            lines.append(f"            {keyword} "
                         f"tag.field=={field.number} {{")
            lines.extend(self.decode_field(msg, field))
            lines.append("            }")
        if msg.fields:
            lines.append("            else {")
        lines.extend([
            "                let skipped=reader.skip(tag.wire);",
            "                if skipped.is_err() {",
            f"                    return Result<{msg.nix_name},"
            "int>.err(skipped.unwrap_err());",
            "                }",
        ])
        if msg.fields:
            # Unknown fields: re-read is impossible after skip,
            # so preservation uses pb_decode_all on the whole
            # buffer in decode_preserving(); plain decode
            # skips. Generated decode() preserves by
            # construction below.
            lines.append("            }")
            lines.extend("            }" for _ in msg.fields[1:])
        lines.append("        }")
        lines.append(f"        return Result<{msg.nix_name},"
                     "int>.ok(move out);")
        lines.append("    }")
        return lines

    def decode_field(self, msg, field):
        """Decode one field body; reader/tag/out in scope.
        Unknown preservation is handled by the caller wrapper
        in gen_message_decode_preserving (see below)."""
        name = nix_field_name(field.name)
        kind, info = self.resolve(field.type)
        lines = []
        err = (f"return Result<{msg.nix_name},int>.err("
               "value_r.unwrap_err());")
        if field.label == "repeated" and self.is_packed(field):
            lines.extend(self.decode_packed(msg, field))
            lines.extend(self.decode_unpacked(msg, field,
                                              packed_alt=True))
            return lines
        lines.extend(self.decode_single(msg, field))
        return lines

    def decode_single(self, msg, field):
        name = nix_field_name(field.name)
        kind, info = self.resolve(field.type)
        repeated = field.label == "repeated"
        lines = []
        wire = (2 if kind == "message" else
                0 if kind == "enum" else SCALARS[info][2])
        lines.append(f"                if tag.wire!={wire} {{")
        lines.append("                    let skipped="
                     "reader.skip(tag.wire);")
        lines.append("                    if skipped.is_err() {")
        lines.append(f"                        return "
                     f"Result<{msg.nix_name},int>.err("
                     "skipped.unwrap_err());")
        lines.append("                    }")
        lines.append("                }else {")
        body = self.decode_value(msg, field)
        lines.extend("    " + line for line in body)
        lines.append("                }")
        return lines

    def decode_value(self, msg, field):
        name = nix_field_name(field.name)
        kind, info = self.resolve(field.type)
        repeated = field.label == "repeated"
        lines = []
        def assign(expr):
            if repeated:
                return [f"                out.{name}.push({expr});"]
            out = [f"                out.{name}={expr};"]
            if field.label == "optional":
                out.append(f"                out.has_{name}=true;")
            return out
        if kind == "message":
            lines.append("                let bytes_r="
                         "reader.bytes();")
            lines.append("                if bytes_r.is_err() {")
            lines.append(f"                    return "
                         f"Result<{msg.nix_name},int>.err("
                         "bytes_r.unwrap_err());")
            lines.append("                }")
            lines.append(f"                let sub_r="
                         f"{info.nix_name}.decode(bytes_r.take());")
            lines.append("                if sub_r.is_err() {")
            lines.append(f"                    return "
                         f"Result<{msg.nix_name},int>.err("
                         "sub_r.unwrap_err());")
            lines.append("                }")
            if repeated:
                lines.append(f"                out.{name}."
                             "push(sub_r.take());")
            else:
                # Class field assignment is move-only; use the
                # generated assign() helper on the message.
                lines.append(f"                out.{name}."
                             "assign_from(sub_r.take());")
                lines.append(f"                out.has_{name}"
                             "=true;")
            return lines
        if kind == "enum":
            lines.append("                let value_r="
                         "reader.varint();")
            lines.append("                if value_r.is_err() {")
            lines.append(f"                    return "
                         f"Result<{msg.nix_name},int>.err("
                         "value_r.unwrap_err());")
            lines.append("                }")
            lines.extend(assign("pb_bits_i32(value_r.unwrap())"))
            return lines
        typ = info
        if typ in ("int32", "int64", "uint32", "uint64",
                   "sint32", "sint64", "bool"):
            lines.append("                let value_r="
                         "reader.varint();")
            lines.append("                if value_r.is_err() {")
            lines.append(f"                    return "
                         f"Result<{msg.nix_name},int>.err("
                         "value_r.unwrap_err());")
            lines.append("                }")
            conv = {
                "int32": "pb_bits_i32(value_r.unwrap())",
                "int64": "pb_bits_i64(value_r.unwrap())",
                "uint32": "value_r.unwrap()%4294967296",
                "uint64": "value_r.unwrap()",
                "sint32": "pb_unzigzag32(value_r.unwrap())",
                "sint64": "pb_unzigzag64(value_r.unwrap())",
                "bool": "value_r.unwrap()!=0",
            }[typ]
            lines.extend(assign(conv))
        elif typ in ("fixed32", "sfixed32", "float"):
            if typ == "float":
                lines.append("                let value_r="
                             "reader.float_value();")
                lines.append("                if value_r.is_err() {")
                lines.append(f"                    return "
                             f"Result<{msg.nix_name},int>.err("
                             "value_r.unwrap_err());")
                lines.append("                }")
                lines.extend(assign("value_r.unwrap()"))
            else:
                lines.append("                let value_r="
                             "reader.fixed32();")
                lines.append("                if value_r.is_err() {")
                lines.append(f"                    return "
                             f"Result<{msg.nix_name},int>.err("
                             "value_r.unwrap_err());")
                lines.append("                }")
                conv = ("pb_bits_i32(value_r.unwrap())"
                        if typ == "sfixed32"
                        else "value_r.unwrap()")
                lines.extend(assign(conv))
        elif typ in ("fixed64", "sfixed64", "double"):
            if typ == "double":
                lines.append("                let value_r="
                             "reader.double_value();")
                lines.append("                if value_r.is_err() {")
                lines.append(f"                    return "
                             f"Result<{msg.nix_name},int>.err("
                             "value_r.unwrap_err());")
                lines.append("                }")
                lines.extend(assign("value_r.unwrap()"))
            else:
                lines.append("                let value_r="
                             "reader.fixed64();")
                lines.append("                if value_r.is_err() {")
                lines.append(f"                    return "
                             f"Result<{msg.nix_name},int>.err("
                             "value_r.unwrap_err());")
                lines.append("                }")
                conv = ("pb_bits_i64(value_r.unwrap())"
                        if typ == "sfixed64"
                        else "value_r.unwrap()")
                lines.extend(assign(conv))
        else:  # string / bytes
            lines.append("                let bytes_r="
                         "reader.bytes();")
            lines.append("                if bytes_r.is_err() {")
            lines.append(f"                    return "
                         f"Result<{msg.nix_name},int>.err("
                         "bytes_r.unwrap_err());")
            lines.append("                }")
            if repeated:
                lines.append(f"                out.{name}."
                             "push(bytes_r.take());")
            else:
                lines.append(f"                out.{name}.clear();")
                lines.append(f"                out.{name}."
                             "append_owned(bytes_r.take());")
                if field.label == "optional":
                    lines.append(f"                out.has_{name}"
                                 "=true;")
        return lines

    def decode_packed(self, msg, field):
        name = nix_field_name(field.name)
        kind, info = self.resolve(field.type)
        packed_kind = ("int64" if kind == "enum"
                       else SCALARS[info][3])
        lines = ["                if tag.wire==2 {"]
        lines.append("                    let bytes_r="
                     "reader.bytes();")
        lines.append("                    if bytes_r.is_err() {")
        lines.append(f"                        return "
                     f"Result<{msg.nix_name},int>.err("
                     "bytes_r.unwrap_err());")
        lines.append("                    }")
        if packed_kind in ("fixed32", "sfixed32", "float"):
            reader_fn = "packed_fixed32"
        elif packed_kind in ("fixed64", "sfixed64", "double"):
            reader_fn = "packed_fixed64"
        else:
            reader_fn = "packed_varints"
        lines.append(f"                    let values_r="
                     f"PbReader.{reader_fn}(bytes_r.take());")
        lines.append("                    if values_r.is_err() {")
        lines.append(f"                        return "
                     f"Result<{msg.nix_name},int>.err("
                     "values_r.unwrap_err());")
        lines.append("                    }")
        lines.append("                    let values="
                     "values_r.take();")
        lines.append("                    for i in range(0,"
                     "values.length()) {")
        conv = {
            "int64": "pb_bits_i64(values.at(i))",
            "varint": "values.at(i)",
            "sint32": "pb_unzigzag32(values.at(i))",
            "sint64": "pb_unzigzag64(values.at(i))",
            "bool": "values.at(i)!=0",
            "fixed32": "values.at(i)",
            "sfixed32": "pb_bits_i32(values.at(i))",
            "fixed64": "values.at(i)",
            "sfixed64": "pb_bits_i64(values.at(i))",
            "float": "pb_bits_float(values.at(i))",
            "double": "pb_bits_double(values.at(i))",
        }[packed_kind]
        if field.type == "uint32":
            conv = "values.at(i)%4294967296"
        if field.type == "int32" or kind == "enum":
            conv = "pb_bits_i32(values.at(i))"
        lines.append(f"                        out.{name}."
                     f"push({conv});")
        lines.append("                    }")
        lines.append("                }else {")
        return lines

    def decode_unpacked(self, msg, field, packed_alt=False):
        # Single-element form of a packed-capable field, with
        # wire-type check (other wire types are skipped).
        kind, info = self.resolve(field.type)
        wire = 0 if kind == "enum" else SCALARS[info][2]
        lines = [f"                    if tag.wire!={wire} {{"]
        lines.append("                        let skipped="
                     "reader.skip(tag.wire);")
        lines.append("                        if skipped.is_err() {")
        lines.append(f"                            return "
                     f"Result<{msg.nix_name},int>.err("
                     "skipped.unwrap_err());")
        lines.append("                        }")
        lines.append("                    }else {")
        for line in self.decode_value(msg, field):
            lines.append("    " + line)
        lines.append("                    }")
        lines.append("                }")
        return lines

    def gen_service(self, service):
        lines = []
        pkg_path = ("/" + self.package + "." + service.name
                    if self.package else "/" + service.name)
        # Client stub.
        lines.append(f"class {service.name}Client {{")
        lines.append("    public let client:GrpcClient;")
        lines.append("    public constructor(client:GrpcClient) {")
        lines.append("        self.client=move client;")
        lines.append("    }")
        for rpc in service.rpcs:
            lines.extend(self.gen_client_rpc(service, rpc,
                                             pkg_path))
        lines.append("}")
        lines.append("")
        # Service base.
        lines.append(f"class {service.name}Service "
                     "extends GrpcService {")
        lines.append("    public constructor() {super();}")
        for rpc in service.rpcs:
            req = self.resolve(rpc.req)[1].nix_name
            resp = self.resolve(rpc.resp)[1].nix_name
            method = nix_field_name(
                rpc.name[0].lower() + rpc.name[1:])
            if rpc.req_stream and rpc.resp_stream:
                sig = (f"Vector<{req}>", f"Vector<{resp}>")
            elif rpc.req_stream:
                sig = (f"Vector<{req}>", resp)
            elif rpc.resp_stream:
                sig = (req, f"Vector<{resp}>")
            else:
                sig = (req, resp)
            lines.append(f"    public virtual function {method}"
                         f"(request:{sig[0]}):{sig[1]} {{")
            if sig[1].startswith("Vector<"):
                lines.append(f"        return {sig[1]}();")
            else:
                lines.append(f"        return {sig[1]}();")
            lines.append("    }")
        lines.append("    public override function handle"
                     "(call:GrpcCall):GrpcResult {")
        lines.append("        let path=call.path.clone();")
        for rpc in service.rpcs:
            lines.extend(self.gen_dispatch_rpc(service, rpc,
                                               pkg_path))
        lines.append("        return GrpcResult.error(12,"
                     "\"unknown method\");")
        lines.append("    }")
        lines.append("}")
        lines.append("")
        return lines

    def gen_client_rpc(self, service, rpc, pkg_path):
        req = self.resolve(rpc.req)[1].nix_name
        resp = self.resolve(rpc.resp)[1].nix_name
        method = nix_field_name(rpc.name[0].lower() + rpc.name[1:])
        path = f"{pkg_path}/{rpc.name}"
        lines = []
        if rpc.req_stream:
            lines.append(f"    public function {method}"
                         f"(requests:Vector<{req}>,"
                         "metadata:H2HeaderList)")
        else:
            lines.append(f"    public function {method}"
                         f"(request:{req},"
                         "metadata:H2HeaderList)")
        if rpc.resp_stream:
            lines.append(f"            :Result<Vector<{resp}>,"
                         "int> {")
        else:
            lines.append(f"            :Result<{resp},int> {{")
        lines.append("        let messages=GrpcMessages();")
        if rpc.req_stream:
            lines.append("        while requests.length()>0 {")
            lines.append("            let item=requests.remove(0);")
            lines.append("            messages.add(item.encode());")
            lines.append("        }")
        else:
            lines.append("        messages.add(request.encode());")
        lines.append(f"        let result_r=self.client.call("
                     f"\"{path}\",move messages,move metadata);")
        lines.append("        if result_r.is_err() {")
        if rpc.resp_stream:
            lines.append(f"            return Result<Vector<"
                         f"{resp}>,int>.err("
                         "result_r.unwrap_err());")
        else:
            lines.append(f"            return Result<{resp},int>"
                         ".err(result_r.unwrap_err());")
        lines.append("        }")
        lines.append("        let result=result_r.take();")
        lines.append("        if result.status!=0 {")
        if rpc.resp_stream:
            lines.append(f"            return Result<Vector<"
                         f"{resp}>,int>.err("
                         "(int)result.status);")
        else:
            lines.append(f"            return Result<{resp},int>"
                         ".err((int)result.status);")
        lines.append("        }")
        if rpc.resp_stream:
            lines.append(f"        let out=Vector<{resp}>();")
            lines.append("        for i in range(0,"
                         "result.messages.length()) {")
            lines.append(f"            let decoded={resp}.decode("
                         "result.messages.at(i));")
            lines.append("            if decoded.is_err() {")
            lines.append(f"                return Result<Vector<"
                         f"{resp}>,int>.err("
                         "decoded.unwrap_err());")
            lines.append("            }")
            lines.append("            out.push(decoded.take());")
            lines.append("        }")
            lines.append(f"        return Result<Vector<{resp}>,"
                         "int>.ok(move out);")
        else:
            lines.append("        if result.messages.length()"
                         "==0 {")
            lines.append(f"            return Result<{resp},int>"
                         ".ok(" + resp + "());")
            lines.append("        }")
            lines.append(f"        return {resp}.decode("
                         "result.messages.at(0));")
        lines.append("    }")
        return lines

    def gen_dispatch_rpc(self, service, rpc, pkg_path):
        req = self.resolve(rpc.req)[1].nix_name
        resp = self.resolve(rpc.resp)[1].nix_name
        method = nix_field_name(rpc.name[0].lower() + rpc.name[1:])
        path = f"{pkg_path}/{rpc.name}"
        lines = [f"        if path.equals_text(\"{path}\") {{"]
        if rpc.req_stream:
            lines.append(f"            let requests="
                         f"Vector<{req}>();")
            lines.append("            for i in range(0,"
                         "call.messages.length()) {")
            lines.append(f"                let decoded={req}."
                         "decode(call.messages.at(i));")
            lines.append("                if decoded.is_err() {")
            lines.append("                    return "
                         "GrpcResult.error(3,"
                         "\"bad request message\");")
            lines.append("                }")
            lines.append("                requests.push("
                         "decoded.take());")
            lines.append("            }")
            lines.append(f"            let response=self."
                         f"{method}(move requests);")
        else:
            lines.append("            if call.messages.length()"
                         "!=1 {")
            lines.append("                return "
                         "GrpcResult.error(3,"
                         "\"expected one request message\");")
            lines.append("            }")
            lines.append(f"            let decoded={req}.decode("
                         "call.messages.at(0));")
            lines.append("            if decoded.is_err() {")
            lines.append("                return "
                         "GrpcResult.error(3,"
                         "\"bad request message\");")
            lines.append("            }")
            lines.append(f"            let response=self."
                         f"{method}(decoded.take());")
        lines.append("            let result=GrpcResult.ok();")
        if rpc.resp_stream:
            lines.append("            while response.length()>0 {")
            lines.append("                let item="
                         "response.remove(0);")
            lines.append("                result.messages.add("
                         "item.encode());")
            lines.append("            }")
        else:
            lines.append("            result.messages.add("
                         "response.encode());")
        lines.append("            return move result;")
        lines.append("        }")
        return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--import-prefix", default="std:web/")
    args = parser.parse_args(argv)
    with open(args.input, encoding="utf-8") as handle:
        text = handle.read()
    try:
        package, messages, enums, services = parse_proto(text)
        gen = Generator(package, messages, enums, services,
                        args.import_prefix)
        output = gen.generate()
    except ProtoError as error:
        print(f"proto_codegen: {error}", file=sys.stderr)
        return 1
    with open(args.output, "w", encoding="utf-8") as handle:
        handle.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
