#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""SPIR-V generation from the Nox GPU kernel subset (item 21).
Front half (lexer/parser/AST) lives in gpu_spirv_front.py; this module
holds codegen + public API. See gpu_spirv_front docstring for the
subset contract. Correctness/API only: no speed/vendor/CUDA claim.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gpu_spirv_front import *  # noqa: F401,F403
from gpu_spirv_front import (GpuKernelError, Parser, Tok, _directive, _is_vec,
                             _lex, _tname)
class Module:
    def __init__(self):
        self.next_id = 1
        self.names = []        # (id, str)
        self.decorations = []  # instruction operand lists (op, ...)
        self.types = {}        # key -> id
        self.type_ins = []     # instruction operand lists, dependency order
        self.consts = {}
        self.globals = []      # OpVariable instruction lists
        self.ext_import = None

    def new_id(self):
        i = self.next_id
        self.next_id += 1
        return i

    def type_id(self, key, make):
        if key not in self.types:
            i = self.new_id()
            self.types[key] = i
            self.type_ins.append(make(i))
        return self.types[key]

    def scalar(self, t):
        if t == "void":
            return self.type_id("void", lambda i: [OP["TypeVoid"], i])
        if t == "bool":
            return self.type_id("bool", lambda i: [OP["TypeBool"], i])
        if t == "float":
            return self.type_id("float", lambda i: [OP["TypeFloat"], i, 32])
        if t in ("int", "uint"):
            return self.type_id(t, lambda i: [OP["TypeInt"], i, 32,
                                              1 if t == "int" else 0])
        raise AssertionError(t)

    def vec(self, n, elem="float"):
        e = self.scalar(elem)
        return self.type_id(("vec", n, elem),
                            lambda i: [OP["TypeVector"], i, e, n])

    def type_of(self, t):
        if isinstance(t, str):
            return self.scalar(t)
        if t[0] == "vec":
            return self.vec(t[1])
        if t[0] == "array":
            e = self.scalar(t[1])
            n = self.constant("uint", t[2])
            return self.type_id(("array", t[1], t[2]),
                                lambda i: [OP["TypeArray"], i, e, n])
        raise AssertionError(t)

    def pointer(self, storage, pointee_id):
        return self.type_id(("ptr", storage, pointee_id),
                            lambda i: [OP["TypePointer"], i, storage,
                                       pointee_id])

    def runtime_array(self, elem):
        e = self.scalar(elem)
        return self.type_id(("rtarray", elem),
                            lambda i: [OP["TypeRuntimeArray"], i, e])

    def struct(self, key, member_ids):
        return self.type_id(key,
                            lambda i: [OP["TypeStruct"], i] + list(member_ids))

    def constant(self, t, value):
        if t == "bool":
            key = ("bool", bool(value))
            if key not in self.consts:
                i = self.new_id()
                self.consts[key] = i
                self.scalar("bool")
                self.type_ins.append(
                    [OP["ConstantTrue"] if value else OP["ConstantFalse"],
                     self.scalar("bool"), i])
            return self.consts[key]
        if t == "float":
            bits = struct.unpack("<I", struct.pack("<f", value))[0]
            key = ("float", bits)
            word = bits
        elif t == "int":
            if not -2**31 <= value <= 2**31 - 1:
                raise GpuKernelError("int literal %d out of i32 range" % value)
            key = ("int", value)
            word = value & 0xFFFFFFFF
        elif t == "uint":
            if not 0 <= value <= 2**32 - 1:
                raise GpuKernelError("uint literal %d out of u32 range" % value)
            key = ("uint", value)
            word = value
        else:
            raise AssertionError(t)
        if key not in self.consts:
            i = self.new_id()
            self.consts[key] = i
            tid = self.scalar(t)
            self.type_ins.append([OP["Constant"], tid, i, word])
        return self.consts[key]

    def constant_null(self, type_id):
        key = ("null", type_id)
        if key not in self.consts:
            i = self.new_id()
            self.consts[key] = i
            self.type_ins.append([OP["ConstantNull"], type_id, i])
        return self.consts[key]

    def glsl_import(self):
        if self.ext_import is None:
            self.ext_import = self.new_id()
        return self.ext_import


class Sym:
    """A named entity: kind in buffer/push/in/out/local/shared."""
    __slots__ = ("kind", "type", "var", "qual", "member", "const")

    def __init__(self, kind, typ, var=None, qual=None, member=None,
                 const=False):
        self.kind, self.type, self.var = kind, typ, var
        self.qual, self.member, self.const = qual, member, const


class Codegen:
    def __init__(self, kind, workgroup, func):
        self.kind, self.workgroup = kind, workgroup
        self.name, self.params, self.body, self.name_tok, _ = func
        self.m = Module()
        self.scopes = [{}]
        self.blocks = []       # list of instruction lists
        self.entry_vars = []   # Function-storage OpVariable lists
        self.cur = None
        self.cur_reachable = True
        self.loops = []        # (merge_id, continue_id, has_break list)
        self.if_depth = 0
        self.interface = []    # Input/Output var ids (graphics kinds)
        self.builtins = {}     # builtin name -> var id
        self.push_var = None
        self.push_members = []  # scalar types in order
        self._decorated = set()

    def decorate(self, ins):
        key = tuple(ins)
        if key not in self._decorated:
            self._decorated.add(key)
            self.m.decorations.append(ins)

    # -- helpers ----------------------------------------------------
    def err(self, tok, msg):
        raise GpuKernelError("%s: %s" % (tok.loc(), msg))

    def emit(self, ins):
        self.cur.append(ins)

    def new_block(self):
        bid = self.m.new_id()
        blk = [[OP["Label"], bid]]
        self.blocks.append(blk)
        self.cur = blk
        return bid

    def terminated(self):
        return self.cur[-1][0] in (OP["Branch"], OP["BranchConditional"],
                                   OP["Return"], OP["Unreachable"])

    def branch_to(self, target):
        if not self.terminated():
            self.emit([OP["Branch"], target])

    def lookup(self, name):
        for s in reversed(self.scopes):
            if name in s:
                return s[name]
        return None

    def declare(self, name, sym, tok):
        if name in self.scopes[-1]:
            self.err(tok, "duplicate declaration of %r in same scope" % name)
        self.scopes[-1][name] = sym

    # -- globals ----------------------------------------------------
    def builtin_var(self, builtin, typ):
        if builtin in self.builtins:
            return self.builtins[builtin]
        m = self.m
        tid = m.vec(3, "uint") if typ == "vec3u" else m.type_of(typ)
        ptr = m.pointer(SC_INPUT, tid)
        var = m.new_id()
        m.globals.append([OP["Variable"], ptr, var, SC_INPUT])
        self.decorate([OP["Decorate"], var, DEC_BUILTIN,
                              BUILTIN[builtin]])
        m.names.append((var, builtin))
        self.builtins[builtin] = var
        # SPIR-V 1.3 / Vulkan 1.1: every statically used Input/Output
        # variable (builtins included, compute included) is listed in
        # the entry-point interface.  StorageBuffer/PushConstant/
        # Workgroup variables are not listed at this version.
        self.interface.append(var)
        return var

    def setup_params(self):
        m = self.m
        binding = 0
        location_in = 0
        location_out = 0
        seen_position = False
        seen_color = False
        # First pass: push-constant member list (scalar params).
        for qual, name, typ, tok in self.params:
            if typ in NUMERIC and qual is None:
                self.push_members.append(typ)
        if self.push_members:
            member_ids = [m.scalar(t) for t in self.push_members]
            sid = m.struct(("pushstruct", tuple(self.push_members)),
                           member_ids)
            self.decorate([OP["Decorate"], sid, DEC_BLOCK])
            for idx in range(len(member_ids)):
                self.decorate([OP["MemberDecorate"], sid, idx,
                                      DEC_OFFSET, idx * 4])
            ptr = m.pointer(SC_PUSH, sid)
            self.push_var = m.new_id()
            m.globals.append([OP["Variable"], ptr, self.push_var, SC_PUSH])
            m.names.append((self.push_var, "push_constants"))
        push_idx = 0
        for qual, name, typ, tok in self.params:
            if isinstance(typ, tuple) and typ[0] == "buffer":
                if self.kind != "compute":
                    self.err(tok, "buffer parameters are only supported "
                                  "in compute kernels (labelled remainder "
                                  "for %s shaders)" % self.kind)
                if qual not in (None, "readonly", "writeonly"):
                    self.err(tok, "buffer parameter qualifier must be "
                                  "readonly/writeonly or none, got %r" % qual)
                elem = typ[1]
                rt = m.runtime_array(elem)
                self.decorate([OP["Decorate"], rt, DEC_ARRAYSTRIDE, 4])
                sid = m.struct(("bufstruct", elem), [rt])
                self.decorate([OP["Decorate"], sid, DEC_BLOCK])
                self.decorate([OP["MemberDecorate"], sid, 0,
                                      DEC_OFFSET, 0])
                ptr = m.pointer(SC_STORAGE, sid)
                var = m.new_id()
                m.globals.append([OP["Variable"], ptr, var, SC_STORAGE])
                self.decorate([OP["Decorate"], var, DEC_DESCSET, 0])
                self.decorate([OP["Decorate"], var, DEC_BINDING,
                                      binding])
                binding += 1
                if qual == "readonly":
                    self.decorate([OP["Decorate"], var,
                                          DEC_NONWRITABLE])
                elif qual == "writeonly":
                    self.decorate([OP["Decorate"], var,
                                          DEC_NONREADABLE])
                m.names.append((var, name))
                self.declare(name, Sym("buffer", typ, var, qual), tok)
            elif typ in NUMERIC and qual is None:
                self.declare(name, Sym("push", typ, self.push_var,
                                       member=push_idx), tok)
                push_idx += 1
            elif self.kind == "vertex" and qual == "out":
                if typ not in ("float",) and not _is_vec(typ):
                    self.err(tok, "vertex out parameter must be float or "
                                  "vec2/vec3/vec4, got %s" % _tname(typ))
                tid = m.type_of(typ)
                ptr = m.pointer(SC_OUTPUT, tid)
                var = m.new_id()
                m.globals.append([OP["Variable"], ptr, var, SC_OUTPUT])
                if name == "position":
                    if typ != ("vec", 4):
                        self.err(tok, "'position' output must be vec4")
                    if seen_position:
                        self.err(tok, "duplicate position output")
                    seen_position = True
                    self.decorate([OP["Decorate"], var, DEC_BUILTIN,
                                          BUILTIN["Position"]])
                else:
                    self.decorate([OP["Decorate"], var, DEC_LOCATION,
                                          location_out])
                    location_out += 1
                m.names.append((var, name))
                self.interface.append(var)
                self.declare(name, Sym("out", typ, var, qual), tok)
            elif self.kind == "fragment" and qual == "in":
                if typ not in ("float",) and not _is_vec(typ):
                    self.err(tok, "fragment in parameter must be float or "
                                  "vec2/vec3/vec4, got %s" % _tname(typ))
                tid = m.type_of(typ)
                ptr = m.pointer(SC_INPUT, tid)
                var = m.new_id()
                m.globals.append([OP["Variable"], ptr, var, SC_INPUT])
                self.decorate([OP["Decorate"], var, DEC_LOCATION,
                                      location_in])
                location_in += 1
                m.names.append((var, name))
                self.interface.append(var)
                self.declare(name, Sym("in", typ, var, qual), tok)
            elif self.kind == "fragment" and qual == "out":
                if typ != ("vec", 4):
                    self.err(tok, "fragment colour output must be vec4, "
                                  "got %s" % _tname(typ))
                if seen_color:
                    self.err(tok, "exactly one fragment colour output "
                                  "is supported")
                seen_color = True
                tid = m.type_of(typ)
                ptr = m.pointer(SC_OUTPUT, tid)
                var = m.new_id()
                m.globals.append([OP["Variable"], ptr, var, SC_OUTPUT])
                self.decorate([OP["Decorate"], var, DEC_LOCATION, 0])
                m.names.append((var, name))
                self.interface.append(var)
                self.declare(name, Sym("out", typ, var, qual), tok)
            else:
                self.err(tok, "unsupported parameter %r (%s %s) for %s: "
                              "see module docstring for the subset"
                         % (name, qual or "", _tname(typ), self.kind))
        if self.kind == "vertex" and not seen_position:
            self.err(self.name_tok, "vertex shader must declare "
                                    "'out position: vec4'")
        if self.kind == "fragment" and not seen_color:
            self.err(self.name_tok, "fragment shader must declare exactly "
                                    "one 'out <name>: vec4' colour output")
        # Shared declarations are globals; predeclare from body top level.
        for stmt in self.body:
            if stmt[0] == "shared":
                _, sname, typ, tok = stmt
                if self.kind != "compute":
                    self.err(tok, "shared memory is compute-only")
                tid = m.type_of(typ)
                ptr = m.pointer(SC_WORKGROUP, tid)
                var = m.new_id()
                m.globals.append([OP["Variable"], ptr, var, SC_WORKGROUP])
                m.names.append((var, sname))
                self.declare(sname, Sym("shared", typ, var), tok)

    # -- statements -------------------------------------------------
    def gen_body(self, stmts, top=False):
        self.scopes.append({})
        for stmt in stmts:
            if not self.cur_reachable:
                self.err(stmt[-1], "unreachable statement after "
                                   "return/break/continue")
            self.gen_stmt(stmt, top)
        self.scopes.pop()

    def gen_stmt(self, stmt, top=False):
        kind = stmt[0]
        m = self.m
        if kind == "shared":
            if not top:
                self.err(stmt[-1], "shared declaration must be a direct "
                                   "child of the function body")
            return  # predeclared global
        if kind == "let":
            _, is_const, name, typ, init, tok = stmt
            if isinstance(typ, tuple) and typ[0] == "array" and init is not None:
                self.err(tok, "array locals take no initializer "
                              "(zero-initialised)")
            init_val = None
            if init is not None:
                init_val, init_type = self.gen_expr(init)
                if typ is None:
                    typ = init_type
                elif typ != init_type:
                    self.err(tok, "initializer type %s does not match "
                                  "declared type %s (no implicit "
                                  "conversions)" % (_tname(init_type),
                                                    _tname(typ)))
            if typ == "bool" and init is None:
                pass
            tid = m.type_of(typ)
            ptr = m.pointer(SC_FUNCTION, tid)
            var = m.new_id()
            self.entry_vars.append([OP["Variable"], ptr, var, SC_FUNCTION])
            m.names.append((var, name))
            self.declare(name, Sym("local", typ, var, const=is_const), tok)
            if init_val is not None:
                self.emit([OP["Store"], var, init_val])
            else:
                self.emit([OP["Store"], var, m.constant_null(tid)])
            return
        if kind == "assign":
            _, op, target, rhs, tok = stmt
            self.gen_assign(op, target, rhs, tok)
            return
        if kind == "exprstmt":
            expr = stmt[1]
            if expr[0] == "call" and expr[1] == "barrier":
                self.gen_barrier(expr)
                return
            if expr[0] == "call":
                # Route through gen_call so recursion / unknown
                # builtin get their specific located errors.
                self.gen_call(expr)
            self.err(stmt[-1], "only barrier() may be used as a "
                               "statement expression")
        if kind == "return":
            self.emit([OP["Return"]])
            self.cur_reachable = False
            return
        if kind in ("break", "continue"):
            if not self.loops:
                self.err(stmt[-1], "%s outside a loop" % kind)
            merge, cont, has_break = self.loops[-1]
            if kind == "break":
                has_break[0] = True
                self.emit([OP["Branch"], merge])
            else:
                self.emit([OP["Branch"], cont])
            self.cur_reachable = False
            return
        if kind == "block":
            self.gen_body(stmt[1])
            return
        if kind == "if":
            _, cond, then, els, tok = stmt
            cid, ctype = self.gen_expr(cond)
            if ctype != "bool":
                self.err(tok, "if condition must be bool, got %s"
                         % _tname(ctype))
            merge = m.new_id()
            then_id = m.new_id()
            else_id = m.new_id() if els is not None else merge
            self.emit([OP["SelectionMerge"], merge, 0])
            self.emit([OP["BranchConditional"], cid, then_id, else_id])
            # then arm
            self.blocks.append([[OP["Label"], then_id]])
            self.cur = self.blocks[-1]
            self.cur_reachable = True
            self.if_depth += 1
            self.gen_body(then)
            self.if_depth -= 1
            then_fall = self.cur_reachable and not self.terminated()
            self.branch_to(merge)
            else_fall = els is None
            if els is not None:
                self.blocks.append([[OP["Label"], else_id]])
                self.cur = self.blocks[-1]
                self.cur_reachable = True
                self.if_depth += 1
                self.gen_body(els)
                self.if_depth -= 1
                else_fall = self.cur_reachable and not self.terminated()
                self.branch_to(merge)
            self.blocks.append([[OP["Label"], merge]])
            self.cur = self.blocks[-1]
            self.cur_reachable = then_fall or else_fall
            return
        if kind == "while":
            _, cond, body, tok = stmt
            header = m.new_id()
            cond_id = m.new_id()
            body_id = m.new_id()
            cont = m.new_id()
            merge = m.new_id()
            self.branch_to(header)
            self.blocks.append([[OP["Label"], header]])
            self.cur = self.blocks[-1]
            self.cur_reachable = True
            self.emit([OP["LoopMerge"], merge, cont, 0])
            self.emit([OP["Branch"], cond_id])
            self.blocks.append([[OP["Label"], cond_id]])
            self.cur = self.blocks[-1]
            cid, ctype = self.gen_expr(cond)
            if ctype != "bool":
                self.err(tok, "while condition must be bool, got %s"
                         % _tname(ctype))
            self.emit([OP["BranchConditional"], cid, body_id, merge])
            self.blocks.append([[OP["Label"], body_id]])
            self.cur = self.blocks[-1]
            self.cur_reachable = True
            has_break = [False]
            self.loops.append((merge, cont, has_break))
            self.gen_body(body)
            self.loops.pop()
            self.branch_to(cont)
            self.blocks.append([[OP["Label"], cont]])
            self.cur = self.blocks[-1]
            self.emit([OP["Branch"], header])
            self.blocks.append([[OP["Label"], merge]])
            self.cur = self.blocks[-1]
            literal_true = cond[0] == "lit" and cond[2] is True
            self.cur_reachable = (not literal_true) or has_break[0]
            return
        if kind == "for":
            _, name, args, body, tok = stmt
            if len(args) == 1:
                start_e, end_e, step_e = ("lit", "int", 0, tok), args[0], None
            elif len(args) == 2:
                start_e, end_e, step_e = args[0], args[1], None
            else:
                start_e, end_e, step_e = args
            start_id, stype = self.gen_expr(start_e)
            end_id, etype = self.gen_expr(end_e)
            if stype not in ("int", "uint") or etype != stype:
                self.err(tok, "range bounds must both be int or both "
                              "uint, got %s and %s"
                         % (_tname(stype), _tname(etype)))
            if step_e is not None:
                step_id, stept = self.gen_expr(step_e)
                if stept != stype:
                    self.err(tok, "range step must be %s" % stype)
            else:
                step_id = m.constant(stype, 1)
            # Hidden locals: loop var, hoisted end, hoisted step.
            tid = m.scalar(stype)
            ptr = m.pointer(SC_FUNCTION, tid)
            var = m.new_id()
            end_var = m.new_id()
            step_var = m.new_id()
            for v in (var, end_var, step_var):
                self.entry_vars.append([OP["Variable"], ptr, v, SC_FUNCTION])
            m.names.append((var, name))
            self.emit([OP["Store"], var, start_id])
            self.emit([OP["Store"], end_var, end_id])
            self.emit([OP["Store"], step_var, step_id])
            header = m.new_id()
            cond_id = m.new_id()
            body_id = m.new_id()
            cont = m.new_id()
            merge = m.new_id()
            self.branch_to(header)
            self.blocks.append([[OP["Label"], header]])
            self.cur = self.blocks[-1]
            self.cur_reachable = True
            self.emit([OP["LoopMerge"], merge, cont, 0])
            self.emit([OP["Branch"], cond_id])
            self.blocks.append([[OP["Label"], cond_id]])
            self.cur = self.blocks[-1]
            cur_id = m.new_id()
            self.emit([OP["Load"], tid, cur_id, var])
            end_ld = m.new_id()
            self.emit([OP["Load"], tid, end_ld, end_var])
            cmp_id = m.new_id()
            cmp_op = OP["SLessThan"] if stype == "int" else OP["ULessThan"]
            self.emit([cmp_op, m.scalar("bool"), cmp_id, cur_id, end_ld])
            self.emit([OP["BranchConditional"], cmp_id, body_id, merge])
            self.blocks.append([[OP["Label"], body_id]])
            self.cur = self.blocks[-1]
            self.cur_reachable = True
            has_break = [False]
            self.loops.append((merge, cont, has_break))
            self.scopes.append({name: Sym("local", stype, var, const=True)})
            # Body statements share the loop-variable scope.
            for s in body:
                if not self.cur_reachable:
                    self.err(s[-1], "unreachable statement after "
                                    "return/break/continue")
                self.gen_stmt(s)
            self.scopes.pop()
            self.loops.pop()
            self.branch_to(cont)
            self.blocks.append([[OP["Label"], cont]])
            self.cur = self.blocks[-1]
            self.cur_reachable = True
            cur_id = m.new_id()
            self.emit([OP["Load"], tid, cur_id, var])
            step_ld = m.new_id()
            self.emit([OP["Load"], tid, step_ld, step_var])
            nxt = m.new_id()
            self.emit([OP["IAdd"], tid, nxt, cur_id, step_ld])
            self.emit([OP["Store"], var, nxt])
            self.emit([OP["Branch"], header])
            self.blocks.append([[OP["Label"], merge]])
            self.cur = self.blocks[-1]
            self.cur_reachable = True
            return
        self.err(stmt[-1], "unsupported statement %r" % (kind,))

    def gen_barrier(self, expr):
        tok = expr[3]
        if expr[2]:
            self.err(tok, "barrier() takes no arguments")
        if self.kind != "compute":
            self.err(tok, "barrier() is compute-only; not allowed in "
                          "%s shader" % self.kind)
        if self.if_depth:
            self.err(tok, "barrier() inside if/else is rejected "
                          "(divergent control flow); place it where "
                          "all workgroup invocations reach it")
        m = self.m
        wg = m.constant("uint", 2)          # Scope Workgroup
        sem = m.constant("uint", 0x8 | 0x100)  # AcquireRelease|WorkgroupMemory
        self.emit([OP["ControlBarrier"], wg, wg, sem])

    # -- assignment -------------------------------------------------
    def lvalue_ptr(self, target, tok, for_write=True):
        """Return (ptr_id, elem_type, storage) for an assignable target."""
        m = self.m
        if target[0] == "name":
            name, ntok = target[1], target[2]
            sym = self.lookup(name)
            if sym is None:
                self.err(ntok, "unknown name %r" % name)
            if sym.kind == "local":
                if sym.const:
                    self.err(ntok, "cannot assign to const/loop variable %r"
                             % name)
                if isinstance(sym.type, tuple) and sym.type[0] == "array":
                    self.err(ntok, "cannot assign a whole array; assign "
                                   "an element")
                return sym.var, sym.type, SC_FUNCTION
            if sym.kind == "shared":
                if isinstance(sym.type, tuple) and sym.type[0] == "array":
                    self.err(ntok, "cannot assign a whole shared array; "
                                   "assign an element")
                return sym.var, sym.type, SC_WORKGROUP
            if sym.kind == "out":
                return sym.var, sym.type, SC_OUTPUT
            if sym.kind == "in":
                self.err(ntok, "cannot assign to input %r" % name)
            if sym.kind == "push":
                self.err(ntok, "cannot assign to push-constant parameter %r"
                         % name)
            if sym.kind == "buffer":
                self.err(ntok, "cannot assign to buffer %r; assign an "
                               "element %s[i] = ..." % (name, name))
        if target[0] == "index":
            base, idx_e, itok = target[1], target[2], target[3]
            if base[0] != "name":
                self.err(itok, "only a named buffer/array can be indexed")
            sym = self.lookup(base[1])
            if sym is None:
                self.err(base[2], "unknown name %r" % base[1])
            idx_id, idx_type = self.gen_expr(idx_e)
            if idx_type not in ("int", "uint"):
                self.err(itok, "index type mismatch: index must be int "
                               "or uint, got %s" % _tname(idx_type))
            if sym.kind == "buffer":
                if for_write and sym.qual == "readonly":
                    self.err(itok, "cannot store to readonly buffer %r"
                             % base[1])
                if not for_write and sym.qual == "writeonly":
                    self.err(itok, "cannot load from writeonly buffer %r"
                             % base[1])
                elem = sym.type[1]
                ptr_t = m.pointer(SC_STORAGE, m.scalar(elem))
                ptr = m.new_id()
                zero = m.constant("int", 0)
                self.emit([OP["AccessChain"], ptr_t, ptr, sym.var,
                           zero, idx_id])
                return ptr, elem, SC_STORAGE
            if sym.kind in ("local", "shared") and isinstance(sym.type, tuple) \
                    and sym.type[0] == "array":
                elem = sym.type[1]
                storage = SC_FUNCTION if sym.kind == "local" else SC_WORKGROUP
                ptr_t = m.pointer(storage, m.scalar(elem))
                ptr = m.new_id()
                self.emit([OP["AccessChain"], ptr_t, ptr, sym.var, idx_id])
                return ptr, elem, storage
            self.err(itok, "%r of type %s is not indexable"
                     % (base[1], _tname(sym.type)))
        if target[0] == "member":
            self.err(target[3], "component assignment is unsupported "
                                "(labelled remainder); construct a new "
                                "vec value instead")
        self.err(tok, "invalid assignment target")

    def gen_assign(self, op, target, rhs, tok):
        ptr, typ, _storage = self.lvalue_ptr(target, tok, for_write=True)
        if op == "=":
            val, vtype = self.gen_expr(rhs)
        else:
            cur = self.m.new_id()
            self.emit([OP["Load"], self.m.type_of(typ), cur, ptr])
            rhs_val, rhs_type = self.gen_expr(rhs)
            val, vtype = self.gen_binary(op[0], (cur, typ),
                                         (rhs_val, rhs_type), tok)
        if vtype != typ:
            self.err(tok, "assignment type mismatch: %s value into %s "
                          "target (no implicit conversions)"
                     % (_tname(vtype), _tname(typ)))
        self.emit([OP["Store"], ptr, val])

    # -- expressions ------------------------------------------------
    def gen_binary(self, op, left, right, tok):
        lid, lt = left
        rid, rt = right
        m = self.m
        if op in ("&&", "||"):
            if lt != "bool" or rt != "bool":
                self.err(tok, "%s requires bool operands, got %s and %s"
                         % (op, _tname(lt), _tname(rt)))
            out = m.new_id()
            self.emit([OP["LogicalAnd"] if op == "&&" else OP["LogicalOr"],
                       m.scalar("bool"), out, lid, rid])
            return out, "bool"
        if op in ("<<", ">>"):
            if lt not in ("int", "uint") or rt not in ("int", "uint"):
                self.err(tok, "shift requires int/uint operands, got %s "
                              "and %s" % (_tname(lt), _tname(rt)))
            opcode = (OP["ShiftLeftLogical"] if op == "<<"
                      else OP["ShiftRightArithmetic"] if lt == "int"
                      else OP["ShiftRightLogical"])
            out = m.new_id()
            self.emit([opcode, m.scalar(lt), out, lid, rid])
            return out, lt
        if lt != rt:
            self.err(tok, "type mismatch for %s: %s and %s (no implicit "
                          "conversions; use int()/uint()/float())"
                     % (op, _tname(lt), _tname(rt)))
        if op in ("==", "!=", "<", "<=", ">", ">="):
            if _is_vec(lt) or lt == "bool" and op not in ("==", "!="):
                self.err(tok, "comparison %s not supported for %s"
                         % (op, _tname(lt)))
            table = {
                "int": dict(**{"==": "IEqual", "!=": "INotEqual",
                               "<": "SLessThan", "<=": "SLessThanEqual",
                               ">": "SGreaterThan", ">=": "SGreaterThanEqual"}),
                "uint": dict(**{"==": "IEqual", "!=": "INotEqual",
                                "<": "ULessThan", "<=": "ULessThanEqual",
                                ">": "UGreaterThan", ">=": "UGreaterThanEqual"}),
                "float": dict(**{"==": "FOrdEqual", "!=": "FOrdNotEqual",
                                 "<": "FOrdLessThan", "<=": "FOrdLessThanEqual",
                                 ">": "FOrdGreaterThan",
                                 ">=": "FOrdGreaterThanEqual"}),
                "bool": {"==": "LogicalEqual", "!=": "LogicalNotEqual"},
            }
            out = m.new_id()
            self.emit([OP[table[lt][op]], m.scalar("bool"), out, lid, rid])
            return out, "bool"
        if op in ("&", "|", "^"):
            if lt not in ("int", "uint"):
                self.err(tok, "bitwise %s requires int/uint, got %s"
                         % (op, _tname(lt)))
            opcode = {"&": "BitwiseAnd", "|": "BitwiseOr",
                      "^": "BitwiseXor"}[op]
            out = m.new_id()
            self.emit([OP[opcode], m.scalar(lt), out, lid, rid])
            return out, lt
        # Arithmetic.
        if lt == "bool":
            self.err(tok, "arithmetic on bool is unsupported")
        if _is_vec(lt):
            if op == "%":
                self.err(tok, "vector %% is unsupported")
            opcode = {"+": "FAdd", "-": "FSub", "*": "FMul",
                      "/": "FDiv"}[op]
            out = m.new_id()
            self.emit([OP[opcode], m.type_of(lt), out, lid, rid])
            return out, lt
        if lt == "float":
            opcode = {"+": "FAdd", "-": "FSub", "*": "FMul",
                      "/": "FDiv", "%": "FMod"}[op]
        elif lt == "int":
            opcode = {"+": "IAdd", "-": "ISub", "*": "IMul",
                      "/": "SDiv", "%": "SRem"}[op]
        else:  # uint
            opcode = {"+": "IAdd", "-": "ISub", "*": "IMul",
                      "/": "UDiv", "%": "UMod"}[op]
        out = m.new_id()
        self.emit([OP[opcode], m.scalar(lt), out, lid, rid])
        return out, lt

    def gen_expr(self, e):
        m = self.m
        kind = e[0]
        if kind == "lit":
            _, typ, value, tok = e
            if typ == "bool":
                return m.constant("bool", value), "bool"
            try:
                return m.constant(typ, value), typ
            except GpuKernelError as exc:
                self.err(tok, str(exc))
        if kind == "name":
            name, tok = e[1], e[2]
            sym = self.lookup(name)
            if sym is None:
                self.err(tok, "unknown name %r" % name)
            if sym.kind in ("local", "shared"):
                if isinstance(sym.type, tuple) and sym.type[0] == "array":
                    self.err(tok, "array %r must be indexed" % name)
                out = m.new_id()
                self.emit([OP["Load"], m.type_of(sym.type), out, sym.var])
                return out, sym.type
            if sym.kind == "in":
                out = m.new_id()
                self.emit([OP["Load"], m.type_of(sym.type), out, sym.var])
                return out, sym.type
            if sym.kind == "out":
                self.err(tok, "reading output %r is unsupported "
                              "(labelled remainder)" % name)
            if sym.kind == "push":
                ptr_t = m.pointer(SC_PUSH, m.scalar(sym.type))
                ptr = m.new_id()
                idx = m.constant("int", sym.member)
                self.emit([OP["AccessChain"], ptr_t, ptr, sym.var, idx])
                out = m.new_id()
                self.emit([OP["Load"], m.scalar(sym.type), out, ptr])
                return out, sym.type
            if sym.kind == "buffer":
                self.err(tok, "buffer %r must be indexed" % name)
        if kind == "index":
            ptr, elem, _ = self.lvalue_ptr(e, e[3], for_write=False)
            out = m.new_id()
            self.emit([OP["Load"], m.scalar(elem), out, ptr])
            return out, elem
        if kind == "member":
            base, comp, tok = e[1], e[2], e[3]
            if comp not in ("x", "y", "z", "w"):
                self.err(tok, "unsupported component %r (only .x/.y/.z/.w)"
                         % comp)
            bid, btype = self.gen_expr(base)
            if not _is_vec(btype):
                self.err(tok, "component access on non-vector %s"
                         % _tname(btype))
            idx = "xyzw".index(comp)
            if idx >= btype[1]:
                self.err(tok, "%s has no .%s component"
                         % (_tname(btype), comp))
            out = m.new_id()
            self.emit([OP["CompositeExtract"], m.scalar("float"), out,
                       bid, idx])
            return out, "float"
        if kind == "un":
            op, sub, tok = e[1], e[2], e[3]
            sid, stype = self.gen_expr(sub)
            if op == "!":
                if stype != "bool":
                    self.err(tok, "! requires bool, got %s" % _tname(stype))
                out = m.new_id()
                self.emit([OP["LogicalNot"], m.scalar("bool"), out, sid])
                return out, "bool"
            if op == "~":
                if stype not in ("int", "uint"):
                    self.err(tok, "~ requires int/uint, got %s" % _tname(stype))
                out = m.new_id()
                self.emit([OP["Not"], m.scalar(stype), out, sid])
                return out, stype
            # unary -
            if stype == "float" or _is_vec(stype):
                out = m.new_id()
                self.emit([OP["FNegate"], m.type_of(stype), out, sid])
                return out, stype
            if stype in ("int", "uint"):
                out = m.new_id()
                self.emit([OP["SNegate"], m.scalar(stype), out, sid])
                return out, stype
            self.err(tok, "unary - on %s is unsupported" % _tname(stype))
        if kind == "bin":
            _, op, left, right, tok = e
            return self.gen_binary(op, self.gen_expr(left),
                                   self.gen_expr(right), tok)
        if kind == "call":
            return self.gen_call(e)
        self.err(e[-1], "unsupported expression %r" % (kind,))

    def gen_call(self, e):
        _, name, args, tok = e
        m = self.m
        compute_builtins = ("gid", "lid", "workgroup_id",
                            "num_workgroups", "workgroup_size", "barrier")
        if name == "barrier":
            self.err(tok, "barrier() is a statement, not a value")
        if name in ("gid", "lid", "workgroup_id", "num_workgroups",
                    "workgroup_size"):
            if self.kind != "compute":
                self.err(tok, "%s() is compute-only, not available in "
                              "%s shader" % (name, self.kind))
            if args:
                self.err(tok, "%s() takes no arguments" % name)
            if name == "workgroup_size":
                return m.constant("uint", self.workgroup), "uint"
            builtin = dict(gid="GlobalInvocationId",
                           lid="LocalInvocationId",
                           workgroup_id="WorkgroupId",
                           num_workgroups="NumWorkgroups")[name]
            var = self.builtin_var(builtin, "vec3u")
            vec = m.new_id()
            self.emit([OP["Load"], m.vec(3, "uint"), vec, var])
            out = m.new_id()
            self.emit([OP["CompositeExtract"], m.scalar("uint"), out,
                       vec, 0])
            return out, "uint"
        if name in ("vertex_id", "instance_id"):
            if self.kind != "vertex":
                self.err(tok, "%s() is vertex-only, not available in "
                              "%s" % (name, self.kind))
            if args:
                self.err(tok, "%s() takes no arguments" % name)
            builtin = ("VertexIndex" if name == "vertex_id"
                       else "InstanceIndex")
            var = self.builtin_var(builtin, "int")
            out = m.new_id()
            self.emit([OP["Load"], m.scalar("int"), out, var])
            return out, "int"
        if name == "frag_coord":
            if self.kind != "fragment":
                self.err(tok, "frag_coord() is fragment-only, not "
                              "available in %s" % self.kind)
            if args:
                self.err(tok, "frag_coord() takes no arguments")
            var = self.builtin_var("FragCoord", ("vec", 4))
            out = m.new_id()
            self.emit([OP["Load"], m.vec(4), out, var])
            return out, ("vec", 4)
        if name in ("int", "uint", "float"):
            if len(args) != 1:
                self.err(tok, "%s() cast takes one argument" % name)
            aid, atype = self.gen_expr(args[0])
            if atype not in NUMERIC:
                self.err(tok, "cannot cast %s to %s"
                         % (_tname(atype), name))
            if atype == name:
                return aid, name
            opcode = {("float", "int"): "ConvertFToS",
                      ("float", "uint"): "ConvertFToU",
                      ("int", "float"): "ConvertSToF",
                      ("uint", "float"): "ConvertUToF"}.get((atype, name))
            out = m.new_id()
            if opcode is None:
                # int <-> uint: same 32-bit representation, no SPIR-V
                # conversion instruction needed; retype via a copy is
                # not expressible, so use OpBitcast (124).
                self.emit([124, m.scalar(name), out, aid])
            else:
                self.emit([OP[opcode], m.scalar(name), out, aid])
            return out, name
        if name in ("vec2", "vec3", "vec4"):
            n = int(name[3])
            vals = [self.gen_expr(a) for a in args]
            for vid, vt in vals:
                if vt != "float":
                    self.err(tok, "%s components must be float, got %s"
                             % (name, _tname(vt)))
            if len(vals) == 1:
                vals = vals * n
            elif len(vals) != n:
                self.err(tok, "%s takes %d components or one splat, "
                              "got %d" % (name, n, len(vals)))
            out = m.new_id()
            self.emit([OP["CompositeConstruct"], m.vec(n), out]
                      + [v for v, _ in vals])
            return out, ("vec", n)
        if name in ("sqrt", "floor", "abs", "min", "max", "clamp"):
            vals = [self.gen_expr(a) for a in args]
            types = [t for _, t in vals]
            if name in ("sqrt", "floor"):
                if types != ["float"]:
                    self.err(tok, "%s() requires one float argument" % name)
                glsl = "Sqrt" if name == "sqrt" else "Floor"
                result = "float"
            elif name == "abs":
                if types == ["float"]:
                    glsl, result = "FAbs", "float"
                elif types == ["int"]:
                    glsl, result = "SAbs", "int"
                else:
                    self.err(tok, "abs() requires float or int, got %s"
                             % ", ".join(_tname(t) for t in types))
            elif name in ("min", "max"):
                if len(types) != 2 or types[0] != types[1] \
                        or types[0] not in NUMERIC:
                    self.err(tok, "%s() requires two arguments of the "
                                  "same numeric type" % name)
                glsl = {"float": "F", "uint": "U", "int": "S"}[types[0]] \
                    + ("Min" if name == "min" else "Max")
                result = types[0]
            else:  # clamp
                if len(types) != 3 or len(set(types)) != 1 \
                        or types[0] not in NUMERIC:
                    self.err(tok, "clamp() requires three arguments of "
                                  "the same numeric type")
                glsl = {"float": "F", "uint": "U", "int": "S"}[types[0]] \
                    + "Clamp"
                result = types[0]
            out = m.new_id()
            self.emit([OP["ExtInst"], m.scalar(result), out,
                       m.glsl_import(), GLSL[glsl]]
                      + [v for v, _ in vals])
            return out, result
        if name == self.name:
            self.err(tok, "recursion is rejected: %s() calls itself "
                          "(no helper functions in GPU subset)" % name)
        self.err(tok, "unknown builtin/function %r in GPU subset "
                      "(known: gid lid workgroup_id num_workgroups "
                      "workgroup_size barrier vertex_id instance_id "
                      "frag_coord int uint float vec2 vec3 vec4 sqrt "
                      "floor abs min max clamp)" % name)

    # -- assembly ---------------------------------------------------
    def generate(self):
        m = self.m
        self.setup_params()
        void_id = m.scalar("void")
        fn_type = m.type_id(("fnvoid",),
                            lambda i: [OP["TypeFunction"], i, void_id])
        fn_id = m.new_id()
        m.names.append((fn_id, self.name))
        entry_label = m.new_id()
        self.blocks.append([[OP["Label"], entry_label]])
        self.cur = self.blocks[-1]
        self.cur_reachable = True
        self.gen_body(self.body, top=True)
        if self.cur_reachable and not self.terminated():
            self.emit([OP["Return"]])
        elif not self.cur_reachable and not self.terminated():
            self.emit([OP["Unreachable"]])

        words = []

        def ins(op, *operands):
            words.append(((1 + len(operands)) << 16) | op)
            words.extend(operands)

        def ins_str(op, before, text, after=()):
            data = text.encode("utf-8") + b"\x00"
            data += b"\x00" * ((-len(data)) % 4)
            str_words = list(struct.unpack("<%dI" % (len(data) // 4), data))
            ins(op, *(list(before) + str_words + list(after)))

        # Header placeholder; bound patched at the end.
        words.extend([0x07230203, 0x00010300, 0x4E495800, 0, 0])
        ins(OP["Capability"], CAP_SHADER)
        if m.ext_import is not None:
            ins_str(OP["ExtInstImport"], [m.ext_import], "GLSL.std.450")
        ins(OP["MemoryModel"], ADDR_LOGICAL, MEM_GLSL450)
        ins_str(OP["EntryPoint"], [EXEC_MODEL[self.kind], fn_id],
                self.name, self.interface)
        if self.kind == "compute":
            ins(OP["ExecutionMode"], fn_id, MODE_LOCAL_SIZE,
                self.workgroup, 1, 1)
        elif self.kind == "fragment":
            ins(OP["ExecutionMode"], fn_id, MODE_ORIGIN_UPPER_LEFT)
        for nid, text in m.names:
            ins_str(OP["Name"], [nid], text)
        for dec in m.decorations:
            ins(dec[0], *dec[1:])
        for tins in m.type_ins:
            ins(tins[0], *tins[1:])
        for g in m.globals:
            ins(g[0], *g[1:])
        ins(OP["Function"], void_id, fn_id, 0, fn_type)
        # Entry block first, with Function variables at its head.
        first, rest = self.blocks[0], self.blocks[1:]
        ins(first[0][0], *first[0][1:])
        for v in self.entry_vars:
            ins(v[0], *v[1:])
        for i in first[1:]:
            ins(i[0], *i[1:])
        for blk in rest:
            for i in blk:
                ins(i[0], *i[1:])
        ins(OP["FunctionEnd"])
        words[3] = m.next_id  # bound: one past the largest id
        return struct.pack("<%dI" % len(words), *words)


def _compile(source, expected_kind):
    if not isinstance(source, str):
        raise GpuKernelError("source must be str, got %s"
                             % type(source).__name__)
    toks, comments = _lex(source)
    kind, workgroup = _directive(comments)
    if expected_kind is not None and kind != expected_kind:
        raise GpuKernelError(
            "directive declares %s but %s was requested"
            % (kind, expected_kind))
    func = Parser(toks).parse_program()
    return Codegen(kind, workgroup, func).generate()


def compile_kernel(source):
    """Compile a compute kernel source to SPIR-V 1.3 bytes."""
    return _compile(source, "compute")


def compile_shader(source, kind):
    """Compile a vertex/fragment shader source to SPIR-V 1.3 bytes."""
    if kind not in ("vertex", "fragment"):
        raise GpuKernelError("shader kind must be 'vertex' or "
                             "'fragment', got %r" % (kind,))
    return _compile(source, kind)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Restricted Nox GPU subset -> SPIR-V 1.3 (Vulkan 1.1+)")
    ap.add_argument("input", help="input .nx kernel/shader source")
    ap.add_argument("-o", "--output", required=True, help="output .spv")
    ap.add_argument("--kind", choices=("compute", "vertex", "fragment"),
                    default=None, help="expected kind (default: from "
                                       "directive comment)")
    args = ap.parse_args(argv)
    try:
        with open(args.input, "r", encoding="utf-8") as fh:
            source = fh.read()
    except OSError as exc:
        print("gpu_spirv: %s" % exc, file=sys.stderr)
        return 2
    try:
        data = _compile(source, args.kind)
    except GpuKernelError as exc:
        print("gpu_spirv: %s: %s" % (args.input, exc), file=sys.stderr)
        return 2
    try:
        with open(args.output, "wb") as fh:
            fh.write(data)
    except OSError as exc:
        print("gpu_spirv: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
