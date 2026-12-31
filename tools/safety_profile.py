#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Safety-profile checker for Nox source (item 20, child A).

    python3 tools/safety_profile.py [--json] [--strict]
                                    [--forbid-unsafe] file.nx...

A token/AST-light static checker for a safety-critical profile:
no panic, no allocation, bounded loops, no recursion, and an
unsafe/extern inventory.  It adds no syntax and makes no
certification claim: it is a located, honest report over the
given files taken together as one program (imports are not
followed), in the same spirit as tools/tooling/effects.py, whose
tokenizer it reuses when available.

Rules (every finding is file:line:col with a rule id):

  SP001 explicit-panic      panic/assert*/unreachable/todo/panicf
                            calls.  Always an error.
  SP002 panic-site          Implicit panic sites: indexing,
                            division/modulo, checked arithmetic
                            (+ - * << >>, compound assignment,
                            ++/--, unary minus), unwrap/expect,
                            wrapping_div/wrapping_rem by a
                            possibly-zero divisor.  Each site is
                            classified "proven" (cannot panic, by
                            the narrow proofs below) or
                            "unproven".  Unproven sites are
                            warnings by default and errors under
                            --strict; a site that certainly
                            panics (division by literal 0, literal
                            index past a known literal array) is
                            an error in both modes.  Proven sites
                            are listed in the JSON panic_sites
                            inventory, not as findings.
  SP003 allocation          Heap-allocation-shaped constructs:
                            Vector/HashMap/HashSet/String/List/
                            Dict/Set/Map/Queue/Stack/Deque/Box/
                            Arc/Rc constructors (including
                            .new/.from/.with_capacity forms),
                            push/append/insert/reserve,
                            alloc/box/malloc/calloc/realloc/
                            strdup, format/sprintf/errorf/
                            to_string/concat/join/split/replace/
                            clone, string concatenation with a
                            literal, f-string interpolation, and
                            closures with a non-empty capture
                            list (an erased closure environment).
                            Always an error.
  SP004 unbounded-loop      A for/while loop with no obvious
                            bound.  Bounded forms: for over
                            range(...) or a..b with a literal or
                            const upper bound, for over an array/
                            string literal or a const-sized array,
                            and while i < N / i <= N (incremented
                            in the body) or while i > N / i >= N
                            (decremented), N literal or const.
                            The bound is reported for every loop.
                            Always an error when unbounded.
  SP005 recursion           Direct or mutual recursion through
                            the call graph of the analyzed files
                            (name+arity resolution, methods and
                            constructors included; a shortest
                            cycle is reported).  Always an error.
  SP006 unsafe              Inventory of unsafe blocks, unsafe
                            functions/impls and extern
                            declarations.  Info by default;
                            an error under --forbid-unsafe.

Exit codes: 0 = profile holds (warnings/info allowed),
1 = at least one error finding, 2 = usage / IO / tokenize error.

JSON schema "nix-safety/1": {schema, ok, strict, forbid_unsafe,
files, summary{...exact counts...}, findings[], panic_sites[],
loops[], unsafe_inventory[], functions[]}.

Honest limits (token-light, no type checker is re-run):
  * Proofs are narrow and syntactic: division/modulo by a
    non-zero literal or const (other than -1), literal-literal
    arithmetic within i64, arithmetic identities (+0, -0, *0,
    *1), >> by a literal < 64, and a literal/const index into a
    variable initialized with an array literal of known length
    that is never pushed to or reassigned in the file.  Guards
    such as `if i < len(xs) { xs[i] }` are NOT proven and are
    reported unproven; --strict therefore rejects some safe
    programs.  That is the intended conservative direction.
  * Checked arithmetic is flagged without knowing operand
    types, so float arithmetic on variables is reported as an
    unproven panic site (float literals are exempt), and `+`
    on non-literal strings is treated as arithmetic, not
    allocation.  Name-based allocation detection can flag a
    user function that shadows a known allocating name, and
    cannot see allocation inside callees in other files,
    array/dict literals, or runtime services.
  * Loop bounds are syntactic: a while counter incremented
    only conditionally, a bound mutated in the body, or
    iteration over a collection of unknown length is reported
    unbounded even if it terminates.  The reported bound is
    the limit expression/value, not a WCET or iteration proof
    (iterations are only computed when start, limit and step
    are all literal/const).
  * Recursion resolution is name+arity over the given files:
    calls through function values, dynamic dispatch and
    imported callees are invisible, and same name+arity units
    in different files/owners are all treated as possible
    targets (over-approximating toward recursion).
  * Unsafe intrinsics used outside an unsafe block are not
    inventoried separately; only unsafe blocks/functions/impls
    and extern declarations are.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from safety_analyzer import _Analyzer  # noqa: E402
from safety_common import (  # noqa: E402,F401
    ALLOC_BARE, ALLOC_CTOR_METHODS, ALLOC_METHODS, ALLOC_TYPES,
    EXPLICIT_PANIC, KEYWORDS, MODIFIERS, SCHEMA, SafetyError,
    _File, _Unit, _int_literal, _is_float_literal)


def analyze_sources(sources, strict=False, forbid_unsafe=False):
    """Analyze [(path, text), ...] together; returns the
    nix-safety/1 report dict.  Raises SafetyError on a
    tokenize error."""
    return _Analyzer(sources, strict, forbid_unsafe).run()


def analyze_text(text, path="<input>", strict=False,
                 forbid_unsafe=False):
    return analyze_sources([(path, text)], strict, forbid_unsafe)


def format_report(report):
    lines = []
    for x in report["findings"]:
        lines.append(
            f"{x['file']}:{x['line']}:{x['col']}: "
            f"{x['severity']} {x['rule']} {x['name']}: "
            f"{x['message']}")
    for loop in report["loops"]:
        if loop["bounded"]:
            lines.append(
                f"{loop['file']}:{loop['line']}:{loop['col']}: "
                f"info bounded-loop {loop['kind']} "
                f"bound={loop['bound']} "
                f"bound_expr={loop['bound_expr']} "
                f"iterations={loop['iterations']}")
    s = report["summary"]
    lines.append(
        f"safety: {'OK' if report['ok'] else 'FAIL'} "
        f"files={s['files']} functions={s['functions']} "
        f"violations={s['violations']} warnings={s['warnings']} "
        f"panic_sites={s['panic_sites']} "
        f"(explicit={s['explicit_panics']} "
        f"proven={s['panic_proven']} "
        f"unproven={s['panic_unproven']}) "
        f"allocations={s['allocations']} loops={s['loops']} "
        f"bounded={s['bounded_loops']} "
        f"unbounded={s['unbounded_loops']} "
        f"recursive={s['recursive_functions']} "
        f"unsafe_blocks={s['unsafe_blocks']} "
        f"externs={s['externs']}")
    return "\n".join(lines) + "\n"


USAGE = ("usage: python3 tools/safety_profile.py [--json] "
         "[--strict] [--forbid-unsafe] file.nx...")


def main(argv):
    json_out = strict = forbid_unsafe = False
    paths, i = [], 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--":
            paths.extend(argv[i + 1:])
            break
        elif arg == "--json":
            json_out = True
        elif arg == "--strict":
            strict = True
        elif arg == "--forbid-unsafe":
            forbid_unsafe = True
        elif arg in ("-h", "--help"):
            print(USAGE)
            print(__doc__.split("\n\n")[1])
            return 0
        elif arg.startswith("-") and arg != "-":
            print(f"safety_profile: unknown option {arg!r}\n"
                  f"{USAGE}", file=sys.stderr)
            return 2
        else:
            paths.append(arg)
        i += 1
    if not paths:
        print(f"safety_profile: no input files\n{USAGE}",
              file=sys.stderr)
        return 2
    sources = []
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                sources.append((path, fh.read()))
        except OSError as e:
            print(f"safety_profile: {path}: {e.strerror or e}",
                  file=sys.stderr)
            return 2
    try:
        report = analyze_sources(sources, strict, forbid_unsafe)
    except SafetyError as e:
        print(f"safety_profile: {e}", file=sys.stderr)
        return 2
    if json_out:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_report(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
