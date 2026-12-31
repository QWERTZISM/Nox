#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Static WCET-style bound + stack bound analysis for Nox source.

Usage:
    python3 tools/wcet.py [--json] [--clock-mhz N] file.nx

Exit status: 0 = entry verdict BOUNDED, 1 = UNBOUNDED, 2 = usage/IO/parse
error.  The analysis itself succeeding does not imply the program is bounded.

======================================================================
COST MODEL -- READ THIS BEFORE QUOTING ANY NUMBER
======================================================================
Every number this tool prints is an ESTIMATE produced by the small,
fixed instruction/cycle model below.  It is NOT a proof about any
chip, NOT measured on hardware, and NOT a certification artifact.
It ignores (among other things) pipelines, caches, branch prediction,
memory wait states, interrupts, DMA contention, compiler optimisation,
runtime/GC work, and library internals.  Its purpose is comparative
and structural: to show which functions/loops have a statically
derivable bound at all under stated assumptions, and roughly how the
bounded parts scale.  For a safety case, use a target-specific WCET
tool on the compiled binary; this source-level estimate cannot
substitute for that.

Per-operation costs (cycles, ESTIMATE), also emitted in JSON as
model.costs so a result is reproducible from the report alone:

    literal ................ 1      variable load .......... 1
    +  - ................... 1      * ...................... 3
    /  % ................... 20     comparisons/equality ... 1
    && || & | ^ << >> ...... 1      unary ! ~ - + & * ...... 1
    assignment = ........... 1      compound assign += etc . 2
    ++ -- .................. 2      member access . ........ 1
    indexing [ ] ........... 2      ternary ? .............. 2
    parentheses/commas ..... 0      allocation `new` ....... 20
    call overhead .......... 5      (+ argument costs + callee)
    struct construction .... 2      (+ argument costs; a call to a
                                      locally defined struct name,
                                      no call overhead)
    declaration let/const .. 1      (+ initialiser cost)
    return ................. 2      (+ expression cost)
    break / continue ....... 2      defer registration ..... 1
    if overhead ............ 2      (+ condition + max branch)
    switch overhead ........ 3      (+ scrutinee + max case)
    for setup .............. 2      (+ range bound expressions)
    for iteration .......... 3      (+ body, per iteration)
    while check ............ 2      (+ condition, per check,
                                      including the final failing one)

Builtins with an estimated cost (everything else that is called but
not defined in the file -- extern declarations, library functions,
`print`, method calls that do not resolve to a local definition --
is UNBOUNDED, because its cost is not known here):

    len 5, sizeof 1, alignof 1, abs 3, min 3, max 3

Composition rules (worst path):
  * sequence adds;  `if`/`switch` take the maximum branch/case;
  * a bounded loop multiplies its body by its iteration bound;
  * a call adds call overhead + arguments + the callee's inclusive
    bound (call-graph inlining of local functions; overloads are
    resolved by name + argument count, methods by short name +
    argument count, with a leading `self` parameter not counted);
  * `defer` is counted once at its registration point on that path.

Loop bounds are derived only from:
  * `for x in range(a, b[, step])`, `range(b)`, `a..b`, `a..=b`
    where a/b/step are constant expressions (literals, `const`
    names, arithmetic over them);
  * `while` with a counter pattern: the counter has a known constant
    value on entry (tracked through preceding declarations and
    assignments in the same block), the condition is a comparison of
    the counter against a constant expression (optionally `&&`-ed
    with other conditions, which can only exit earlier), and the
    body contains exactly one mutation of the counter, as a direct
    statement of the body, stepping it by a non-zero constant toward
    the bound (`i = i + s`, `i += s`, `i++`, and mirror forms), with
    no `continue`, no shadowing declaration, and no address-of the
    counter in the body.  `break` is allowed (it only exits earlier).
Anything else -- a parameter or `len(...)` bound, `while true`,
`while b != 0` with data-dependent updates, iterating a collection,
recursion (direct or mutual), an unknown/external call, a closure,
`await`, `goto` -- yields verdict UNBOUNDED with a located reason,
and the cycle fields are null / the word UNBOUNDED, never a number.
A loop proven to run zero iterations does not taint the result with
its (never executed) body.

Stack bound (also an ESTIMATE):
    frame_bytes(function) = FRAME_OVERHEAD (16: return address +
                            saved frame pointer)
                          + locals * SLOT_BYTES (8)
where locals = parameters + declaration occurrences (`let`/`const`/
`var`) + `for` variables in the body.  Temporaries, spilled
registers, alignment beyond the fixed overhead, and runtime frames
are not modelled.  stack_bytes(function) = its frame + the maximum
stack_bytes over its callees (deepest call chain; a builtin callee
contributes a flat 16 B).  Recursion or an unknown/external callee
makes the stack UNBOUNDED (null).  A cycle-unbounded loop does not
by itself make the stack unbounded.

Entry / total: if the file has top-level statements they form the
`<toplevel>` entry; total_cycles / total_stack_bytes are its
inclusive bound, and the overall verdict is the entry verdict (an
uncalled unbounded function is still reported per-function, and
`all_functions_bounded` says so).  With no top-level code there is
no entry: totals are null, total_stack_bytes is the maximum
per-function stack, and the verdict is BOUNDED only if every
function is.

Assumptions that can invalidate a bound (stated, not checked):
no aliasing mutation of tracked counters through pointers; braced
loop/branch bodies (unbraced bodies are reported UNBOUNDED rather
than guessed); a constant expression in a bound is not mutated
between definition and loop (tracked assignments invalidate it);
calls do not mutate caller locals except through the return value.

JSON schema: nix-wcet/1 (see --json output; `model` carries the
cost table and this disclaimer in machine-readable form).
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wcet_analyzer import Analyzer  # noqa: E402,F401
from wcet_core import (  # noqa: E402,F401
    BUILTIN_COSTS, BUILTIN_STACK_BYTES, COSTS, DEFAULT_CLOCK_MHZ,
    FRAME_OVERHEAD_BYTES, OP_COSTS, ParseError, SCHEMA,
    SLOT_BYTES, STACK_TAINT_KINDS, const_eval,
    dedupe_reasons,
    extract_functions, tokenize, tree_calls, tree_reasons)


# ------------------------------------------------------------- evaluation
class Evaluator:
    def __init__(self, analyzer):
        self.a = analyzer
        self.graph = {k: [c[1] for c in tree_calls(f.tree)]
                      for k, f in analyzer.funcs.items()}
        self.recursive = self._find_recursive()
        self._cycles_memo = {}
        self._stack_memo = {}

    def _find_recursive(self):
        recursive = {}
        for start in self.graph:
            # DFS for a path back to start
            stack = [(start, [start])]
            seen = set()
            while stack:
                node, path = stack.pop()
                for nxt in self.graph.get(node, []):
                    if nxt == start:
                        recursive[start] = path + [start]
                        stack = []
                        break
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append((nxt, path + [nxt]))
                else:
                    continue
                break
        return recursive

    def cycles(self, key):
        """(inclusive_cycles|None, exclusive_cycles|None, reasons)"""
        if key in self._cycles_memo:
            return self._cycles_memo[key]
        f = self.a.funcs[key]
        own = dedupe_reasons(tree_reasons(f.tree))
        if key in self.recursive:
            path = " -> ".join(self.a.funcs[k].name
                                for k in self.recursive[key])
            r = {"kind": "recursion",
                 "message": f"recursive call cycle {path} has no "
                            f"statically known depth, cycle bound, "
                            f"or stack bound",
                 "line": f.line, "column": f.col, "function": f.name}
            result = (None, None, dedupe_reasons([r] + own))
            self._cycles_memo[key] = result
            return result
        exclusive = self._eval(f.tree, inclusive=False)
        inclusive, reasons = self._eval_inclusive(f.tree, own)
        if inclusive is None:
            # never report a number for an unbounded function
            exclusive = None
        result = (inclusive, exclusive, dedupe_reasons(reasons))
        self._cycles_memo[key] = result
        return result

    def _eval(self, node, inclusive):
        kind = node[0]
        if kind == "const":
            return node[1]
        if kind == "unbounded":
            return None
        if kind == "call":
            if not inclusive:
                return 0
            return self.cycles(node[1])[0]
        if kind == "mul":
            if node[1] == 0:
                return 0
            v = self._eval(node[2], inclusive)
            return None if v is None else node[1] * v
        vals = [self._eval(s, inclusive) for s in node[1]]
        if any(v is None for v in vals):
            return None
        return sum(vals) if kind == "add" else max(vals)

    def _eval_inclusive(self, node, own_reasons):
        reasons = list(own_reasons)
        for call in tree_calls(node):
            callee_cycles, _, callee_reasons = self.cycles(call[1])
            if callee_cycles is None:
                reasons.append({
                    "kind": "unbounded-callee",
                    "message": f"call to '{call[4]}' is unbounded, so "
                               f"the caller is unbounded",
                    "line": call[2], "column": call[3],
                    "function": None})
                reasons.extend(callee_reasons)
        return self._eval(node, inclusive=True), reasons

    def stack(self, key):
        """(stack_bytes|None, reasons) -- frame + deepest callee chain."""
        if key in self._stack_memo:
            return self._stack_memo[key]
        f = self.a.funcs[key]
        frame = FRAME_OVERHEAD_BYTES + f.locals * SLOT_BYTES
        reasons = [r for r in tree_reasons(f.tree)
                   if r["kind"] in STACK_TAINT_KINDS]
        if key in self.recursive:
            path = " -> ".join(self.a.funcs[k].name
                                for k in self.recursive[key])
            reasons.append({"kind": "recursion",
                            "message": f"recursive call cycle {path} "
                                       f"has no statically known "
                                       f"depth, cycle bound, or "
                                       f"stack bound",
                            "line": f.line, "column": f.col,
                            "function": f.name})
            result = (None, dedupe_reasons(reasons))
            self._stack_memo[key] = result
            return result
        if reasons:
            result = (None, dedupe_reasons(reasons))
            self._stack_memo[key] = result
            return result
        deepest = BUILTIN_STACK_BYTES if f.builtin_calls else 0
        for callee in set(self.graph.get(key, [])):
            sub, sub_reasons = self.stack(callee)
            if sub is None:
                reasons.extend(sub_reasons)
                result = (None, dedupe_reasons(reasons))
                self._stack_memo[key] = result
                return result
            deepest = max(deepest, sub)
        result = (frame + deepest, [])
        self._stack_memo[key] = result
        return result


def global_const_env(toks):
    """Top-level `const NAME = <const expr>;` at brace depth 0."""
    env, depth, i = {}, 0, 0
    while i < len(toks):
        t = toks[i]
        if t.text == "{":
            depth += 1
        elif t.text == "}":
            depth -= 1
        elif depth == 0 and t.text == "const" and i + 1 < len(toks) \
                and toks[i + 1].kind == "ident":
            # collect to ';'
            j, d = i + 1, 0
            stmt = []
            while j < len(toks):
                if toks[j].text in ("(", "[", "{"):
                    d += 1
                elif toks[j].text in (")", "]", "}"):
                    d -= 1
                if d == 0 and toks[j].text == ";":
                    break
                stmt.append(toks[j])
                j += 1
            eq = next((k for k, x in enumerate(stmt) if x.text == "="),
                      None)
            if eq is not None:
                v = const_eval(stmt[eq + 1:], env)
                if v is not None:
                    env[stmt[0].text] = v
            i = j
        i += 1
    return env


def analyze(path, src, clock_mhz):
    toks = tokenize(src)
    funcs, removed, start_map = extract_functions(toks)
    toplevel = [t for k, t in enumerate(toks) if k not in removed]
    struct_names = {toks[i + 1].text for i, t in enumerate(toks[:-1])
                    if t.text == "struct"
                    and toks[i + 1].kind == "ident"}
    analyzer = Analyzer(toks, funcs, start_map,
                        global_const_env(toplevel), struct_names)
    top = analyzer.analyze_all(toplevel)
    ev = Evaluator(analyzer)

    fn_reports = []
    for key, f in analyzer.funcs.items():
        inclusive, exclusive, reasons = ev.cycles(key)
        stack_bytes, stack_reasons = ev.stack(key)
        # stack reasons are a subset of cycle reasons except when the
        # stack is unbounded but cycles are bounded (cannot happen:
        # stack taint kinds are also cycle-unbounded) -- merge anyway
        all_reasons = dedupe_reasons(reasons + stack_reasons)
        for r in all_reasons:
            if r["function"] is None:
                r["function"] = f.name
        fn_reports.append({
            "name": f.name,
            "arity": f.arity,
            "line": f.line,
            "params": len(f.params),
            "locals": f.locals,
            "frame_bytes": FRAME_OVERHEAD_BYTES + f.locals * SLOT_BYTES,
            "stack_bytes": stack_bytes,
            "cycles_exclusive": exclusive,
            "cycles_inclusive": inclusive,
            "microseconds": (round(inclusive / clock_mhz, 6)
                             if inclusive is not None else None),
            "verdict": "BOUNDED" if inclusive is not None else "UNBOUNDED",
            "calls": sorted({analyzer.funcs[c[1]].name
                             for c in tree_calls(f.tree)}),
            "reasons": all_reasons,
        })
    fn_reports.sort(key=lambda r: (r["line"], r["name"]))

    all_bounded = all(r["verdict"] == "BOUNDED" for r in fn_reports)
    if top is not None:
        entry = next(r for r in fn_reports if r["name"] == "<toplevel>")
        verdict = entry["verdict"]
        total_cycles = entry["cycles_inclusive"]
        total_stack = entry["stack_bytes"]
        total_basis = "toplevel entry, inclusive of callees"
        entry_reasons = entry["reasons"]
    else:
        entry = None
        verdict = "BOUNDED" if all_bounded else "UNBOUNDED"
        total_cycles = None
        stacks = [r["stack_bytes"] for r in fn_reports]
        total_stack = max(stacks) if stacks and \
            all(s is not None for s in stacks) else None
        total_basis = ("no top-level entry: total_cycles is null, "
                       "total_stack_bytes is the maximum per-function "
                       "stack")
        entry_reasons = dedupe_reasons(
            [r for rep in fn_reports for r in rep["reasons"]])

    return {
        "schema": SCHEMA,
        "file": path,
        "clock_mhz": clock_mhz,
        "model": {
            "kind": "estimate",
            "disclaimer": "ESTIMATE from the documented source-level "
                          "cost model in tools/wcet.py; not chip "
                          "proof, not measured, no certification. "
                          "Ignores pipelines, caches, memory wait "
                          "states, interrupts, compiler optimisation "
                          "and runtime work.",
            "costs": COSTS,
            "builtin_costs": BUILTIN_COSTS,
            "slot_bytes": SLOT_BYTES,
            "frame_overhead_bytes": FRAME_OVERHEAD_BYTES,
            "builtin_stack_bytes": BUILTIN_STACK_BYTES,
        },
        "entry": "<toplevel>" if top is not None else None,
        "verdict": verdict,
        "total_cycles": total_cycles,
        "total_microseconds": (round(total_cycles / clock_mhz, 6)
                               if total_cycles is not None else None),
        "total_stack_bytes": total_stack,
        "total_basis": total_basis,
        "all_functions_bounded": all_bounded,
        "functions": fn_reports,
        "reasons": entry_reasons,
    }


def fmt_num(v, suffix=""):
    return "UNBOUNDED" if v is None else f"{v}{suffix}"


def print_text(rep):
    print(f"WCET estimate ({rep['schema']}) -- ESTIMATE, not chip "
          f"proof, no certification")
    print(f"file: {rep['file']}   clock: {rep['clock_mhz']:g} MHz")
    for f in rep["functions"]:
        print(f"{f['name']}/{f['arity']} (line {f['line']}): "
              f"cycles={fmt_num(f['cycles_inclusive'])} "
              f"(exclusive {fmt_num(f['cycles_exclusive'])}) "
              f"time={fmt_num(f['microseconds'], ' us')} "
              f"stack={fmt_num(f['stack_bytes'], ' B')} "
              f"frame={f['frame_bytes']} B locals={f['locals']} "
              f"verdict={f['verdict']}")
        for r in f["reasons"]:
            loc = f"{r['line']}:{r['column']}" if r["line"] else "?"
            print(f"  {loc} [{r['kind']}] {r['message']}")
    print(f"entry: {rep['entry']} ({rep['total_basis']})")
    print(f"total: cycles={fmt_num(rep['total_cycles'])} "
          f"time={fmt_num(rep['total_microseconds'], ' us')} "
          f"stack={fmt_num(rep['total_stack_bytes'], ' B')}")
    print(f"verdict: {rep['verdict']}")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Static WCET-style bound + stack bound estimate "
                    "for Nox source (see module docstring for the "
                    "cost model; ESTIMATE, not chip proof).")
    ap.add_argument("file", help="Nox source file (.nx)")
    ap.add_argument("--json", action="store_true",
                    help="emit JSON (schema nix-wcet/1)")
    ap.add_argument("--clock-mhz", type=float, default=DEFAULT_CLOCK_MHZ,
                    help=f"clock for microseconds conversion "
                         f"(default {DEFAULT_CLOCK_MHZ:g})")
    args = ap.parse_args(argv)
    if not (math.isfinite(args.clock_mhz) and args.clock_mhz > 0):
        print("error: --clock-mhz must be a positive number",
              file=sys.stderr)
        return 2
    try:
        with open(args.file, "r", encoding="utf-8") as fh:
            src = fh.read()
    except OSError as e:
        print(f"error: cannot read {args.file}: {e}", file=sys.stderr)
        return 2
    try:
        rep = analyze(args.file, src, args.clock_mhz)
    except ParseError as e:
        print(f"error: {args.file}: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rep, indent=2))
    else:
        print_text(rep)
    return 0 if rep["verdict"] == "BOUNDED" else 1


if __name__ == "__main__":
    sys.exit(main())
