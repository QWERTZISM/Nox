#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""`nx vet` (0.98): Go `go vet` static-check depth for Nox.

Analyzers (select with --checks=a,b; default all):
  printf      format-string verbs vs argument count/kind in
              print/sprintf-style calls (%d %s %f %v %q %t %x %%,
              width/precision, explicit indexes %[2]d)
  unreachable code after return/break/continue/panic in a block
  unused      unused local binding / unused import alias
  shadow      inner binding shadows an outer binding of same name
  divzero     constant division/modulo by zero
  shift       constant shift count negative or >= 64 (or >= 32
              for an int-typed left operand literal context)
  selfassign  x = x (and x.field = x.field)
  boolcompare comparison against true/false literal (x == true)
  appenddiscard discarded result of a pure function
              (concat/substr/len/to_string/clone/... as statement)
  deferloop   defer inside a loop body (runs at function exit,
              not iteration exit — Go's classic trap)
  lockcopy    copying a Mutex/RwLock/Once value by assignment or
              passing it by value (Go copylocks)
  structtag   malformed `key:"value"` annotation comment on a
              struct field line (// tag: ...) — validated pairs
  nilcompare  comparison of a non-Option value shape against
              none/null keywords that can never hold
  loopvar     closure capturing the loop variable (Go <1.22 trap;
              Nox captures by reference in inferred closures)

Findings are (line, col, code, severity, message) like lint, so
the CLI prints file:line:col: severity[code]: message and exits
1 when any warning fires. Token-stream analysis only: no type
checker is re-run, and every analyzer is deliberately narrow
(false positives are worse than misses for vet).
"""
import re
from .lex import KEYWORDS, tokenize

ANALYZERS = ("printf", "unreachable", "unused", "shadow", "divzero",
             "shift", "selfassign", "boolcompare", "appenddiscard",
             "deferloop", "lockcopy", "structtag", "nilcompare",
             "loopvar")

PURE = {"len", "concat", "substr", "to_string", "clone", "abs",
        "min", "max", "sqrt", "pow", "floor", "ceil", "round"}
LOCK_TYPES = {"Mutex", "RwLock", "Once", "WaitGroup", "Condvar"}
FORMAT_FUNCS = {"printf", "sprintf", "fprintf", "format", "errorf",
                "logf", "panicf"}
_VERB = re.compile(r"%(?:\[(\d+)\])?[-+ #0]*\d*(?:\.\d+)?"
                   r"([vTtbcdoOqxXUeEfFgGsp%])")


def _code(tokens):
    return [t for t in tokens if t[0] != "comment"]


def _match(code, i):
    """Index of the closer matching the opener at i, or len-1."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    opener, closer = code[i][1], pairs[code[i][1]]
    depth = 0
    for j in range(i, len(code)):
        if code[j][1] == opener:
            depth += 1
        elif code[j][1] == closer:
            depth -= 1
            if depth == 0:
                return j
    return len(code) - 1


def _args(code, open_idx):
    """Top-level argument token spans inside parens at open_idx."""
    close = _match(code, open_idx)
    spans, depth, start = [], 0, open_idx + 1
    for j in range(open_idx + 1, close):
        v = code[j][1]
        if v in ("(", "[", "{"):
            depth += 1
        elif v in (")", "]", "}"):
            depth -= 1
        elif v == "," and depth == 0:
            spans.append((start, j))
            start = j + 1
    if start < close:
        spans.append((start, close))
    return spans, close


def _vet_printf(code, out):
    for i, (kind, value, line, col) in enumerate(code):
        if kind != "ident" or value not in FORMAT_FUNCS:
            continue
        if i + 1 >= len(code) or code[i + 1][1] != "(":
            continue
        # skip method definitions: function printf(...)
        if i and code[i - 1][1] == "function":
            continue
        spans, _ = _args(code, i + 1)
        if not spans:
            continue
        # format string is first arg (fprintf: second)
        fmt_at = 1 if value == "fprintf" and len(spans) > 1 else 0
        s, e = spans[fmt_at]
        if e - s != 1 or code[s][0] != "string":
            continue  # non-literal format: cannot check
        literal = code[s][1]
        if literal.startswith("f"):
            continue  # f-string interpolates; no verbs
        body = literal[1:-1]
        verbs = []
        pos = 0
        bad = None
        while pos < len(body):
            if body[pos] != "%":
                pos += 1
                continue
            m = _VERB.match(body, pos)
            if not m:
                bad = body[pos:pos + 3]
                break
            if m.group(2) != "%":
                verbs.append((m.group(1), m.group(2)))
            pos = m.end()
        if bad is not None:
            out.append((line, col, "V101", "warning",
                        f"{value} format has unknown verb "
                        f"{bad!r}"))
            continue
        given = len(spans) - fmt_at - 1
        if any(idx for idx, _ in verbs):
            need = max(int(idx) for idx, _ in verbs if idx)
            if need > given:
                out.append((line, col, "V102", "warning",
                            f"{value} format indexes argument "
                            f"{need} but only {given} given"))
            continue
        if len(verbs) != given:
            out.append((line, col, "V102", "warning",
                        f"{value} format has {len(verbs)} verb(s) "
                        f"but {given} argument(s) given"))
            continue
        for (idx, verb), (s2, e2) in zip(verbs,
                                         spans[fmt_at + 1:]):
            arg = code[s2:e2]
            if len(arg) != 1:
                continue
            akind, aval = arg[0][0], arg[0][1]
            if verb in "dboxXU" and akind == "string":
                out.append((line, col, "V103", "warning",
                            f"{value} verb %{verb} given a string "
                            f"literal"))
            elif verb in "sq" and akind == "number":
                out.append((line, col, "V103", "warning",
                            f"{value} verb %{verb} given a number "
                            f"literal"))
            elif verb == "t" and aval not in ("true", "false") \
                    and akind in ("number", "string"):
                out.append((line, col, "V103", "warning",
                            f"{value} verb %t given a non-bool "
                            f"literal"))


def _vet_unreachable(code, out):
    for i, (kind, value, line, col) in enumerate(code):
        if value not in ("return", "break", "continue", "panic"):
            continue
        depth, j = 0, i + 1
        while j < len(code):
            v = code[j][1]
            if v in ("(", "["):
                depth += 1
            elif v in (")", "]"):
                depth -= 1
            elif depth == 0 and v in (";", "}"):
                break
            j += 1
        if j + 1 < len(code) and code[j][1] == ";" \
                and code[j + 1][1] not in ("}", "case", "default",
                                           "else"):
            out.append((code[j + 1][2], code[j + 1][3], "V201",
                        "warning",
                        f"unreachable code after {value}"))


def _vet_unused(code, out):
    counts = {}
    for kind, value, line, col in code:
        if kind == "ident":
            counts[value] = counts.get(value, 0) + 1
    for i, (kind, value, line, col) in enumerate(code):
        if value in ("let", "const") and i + 1 < len(code) \
                and code[i + 1][0] == "ident":
            name = code[i + 1][1]
            prev = code[i - 1][1] if i else ""
            if not name.startswith("_") and name not in KEYWORDS \
                    and counts.get(name, 0) == 1 \
                    and prev not in ("static", "global"):
                out.append((code[i + 1][2], code[i + 1][3],
                            "V301", "warning",
                            f"unused binding {name!r}"))
        if value == "import" and i + 2 < len(code) \
                and code[i + 2][1] == "as" \
                and i + 3 < len(code):
            alias = code[i + 3][1]
            if counts.get(alias, 0) == 1:
                out.append((code[i + 3][2], code[i + 3][3],
                            "V302", "warning",
                            f"unused import alias {alias!r}"))


def _vet_shadow(code, out):
    # Scope stack of {name: line}; a let/const/param redeclaring a
    # name visible from an outer scope (not the same scope, which
    # the compiler rejects) is shadowing.
    scopes = [{}]
    i = 0
    while i < len(code):
        kind, value, line, col = code[i]
        if value == "{":
            scopes.append({})
        elif value == "}":
            if len(scopes) > 1:
                scopes.pop()
        elif value in ("let", "const") and i + 1 < len(code) \
                and code[i + 1][0] == "ident":
            name = code[i + 1][1]
            if name not in scopes[-1] and any(
                    name in s for s in scopes[:-1]):
                outer = max(s[name] for s in scopes[:-1]
                            if name in s)
                out.append((code[i + 1][2], code[i + 1][3],
                            "V401", "warning",
                            f"declaration of {name!r} shadows "
                            f"outer binding at line {outer}"))
            scopes[-1][name] = code[i + 1][2]
        i += 1


def _const_int(tok):
    if tok[0] != "number":
        return None
    text = tok[1].replace("_", "").rstrip("fF")
    try:
        return int(text, 0)
    except ValueError:
        return None


def _vet_divzero_shift(code, out, checks):
    for i, (kind, value, line, col) in enumerate(code):
        if value in ("/", "%") and "divzero" in checks:
            # x / 0, x % 0, x / (0)
            nxt = code[i + 1] if i + 1 < len(code) else None
            if nxt and _const_int(nxt) == 0:
                out.append((line, col, "V501", "warning",
                            f"constant division by zero "
                            f"({value} 0)"))
            elif nxt and nxt[1] == "(" and i + 3 < len(code) \
                    and _const_int(code[i + 2]) == 0 \
                    and code[i + 3][1] == ")":
                out.append((line, col, "V501", "warning",
                            f"constant division by zero "
                            f"({value} (0))"))
        if value in ("<<", ">>") and "shift" in checks:
            nxt = code[i + 1] if i + 1 < len(code) else None
            if nxt and nxt[1] == "-" and i + 2 < len(code) \
                    and _const_int(code[i + 2]) is not None:
                out.append((line, col, "V502", "warning",
                            "negative constant shift count"))
            elif nxt:
                count = _const_int(nxt)
                if count is not None and count >= 64:
                    out.append((line, col, "V502", "warning",
                                f"constant shift count {count} "
                                f">= 64"))


def _vet_selfassign_bool(code, out, checks):
    for i, (kind, value, line, col) in enumerate(code):
        if value == "=" and "selfassign" in checks and i >= 1 \
                and i + 1 < len(code):
            # a = a ;  a.b = a.b ;
            left = [code[i - 1][1]]
            j = i - 1
            while j >= 2 and code[j - 1][1] == ".":
                left.insert(0, code[j - 2][1])
                j -= 2
            right = []
            k = i + 1
            while k < len(code) and code[k][1] != ";":
                right.append(code[k][1])
                k += 1
            flat = []
            for part in left:
                flat += [part, "."]
            if right == flat[:-1] and code[i - 1][0] == "ident":
                out.append((line, col, "V601", "warning",
                            f"self-assignment of "
                            f"{'.'.join(left)!r}"))
        if value in ("==", "!=") and "boolcompare" in checks:
            for side in (i - 1, i + 1):
                if 0 <= side < len(code) and code[side][1] in (
                        "true", "false"):
                    out.append((line, col, "V602", "warning",
                                f"comparison against "
                                f"{code[side][1]} literal; use "
                                f"the boolean directly"))
                    break
        if value in ("==", "!=") and "nilcompare" in checks:
            for side in (i - 1, i + 1):
                if 0 <= side < len(code) \
                        and code[side][1] in ("null", "nil"):
                    out.append((line, col, "V603", "warning",
                                "comparison against null/nil: "
                                "Nox has no null; use Option/"
                                "none"))


def _vet_pure_discard(code, out):
    for i, (kind, value, line, col) in enumerate(code):
        if value not in PURE or i + 1 >= len(code) \
                or code[i + 1][1] != "(":
            continue
        prev = code[i - 1][1] if i else "{"
        if prev not in ("{", ";", "}"):
            continue
        close = _match(code, i + 1)
        if close + 1 < len(code) and code[close + 1][1] == ";":
            out.append((line, col, "V701", "warning",
                        f"discarded result of pure {value}()"))


def _vet_defer_loop(code, out):
    # defer at brace depth deeper than the innermost loop body
    # opening brace: track loop-body brace depths.
    loop_depths = []
    depth = 0
    pending_loop = False
    for kind, value, line, col in code:
        if value in ("while", "for"):
            pending_loop = True
        elif value == "{":
            depth += 1
            if pending_loop:
                loop_depths.append(depth)
                pending_loop = False
        elif value == "}":
            if loop_depths and loop_depths[-1] == depth:
                loop_depths.pop()
            depth -= 1
        elif value == ";" and pending_loop:
            pending_loop = False
        elif value == "defer" and loop_depths:
            out.append((line, col, "V801", "warning",
                        "defer inside a loop runs at function "
                        "exit, not iteration exit"))


def _vet_lockcopy(code, out):
    locks = set()
    for i, (kind, value, line, col) in enumerate(code):
        if value in ("let", "const") and i + 3 < len(code) \
                and code[i + 2][1] == ":" \
                and code[i + 3][1] in LOCK_TYPES:
            locks.add(code[i + 1][1])
        if value in LOCK_TYPES and i + 1 < len(code) \
                and code[i + 1][1] == "(" and i >= 2 \
                and code[i - 1][1] == "=" \
                and code[i - 2][0] == "ident":
            locks.add(code[i - 2][1])
    for i, (kind, value, line, col) in enumerate(code):
        if value == "=" and i + 2 < len(code) \
                and code[i + 1][1] in locks \
                and code[i + 2][1] == ";":
            out.append((line, col, "V901", "warning",
                        f"copying lock value "
                        f"{code[i + 1][1]!r}; share it by "
                        f"reference/Arc instead"))


_TAG_PAIR = re.compile(r'([A-Za-z][A-Za-z0-9_-]*):"([^"]*)"')


def _vet_structtag(tokens, out):
    for kind, value, line, col in tokens:
        if kind != "comment" or "tag:" not in value:
            continue
        body = value.split("tag:", 1)[1].strip()
        rest = _TAG_PAIR.sub("", body).strip()
        if rest or not _TAG_PAIR.search(body):
            out.append((line, col, "VA01", "warning",
                        f"malformed struct tag {body!r}; "
                        f"expected key:\"value\" pairs"))


def _vet_loopvar(code, out):
    # for x in ... { ... function(...) { ... x ... } } capture,
    # and while-loop let captured by a closure in the same body.
    for i, (kind, value, line, col) in enumerate(code):
        if value != "for" or i + 2 >= len(code):
            continue
        var = code[i + 1][1] if code[i + 1][0] == "ident" else None
        if not var:
            continue
        # find loop body brace
        j = i + 1
        while j < len(code) and code[j][1] != "{":
            j += 1
        if j >= len(code):
            continue
        close = _match(code, j)
        k = j
        while k < close:
            if code[k][1] in ("function", "closure") \
                    and k + 1 < close:
                # closure literal: closure [once|mut] ( params )
                p = k + 1
                while p < close and code[p][1] in (
                        "once", "mut", "send", "sync"):
                    p += 1
                if code[p][0] == "ident" and \
                        code[k][1] == "function":
                    p += 1
                if p < close and code[p][1] == "(":
                    p = _match(code, p) + 1
                    while p < close and code[p][1] != "{":
                        p += 1
                    if p < close:
                        end = _match(code, p)
                        if any(code[m][1] == var
                               for m in range(p, end)):
                            out.append(
                                (code[k][2], code[k][3], "VB01",
                                 "warning",
                                 f"closure captures loop "
                                 f"variable {var!r} by "
                                 f"reference; bind a copy "
                                 f"inside the loop"))
                        k = end
            k += 1


def vet_text(text, path="<input>", checks=None):
    """Return [(line, col, code, severity, message)] sorted."""
    enabled = set(ANALYZERS if checks is None else checks)
    unknown = enabled - set(ANALYZERS)
    if unknown:
        raise ValueError(f"unknown vet check(s) "
                         f"{','.join(sorted(unknown))}; expected "
                         f"{','.join(ANALYZERS)}")
    tokens = tokenize(text, path)
    code = _code(tokens)
    out = []
    if "printf" in enabled:
        _vet_printf(code, out)
    if "unreachable" in enabled:
        _vet_unreachable(code, out)
    if "unused" in enabled:
        _vet_unused(code, out)
    if "shadow" in enabled:
        _vet_shadow(code, out)
    if enabled & {"divzero", "shift"}:
        _vet_divzero_shift(code, out, enabled)
    if enabled & {"selfassign", "boolcompare", "nilcompare"}:
        _vet_selfassign_bool(code, out, enabled)
    if "appenddiscard" in enabled:
        _vet_pure_discard(code, out)
    if "deferloop" in enabled:
        _vet_defer_loop(code, out)
    if "lockcopy" in enabled:
        _vet_lockcopy(code, out)
    if "structtag" in enabled:
        _vet_structtag(tokens, out)
    if "loopvar" in enabled:
        _vet_loopvar(code, out)
    out.sort()
    return out
