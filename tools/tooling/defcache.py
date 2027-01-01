#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Def-level incremental codegen + sealed std archive (item 22).

The whole-closure compile cache (item 8) is all-or-nothing: one
changed line re-runs the whole program through LLVM O2. This
module splits the driver's (pre-prune) IR into per-define
translation units plus bucketed globals units, computes the
reachable set from the entry roots (main, nix_rt_*, weak
defines -- mirroring dead_strip in src/backend.c), trims the
panic symbols table to reachable defines, and caches each
unit's object code in the HMAC-sealed store from
incremental.py. A warm rebuild therefore re-optimizes only the
defines whose IR text changed; unchanged std defines are
reused across programs, which is the sealed std archive: the
shared, content-addressed, HMAC-sealed def-object store.
Overlapping std closures cannot collide because each define
exists once in the store and every Nox-owned symbol is hidden
visibility in its unit; dead code is dropped by reachability
plus linker --gc-sections over per-function/per-global
sections, so binaries do not carry the whole closure.

Correctness rules (item 8): a cache hit requires byte-identical
unit IR plus identical triple/opt/backend identity; corrupted
or forged entries are rejected by the store and rebuilt. Any
failure anywhere in this path returns None and the caller falls
back to the ordinary whole-program driver build, so semantics
and diagnostics are always the driver's own. Known labelled
differences from a clean driver build: cross-unit inlining is
lost (inlinehint cannot cross units), so runtime speed and
backtrace frames may differ; stdout, exit codes and panic
messages/locations are differential-tested identical.

Scope: native x86-64 Linux executable builds at -O2 only.
Anything else (targets, -g, --race, freestanding, obj/lib/asm)
stays on the driver path.
"""
import hashlib
import os
import sys
import re
import subprocess
from pathlib import Path

_REF = re.compile(r"@([A-Za-z0-9_.$-]+)")
_DEFINE = re.compile(
    r"define (internal |private |weak |linkonce_odr )?(.*?) "
    r"@([^\s(]+)\((.*)\)\s*(.*?)\s*\{")
_GLOBAL = re.compile(
    r"(@[^ ]+) = (private |internal |external )?(constant|global) (.*)$")
_TYPE = re.compile(r"%[^ ]+ = type")
_DECLARE_NAME = re.compile(r"declare .*@([^\s(]+)\(")
_BUCKETS = 16


def _unquoted_refs(text):
    """@names referenced outside quoted strings, in order.
    String contents (c"...@str6...") and inline-asm text are
    data, not references; LLVM c-strings escape the quote byte
    itself, so splitting on '"' is exact for driver IR."""
    if "@" not in text:
        return []
    refs = []
    for part in text.split('"')[::2]:
        refs.extend(_REF.findall(part))
    return refs


def _rewrite_refs(text, rename):
    """Single-pass quote-aware @old -> @new substitution."""
    if "@" not in text:
        return text
    def sub(match):
        return "@" + rename.get(match.group(1), match.group(1))
    if '"' not in text:
        return _REF.sub(sub, text)
    parts = text.split('"')
    for at in range(0, len(parts), 2):
        parts[at] = _REF.sub(sub, parts[at])
    return '"'.join(parts)


def _colour(body, colour, pending, members=frozenset(), local=None):
    """Content colour of one constant initializer: references
    to renamed constants contribute their own colour (so a
    panic site's colour covers the strings it points at),
    references inside a cyclic component contribute the
    component-local colour (or a placeholder on the first
    refinement round), and every other reference keeps its
    program-stable name."""
    if "@" not in body:
        return hashlib.sha256(body.encode()).hexdigest()
    def sub(match):
        ref = match.group(1)
        if ref in members:
            return "\x00cycle" if local is None \
                else "\x00" + local[ref]
        if ref in pending:
            return "\x00" + colour[ref]
        return match.group(0)
    if '"' not in body:
        return hashlib.sha256(
            _REF.sub(sub, body).encode()).hexdigest()
    parts = body.split('"')
    for at in range(0, len(parts), 2):
        parts[at] = _REF.sub(sub, parts[at])
    return hashlib.sha256('"'.join(parts).encode()).hexdigest()


def _sccs(edges):
    """Strongly connected components (iterative Kosaraju).
    Returned in an order whose reverse processes every
    component after the components it references."""
    visited, order = set(), []
    for start in edges:
        if start in visited:
            continue
        stack = [(start, iter(edges[start]))]
        visited.add(start)
        while stack:
            node, children = stack[-1]
            advanced = False
            for child in children:
                if child not in visited:
                    visited.add(child)
                    stack.append((child, iter(edges[child])))
                    advanced = True
                    break
            if not advanced:
                order.append(node)
                stack.pop()
    reverse = {name: [] for name in edges}
    for name, refs in edges.items():
        for ref in refs:
            reverse[ref].append(name)
    components, seen = [], set()
    for start in reversed(order):
        if start in seen:
            continue
        component, stack = [], [start]
        seen.add(start)
        while stack:
            node = stack.pop()
            component.append(node)
            for child in reverse[node]:
                if child not in seen:
                    seen.add(child)
                    stack.append(child)
        components.append(component)
    return components


class _Module:
    def __init__(self, text):
        self.target = []
        self.types = {}
        self.declares = {}      # name -> line
        self.globals = {}       # name -> line
        self.defines = {}       # name -> [lines]
        lines = text.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith("define "):
                if line.rstrip().endswith("}") and "{" in line:
                    body, j = [line], i
                else:
                    j = i + 1
                    while j < len(lines) and lines[j] != "}":
                        j += 1
                    if j >= len(lines):
                        raise ValueError("unterminated define")
                    body = lines[i:j + 1]
                match = _DEFINE.match(line)
                if not match:
                    raise ValueError("unparseable define")
                self.defines[match.group(3)] = body
                i = j + 1
                continue
            if line.startswith("target "):
                self.target.append(line)
            elif line.startswith("declare "):
                match = _DECLARE_NAME.match(line)
                if match:
                    self.declares[match.group(1)] = line
            elif _GLOBAL.match(line):
                self.globals[line.split(" =", 1)[0][1:]] = line
            elif _TYPE.match(line):
                self.types[line.split(" =", 1)[0][1:]] = line
            i += 1
        if "main" not in self.defines:
            raise ValueError("no main define")
        self._canonicalize_globals()

    def _canonicalize_globals(self):
        # Panic-site/string globals are numbered per program
        # (@nix.panic.site17, @str6), so identical std defines
        # hash differently in different programs and the sealed
        # archive never hits cross-program. Rename every
        # constant global to a content-hash name, making unit
        # IR program-independent. Mutable and external globals
        # keep their names (external definitions live outside
        # this module; renaming them would break linkage), as
        # does the panic symbols table (trimmed per program in
        # _units; its references are rewritten).
        #
        # Item 26 fix: references are collected from the
        # initializer body only, never the definition line as a
        # whole -- the left-hand @name made every constant look
        # self-referential, so no global was ever renamed
        # (0/527 on a hashmap program; safe misses only).
        # Genuine cycles (a constant whose initializer really
        # references itself or a mutually referencing group)
        # are coloured by bounded Weisfeiler-Lehman refinement
        # inside their strongly connected component instead of
        # abandoning renaming for the whole module. Duplicate
        # contents (two @str globals holding "blue") keep
        # distinct names via a deterministic suffix, so the
        # renaming stays injective and pointer identity is
        # preserved; a truncated-hash collision between
        # different contents is likewise suffixed, never merged.
        pending = {name: line for name, line in self.globals.items()
                   if " constant " in line
                   and " = external " not in line
                   and name != "nix.panic.symbols"
                   and re.fullmatch(r"[A-Za-z0-9_.$-]+", name)}
        if not pending:
            return
        bodies = {name: line.split(" =", 1)[1]
                  for name, line in pending.items()}
        edges = {name: [ref for ref in _unquoted_refs(bodies[name])
                        if ref in pending]
                 for name in pending}
        colour = {}
        # Kahn peeling colours the acyclic majority (strings,
        # then the panic sites referencing them) in dependency
        # order; only constants in or downstream of a genuine
        # cycle remain for SCC refinement.
        dependents = {name: [] for name in pending}
        uncoloured_refs = {}
        for name, refs in edges.items():
            distinct = set(refs)
            uncoloured_refs[name] = len(distinct)
            for ref in distinct:
                dependents[ref].append(name)
        queue = [name for name in pending
                 if uncoloured_refs[name] == 0]
        while queue:
            name = queue.pop()
            colour[name] = _colour(bodies[name], colour, pending)
            for dependent in dependents[name]:
                uncoloured_refs[dependent] -= 1
                if uncoloured_refs[dependent] == 0:
                    queue.append(dependent)
        remaining = {name: [ref for ref in edges[name]
                            if ref not in colour]
                     for name in pending if name not in colour}
        for component in reversed(_sccs(remaining)):
            cyclic = len(component) > 1 or \
                component[0] in remaining[component[0]]
            if not cyclic:
                name = component[0]
                colour[name] = _colour(bodies[name], colour, pending)
                continue
            members = set(component)
            local = {name: _colour(bodies[name], colour, pending,
                                   members, None)
                     for name in component}
            for _ in range(min(len(component) + 1, 64)):
                refined = {name: _colour(bodies[name], colour,
                                         pending, members, local)
                           for name in component}
                stable = len(set(refined.values())) == \
                    len(set(local.values()))
                local = refined
                if stable:
                    break
            colour.update(local)
        taken = (set(self.globals) - set(pending)) | \
            set(self.defines) | set(self.declares)
        rename = {}
        by_base = {}
        for name in pending:
            by_base.setdefault(
                "nixdef.g" + colour[name][:32], []).append(name)
        # Natural order (@str99 before @str100) approximates
        # emission order, so duplicate copies receive the same
        # suffix assignment in another program whose numbering
        # is merely offset.
        def natural(name):
            return [(0, int(part)) if part.isdigit() else (1, part)
                    for part in re.split(r"(\d+)", name)]
        for base in sorted(by_base):
            group = by_base[base]
            if len(group) > 1:
                group.sort(key=natural)
            for name in group:
                candidate, suffix = base, 0
                while candidate in taken:
                    suffix += 1
                    candidate = f"{base}.{suffix}"
                taken.add(candidate)
                rename[name] = candidate
        self.globals = {
            rename.get(name, name):
            (f"@{rename[name]} ="
             + _rewrite_refs(bodies[name], rename)
             if name in rename
             else _rewrite_refs(line, rename))
            for name, line in self.globals.items()}
        # Rewrite each define in one pass over its joined body
        # (quoted strings never span lines in driver IR).
        self.defines = {
            name: _rewrite_refs("\n".join(body), rename).split("\n")
            for name, body in self.defines.items()}

    def refs(self, text):
        return set(_REF.findall(text))


def _reachable(mod):
    """Defines/globals reachable from entry roots. The panic
    symbols table is not a reachability edge (it is trimmed to
    the reachable set instead), mirroring dead_strip."""
    roots = [name for name, body in mod.defines.items()
             if name == "main" or name.startswith("nix_rt_")
             or body[0].startswith("define weak ")]
    live_defs, live_globals, stack = set(), set(), list(roots)
    # Mutable globals are always kept: few, and a missed edge
    # would silently split state.
    for name, line in mod.globals.items():
        if " constant " not in line:
            live_globals.add(name)
            stack.extend(mod.refs(line))
    while stack:
        name = stack.pop()
        if name in mod.defines and name not in live_defs:
            live_defs.add(name)
            for ref in mod.refs("\n".join(mod.defines[name])):
                if ref not in live_defs and ref not in live_globals:
                    stack.append(ref)
        elif name in mod.globals and name not in live_globals:
            live_globals.add(name)
            if name == "nix.panic.symbols":
                continue
            for ref in mod.refs(mod.globals[name]):
                if ref not in live_defs and ref not in live_globals:
                    stack.append(ref)
    if "nix.panic.symbols" in live_globals:
        for entry in re.findall(
                r"\{ptr,ptr\} \{ptr @([A-Za-z0-9_.$-]+), "
                r"ptr @([A-Za-z0-9_.$-]+)\}",
                mod.globals["nix.panic.symbols"]):
            if entry[0] in live_defs:
                live_globals.add(entry[1])
    return live_defs, live_globals


def _global_external(line):
    match = _GLOBAL.match(line)
    if not match:
        raise ValueError("unparseable global")
    name, kind, rest = match.group(1), match.group(3), match.group(4)
    if rest.startswith("["):
        typ = rest[:rest.index("]") + 1]
    elif rest.startswith("{"):
        depth = 0
        typ = None
        for at, char in enumerate(rest):
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    typ = rest[:at + 1]
                    break
        if typ is None:
            raise ValueError("unbalanced global type")
    else:
        typ = rest.split()[0]
    return f"{name} = external {kind} {typ}"


def _define_declare(body):
    match = _DEFINE.match(body[0])
    if not match:
        raise ValueError("unparseable define head")
    ret, name, params, attrs = (match.group(2), match.group(3),
                                match.group(4), match.group(5))
    if params.strip():
        kept = []
        for param in params.split(","):
            toks = param.strip().split()
            kept.append(toks[0] if len(toks) > 1 else param.strip())
        params = ",".join(kept)
    return f"declare {ret} @{name}({params})" + \
        (f" {attrs}" if attrs else "")


def _section_name(prefix, name):
    safe = re.sub(r"[^A-Za-z0-9_.$-]", "_", name)
    return f'{prefix}{safe}'


def _normalize(text):
    # SSA/label numbering is a whole-program counter (%p330 in
    # one program, %p276 in another for the same define).
    # Renumber digit-suffixed locals by first appearance so
    # identical defines hash identically across programs.
    rename = {}
    def sub(match):
        name = match.group(1)
        if name not in rename:
            rename[name] = "v%d" % len(rename)
        return "%" + rename[name]
    # Never rename inside quoted strings: inline asm register
    # names (%xmm0) and format strings live there.
    parts = text.split('"')
    for at in range(0, len(parts), 2):
        parts[at] = re.sub(r"%([A-Za-z_][A-Za-z0-9_.]*\d+)"
                           r"(?![A-Za-z0-9_.$-])", sub, parts[at])
    text = '"'.join(parts)
    def label(match):
        name = match.group(1)
        if name not in rename:
            rename[name] = "v%d" % len(rename)
        return rename[name] + ":"
    return re.sub(r"(?m)^([A-Za-z_][A-Za-z0-9_.]*\d+):",
                  label, text)


def _units(mod, live_defs, live_globals):
    """Stream normalized IR in deterministic definition and bucket order."""
    declares = {name: _define_declare(body)
                for name, body in mod.defines.items()}
    symbols_line = mod.globals.get("nix.panic.symbols")
    symbol_entries = []
    if symbols_line and "nix.panic.symbols" in live_globals:
        symbol_entries = [
            entry for entry in re.findall(
                r"\{ptr,ptr\} \{ptr @([A-Za-z0-9_.$-]+), "
                r"ptr @([A-Za-z0-9_.$-]+)\}", symbols_line)
            if entry[0] in live_defs]
    old_count = None
    if symbols_line:
        match = re.search(r"\[(\d+) x \{ptr,ptr\}\]", symbols_line)
        old_count = int(match.group(1)) if match else None

    def header(refs, skip=None, text=""):
        decls = []
        for ref in sorted(refs):
            if ref == skip:
                continue
            if ref in declares and ref in live_defs:
                decls.append(declares[ref])
            elif ref in mod.declares:
                decls.append(mod.declares[ref])
            elif ref in mod.globals and ref in live_globals:
                decls.append(_global_external(mod.globals[ref]))
        wanted, queue = set(), re.findall(
            r"%([A-Za-z_][A-Za-z0-9_.$-]*)",
            text + "\n" + "\n".join(decls))
        while queue:
            name = queue.pop()
            if name in mod.types and name not in wanted:
                wanted.add(name)
                queue.extend(re.findall(
                    r"%([A-Za-z_][A-Za-z0-9_.$-]*)",
                    mod.types[name]))
        return (list(mod.target)
                + [mod.types[name] for name in sorted(wanted)]
                + decls)

    for name in sorted(live_defs):
        body = list(mod.defines[name])
        head = body[0]
        head = re.sub(r"^define (internal |private )", "define ", head)
        if name != "main" and " hidden " not in head:
            head = re.sub(r"^define (weak )?", r"define \1hidden ",
                          head, count=1)
        body[0] = head
        if name == "nix.panic" and old_count is not None:
            body = [re.sub(rf"icmp slt i64 %j, {old_count}\b",
                           f"icmp slt i64 %j, {len(symbol_entries)}",
                           line) for line in body]
        text = "\n".join(body)
        refs = mod.refs(text)
        lines = header(refs, skip=name, text=text)
        yield f"def:{name}", _normalize("\n".join([*lines, text]) + "\n")
    buckets = {}
    for name in sorted(live_globals):
        if " = external " in mod.globals[name]:
            continue  # declared in headers, defined by libc
        if name == "nix.panic.symbols":
            bucket = "symbols"
        elif " constant " not in mod.globals[name]:
            bucket = "mutable"
        else:
            bucket = "g%d" % (int(hashlib.sha256(
                name.encode()).hexdigest()[:8], 16) % _BUCKETS)
        buckets.setdefault(bucket, []).append(name)
    for bucket, names in sorted(buckets.items()):
        definitions, refs = [], set()
        for name in names:
            if name == "nix.panic.symbols":
                inner = ", ".join(
                    "{ptr,ptr} {ptr @%s, ptr @%s}" % entry
                    for entry in symbol_entries)
                line = ("@nix.panic.symbols = hidden constant "
                        f"[{len(symbol_entries)} x {{ptr,ptr}}] "
                        f"[{inner}]")
            else:
                line = re.sub(r"^(@[^ ]+ = )(private |internal )",
                              r"\1hidden ", mod.globals[name])
                if " hidden " not in line.split("=", 1)[1][:20]:
                    line = line.replace(" = ", " = hidden ", 1)
            kind = "rodata" if " constant " in line else "data"
            line += ', section "%s"' % _section_name(
                f".{kind}.nixdef.", name)
            definitions.append(line)
            refs |= mod.refs(line)
        text = "\n".join(definitions)
        lines = header(refs - set(names), text=text)
        yield f"globals:{bucket}", _normalize("\n".join([*lines, text]) + "\n")


def _link(objects, out, root, work, undefined):
    """Native Linux link mirroring bridge.c selection, reduced:
    runtime objects only when the IR declares demand them.
    Threads/async seam programs fall back to the driver: the
    preemption section layout (.text.nixgen + linker script)
    is a whole-program property this path does not reproduce."""
    if undefined & {"nix_parallel", "nix_lock", "nix_unlock",
                    "nix_try_lock", "nix_yield"}:
        return False
    std = root / "std"
    extra, libs = [], []
    if any(name.startswith("nx2_") for name in undefined):
        if not (std / "nx_host.o").is_file():
            return False
        extra.append(str(std / "nx_host.o"))
        libs += ["-lssl", "-lcrypto", "-lsqlite3", "-lz", "-lbz2",
                 "-llzma", "-lbrotlienc", "-lbrotlidec", "-lzstd"]
    elif undefined & {"nx_byte", "nx_kind", "nx_real", "nx_home",
                      "nx_temp", "nx_list", "nx_sha", "nx_file_sha",
                      "nx_clear", "nx_arg", "nx_execute",
                      "nx_execute_in"}:
        if not (std / "host.o").is_file():
            return False
        extra.append(str(std / "host.o"))
        libs.append("-lcrypto")
    staged = work / "product"
    import shutil
    for linker in (["-fuse-ld=lld"] if shutil.which("ld.lld")
                   else []) + [[]]:
        cmd = ["cc", *linker, "-Wl,--as-needed",
               *map(str, objects), *extra,
               "-Wl,--gc-sections", "-s", "-Wl,--build-id=none",
               "-Wl,-z,noseparate-code", *libs, "-lm",
               "-o", str(staged)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0 and staged.is_file():
            break
    else:
        return False
    staged.replace(out)
    return True


def build(driver, ir_object, source, out, cache_dir, backend,
          fingerprint, work, module_count=99):
    """Incremental build; returns stats dict or None to fall back
    to the whole-program driver build. Never raises."""
    try:
        return _build(driver, ir_object, source, out, cache_dir,
                      backend, fingerprint, work, module_count)
    except Exception:
        return None


def _build(driver, ir_object, source, out, cache_dir, backend,
           fingerprint, work, module_count=99):
    if not sys.platform.startswith("linux"):
        return None  # ELF/GNU-linker path; driver elsewhere
    if not Path(ir_object).is_file() or module_count < 4:
        return None  # small closure: driver build is faster
    result = subprocess.run([str(driver), "ir", str(source)],
                            capture_output=True, text=True)
    if result.returncode != 0 or result.stderr:
        return None
    mod = _Module(result.stdout)
    del result  # release the driver stdout before generating unit IR
    live_defs, live_globals = _reachable(mod)
    units = _units(mod, live_defs, live_globals)
    # Preserve the exact cutoff without materializing the whole IR.
    if len(live_defs) < 40:
        from itertools import chain, islice
        prefix = list(islice(units, 40))
        units = chain(prefix, units)
        if len(prefix) < 40:
            return None  # small program: driver build is faster
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tooling.incremental import Store
    store = Store(Path(cache_dir) / "defcache")
    if not store.usable:
        return None
    objects, misses = [], []
    for index, (name, text) in enumerate(units):
        inputs = {"unit": name,
                  "ir": hashlib.sha256(text.encode()).hexdigest(),
                  "triple": "x86_64-unknown-linux-gnu", "opt": 2,
                  "backend": backend, "fingerprint": fingerprint,
                  "v": 1}
        payload = store.get("defobj", inputs)
        obj = work / f"unit{index:04d}.o"
        if payload is not None:
            obj.write_bytes(payload)
        else:
            ll = work / f"unit{index:04d}.ll"
            ll.write_text(text)
            misses.append((ll, obj, inputs))
        objects.append(obj)
    defines_total = len(mod.defines)
    del mod.defines, mod.globals, mod.types
    if misses:
        manifest = work / "batch.txt"
        manifest.write_text("".join(f"{ll}\t{obj}\n"
                                    for ll, obj, _ in misses))
        result = subprocess.run(
            [str(ir_object), "--batch", str(manifest)],
            capture_output=True, text=True)
        if result.returncode != 0:
            return None
        for ll, obj, inputs in misses:
            if not obj.is_file():
                return None
            store.put("defobj", inputs, obj.read_bytes())
    root = Path(driver).resolve().parent
    if not _link(objects, Path(out), root, work,
                 {name for name, line in mod.declares.items()
                  if "extern_weak" not in line}):
        return None
    return {"units": len(objects), "compiled": len(misses),
            "cached": len(objects) - len(misses),
            "defines": len(live_defs),
            "defines_total": defines_total}
