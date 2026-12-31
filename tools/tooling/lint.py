#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Lint rules over the token stream.

L012 (hidden effect, item 11) is opt-in so existing lint counts
never change by default: it runs only when the `effects`
parameter of lint_text or the NIX_EFFECTS_LINT environment
variable enables it.  Values are "off" (the default), "warn"
(the default severity once enabled -- a warning, never an
error unless asked) and "error".  The parameter overrides the
environment.  See tooling/effects.py for what counts as hidden.
"""
import os
import re
from .lex import KEYWORDS, RESERVED, tokenize


def _edit_distance1(a, b):
    if abs(len(a) - len(b)) > 1:
        return False
    if a == b:
        return False
    i = j = diff = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        diff += 1
        if diff > 1:
            return False
        if len(a) > len(b):
            i += 1
        elif len(b) > len(a):
            j += 1
        else:
            i += 1
            j += 1
    return True


def _effects_mode(effects):
    """Resolve the L012 mode: parameter, else NIX_EFFECTS_LINT,
    else "off".  True means "warn", False means "off"."""
    if effects is None:
        effects = os.environ.get("NIX_EFFECTS_LINT", "off")
    if effects is True:
        return "warn"
    if effects is False:
        return "off"
    mode = str(effects).strip().lower()
    if mode not in ("off", "warn", "error"):
        raise ValueError(
            f"effects lint mode {effects!r}: "
            "expected off, warn or error")
    return mode


def lint_text(text, path="<input>", effects=None):
    """Return [(line, col, code, severity, message)].

    `effects` enables L012 hidden-effect findings: None (the
    default) reads NIX_EFFECTS_LINT and is off when that is
    unset, so default lint output is unchanged; "warn"/True
    reports them as warnings, "error" as errors, "off"/False
    disables them regardless of the environment."""
    effects_mode = _effects_mode(effects)
    tokens = tokenize(text, path)
    code = [t for t in tokens if t[0] != "comment"]
    findings = []
    counts = {}
    for kind, value, line, col in code:
        if kind == "ident":
            counts[value] = counts.get(value, 0) + 1
    # L001 unused local binding (let/const name used nowhere else)
    # L005 reserved-name near miss
    for i, (kind, value, line, col) in enumerate(code):
        if kind == "ident" and value in ("let", "const"):
            if i + 1 < len(code) and code[i + 1][0] == "ident":
                name = code[i + 1][1]
                # static/global bindings are module state and may be
                # used from another layer file (frontend split), so
                # per-file counts cannot prove them unused.
                prev = code[i - 1][1] if i else ""
                if (not name.startswith("_") and counts.get(name, 0) == 1
                        and name not in KEYWORDS
                        and prev not in ("static", "global")):
                    findings.append((code[i + 1][2], code[i + 1][3], "L001",
                                     "warning", f"unused binding {name!r}"))
        if kind == "ident" and value not in RESERVED:
            for reserved in RESERVED:
                if _edit_distance1(value, reserved):
                    findings.append((line, col, "L005", "warning",
                                     f"{value!r} is one edit from reserved "
                                     f"name {reserved!r}"))
                    break
    # L003 unreachable statement after return/break/continue in a block
    for i, (kind, value, line, col) in enumerate(code):
        if value in ("return", "break", "continue"):
            j = i + 1
            # skip to the terminating semicolon of this statement
            depth = 0
            while j < len(code):
                if code[j][1] in ("(", "["):
                    depth += 1
                elif code[j][1] in (")", "]"):
                    depth -= 1
                elif code[j][1] == ";" and depth == 0:
                    break
                elif code[j][1] == "}" and depth == 0:
                    break
                j += 1
            if j + 1 < len(code) and code[j][1] == ";" \
                    and code[j + 1][1] not in ("}", "case", "default", "else"):
                findings.append((code[j + 1][2], code[j + 1][3], "L003",
                                 "warning", f"unreachable code after {value}"))
    # L006 discarded pure result: len(...); as a statement
    for i, (kind, value, line, col) in enumerate(code):
        if value == "len" and i + 1 < len(code) and code[i + 1][1] == "(":
            prev = code[i - 1][1] if i else "{"
            if prev in ("{", ";", "}"):
                depth = 0
                j = i + 1
                while j < len(code):
                    if code[j][1] == "(":
                        depth += 1
                    elif code[j][1] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                if j + 1 < len(code) and code[j + 1][1] == ";":
                    findings.append((line, col, "L006", "warning",
                                     "discarded len() result"))
    # L007 TODO/FIXME surfacing
    for kind, value, line, col in tokens:
        if kind == "comment" and re.search(r"\b(TODO|FIXME)\b", value):
            findings.append((line, col, "L007", "info",
                             value.lstrip("/ ").strip()))
    # L008 file size: one responsibility per file, ~1200-line cap
    # (STYLE.md; frontend/Nui splits are the precedent).
    n_lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
    if n_lines > 1200:
        findings.append((1, 1, "L008", "warning",
                         f"file is {n_lines} lines (cap 1200); "
                         "split by responsibility"))
    # L009 function size: ~60-line target, 120-line warning cap.
    for i, (kind, value, line, col) in enumerate(code):
        if value != "function":
            continue
        name = code[i + 1][1] if i + 1 < len(code) else "?"
        depth = 0
        end_line = line
        started = False
        for kind2, value2, line2, col2 in code[i:]:
            if value2 == "{":
                depth += 1
                started = True
            elif value2 == "}":
                depth -= 1
                if started and depth == 0:
                    end_line = line2
                    break
        span = end_line - line + 1
        if started and span > 120:
            findings.append((line, col, "L009", "warning",
                             f"function {name!r} is {span} lines "
                             "(cap 120); extract a named helper"))
    # L010 trusted-length primitives (0.74): text_byte/text_part/
    # text_join trust the supplied length; over-stating it reads
    # adjacent memory (documented contract violation). Audited
    # internal use in bootstrap/ and std/ is exempt; user code
    # gets a warning pointing at the safe String API.
    norm = str(path).replace("\\", "/")
    if "/bootstrap/" not in norm and "/std/" not in norm \
            and not norm.startswith(("bootstrap/", "std/")):
        for kind, value, line, col in code:
            if value in ("text_byte", "text_part", "text_join"):
                findings.append((line, col, "L010", "warning",
                                 f"trusted-length {value}(): supplied "
                                 "length must not exceed actual length; "
                                 "prefer String byte_at/append"))
    # L011 unsafe Send/Sync impls (0.79): a positive marker impl
    # is a proof obligation the compiler cannot verify; surface
    # every one in user code for audit (the compiler's
    # --audit-send-sync lists them with source files). Audited
    # internal use in bootstrap/ and std/ is exempt.
    if "/bootstrap/" not in norm and "/std/" not in norm \
            and not norm.startswith(("bootstrap/", "std/")):
        values = [value for kind, value, line, col in code]
        for i, (kind, value, line, col) in enumerate(code):
            if value == "unsafe" and i + 1 < len(values) \
                    and values[i + 1] == "impl":
                findings.append((line, col, "L011", "warning",
                                 "unsafe Send/Sync impl: proof "
                                 "obligation the compiler cannot "
                                 "verify; audit with "
                                 "--audit-send-sync"))
    # L012 hidden effect (item 11, opt-in; see module docstring):
    # inferred effects a reader cannot see in the function's own
    # body or name -- transitive-only effects, an unknown callee
    # reached through a helper, direct effects of a pure-sounding
    # name.  Severity is a warning unless "error" was configured.
    if effects_mode != "off":
        from .effects import analyze_text, hidden_warnings
        severity = "error" if effects_mode == "error" else "warning"
        report = analyze_text(text, str(path))
        for warning in hidden_warnings(report, severity):
            findings.append((warning["line"], warning["col"],
                             warning["code"], warning["severity"],
                             warning["message"]))
    findings.sort()
    return findings


