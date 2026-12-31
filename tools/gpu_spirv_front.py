#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Restricted Nox GPU kernel/shader subset -> SPIR-V 1.3 (Vulkan 1.1+).

Item 21 group A.  CORRECTNESS/API ONLY.  It does
not add syntax to the Nox language: the subset below is a documented
source convention consumed only by this tool (directive comments plus
``buffer<T>`` parameter spelling).  The native compiler, frontend,
std library, and hello/native paths are untouched.

Public API (contract for other groups):
    compile_kernel(source: str) -> bytes          # compute
    compile_shader(source: str, kind: str) -> bytes
        kind in {"vertex", "fragment"}
    class GpuKernelError(Exception)               # located message
    CLI: python3 tools/gpu_spirv.py INPUT.nx -o OUT.spv
             [--kind compute|vertex|fragment]

Subset (anything else is rejected with GpuKernelError, never silently
miscompiled):

  Directive (required, exactly one, in a // comment):
    // gpu-kernel workgroup=64     compute; 1-D workgroup, 1..1024
    // gpu-vertex                  vertex shader
    // gpu-fragment                fragment shader
  Exactly one function, void return (``: void`` or omitted), no
  helper functions and no recursion (labelled remainder).

  Compute parameters, in declaration order:
    [readonly|writeonly] name: buffer<float|int|uint>
        Storage buffer (SPIR-V StorageBuffer, Block struct wrapping a
        runtime array), descriptor set 0, binding = ordinal among
        buffer parameters.  readonly -> NonWritable decoration and
        stores are rejected; writeonly -> NonReadable and loads are
        rejected; unqualified is read/write.
    name: int|uint|float
        Scalar push constant.  All scalar parameters form one
        push-constant Block struct in declaration order, 4-byte
        members at offsets 0, 4, 8, ...  (Push constants chosen over
        a uniform buffer; labelled choice, host must match.)
  Vertex parameters: ``out name: vec4`` named ``position`` is the
  gl_Position equivalent (BuiltIn Position, required, exactly one);
  other ``out`` float/vec2/vec3/vec4 parameters are varyings at
  Location 0,1,... in declaration order; plain scalar parameters are
  push constants as above.  No vertex input attributes and no buffers
  in shaders (labelled remainders).
  Fragment parameters: ``in name: float|vec2|vec3|vec4`` varyings at
  Location 0,1,...; exactly one ``out name: vec4`` colour output at
  Location 0; plain scalars are push constants.  Execution mode
  OriginUpperLeft.

  Types: bool, int (i32), uint (u32), float (f32), vec2/vec3/vec4 of
  float (shaders and locals), fixed arrays ``T[N]`` for locals/shared
  (T scalar), buffer<T> parameters only.  No string/Vector/class/
  double/64-bit types.  No implicit conversions (matching Nox):
  use int(x)/uint(x)/float(x).  Literals: 1 int, 1u uint, 1.0 float,
  true/false bool.

  Statements: let/const with optional ``: type``, assignment and
  += -= *= /= %=, buffer/array element store, if/else if/else,
  while, ``for i in range(a, b[, step])`` (Nox spelling; bounds and
  step are evaluated once, step must be added each iteration and the
  loop tests i < b, so a non-positive step with a < b does not
  terminate -- host/source responsibility, labelled), break,
  continue, ``return;``, expression statements for barrier() only,
  ``shared name: T[N];`` / ``shared name: T;`` workgroup-shared
  memory (compute only, direct child of the function body).
  Local arrays are zero-initialised at declaration.  Statements after
  return/break/continue in the same block are rejected as unreachable.

  Expressions: + - * / %, comparisons, && || ! (both operands always
  evaluated: NO short-circuit, labelled divergence from CPU Nox --
  do not guard a buffer load with &&), bitwise & | ^ << >> (int/uint),
  unary -, indexing, vec component .x/.y/.z/.w, vec2/vec3/vec4
  constructors (full components or single-scalar splat), casts
  int()/uint()/float(), and math builtins sqrt/abs/min/max/clamp/
  floor (GLSL.std.450).  Vector arithmetic is component-wise for
  + - * / and unary -; vector comparisons are rejected.

  Builtins by kind:
    compute: gid() uint (GlobalInvocationId.x), lid() uint
      (LocalInvocationId.x), workgroup_id() uint (WorkgroupId.x),
      num_workgroups() uint (NumWorkgroups.x), workgroup_size()
      uint (compile-time constant), barrier() ->
      OpControlBarrier Workgroup/Workgroup,
      AcquireRelease|WorkgroupMemory (GLSL barrier() equivalent;
      workgroup scope only -- it does NOT make storage-buffer writes
      visible to other workgroups, labelled).  barrier() is rejected
      in vertex/fragment and inside if/else (divergent control flow);
      inside a loop it is allowed and uniformity is the source's
      responsibility (labelled).
    vertex: vertex_id() int (VertexIndex), instance_id() int.
    fragment: frag_coord() vec4 (FragCoord).
  Dispatch is 1-D only (LocalSize N,1,1; .x components only) --
  labelled remainder.  Bounds checking is the source's job: buffer
  indices are not checked (labelled; guard with gid() < n).

  Arithmetic semantics (labelled divergences from CPU Nox checked
  arithmetic): int/uint overflow wraps; int division truncates toward
  zero (OpSDiv), int % is OpSRem (sign of dividend), uint / and %
  are OpUDiv/OpUMod, float % is OpFMod (sign of divisor, GLSL mod).
  Division/modulo by zero and INT_MIN / -1 are undefined behaviour on
  the GPU (no trap).  Float is IEEE f32; exact bit results may vary
  by device for transcendentals -- CPU reference comparisons need a
  tolerance for float kernels and are exact for int/uint kernels.

Output: SPIR-V 1.3 binary, Logical addressing, GLSL450 memory model,
Shader capability only, deterministic (same source -> same bytes).
"""
import argparse
import re
import struct
import sys



class GpuKernelError(Exception):
    """Located rejection of a source outside the documented subset."""


# ---------------------------------------------------------------- SPIR-V
# Opcodes / enumerants used (SPIR-V 1.3 unified spec).
OP = dict(
    Source=3, Name=5, ExtInstImport=11, ExtInst=12, MemoryModel=14,
    EntryPoint=15, ExecutionMode=16, Capability=17, TypeVoid=19,
    TypeBool=20, TypeInt=21, TypeFloat=22, TypeVector=23,
    TypeArray=28, TypeRuntimeArray=29, TypeStruct=30, TypePointer=32,
    TypeFunction=33, ConstantTrue=41, ConstantFalse=42, Constant=43,
    ConstantNull=46, Function=54, FunctionEnd=56, Variable=59,
    Load=61, Store=62, AccessChain=65, Decorate=71, MemberDecorate=72,
    CompositeConstruct=80, CompositeExtract=81, ConvertFToU=109,
    ConvertFToS=110, ConvertSToF=111, ConvertUToF=112,
    SNegate=126, FNegate=127, IAdd=128, FAdd=129, ISub=130, FSub=131,
    IMul=132, FMul=133, UDiv=134, SDiv=135, FDiv=136, UMod=137,
    SRem=138, FMod=141, LogicalEqual=164, LogicalNotEqual=165,
    LogicalOr=166, LogicalAnd=167, LogicalNot=168,
    IEqual=170, INotEqual=171, UGreaterThan=172, SGreaterThan=173,
    UGreaterThanEqual=174, SGreaterThanEqual=175, ULessThan=176,
    SLessThan=177, ULessThanEqual=178, SLessThanEqual=179,
    FOrdEqual=180, FOrdNotEqual=182, FOrdLessThan=184,
    FOrdGreaterThan=186, FOrdLessThanEqual=188, FOrdGreaterThanEqual=190,
    ShiftRightLogical=194, ShiftRightArithmetic=195, ShiftLeftLogical=196,
    BitwiseOr=197, BitwiseXor=198, BitwiseAnd=199, Not=200,
    ControlBarrier=224, Label=248, Branch=249, BranchConditional=250,
    Return=253, Unreachable=255, SelectionMerge=247, LoopMerge=246,
)
CAP_SHADER = 1
ADDR_LOGICAL, MEM_GLSL450 = 0, 1
EXEC_MODEL = {"vertex": 0, "fragment": 4, "compute": 5}
SC_INPUT, SC_UNIFORM, SC_OUTPUT, SC_WORKGROUP, SC_FUNCTION = 1, 2, 3, 4, 7
SC_PUSH, SC_STORAGE = 9, 12
DEC_BLOCK, DEC_BUILTIN, DEC_NONWRITABLE, DEC_NONREADABLE = 2, 11, 24, 25
DEC_LOCATION, DEC_BINDING, DEC_DESCSET, DEC_OFFSET, DEC_ARRAYSTRIDE = 30, 33, 34, 35, 6
BUILTIN = dict(Position=0, FragCoord=15, NumWorkgroups=24, WorkgroupId=26,
               LocalInvocationId=27, GlobalInvocationId=28,
               VertexIndex=42, InstanceIndex=43)
MODE_ORIGIN_UPPER_LEFT, MODE_LOCAL_SIZE = 7, 17
# GLSL.std.450 extended instruction numbers.
GLSL = dict(FAbs=4, SAbs=5, Floor=8, Sqrt=31, FMin=37, UMin=38, SMin=39,
            FMax=40, UMax=41, SMax=42, FClamp=43, UClamp=44, SClamp=45)

SCALARS = ("bool", "int", "uint", "float")
NUMERIC = ("int", "uint", "float")


def _is_vec(t):
    return isinstance(t, tuple) and t[0] == "vec"


def _tname(t):
    if isinstance(t, str):
        return t
    if t[0] == "vec":
        return "vec%d" % t[1]
    if t[0] == "buffer":
        return "buffer<%s>" % t[1]
    if t[0] == "array":
        return "%s[%d]" % (t[1], t[2])
    return str(t)


# ---------------------------------------------------------------- lexer
class Tok:
    __slots__ = ("kind", "text", "line", "col")

    def __init__(self, kind, text, line, col):
        self.kind, self.text, self.line, self.col = kind, text, line, col

    def loc(self):
        return "%d:%d" % (self.line, self.col)


_TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<float>(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?[fF]|\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)
  | (?P<uint>0[xX][0-9a-fA-F]+[uU]|\d+[uU])
  | (?P<int>0[xX][0-9a-fA-F]+|\d+)
  | (?P<string>"(?:[^"\\]|\\.)*")
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>==|!=|<=|>=|&&|\|\||<<|>>|\+=|-=|\*=|/=|%=|.)
""", re.VERBOSE | re.DOTALL)


def _lex(source):
    toks, comments = [], []
    line, line_start = 1, 0
    pos = 0
    for m in _TOKEN_RE.finditer(source):
        if m.start() != pos:  # pragma: no cover - regex covers all chars
            raise GpuKernelError("lex error at offset %d" % pos)
        pos = m.end()
        text = m.group()
        kind = m.lastgroup
        col = m.start() - line_start + 1
        if kind == "comment":
            comments.append((text, line))
        elif kind != "ws":
            toks.append(Tok(kind, text, line, col))
        nl = text.rfind("\n")
        if nl >= 0:
            line += text.count("\n")
            line_start = m.start() + nl + 1
    toks.append(Tok("eof", "", line, 1))
    return toks, comments


def _directive(comments):
    found = []
    for text, line in comments:
        body = text[2:].strip() if text.startswith("//") else ""
        m = re.match(r"gpu-(kernel|compute|vertex|fragment)\b(.*)$", body)
        if m:
            found.append((m.group(1), m.group(2).strip(), line))
    if not found:
        raise GpuKernelError(
            "1:1: missing directive comment: expected "
            "'// gpu-kernel workgroup=N', '// gpu-vertex', or "
            "'// gpu-fragment'")
    if len(found) > 1:
        raise GpuKernelError("%d:1: duplicate gpu directive" % found[1][2])
    kind, rest, line = found[0]
    if kind in ("kernel", "compute"):
        m = re.fullmatch(r"workgroup\s*=\s*(\d+)", rest)
        if not m:
            raise GpuKernelError(
                "%d:1: compute directive must be exactly "
                "'// gpu-kernel workgroup=N' (missing workgroup size)" % line)
        wg = int(m.group(1))
        if not 1 <= wg <= 1024:
            raise GpuKernelError(
                "%d:1: workgroup size %d out of range 1..1024 "
                "(host must also check device limits)" % (line, wg))
        return "compute", wg
    if rest:
        raise GpuKernelError("%d:1: unexpected text after gpu-%s directive"
                             % (line, kind))
    return kind, None


# ---------------------------------------------------------------- parser
# AST nodes are tuples; last element is a Tok for location where useful.
class Parser:
    def __init__(self, toks):
        self.toks, self.i = toks, 0

    def peek(self, k=0):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def err(self, tok, msg):
        raise GpuKernelError("%s: %s" % (tok.loc(), msg))

    def expect(self, text):
        t = self.next()
        if t.text != text:
            self.err(t, "expected %r, got %r" % (text, t.text or "end of file"))
        return t

    def accept(self, text):
        if self.peek().text == text:
            return self.next()
        return None

    def expect_ident(self, what="identifier"):
        t = self.next()
        if t.kind != "ident":
            self.err(t, "expected %s, got %r" % (what, t.text))
        return t

    # -- types ------------------------------------------------------
    def parse_type(self):
        t = self.next()
        if t.kind != "ident":
            self.err(t, "expected a type, got %r" % t.text)
        name = t.text
        if name == "buffer":
            self.expect("<")
            inner_tok = self.peek()
            inner = self.parse_type()
            self.expect(">")
            if inner not in ("float", "int", "uint"):
                self.err(inner_tok,
                         "unsupported buffer element type %s "
                         "(only buffer<float|int|uint>)" % _tname(inner))
            typ = ("buffer", inner)
        elif name in SCALARS:
            typ = name
        elif name in ("vec2", "vec3", "vec4"):
            typ = ("vec", int(name[3]))
        else:
            # Consume a generic argument list so the error is the point.
            if self.peek().text == "<":
                depth = 0
                while True:
                    x = self.next()
                    if x.text == "<":
                        depth += 1
                    elif x.text == ">":
                        depth -= 1
                        if depth == 0:
                            break
                    elif x.kind == "eof":
                        break
            self.err(t, "unsupported type %r in GPU subset "
                        "(allowed: bool int uint float vec2 vec3 vec4 "
                        "buffer<float|int|uint> and fixed arrays)" % name)
        if self.peek().text == "[":
            self.next()
            n = self.next()
            if n.kind != "int" or int(n.text, 0) <= 0:
                self.err(n, "array size must be a positive integer literal")
            self.expect("]")
            if typ not in NUMERIC:
                self.err(t, "array element type must be int/uint/float, "
                            "got %s" % _tname(typ))
            typ = ("array", typ, int(n.text, 0))
        return typ

    # -- program ----------------------------------------------------
    def parse_program(self):
        funcs = []
        while self.peek().kind != "eof":
            t = self.peek()
            if t.text == "function":
                funcs.append(self.parse_function())
            elif t.text in ("class", "struct", "enum", "import", "let",
                            "const", "print"):
                self.err(t, "unsupported top-level %r in GPU subset: "
                            "exactly one function is allowed" % t.text)
            else:
                self.err(t, "unsupported top-level construct %r in GPU "
                            "subset: exactly one function is allowed"
                            % t.text)
        if not funcs:
            self.err(self.peek(), "no function found")
        if len(funcs) > 1:
            self.err(funcs[1][4], "exactly one function is allowed in "
                                  "GPU subset (no helper functions; "
                                  "recursion is therefore rejected)")
        return funcs[0]

    def parse_function(self):
        ftok = self.expect("function")
        name = self.expect_ident("function name")
        if self.peek().text == "<":
            self.err(self.peek(), "generic functions are unsupported "
                                  "in GPU subset")
        self.expect("(")
        params = []
        if self.peek().text != ")":
            while True:
                params.append(self.parse_param())
                if not self.accept(","):
                    break
        self.expect(")")
        if self.accept(":"):
            rt = self.peek()
            if rt.text != "void":
                self.err(rt, "GPU entry function must return void, "
                             "got %r" % rt.text)
            self.next()
        body = self.parse_block()
        return (name.text, params, body, name, ftok)

    def parse_param(self):
        qual = None
        t = self.peek()
        if t.text in ("readonly", "writeonly", "in", "out", "inout"):
            qual = self.next().text
        name = self.expect_ident("parameter name")
        self.expect(":")
        typ = self.parse_type()
        return (qual, name.text, typ, name)

    def parse_block(self):
        self.expect("{")
        stmts = []
        while self.peek().text != "}":
            if self.peek().kind == "eof":
                self.err(self.peek(), "unterminated block")
            stmts.append(self.parse_stmt())
        self.expect("}")
        return stmts

    def parse_stmt(self):
        t = self.peek()
        if t.text in ("let", "const"):
            self.next()
            name = self.expect_ident("variable name")
            typ = None
            if self.accept(":"):
                typ = self.parse_type()
            init = None
            if self.accept("="):
                init = self.parse_expr()
            if typ is None and init is None:
                self.err(name, "let without type or initializer")
            if isinstance(typ, tuple) and typ[0] == "buffer":
                self.err(name, "buffer<T> is only allowed as a parameter")
            self.expect(";")
            return ("let", t.text == "const", name.text, typ, init, name)
        if t.text == "shared":
            self.next()
            name = self.expect_ident("shared variable name")
            self.expect(":")
            typ = self.parse_type()
            if typ not in NUMERIC and not (isinstance(typ, tuple)
                                           and typ[0] == "array"):
                self.err(name, "shared type must be a scalar or fixed "
                               "array of scalars, got %s" % _tname(typ))
            self.expect(";")
            return ("shared", name.text, typ, name)
        if t.text == "if":
            self.next()
            cond = self.parse_expr()
            then = self.parse_block()
            els = None
            if self.accept("else"):
                if self.peek().text == "if":
                    els = [self.parse_stmt()]
                else:
                    els = self.parse_block()
            return ("if", cond, then, els, t)
        if t.text == "while":
            self.next()
            cond = self.parse_expr()
            body = self.parse_block()
            return ("while", cond, body, t)
        if t.text == "for":
            self.next()
            name = self.expect_ident("loop variable")
            if not self.accept("in"):
                self.err(self.peek(), "only 'for i in range(a, b[, step])' "
                                      "is supported in GPU subset")
            rt = self.expect_ident("range")
            if rt.text != "range":
                self.err(rt, "only range(...) iteration is supported "
                             "in GPU subset, got %r" % rt.text)
            self.expect("(")
            args = [self.parse_expr()]
            while self.accept(","):
                args.append(self.parse_expr())
            self.expect(")")
            if len(args) not in (1, 2, 3):
                self.err(rt, "range takes 1 to 3 arguments")
            body = self.parse_block()
            return ("for", name.text, args, body, t)
        if t.text in ("break", "continue"):
            self.next()
            self.expect(";")
            return (t.text, t)
        if t.text == "return":
            self.next()
            if self.peek().text != ";":
                self.err(self.peek(), "GPU entry function returns void; "
                                      "'return;' only")
            self.next()
            return ("return", t)
        if t.text == "{":
            return ("block", self.parse_block(), t)
        # Expression / assignment statement.
        expr = self.parse_expr()
        op = self.peek()
        if op.text in ("=", "+=", "-=", "*=", "/=", "%="):
            self.next()
            rhs = self.parse_expr()
            self.expect(";")
            return ("assign", op.text, expr, rhs, op)
        self.expect(";")
        return ("exprstmt", expr, t)

    # -- expressions ------------------------------------------------
    _BIN = [("||",), ("&&",), ("|",), ("^",), ("&",),
            ("==", "!="), ("<", "<=", ">", ">="), ("<<", ">>"),
            ("+", "-"), ("*", "/", "%")]

    def parse_expr(self):
        return self._parse_bin(0)

    def _parse_bin(self, level):
        if level == len(self._BIN):
            return self._parse_unary()
        left = self._parse_bin(level + 1)
        while self.peek().text in self._BIN[level]:
            op = self.next()
            right = self._parse_bin(level + 1)
            left = ("bin", op.text, left, right, op)
        return left

    def _parse_unary(self):
        t = self.peek()
        if t.text in ("-", "!", "~"):
            self.next()
            return ("un", t.text, self._parse_unary(), t)
        return self._parse_postfix()

    def _parse_postfix(self):
        e = self._parse_primary()
        while True:
            t = self.peek()
            if t.text == "[":
                self.next()
                idx = self.parse_expr()
                self.expect("]")
                e = ("index", e, idx, t)
            elif t.text == ".":
                self.next()
                m = self.expect_ident("component name")
                e = ("member", e, m.text, m)
            else:
                return e

    def _parse_primary(self):
        t = self.next()
        if t.kind == "int":
            return ("lit", "int", int(t.text, 0), t)
        if t.kind == "uint":
            return ("lit", "uint", int(t.text[:-1], 0), t)
        if t.kind == "float":
            return ("lit", "float", float(t.text.rstrip("fF")), t)
        if t.kind == "string":
            self.err(t, "string literals are unsupported in GPU subset")
        if t.text == "(":
            e = self.parse_expr()
            self.expect(")")
            return e
        if t.kind == "ident":
            if t.text in ("true", "false"):
                return ("lit", "bool", t.text == "true", t)
            if self.peek().text == "(":
                self.next()
                args = []
                if self.peek().text != ")":
                    args.append(self.parse_expr())
                    while self.accept(","):
                        args.append(self.parse_expr())
                self.expect(")")
                return ("call", t.text, args, t)
            return ("name", t.text, t)
        self.err(t, "unexpected %r in expression" % (t.text or "end of file"))


# ---------------------------------------------------------------- codegen
