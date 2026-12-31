#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Body analyzer for tools/wcet.py (split out under the
1,200-line structure cap; behaviour identical)."""
import math

from wcet_core import (BUILTIN_COSTS, C, COSTS, Func, KEYWORDS,
                       MODIFIERS, OP_COSTS, ParseError, add,
                       const_eval, count_locals, matching,
                       reason, split_top)


# ------------------------------------------------------------- analyzer
class Analyzer:
    def __init__(self, toks, funcs, start_map, global_consts,
                 struct_names=()):
        self.toks = toks
        self.start_map = start_map
        self.global_consts = global_consts
        self.struct_names = set(struct_names)
        self.funcs = {}            # key -> Func (defined, non-extern)
        self.externs = set()       # (name, arity)
        self.by_name = {}          # (name, arity) -> key, first wins
        self.by_short = {}         # (short, arity) -> key, first wins
        for f in funcs:
            if f.extern:
                self.externs.add((f.name, f.arity))
                self.externs.add((f.name.split(".")[-1], f.arity))
                continue
            key = (f.name, f.arity)
            if key in self.funcs:  # duplicate definition: keep both
                key = (f.name + f"@{f.line}", f.arity)
            f.key = key
            f.locals = count_locals(f)
            self.funcs[key] = f
            self.by_name.setdefault((f.name, f.arity), key)
            self.by_short.setdefault((f.name.split(".")[-1], f.arity), key)

    # ---- expression cost over a token slice
    def expr_cost(self, toks, fname, owner):
        nodes, i = [], 0
        while i < len(toks):
            t = toks[i]
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            if t.kind in ("number", "string"):
                nodes.append(C(COSTS["literal"]))
                i += 1
            elif t.kind == "ident":
                if t.text in ("true", "false", "null", "none"):
                    nodes.append(C(COSTS["literal"]))
                    i += 1
                elif t.text in ("closure", "function"):
                    nodes.append(("unbounded", [reason(
                        "closure",
                        "closure/function value body is not analyzed; "
                        "calls through it have no known bound", t, fname)]))
                    # skip a following (...) { ... } if present
                    i += 1
                    while i < len(toks) and toks[i].text != "{":
                        if toks[i].text in (";", ","):
                            break
                        i += 1
                    if i < len(toks) and toks[i].text == "{":
                        j = matching(toks, i)
                        i = (j + 1) if j is not None else len(toks)
                elif t.text == "await":
                    nodes.append(("unbounded", [reason(
                        "await", "await suspension time is not bounded "
                        "by this analysis", t, fname)]))
                    i += 1
                elif t.text == "new":
                    nodes.append(C(COSTS["allocation_new"]))
                    i += 1
                elif nxt is not None and nxt.text == "(" \
                        and t.text not in KEYWORDS:
                    node, i = self.call_cost(toks, i, fname, owner)
                    nodes.append(node)
                elif nxt is not None and nxt.text == "<" \
                        and t.text not in KEYWORDS \
                        and self._generic_call_ahead(toks, i):
                    # name<Type, ...>(args)
                    j = i + 1
                    depth = 0
                    while j < len(toks):
                        if toks[j].text == "<":
                            depth += 1
                        elif toks[j].text == ">":
                            depth -= 1
                            if depth == 0:
                                break
                        j += 1
                    node, i = self.call_cost(toks, i, fname, owner,
                                             paren_at=j + 1)
                    nodes.append(node)
                elif t.text in KEYWORDS:
                    i += 1        # keyword in expression: no direct cost
                else:
                    nodes.append(C(COSTS["variable"]))
                    i += 1
            elif t.text == "[":
                nodes.append(C(COSTS["index"]))
                i += 1
            elif t.text == "(" and i > 0 and toks[i - 1].text in (")", "]"):
                nodes.append(("unbounded", [reason(
                    "indirect-call",
                    "indirect call through a value has no known target "
                    "or bound", t, fname)]))
                j = matching(toks, i)
                if j is not None:
                    for arg in split_top(toks[i + 1:j]):
                        nodes.append(self.expr_cost(arg, fname, owner))
                    i = j + 1
                else:
                    i += 1
            elif t.text in OP_COSTS:
                nodes.append(C(OP_COSTS[t.text]))
                i += 1
            else:
                i += 1            # parens, commas, colons, braces: 0
        return add(*nodes)

    def _generic_call_ahead(self, toks, i):
        j, depth = i + 1, 0
        while j < len(toks):
            tx = toks[j].text
            if tx == "<":
                depth += 1
            elif tx == ">":
                depth -= 1
                if depth == 0:
                    return j + 1 < len(toks) and toks[j + 1].text == "("
            elif tx in (";", "{", "}", "=", "&&", "||"):
                return False
            j += 1
        return False

    def call_cost(self, toks, i, fname, owner, paren_at=None):
        name_tok = toks[i]
        name = name_tok.text
        p = paren_at if paren_at is not None else i + 1
        close = matching(toks, p)
        if close is None:
            raise ParseError(
                f"unbalanced '(' at {toks[p].line}:{toks[p].col}")
        args = split_top(toks[p + 1:close])
        # a trailing closure argument still counts as an argument
        argc = len(args)
        nodes = [C(COSTS["call_overhead"])]
        for arg in args:
            nodes.append(self.expr_cost(arg, fname, owner))
        is_method = i > 0 and toks[i - 1].text in (".", "->")
        key = None
        if not is_method:
            key = self.by_name.get((name, argc))
        if key is None:
            key = self.by_short.get((name, argc))
        if key is not None:
            nodes.append(("call", key, name_tok.line, name_tok.col, name))
        elif not is_method and name in self.struct_names:
            nodes[0] = C(COSTS["construction"])
        elif not is_method and name in BUILTIN_COSTS:
            if owner is not None:
                owner.builtin_calls += 1
            nodes.append(C(BUILTIN_COSTS[name]))
        elif (name, argc) in self.externs:
            nodes.append(("unbounded", [reason(
                "external-call",
                f"call to extern function '{name}' has no known "
                f"cost in this file", name_tok, fname)]))
        else:
            nodes.append(("unbounded", [reason(
                "unknown-call",
                f"call to '{name}' does not resolve to a function "
                f"defined in this file; its cost is unknown",
                name_tok, fname)]))
        return add(*nodes), close + 1

    # ---- statement parsing
    def analyze_body(self, toks, fname, owner, env):
        parser = BodyParser(self, toks, fname, owner, dict(env))
        tree = parser.parse_block(top=True)
        return tree, parser.stmt_count

    def analyze_all(self, toplevel_toks):
        for f in self.funcs.values():
            f.tree, _ = self.analyze_body(
                f.body, f.name, f, self.global_consts)
        top_tree, top_count = self.analyze_body(
            toplevel_toks, "<toplevel>", None, {})
        top = None
        if top_count:
            top = Func("<toplevel>", 0, [], toplevel_toks, 1, 1)
            top.key = ("<toplevel>", 0)
            top.tree = top_tree
            top.locals = count_locals(top)
            # builtin calls made at top level were counted on owner=None;
            # recount from the token stream for the stack estimate
            top.builtin_calls = self._count_builtin_calls(top_tree,
                                                           toplevel_toks)
            self.funcs[top.key] = top
        return top

    def _count_builtin_calls(self, tree, toks):
        # expr_cost already taints unknown calls in the tree; builtin
        # calls leave no node, so count them syntactically (only used
        # for the flat builtin stack contribution).
        n = 0
        for i, t in enumerate(toks[:-1]):
            if t.kind == "ident" and t.text in BUILTIN_COSTS \
                    and toks[i + 1].text == "(" \
                    and (i == 0 or toks[i - 1].text not in (".", "->")):
                n += 1
        return n


class BodyParser:
    def __init__(self, analyzer, toks, fname, owner, env):
        self.a = analyzer
        self.toks = toks
        self.pos = 0
        self.fname = fname
        self.owner = owner
        self.env = env
        self.stmt_count = 0

    # -- token helpers
    def peek(self, k=0):
        j = self.pos + k
        return self.toks[j] if j < len(self.toks) else None

    def at(self, text):
        t = self.peek()
        return t is not None and t.text == text

    def take(self):
        t = self.peek()
        self.pos += 1
        return t

    def collect_until(self, stops):
        """Tokens until a stop symbol at depth 0 (not consumed)."""
        out, depth = [], 0
        while self.pos < len(self.toks):
            t = self.peek()
            if depth == 0 and t.text in stops:
                break
            if t.text in ("(", "[", "{"):
                depth += 1
            elif t.text in (")", "]", "}"):
                if depth == 0:
                    break
                depth -= 1
            out.append(t)
            self.pos += 1
        return out

    def collect_stmt(self):
        """Tokens of one ';'-terminated statement (';' consumed)."""
        out = self.collect_until({";"})
        if self.at(";"):
            self.take()
        return out

    # -- blocks / statements
    def parse_block(self, top=False):
        nodes = []
        while self.pos < len(self.toks):
            if self.at("}"):
                if top:
                    self.take()
                    continue
                break
            before = self.pos
            node = self.parse_stmt()
            if node is not None:
                nodes.append(node)
            if self.pos == before:      # guarantee progress
                self.take()
        return add(*nodes)

    def parse_braced_or_stmt(self):
        """Parse `{ ... }` or a single statement. Returns (tree, braced)."""
        if self.at("{"):
            start = self.pos
            self.take()
            saved = self.env
            self.env = dict(saved)
            tree = self.parse_block()
            if self.at("}"):
                self.take()
            # assignments inside a nested block do not reliably
            # propagate a known constant value to the enclosing scope
            assigned = assigned_names(self.toks[start:self.pos])
            self.env = saved
            for name in assigned:
                self.env[name] = None
            return tree, True
        return self.parse_stmt(), False

    def parse_stmt(self):
        t = self.peek()
        if t is None:
            return None
        # nested function definition: skip its whole token range
        if t.idx in self.a.start_map:
            end_idx = self.a.start_map[t.idx]
            while self.pos < len(self.toks) \
                    and self.toks[self.pos].idx <= end_idx:
                self.pos += 1
            return None
        if t.text == ";":
            self.take()
            return None
        if t.text == "@":                       # annotation
            self.take()
            if self.peek() and self.peek().kind == "ident":
                self.take()
            if self.at("("):
                j = matching(self.toks, self.pos)
                self.pos = (j + 1) if j is not None else len(self.toks)
            return self.parse_stmt()
        if t.text == "{":
            tree, _ = self.parse_braced_or_stmt()
            self.stmt_count += 1
            return tree
        if t.kind == "ident":
            kw = t.text
            if kw in ("import", "use", "from"):
                self.collect_stmt()
                return None
            if kw in ("struct", "enum", "class", "interface", "trait",
                      "impl", "union", "type"):
                self.skip_declaration()
                return None
            if kw == "if":
                self.stmt_count += 1
                return self.parse_if()
            if kw == "while":
                self.stmt_count += 1
                return self.parse_while()
            if kw == "for":
                self.stmt_count += 1
                return self.parse_for()
            if kw == "switch":
                self.stmt_count += 1
                return self.parse_switch()
            if kw == "loop":
                self.stmt_count += 1
                self.take()
                body, _ = self.parse_braced_or_stmt()
                return add(("unbounded", [reason(
                    "unknown-loop",
                    "'loop' has no statically known iteration bound",
                    t, self.fname)]), body)
            if kw == "do":
                self.stmt_count += 1
                return self.parse_do()
            if kw == "match":
                self.stmt_count += 1
                self.take()
                self.collect_until({"{"})
                body = C(0)
                if self.at("{"):
                    body, _ = self.parse_braced_or_stmt()
                return add(("unbounded", [reason(
                    "unanalyzed",
                    "'match' arms are not analyzed by this tool",
                    t, self.fname)]), body)
            if kw == "try":
                self.stmt_count += 1
                return self.parse_try()
            if kw == "unsafe" and self.peek(1) and self.peek(1).text == "{":
                self.take()
                self.stmt_count += 1
                tree, _ = self.parse_braced_or_stmt()
                return tree
            if kw == "defer":
                self.take()
                self.stmt_count += 1
                inner = self.parse_stmt()
                return add(C(COSTS["defer"]), inner)
            if kw in ("let", "const", "var"):
                self.stmt_count += 1
                return self.parse_decl()
            if kw == "return":
                self.take()
                self.stmt_count += 1
                expr = self.collect_stmt()
                return add(C(COSTS["return"]),
                           self.a.expr_cost(expr, self.fname, self.owner))
            if kw in ("break", "continue"):
                self.take()
                if self.peek() and self.peek().kind == "ident" \
                        and not self.at(";"):
                    self.take()                 # label
                if self.at(";"):
                    self.take()
                self.stmt_count += 1
                return C(COSTS["break_continue"])
            if kw == "goto":
                self.take()
                self.collect_stmt()
                self.stmt_count += 1
                return ("unbounded", [reason(
                    "unanalyzed",
                    "'goto' control flow is not analyzed; it may loop",
                    t, self.fname)])
            if kw in ("throw", "panic"):
                self.take()
                self.stmt_count += 1
                expr = self.collect_stmt()
                return add(C(2), self.a.expr_cost(expr, self.fname,
                                                  self.owner))
            # label: ident ':'
            if self.peek(1) and self.peek(1).text == ":":
                self.take()
                self.take()
                return self.parse_stmt()
        # expression / assignment statement
        self.stmt_count += 1
        expr = self.collect_stmt()
        node = self.a.expr_cost(expr, self.fname, self.owner)
        self.update_env_assignment(expr)
        return node

    def skip_declaration(self):
        depth = 0
        while self.pos < len(self.toks):
            t = self.peek()
            if t.text in ("(", "["):
                depth += 1
            elif t.text in (")", "]"):
                depth -= 1
            elif depth == 0 and t.text == "{":
                j = matching(self.toks, self.pos)
                self.pos = (j + 1) if j is not None else len(self.toks)
                if self.at(";"):
                    self.take()
                return
            elif depth == 0 and t.text == ";":
                self.take()
                return
            self.pos += 1

    def parse_decl(self):
        kw = self.take()
        rest = self.collect_stmt()
        nodes = []
        for part in split_top(rest):
            # name [: type] [= init]
            name = None
            init = []
            eq = None
            depth = 0
            for i, t in enumerate(part):
                if t.text in ("(", "[", "{"):
                    depth += 1
                elif t.text in (")", "]", "}"):
                    depth -= 1
                elif depth == 0 and t.text == "=":
                    eq = i
                    break
            head = part if eq is None else part[:eq]
            if eq is not None:
                init = part[eq + 1:]
            for t in head:
                if t.kind == "ident" and t.text not in ("mut", "ref"):
                    name = t.text
                    break
            nodes.append(C(COSTS["declaration"]))
            if init:
                nodes.append(self.a.expr_cost(init, self.fname, self.owner))
            if name:
                self.env[name] = const_eval(init, self.env) if init else None
        return add(*nodes)

    def update_env_assignment(self, expr):
        if len(expr) >= 3 and expr[0].kind == "ident":
            name, op = expr[0].text, expr[1].text
            if op == "=":
                self.env[name] = const_eval(expr[2:], self.env)
                return
            if op in ("+=", "-=", "*=") and self.env.get(name) is not None:
                v = const_eval(expr[2:], self.env)
                if v is not None:
                    cur = self.env[name]
                    self.env[name] = {"+=": cur + v, "-=": cur - v,
                                      "*=": cur * v}[op]
                    return
                self.env[name] = None
                return
            if op in ("++", "--") or (len(expr) == 2 and op in ("++", "--")):
                if self.env.get(name) is not None:
                    self.env[name] += 1 if op == "++" else -1
                return
        for name in assigned_names(expr):
            self.env[name] = None

    def parse_if(self):
        kw = self.take()
        cond = self.collect_until({"{", ";"})
        if not self.at("{"):
            self.collect_stmt()
            return ("unbounded", [reason(
                "unanalyzed",
                "unbraced 'if' body is not analyzed", kw, self.fname)])
        then, _ = self.parse_braced_or_stmt()
        branches = [then]
        if self.peek() and self.peek().text == "else":
            self.take()
            if self.peek() and self.peek().text == "if":
                branches.append(self.parse_if())
            else:
                els, _ = self.parse_braced_or_stmt()
                branches.append(els)
        else:
            branches.append(C(0))
        return add(C(COSTS["if_overhead"]),
                   self.a.expr_cost(cond, self.fname, self.owner),
                   ("max", branches))

    def parse_switch(self):
        kw = self.take()
        scrut = self.collect_until({"{", ";"})
        if not self.at("{"):
            self.collect_stmt()
            return ("unbounded", [reason(
                "unanalyzed", "unbraced 'switch' is not analyzed",
                kw, self.fname)])
        self.take()                              # {
        cases, cur = [], None
        while self.pos < len(self.toks) and not self.at("}"):
            t = self.peek()
            if t.kind == "ident" and t.text in ("case", "default"):
                self.take()
                self.collect_until({":", "{"})
                if self.at(":"):
                    self.take()
                if self.at("{"):
                    body, _ = self.parse_braced_or_stmt()
                    cases.append(body)
                    cur = None
                else:
                    cur = []
                    cases.append(cur)
            else:
                node = self.parse_stmt()
                if cur is None:
                    cur = []
                    cases.append(cur)
                if node is not None:
                    cur.append(node)
        if self.at("}"):
            self.take()
        case_nodes = [add(*c) if isinstance(c, list) else c for c in cases]
        if not case_nodes:
            case_nodes = [C(0)]
        return add(C(COSTS["switch_overhead"]),
                   self.a.expr_cost(scrut, self.fname, self.owner),
                   ("max", case_nodes + [C(0)]))

    def parse_try(self):
        self.take()
        body, _ = self.parse_braced_or_stmt()
        catches, finally_node = [], C(0)
        while self.peek() and self.peek().text in ("catch", "finally"):
            kw = self.take().text
            if self.at("("):
                j = matching(self.toks, self.pos)
                self.pos = (j + 1) if j is not None else len(self.toks)
            blk, _ = self.parse_braced_or_stmt()
            if kw == "catch":
                catches.append(blk)
            else:
                finally_node = blk
        return add(body, ("max", catches + [C(0)]), finally_node)

    # -- loops
    def parse_for(self):
        kw = self.take()                         # for
        header = self.collect_until({"{", ";"})
        if not self.at("{"):
            self.collect_stmt()
            return ("unbounded", [reason(
                "unknown-loop",
                "unbraced 'for' body is not analyzed; iteration "
                "bound not proven", kw, self.fname)])
        body_start = self.pos
        body, _ = self.parse_braced_or_stmt()
        body_toks = self.toks[body_start:self.pos]
        iters, bound_cost, why = self.for_iterations(header)
        if iters is None:
            return add(("unbounded", [reason(
                "unknown-loop",
                f"for-loop iteration bound is not a constant "
                f"expression ({why})", kw, self.fname)]), body)
        for name in assigned_names(body_toks):
            self.env[name] = None
        if iters == 0:
            return add(C(COSTS["for_setup"]), bound_cost)
        return add(C(COSTS["for_setup"]), bound_cost,
                   ("mul", iters, add(C(COSTS["for_iteration"]), body)))

    def for_iterations(self, header):
        """(iterations, bound_expr_cost_node, why_not) for a for header."""
        # C-style: (init; cond; inc) -- not proven here
        if header and header[0].text == "(":
            return None, C(0), "C-style for header"
        # find 'in'
        in_at = None
        for i, t in enumerate(header):
            if t.kind == "ident" and t.text == "in":
                in_at = i
                break
        if in_at is None:
            return None, C(0), "no 'in' in for header"
        rest = header[in_at + 1:]
        # range(a, b[, step]) / range(b)
        if len(rest) >= 3 and rest[0].text == "range" \
                and rest[1].text == "(" and rest[-1].text == ")":
            args = split_top(rest[2:-1])
            vals = [const_eval(a, self.env) for a in args]
            cost = add(*[self.a.expr_cost(a, self.fname, self.owner)
                         for a in args])
            if any(v is None for v in vals) or not (1 <= len(vals) <= 3):
                return None, cost, "range bound is not constant"
            if len(vals) == 1:
                lo, hi, step = 0, vals[0], 1
            else:
                lo, hi = vals[0], vals[1]
                step = vals[2] if len(vals) == 3 else 1
            if step == 0:
                return None, cost, "range step is zero"
            if step > 0:
                iters = max(0, math.ceil((hi - lo) / step)) if hi > lo else 0
            else:
                iters = max(0, math.ceil((lo - hi) / -step)) if lo > hi else 0
            return iters, cost, ""
        # a..b / a..=b
        for i, t in enumerate(rest):
            if t.text in ("..", "..="):
                lo = const_eval(rest[:i], self.env)
                hi = const_eval(rest[i + 1:], self.env)
                cost = add(self.a.expr_cost(rest[:i], self.fname, self.owner),
                           self.a.expr_cost(rest[i + 1:], self.fname,
                                            self.owner))
                if lo is None or hi is None:
                    return None, cost, "range bound is not constant"
                iters = max(0, hi - lo + (1 if t.text == "..=" else 0))
                return iters, cost, ""
        return None, C(0), "iterating a non-range expression"

    def parse_while(self):
        kw = self.take()                         # while
        cond = self.collect_until({"{", ";"})
        if not self.at("{"):
            self.collect_stmt()
            return ("unbounded", [reason(
                "unknown-loop",
                "unbraced 'while' body is not analyzed; iteration "
                "bound not proven", kw, self.fname)])
        body_start = self.pos
        # counter must be read from the env *before* the body runs;
        # parse_braced_or_stmt invalidates assigned names afterwards
        env_before = dict(self.env)
        body, _ = self.parse_braced_or_stmt()
        body_toks = self.toks[body_start:self.pos]
        iters, why = while_iterations(cond, env_before, body_toks,
                                      self.toks[body_start + 1:self.pos - 1]
                                      if self.pos - body_start >= 2 else [])
        cond_cost = self.a.expr_cost(cond, self.fname, self.owner)
        if iters is None:
            return add(("unbounded", [reason(
                "unknown-loop",
                f"while-loop iteration bound is not proven ({why})",
                kw, self.fname)]), body)
        if iters == 0:
            return add(C(COSTS["while_check_overhead"]), cond_cost)
        return add(("mul", iters + 1,
                    add(C(COSTS["while_check_overhead"]), cond_cost)),
                   ("mul", iters, body))

    def parse_do(self):
        kw = self.take()                         # do
        body_start = self.pos
        env_before = dict(self.env)
        body, braced = self.parse_braced_or_stmt()
        body_toks = self.toks[body_start:self.pos]
        cond = []
        if self.peek() and self.peek().text == "while":
            self.take()
            cond = self.collect_stmt()
        if not braced or not cond:
            return add(("unbounded", [reason(
                "unknown-loop",
                "'do' loop without a braced body and while condition "
                "is not proven bounded", kw, self.fname)]), body)
        iters, why = while_iterations(
            cond, env_before, body_toks,
            self.toks[body_start + 1:self.pos - 1]
            if self.pos - body_start >= 2 else [], do_while=True)
        cond_cost = self.a.expr_cost(cond, self.fname, self.owner)
        if iters is None:
            return add(("unbounded", [reason(
                "unknown-loop",
                f"do-while iteration bound is not proven ({why})",
                kw, self.fname)]), body)
        return add(("mul", iters,
                    add(body, C(COSTS["while_check_overhead"]), cond_cost)))


def assigned_names(toks):
    names = set()
    for i, t in enumerate(toks):
        if t.kind == "ident" and i + 1 < len(toks) and toks[i + 1].text in (
                "=", "+=", "-=", "*=", "/=", "%=", "++", "--"):
            if t.text not in KEYWORDS:
                names.add(t.text)
        if t.kind == "ident" and t.text in ("let", "const", "var") \
                and i + 1 < len(toks) and toks[i + 1].kind == "ident":
            names.add(toks[i + 1].text)
    return names


def strip_parens(toks):
    while len(toks) >= 2 and toks[0].text == "(" and toks[-1].text == ")" \
            and matching(toks, 0) == len(toks) - 1:
        toks = toks[1:-1]
    return toks


def split_top_op(toks, op):
    parts, depth, cur = [], 0, []
    for t in toks:
        if t.text in ("(", "[", "{"):
            depth += 1
        elif t.text in (")", "]", "}"):
            depth -= 1
        if t.text == op and depth == 0:
            parts.append(cur)
            cur = []
        else:
            cur.append(t)
    parts.append(cur)
    return parts


_FLIP = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "!=": "!=", "==": "=="}


def while_iterations(cond, env, body_toks, inner_toks, do_while=False):
    """Prove a counter-pattern while bound. Returns (iters, why_not).

    inner_toks are the tokens directly inside the body braces."""
    cond = strip_parens(cond)
    if any(t.text == "||" for t in cond):
        return None, "condition contains '||'"
    comparison = None
    for part in split_top_op(cond, "&&"):
        part = strip_parens(part)
        for i, t in enumerate(part):
            if t.text in _FLIP and i > 0:
                lhs, rhs = part[:i], part[i + 1:]
                if len(lhs) == 1 and lhs[0].kind == "ident":
                    comparison = (lhs[0].text, t.text, rhs)
                elif len(rhs) == 1 and rhs[0].kind == "ident":
                    comparison = (rhs[0].text, _FLIP[t.text], lhs)
                if comparison:
                    break
        if comparison:
            break
    if comparison is None:
        return None, "no counter comparison in condition"
    counter, op, bound_toks = comparison
    if op == "==":
        return None, "equality condition is not a counter bound"
    init = env.get(counter)
    if init is None:
        return None, f"counter '{counter}' has no known constant " \
                     f"value on loop entry"
    bound = const_eval(bound_toks, env)
    if bound is None:
        return None, "loop bound is not a constant expression"
    # exactly one mutation of the counter, as a direct body statement
    step, mutations = None, 0
    # direct statements of the body: split inner tokens on ';' at
    # brace depth 0 (statements inside nested blocks are deeper)
    stmts, depth, cur = [], 0, []
    for idx, t in enumerate(inner_toks):
        if t.text in ("(", "[", "{"):
            depth += 1
        elif t.text in (")", "]", "}"):
            depth -= 1
        if t.text == ";" and depth == 0:
            stmts.append(cur)
            cur = []
            continue
        cur.append(t)
        # a braced block closing back to depth 0 ends the statement
        # (unless an else/catch/finally continues it)
        if t.text == "}" and depth == 0:
            nxt = inner_toks[idx + 1] if idx + 1 < len(inner_toks) else None
            if nxt is None or nxt.text not in ("else", "catch", "finally"):
                stmts.append(cur)
                cur = []
    if cur:
        stmts.append(cur)
    for stmt in stmts:
        s = counter_step(stmt, counter, env)
        if s is not None:
            mutations += 1
            step = s
    # any other assignment/declaration/address-of the counter anywhere
    for i, t in enumerate(body_toks):
        if t.kind == "ident" and t.text == counter:
            nxt = body_toks[i + 1] if i + 1 < len(body_toks) else None
            prv = body_toks[i - 1] if i > 0 else None
            if prv is not None and prv.text == "&":
                return None, f"address of counter '{counter}' is taken"
            if prv is not None and prv.text in ("let", "const", "var", "for"):
                return None, f"counter '{counter}' is shadowed in the body"
            if nxt is not None and nxt.text in (
                    "=", "+=", "-=", "*=", "/=", "%=", "++", "--"):
                mutations += 0   # counted below via total scan
    total_mutations = 0
    for i, t in enumerate(body_toks):
        if t.kind == "ident" and t.text == counter \
                and i + 1 < len(body_toks) and body_toks[i + 1].text in (
                    "=", "+=", "-=", "*=", "/=", "%=", "++", "--"):
            total_mutations += 1
        if t.text in ("++", "--") and i + 1 < len(body_toks) \
                and body_toks[i + 1].text == counter:
            total_mutations += 1
    if total_mutations != 1 or mutations != 1 or step is None:
        return None, f"counter '{counter}' is not mutated exactly " \
                     f"once by a constant step as a direct body statement"
    if any(t.kind == "ident" and t.text == "continue" for t in body_toks):
        return None, "'continue' may skip the counter step"
    if step == 0:
        return None, "counter step is zero"
    # iterations of: v=init; while v OP bound { ...; v += step }
    # (do-while: body runs first, then the same test; the count is
    # the while count computed from init+step, plus the first run --
    # equivalently evaluate the sequence directly with a cap-free
    # closed form below by shifting init.)
    v = init + step if do_while else init
    extra = 1 if do_while else 0
    if op == "<":
        if step < 0:
            return None, "counter steps away from the bound"
        iters = max(0, math.ceil((bound - v) / step)) if v < bound else 0
    elif op == "<=":
        if step < 0:
            return None, "counter steps away from the bound"
        iters = (bound - v) // step + 1 if v <= bound else 0
    elif op == ">":
        if step > 0:
            return None, "counter steps away from the bound"
        iters = max(0, math.ceil((v - bound) / -step)) if v > bound else 0
    elif op == ">=":
        if step > 0:
            return None, "counter steps away from the bound"
        iters = (v - bound) // -step + 1 if v >= bound else 0
    elif op == "!=":
        diff = bound - v
        if diff == 0:
            iters = 0
        elif (diff > 0) == (step > 0) and diff % step == 0:
            iters = diff // step
        else:
            return None, "counter may step over the '!=' bound"
    else:
        return None, f"unsupported comparison '{op}'"
    return iters + extra, ""


def counter_step(stmt, counter, env):
    """Constant step if stmt is exactly a counter increment, else None."""
    if not stmt or stmt[0].text != counter:
        return None
    if len(stmt) == 2 and stmt[1].text in ("++", "--"):
        return 1 if stmt[1].text == "++" else -1
    if len(stmt) >= 3 and stmt[1].text in ("+=", "-="):
        v = const_eval(stmt[2:], env)
        if v is None:
            return None
        return v if stmt[1].text == "+=" else -v
    if len(stmt) >= 5 and stmt[1].text == "=" and stmt[2].text == counter \
            and stmt[3].text in ("+", "-"):
        v = const_eval(stmt[4:], env)
        if v is None:
            return None
        return v if stmt[3].text == "+" else -v
    if len(stmt) >= 5 and stmt[1].text == "=" and stmt[-2].text == "+" \
            and stmt[-1].text == counter:
        v = const_eval(stmt[2:-2], env)
        return v
    return None


