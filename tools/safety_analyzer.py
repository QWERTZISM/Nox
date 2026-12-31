#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Analyzer for tools/safety_profile.py (split out under
the 1,200-line structure cap; behaviour identical)."""
from safety_common import (ALLOC_BARE, ALLOC_CTOR_METHODS,
                           ALLOC_METHODS, ALLOC_TYPES,
                           EXPLICIT_PANIC, I64_MAX, I64_MIN, KEYWORDS,
                           SCHEMA,
                           _File, _int_literal,
                           _is_float_literal)


# ------------------------------------------------------------ analysis
class _Analyzer:
    def __init__(self, sources, strict=False, forbid_unsafe=False):
        self.strict, self.forbid_unsafe = strict, forbid_unsafe
        self.units = []
        self.files = [_File(path, text, idx, self.units)
                      for idx, (path, text) in enumerate(sources)]
        self.findings = []
        self.panic_sites = []
        self.loops = []
        self.unsafe_inventory = []

    # -- reporting helpers
    def _fn_name(self, f, tok_i):
        unit = f.unit_at(tok_i)
        return unit.name if unit else "<toplevel>"

    def _finding(self, f, tok_i, rule, name, severity, message,
                 detail=None, function=None):
        line, col = f.loc(tok_i)
        self.findings.append({
            "rule": rule, "name": name, "severity": severity,
            "file": f.path, "line": line, "col": col,
            "function": function or self._fn_name(f, tok_i),
            "message": message, "detail": detail or {},
        })

    def _panic_site(self, f, tok_i, kind, classification, message,
                    definite=False, detail=None):
        line, col = f.loc(tok_i)
        site = {
            "kind": kind, "classification": classification,
            "definite": definite, "file": f.path, "line": line,
            "col": col, "function": self._fn_name(f, tok_i),
            "message": message, "detail": detail or {},
        }
        self.panic_sites.append(site)
        if classification == "explicit":
            self._finding(f, tok_i, "SP001", "explicit-panic",
                          "error", message, {"kind": kind})
        elif classification == "unproven":
            severity = "error" if (self.strict or definite) \
                else "warning"
            self._finding(f, tok_i, "SP002", "panic-site",
                          severity, message,
                          {"kind": kind, "definite": definite})

    def _alloc(self, f, tok_i, kind, message):
        self._finding(f, tok_i, "SP003", "allocation", "error",
                      message, {"kind": kind})

    # -- main
    def run(self):
        for f in self.files:
            self._scan_calls(f)
            self._scan_panics_and_allocs(f)
            self._scan_loops(f)
            self._scan_unsafe(f)
        self._resolve_calls()
        recursive = self._recursion()
        for key in (self.findings, self.panic_sites, self.loops,
                    self.unsafe_inventory):
            key.sort(key=lambda e: (e["file"], e["line"],
                                    e["col"],
                                    e.get("rule", e.get("kind", ""))))
        errors = sum(1 for x in self.findings
                     if x["severity"] == "error")
        summary = {
            "files": len(self.files),
            "functions": len(self.units),
            "violations": errors,
            "warnings": sum(1 for x in self.findings
                            if x["severity"] == "warning"),
            "info": sum(1 for x in self.findings
                        if x["severity"] == "info"),
            "panic_sites": len(self.panic_sites),
            "explicit_panics": sum(
                1 for s in self.panic_sites
                if s["classification"] == "explicit"),
            "panic_proven": sum(
                1 for s in self.panic_sites
                if s["classification"] == "proven"),
            "panic_unproven": sum(
                1 for s in self.panic_sites
                if s["classification"] == "unproven"),
            "allocations": sum(1 for x in self.findings
                               if x["rule"] == "SP003"),
            "loops": len(self.loops),
            "bounded_loops": sum(1 for x in self.loops
                                 if x["bounded"]),
            "unbounded_loops": sum(1 for x in self.loops
                                   if not x["bounded"]),
            "recursive_functions": len(recursive),
            "unsafe_blocks": sum(
                1 for x in self.unsafe_inventory
                if x["kind"] == "unsafe-block"),
            "externs": sum(1 for x in self.unsafe_inventory
                           if x["kind"].startswith("extern")),
            "unsafe_total": len(self.unsafe_inventory),
        }
        functions = [{
            "name": u.name, "kind": u.kind, "arity": u.arity,
            "file": u.file, "line": u.line, "col": u.col,
            "calls": sorted({self.units[e].name for e in u.edges}),
            "recursive": id(u) in recursive,
            "cycle": recursive.get(id(u), []),
        } for u in self.units]
        functions.sort(key=lambda x: (x["file"], x["line"],
                                      x["col"], x["name"]))
        return {
            "schema": SCHEMA, "ok": errors == 0,
            "strict": self.strict,
            "forbid_unsafe": self.forbid_unsafe,
            "files": [f.path for f in self.files],
            "summary": summary, "findings": self.findings,
            "panic_sites": self.panic_sites, "loops": self.loops,
            "unsafe_inventory": self.unsafe_inventory,
            "functions": functions,
        }

    # -- calls / recursion
    def _scan_calls(self, f):
        for i in range(len(f.code)):
            if f.kind(i) != "ident" or i in f.def_name_idx:
                continue
            name = f.val(i)
            if name in KEYWORDS:
                continue
            j = i + 1
            if f.val(j) == "<":
                close = f.match_angle(j)
                if close is not None and f.val(close + 1) == "(":
                    j = close + 1
            if f.val(j) != "(":
                continue
            unit = f.unit_at(i)
            if unit is None:
                continue
            is_method = f.val(i - 1) in (".", "?.")
            unit.calls.append((name, f.arity_at(j), is_method, i))

    def _resolve_calls(self):
        by_bare, by_method = {}, {}
        for idx, u in enumerate(self.units):
            if u.kind in ("function", "extern", "closure"):
                by_bare.setdefault((u.bare, u.arity), []).append(idx)
                for alias in u.aliases:
                    by_bare.setdefault((alias, u.arity),
                                       []).append(idx)
            elif u.kind == "method":
                by_method.setdefault((u.bare, u.arity),
                                     []).append(idx)
            elif u.kind == "constructor":
                for alias in u.aliases:
                    by_bare.setdefault((alias, u.arity),
                                       []).append(idx)
        for u in self.units:
            for name, arity, is_method, _i in u.calls:
                table = by_method if is_method else by_bare
                for target in table.get((name, arity), []):
                    u.edges.add(target)

    def _recursion(self):
        """{id(unit): shortest cycle [names]} for recursive units."""
        recursive = {}
        for idx, unit in enumerate(self.units):
            # BFS from successors back to idx
            prev, queue = {}, list(unit.edges)
            for t in queue:
                prev.setdefault(t, idx)
            found = idx if idx in unit.edges else None
            head = 0
            while found is None and head < len(queue):
                cur = queue[head]
                head += 1
                for t in self.units[cur].edges:
                    if t == idx:
                        prev[t] = cur
                        found = t
                        break
                    if t not in prev:
                        prev[t] = cur
                        queue.append(t)
            if found is None:
                continue
            chain, cur = [], prev[idx]
            while cur != idx:
                chain.append(cur)
                cur = prev[cur]
            path = [idx] + list(reversed(chain))
            cycle = [self.units[p].name for p in path] \
                + [unit.name]
            recursive[id(unit)] = cycle
            f = self.files[unit.file_idx]
            # locate at the definition name token if findable
            tok = min(unit.def_names) if unit.def_names else 0
            if unit.kind == "closure":
                tok = unit.decl[0]
            self._finding(
                f, tok, "SP005", "recursion", "error",
                f"recursive function {unit.name!r}: "
                f"{' -> '.join(cycle)}",
                {"cycle": cycle, "kind":
                 "direct" if len(cycle) == 2 else "mutual"},
                function=unit.name)
        return recursive

    # -- panic sites + allocation
    def _divisor(self, f, start, end):
        """(classification, definite, value) for a divisor expr
        whose first tokens are in [start, end)."""
        j = start
        while f.val(j) == "(":
            j += 1
        sign = 1
        if f.val(j) in ("-", "+"):
            sign = -1 if f.val(j) == "-" else 1
            j += 1
        if j >= end:
            return "unproven", False, None
        if f.kind(j) == "number":
            v = _int_literal(f.val(j))
            if v is None:
                return ("proven", False, None) \
                    if float(f.val(j).rstrip("fF")) != 0.0 \
                    else ("unproven", True, 0)
            v *= sign
            if v == 0:
                return "unproven", True, 0
            if v == -1:
                return "unproven", False, -1
            return "proven", False, v
        if f.kind(j) == "ident" and sign == 1 \
                and f.val(j) in f.consts:
            v = f.consts[f.val(j)]
            if v == 0:
                return "unproven", True, 0
            if v == -1:
                return "unproven", False, -1
            return "proven", False, v
        return "unproven", False, None

    def _scan_panics_and_allocs(self, f):
        n = len(f.code)
        for i in range(n):
            v, kind = f.val(i), f.kind(i)
            prev, nxt = f.val(i - 1), f.val(i + 1)
            if kind == "string":
                if v.startswith('f"') and "{" in v[2:] \
                        and v.replace("{{", "").replace("}}", "") \
                        .find("{") >= 0:
                    self._alloc(f, i, "interpolation",
                                "f-string interpolation allocates")
                continue
            if kind == "ident" and i not in f.def_name_idx:
                self._scan_ident(f, i)
                continue
            if v == "[":
                self._scan_index(f, i)
            elif v in ("/", "%", "/=", "%=") and prev not in (
                    "", "(", ",", "=", ";", "{", "return"):
                cls, definite, _ = self._divisor(f, i + 1, n)
                word = "division" if v.startswith("/") \
                    else "modulo"
                self._panic_site(
                    f, i, word, cls,
                    f"{word} {'by zero (definite panic)' if definite else 'site'}"
                    f" ({cls})", definite=definite)
            elif v in ("+", "-", "*") and self._is_binary(f, i):
                self._scan_arith(f, i)
            elif v in ("+=", "-=", "*="):
                if f.kind(i + 1) == "number" \
                        and _int_literal(f.val(i + 1)) == 0 \
                        and v in ("+=", "-="):
                    cls = "proven"
                elif f.kind(i + 1) == "number" \
                        and _is_float_literal(f.val(i + 1)):
                    continue
                else:
                    cls = "unproven"
                self._panic_site(
                    f, i, "checked-arith", cls,
                    f"checked arithmetic {v!r} site ({cls})")
            elif v in ("++", "--"):
                self._panic_site(
                    f, i, "checked-arith", "unproven",
                    f"checked arithmetic {v!r} site (unproven)")
            elif v in ("<<", ">>") and self._is_binary(f, i):
                rhs = _int_literal(f.val(i + 1)) \
                    if f.kind(i + 1) == "number" else None
                cls = "proven" if (v == ">>" and rhs is not None
                                   and 0 <= rhs < 64) \
                    else "unproven"
                self._panic_site(
                    f, i, "checked-arith", cls,
                    f"checked shift {v!r} site ({cls})")
            elif v == "-" and not self._is_binary(f, i) \
                    and prev not in ("case",):
                # unary minus: -literal is fine, -expr can overflow
                if f.kind(i + 1) == "number":
                    continue
                if f.kind(i + 1) == "ident" or nxt == "(":
                    # only where an operand is expected
                    if prev in ("", "(", ",", "=", ";", "{", "[",
                                "return", ":", "?", "&&", "||",
                                "==", "!=", "<", ">", "<=", ">=",
                                "+", "-", "*", "/", "%"):
                        self._panic_site(
                            f, i, "checked-arith", "unproven",
                            "checked unary minus site (unproven)")

    def _is_binary(self, f, i):
        prev_kind, prev = f.kind(i - 1), f.val(i - 1)
        return prev_kind in ("number", "string", "char") or \
            prev in (")", "]", "true", "false") or \
            (prev_kind == "ident" and prev not in KEYWORDS)

    def _scan_arith(self, f, i):
        v = f.val(i)
        # string concatenation with a literal: allocation
        if v == "+" and (f.kind(i - 1) == "string"
                         or f.kind(i + 1) == "string"):
            self._alloc(f, i, "string-concat",
                        "string concatenation allocates")
            return
        if (f.kind(i - 1) == "number"
                and _is_float_literal(f.val(i - 1))) or \
                (f.kind(i + 1) == "number"
                 and _is_float_literal(f.val(i + 1))):
            return  # float arithmetic does not trap
        left = _int_literal(f.val(i - 1)) \
            if f.kind(i - 1) == "number" else None
        right = _int_literal(f.val(i + 1)) \
            if f.kind(i + 1) == "number" else None
        cls = "unproven"
        if left is not None and right is not None:
            result = {"+" : left + right, "-": left - right,
                      "*": left * right}[v]
            if I64_MIN <= result <= I64_MAX:
                cls = "proven"
        elif v == "+" and (left == 0 or right == 0):
            cls = "proven"
        elif v == "-" and right == 0:
            cls = "proven"
        elif v == "*" and (left in (0, 1) or right in (0, 1)):
            cls = "proven"
        self._panic_site(f, i, "checked-arith", cls,
                         f"checked arithmetic {v!r} site ({cls})")

    def _scan_index(self, f, i):
        prev, prev_kind = f.val(i - 1), f.kind(i - 1)
        if f.val(i - 1) in ("closure", "mut", "once"):
            return  # closure capture list
        if not (prev_kind == "ident" and prev not in KEYWORDS
                or prev in (")", "]")):
            return  # array literal / pattern / type bracket
        close = f.match(i, "[", "]")
        if close == i + 1:
            return  # empty: slice type int[]
        if prev_kind == "ident" and f.val(i - 2) == ":":
            return  # sized type int[4]
        cls, definite = "unproven", False
        detail = {}
        if prev_kind == "ident" and prev in f.arrays:
            idx = f._literal_value(i + 1, close)
            if idx is not None:
                detail = {"array_length": f.arrays[prev],
                          "index": idx}
                if 0 <= idx < f.arrays[prev]:
                    cls = "proven"
                else:
                    definite = True
        self._panic_site(
            f, i, "index", cls,
            "indexing site (definite out-of-bounds panic)"
            if definite else f"indexing site ({cls})",
            definite=definite, detail=detail)

    def _scan_ident(self, f, i):
        name, prev, nxt = f.val(i), f.val(i - 1), f.val(i + 1)
        is_method = prev in (".", "?.")
        # closure literal with captures -> allocation
        if name == "closure":
            j = i + 1
            if f.val(j) in ("mut", "once"):
                j += 1
            if f.val(j) == "[":
                close = f.match(j, "[", "]")
                captures = [f.val(k) for k in range(j + 1, close)
                            if f.kind(k) == "ident"
                            and f.val(k + 1) == ":"
                            and f.val(k) not in KEYWORDS]
                if captures:
                    self._alloc(
                        f, i, "closure-capture",
                        "closure with captures "
                        f"({', '.join(captures)}) allocates "
                        "an environment")
            return
        # call-shaped checks need '(' (possibly after <...>)
        call_open = None
        if nxt == "(":
            call_open = i + 1
        elif nxt == "<":
            close = f.match_angle(i + 1)
            if close is not None and f.val(close + 1) == "(":
                call_open = close + 1
        if name in EXPLICIT_PANIC or name.startswith("assert_"):
            if call_open is not None:
                self._panic_site(
                    f, i, "explicit", "explicit",
                    f"explicit panic via {name}()")
            return
        if name in ("unwrap", "expect") and call_open is not None:
            self._panic_site(
                f, i, name, "unproven",
                f"{name}() panics on empty/error value "
                "(unproven)")
            return
        if name == "at" and is_method and call_open is not None:
            self._panic_site(f, i, "index", "unproven",
                             "at() indexing site (unproven)")
            return
        if name in ("wrapping_div", "wrapping_rem") \
                and call_open is not None and not is_method:
            args, _ = f.split_args(call_open)
            cls, definite = "unproven", False
            if len(args) >= 2:
                cls, definite, _ = self._divisor(
                    f, args[1][0], args[1][1])
                # divisor must be exactly the literal/const
                if cls == "proven" and \
                        f._literal_value(*args[1]) is None:
                    cls = "unproven"
            word = "division" if name.endswith("div") else "modulo"
            self._panic_site(
                f, i, f"wrapping-{word}", cls,
                f"{name}() {word} site ({cls})",
                definite=definite)
            return
        # allocation: allocating type constructors
        if name in ALLOC_TYPES:
            if call_open is not None:
                self._alloc(f, i, "constructor",
                            f"{name} constructor allocates")
            elif nxt == "." and f.val(i + 2) in ALLOC_CTOR_METHODS \
                    and f.val(i + 3) == "(":
                self._alloc(
                    f, i, "constructor",
                    f"{name}.{f.val(i + 2)}() allocates")
            elif nxt == "<":
                close = f.match_angle(i + 1)
                if close is not None and f.val(close + 1) == "." \
                        and f.val(close + 2) in ALLOC_CTOR_METHODS \
                        and f.val(close + 3) == "(":
                    self._alloc(
                        f, i, "constructor",
                        f"{name}<...>.{f.val(close + 2)}() "
                        "allocates")
            return
        if call_open is None:
            return
        if is_method and name in ALLOC_METHODS:
            self._alloc(f, i, name,
                        f".{name}() may allocate (growth/copy)")
        elif not is_method and name in ALLOC_BARE:
            kind = {"alloc": "alloc", "box": "box"}.get(
                name, name)
            self._alloc(f, i, kind, f"{name}() allocates")

    # -- loops
    def _loop_body(self, f, head):
        """(body_start, body_end) for a loop header ending at head
        ('{' or ';')."""
        if f.val(head) == "{":
            return head + 1, f.match(head, "{", "}")
        return head, head  # empty / single-statement handled by caller

    def _counter_step(self, f, start, end, var):
        """+k / -k if var is stepped by a literal at body top
        level (i += k, i = i + k, i++, i = wrapping_add(i, k),
        and the decrement forms), else None."""
        depth = 0
        for i in range(start, end):
            v = f.val(i)
            if v in ("{", "(", "["):
                depth += 1
                continue
            if v in ("}", ")", "]"):
                depth -= 1
                continue
            if depth != 0:
                continue
            if f.kind(i) == "ident" and v == var:
                if f.val(i + 1) in ("++", "--"):
                    return 1 if f.val(i + 1) == "++" else -1
                if f.val(i + 1) in ("+=", "-=") \
                        and f.kind(i + 2) == "number":
                    k = _int_literal(f.val(i + 2))
                    if k:
                        return k if f.val(i + 1) == "+=" else -k
                if f.val(i + 1) == "=":
                    if f.val(i + 2) == var \
                            and f.val(i + 3) in ("+", "-") \
                            and f.kind(i + 4) == "number":
                        k = _int_literal(f.val(i + 4))
                        if k:
                            return k if f.val(i + 3) == "+" else -k
                    if f.val(i + 2) in ("wrapping_add",
                                        "wrapping_sub") \
                            and f.val(i + 3) == "(" \
                            and f.val(i + 4) == var \
                            and f.val(i + 5) == "," \
                            and f.kind(i + 6) == "number":
                        k = _int_literal(f.val(i + 6))
                        if k:
                            return k if f.val(i + 2) \
                                == "wrapping_add" else -k
            if v in ("++", "--") and f.val(i + 1) == var:
                return 1 if v == "++" else -1
        return None

    def _initial_value(self, f, before, var):
        """Last literal assignment to var before token `before`
        in the same unit, or None."""
        unit = f.unit_at(before)
        start = unit.body[0] if unit and unit.body else 0
        value = None
        for i in range(start, before):
            if f.kind(i) == "ident" and f.val(i) == var \
                    and f.val(i + 1) == "=":
                head = f.header_end(i + 2)
                value = f._literal_value(i + 2, head)
        return value

    def _record_loop(self, f, tok_i, kind, bounded, bound,
                     bound_expr, iterations, message):
        line, col = f.loc(tok_i)
        self.loops.append({
            "kind": kind, "bounded": bounded, "bound": bound,
            "bound_expr": bound_expr, "iterations": iterations,
            "file": f.path, "line": line, "col": col,
            "function": self._fn_name(f, tok_i),
        })
        if not bounded:
            self._finding(f, tok_i, "SP004", "unbounded-loop",
                          "error", message, {"kind": kind})

    def _scan_loops(self, f):
        n = len(f.code)
        for i in range(n):
            if f.val(i) == "for" and f.kind(i + 1) == "ident":
                self._scan_for(f, i)
            elif f.val(i) == "while":
                self._scan_while(f, i)

    def _scan_for(self, f, i):
        head = f.header_end(i + 1)
        # iterable = tokens after top-level 'in'
        in_i, depth = None, 0
        for j in range(i + 1, head):
            v = f.val(j)
            if v in ("(", "["):
                depth += 1
            elif v in (")", "]"):
                depth -= 1
            elif v == "in" and depth == 0:
                in_i = j
                break
        if in_i is None:
            return
        start, end = in_i + 1, head
        expr = "".join(f.val(j) for j in range(start, end))
        bounded, bound, iterations = False, None, None
        if f.val(start) == "range" and f.val(start + 1) == "(":
            args, _ = f.split_args(start + 1)
            vals = [f._literal_value(*a) for a in args]
            if len(args) == 1 and vals[0] is not None:
                bounded, bound, iterations = True, vals[0], \
                    max(vals[0], 0)
            elif len(args) >= 2 and vals[1] is not None:
                bounded, bound = True, vals[1]
                step = vals[2] if len(vals) > 2 else 1
                if vals[0] is not None and step:
                    span = vals[1] - vals[0]
                    iterations = max(
                        0, -(-span // step)) if step > 0 else None
        elif any(f.val(j) in ("..", "...")
                 for j in range(start, end)):
            j = next(j for j in range(start, end)
                     if f.val(j) in ("..", "..."))
            hi = f._literal_value(j + 1, end)
            lo = f._literal_value(start, j)
            if hi is not None:
                bounded, bound = True, hi
                if lo is not None:
                    iterations = max(0, hi - lo
                                     + (1 if f.val(j) == "..."
                                        else 0))
        elif f.val(start) == "[" and f.match(start, "[", "]") \
                == end - 1:
            close = end - 1
            inner = close - start - 1
            commas = sum(1 for j in range(start + 1, close)
                         if f.val(j) == ",")
            bound = 0 if inner == 0 else commas + 1
            bounded, iterations = True, bound
        elif end - start == 1 and f.kind(start) == "string":
            bound = len(f.val(start).strip('f"'))
            bounded, iterations = True, bound
        elif end - start == 1 and f.kind(start) == "ident" \
                and f.val(start) in f.arrays:
            bound = f.arrays[f.val(start)]
            bounded, iterations = True, bound
        self._record_loop(
            f, i, "for", bounded, bound, expr, iterations,
            f"for loop over {expr!r} has no literal/const bound")

    def _scan_while(self, f, i):
        head = f.header_end(i + 1)
        body_start, body_end = self._loop_body(f, head)
        cond = list(range(i + 1, head))
        while len(cond) >= 2 and f.val(cond[0]) == "(" \
                and f.match(cond[0], "(", ")") == cond[-1]:
            cond = cond[1:-1]
        expr = "".join(f.val(j) for j in cond)
        bounded, bound, iterations = False, None, None
        if len(cond) >= 3 and f.kind(cond[0]) == "ident" \
                and f.val(cond[1]) in ("<", "<=", ">", ">="):
            var, rel = f.val(cond[0]), f.val(cond[1])
            limit = f._literal_value(cond[2], head)
            step = self._counter_step(f, body_start, body_end, var)
            if limit is not None and step is not None and (
                    (rel in ("<", "<=") and step > 0)
                    or (rel in (">", ">=") and step < 0)):
                bounded, bound = True, limit
                init = self._initial_value(f, i, var)
                if init is not None:
                    if rel == "<":
                        span = limit - init
                    elif rel == "<=":
                        span = limit + 1 - init
                    elif rel == ">":
                        span = init - limit
                    else:
                        span = init - limit + 1
                    iterations = max(0, -(-span // abs(step)))
        self._record_loop(
            f, i, "while", bounded, bound, expr, iterations,
            f"while loop ({expr}) has no obvious bound: "
            "need counter </<=/>/>= literal-or-const limit with "
            "a literal step in the body")

    # -- unsafe inventory
    def _scan_unsafe(self, f):
        n = len(f.code)
        severity = "error" if self.forbid_unsafe else "info"
        for i in range(n):
            v = f.val(i)
            if v == "unsafe":
                nxt = f.val(i + 1)
                if nxt == "{":
                    kind, what = "unsafe-block", "unsafe block"
                elif nxt == "function":
                    kind, what = "unsafe-function", \
                        "unsafe function"
                elif nxt == "impl":
                    kind, what = "unsafe-impl", "unsafe impl"
                else:
                    continue
                self._unsafe_entry(f, i, kind, what, severity)
            elif v == "extern":
                nxt = f.val(i + 1)
                if nxt == "function" and f.kind(i + 2) == "ident":
                    # counted once here; the unit itself is the
                    # same declaration
                    self._unsafe_entry(
                        f, i, "extern",
                        f"extern function {f.val(i + 2)}",
                        severity, name=f.val(i + 2))
                elif nxt == "{":
                    self._unsafe_entry(f, i, "extern-block",
                                       "extern block", severity)
                elif f.kind(i + 1) == "ident" \
                        and f.val(i - 1) != "function":
                    self._unsafe_entry(
                        f, i, "extern",
                        f"extern declaration {nxt}", severity,
                        name=nxt)

    def _unsafe_entry(self, f, i, kind, what, severity, name=None):
        line, col = f.loc(i)
        self.unsafe_inventory.append({
            "kind": kind, "name": name, "file": f.path,
            "line": line, "col": col,
            "function": self._fn_name(f, i),
        })
        self._finding(f, i, "SP006", "unsafe", severity,
                      f"{what} (unsafe inventory)",
                      {"kind": kind, "name": name})


