#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build constraints (0.98): Go `//go:build` parity in Nox shape.

A source file may carry, in its leading comment block (before any
code, followed by a blank line like Go):

    //nix:build linux && amd64
    //nix:build (windows || darwin) && !race
    // +build linux,amd64 darwin        (legacy: space=AND, comma=OR)

Multiple //nix:build lines are ANDed. Filename suffixes constrain
too, as in Go: `name_linux.nx`, `name_amd64.nx`,
`name_windows_amd64.nx`, `name_unix.nx` (last one or two
underscore-separated components when they name a known GOOS/GOARCH).

Tag set for a target: the GOOS (linux/windows/darwin), GOARCH
(amd64/arm64/arm/riscv64), `unix` on linux/darwin, the compiler
release tag (`nix0_98`, and every earlier `nix0_NN` back to the
supported window, like Go's go1.x tags), plus user `--tags`.
Unknown tags are simply unsatisfied (Go semantics), never errors;
malformed expressions are errors with file:line.
"""
import re

# Driver target -> (GOOS, GOARCH)
TARGET_TAGS = {
    "x86_64": ("linux", "amd64"),
    "aarch64": ("linux", "arm64"),
    "armv7": ("linux", "arm"),
    "riscv64": ("linux", "riscv64"),
    "windows": ("windows", "amd64"),
    "macos": ("darwin", "amd64"),
    "macos-arm64": ("darwin", "arm64"),
    # Item 16: WASI preview1 command module (Go wasip1/wasm tags).
    "wasm32": ("wasip1", "wasm"),
}
GOOS = {"linux", "windows", "darwin", "freebsd", "netbsd", "openbsd",
        "android", "ios", "js", "wasip1", "plan9", "solaris", "aix"}
GOARCH = {"amd64", "arm64", "arm", "riscv64", "386", "wasm",
          "ppc64", "ppc64le", "s390x", "mips", "mipsle", "loong64"}
# Targets nx build --all-targets cross-builds. wasm32 is a
# valid --target but deliberately not in --all-targets yet:
# host-seam programs cannot link for WASI, so sweeping it into
# every project's all-targets build would break them.
ALL_TARGETS = ("x86_64", "aarch64", "armv7", "riscv64",
               "windows", "macos", "macos-arm64")


class TagError(ValueError):
    pass


def tag_set(target="x86_64", extra=(), version="0.111.0"):
    if target not in TARGET_TAGS:
        raise TagError(f"unknown target {target!r}; expected one of "
                       f"{','.join(TARGET_TAGS)}")
    goos, goarch = TARGET_TAGS[target]
    tags = {goos, goarch, target}
    if goos in ("linux", "darwin"):
        tags.add("unix")
    if goos == "darwin":
        tags.add("macos")
    # Release tags: nix0_98 and every earlier minor in the
    # supported upgrade window (0.48+), like Go's go1.x tags.
    m = re.fullmatch(r"(\d+)\.(\d+)\.\d+", version)
    if m:
        major, minor = int(m.group(1)), int(m.group(2))
        for earlier in range(48, minor + 1):
            tags.add(f"nix{major}_{earlier}")
    for tag in extra:
        tag = tag.strip()
        if tag:
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", tag):
                raise TagError(f"invalid build tag {tag!r}")
            tags.add(tag)
    return tags


_TOKEN = re.compile(r"\s*(?:(&&|\|\||!|\(|\))|([A-Za-z0-9_.-]+))")


def _parse(expr, where):
    """Parse a //nix:build expression to an AST (nested tuples)."""
    tokens = []
    pos = 0
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m or m.end() == pos:
            raise TagError(f"{where}: invalid build constraint "
                           f"{expr!r} at column {pos + 1}")
        tokens.append(m.group(1) or m.group(2))
        pos = m.end()
    if not tokens:
        raise TagError(f"{where}: empty build constraint")
    index = 0

    def peek():
        return tokens[index] if index < len(tokens) else None

    def parse_or():
        nonlocal index
        node = parse_and()
        while peek() == "||":
            index += 1
            node = ("or", node, parse_and())
        return node

    def parse_and():
        nonlocal index
        node = parse_unary()
        while peek() == "&&":
            index += 1
            node = ("and", node, parse_unary())
        return node

    def parse_unary():
        nonlocal index
        tok = peek()
        if tok == "!":
            index += 1
            return ("not", parse_unary())
        if tok == "(":
            index += 1
            node = parse_or()
            if peek() != ")":
                raise TagError(f"{where}: missing ) in build "
                               f"constraint {expr!r}")
            index += 1
            return node
        if tok is None or tok in ("&&", "||", ")"):
            raise TagError(f"{where}: expected tag in build "
                           f"constraint {expr!r}")
        index += 1
        return ("tag", tok)

    node = parse_or()
    if index != len(tokens):
        raise TagError(f"{where}: trailing tokens in build "
                       f"constraint {expr!r} (use && / ||)")
    return node


def _eval(node, tags):
    kind = node[0]
    if kind == "tag":
        return node[1] in tags
    if kind == "not":
        return not _eval(node[1], tags)
    if kind == "and":
        return _eval(node[1], tags) and _eval(node[2], tags)
    return _eval(node[1], tags) or _eval(node[2], tags)


def _legacy(expr, where):
    """Legacy `// +build a,b c` -> (a||b) && c."""
    groups = expr.split()
    if not groups:
        raise TagError(f"{where}: empty +build line")
    nodes = []
    for group in groups:
        alts = [("not", ("tag", t[1:])) if t.startswith("!")
                else ("tag", t) for t in group.split(",") if t]
        if not alts:
            raise TagError(f"{where}: empty +build group {group!r}")
        node = alts[0]
        for alt in alts[1:]:
            node = ("or", node, alt)
        nodes.append(node)
    node = nodes[0]
    for other in nodes[1:]:
        node = ("and", node, other)
    return node


def file_constraints(text, path="<input>"):
    """Constraint ASTs from the leading comment block, or []."""
    nodes = []
    lines = text.split("\n")
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("//nix:build"):
            rest = stripped[len("//nix:build"):]
            if rest and not rest[0].isspace():
                continue  # //nix:buildfoo is an ordinary comment
            nodes.append(_parse(rest.strip(),
                                f"{path}:{lineno}"))
            # Go requires a blank line after the constraint block;
            # enforce it when the next line is code.
            nxt = lines[lineno] if lineno < len(lines) else ""
            if nxt.strip() and not nxt.strip().startswith("//"):
                raise TagError(
                    f"{path}:{lineno}: //nix:build line must be "
                    f"followed by a blank line")
        elif stripped.startswith("// +build"):
            rest = stripped[len("// +build"):]
            if rest and not rest[0].isspace():
                continue
            nodes.append(_legacy(rest.strip(), f"{path}:{lineno}"))
        elif stripped == "" or stripped.startswith("//"):
            continue
        else:
            break  # first code line ends the leading block
    return nodes


def filename_constraints(name):
    """GOOS/GOARCH suffix constraints from a file name, or []."""
    stem = name[:-3] if name.endswith(".nx") else name
    parts = stem.split("_")
    nodes = []
    # name_<goos>_<goarch>.nx, name_<goos>.nx, name_<goarch>.nx,
    # name_unix.nx (Go's special unix suffix).
    if len(parts) >= 3 and parts[-2] in GOOS and parts[-1] in GOARCH:
        nodes = [("tag", parts[-2]), ("tag", parts[-1])]
    elif len(parts) >= 2 and (parts[-1] in GOOS
                              or parts[-1] in GOARCH
                              or parts[-1] == "unix"):
        nodes = [("tag", parts[-1])]
    return nodes


def satisfied(text, name, tags):
    """True when every constraint on this file holds for tags."""
    for node in file_constraints(text, name):
        if not _eval(node, tags):
            return False
    for node in filename_constraints(name.rsplit("/", 1)[-1]):
        if not _eval(node, tags):
            return False
    return True


def explain(text, name, tags):
    """Human-readable constraint summary for `nx build --tags` logs."""
    found = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("//nix:build", "// +build")):
            found.append(stripped)
        elif stripped and not stripped.startswith("//"):
            break
    suffix = [node[1] for node in
              filename_constraints(name.rsplit("/", 1)[-1])]
    if suffix:
        found.append("filename:" + "+".join(suffix))
    return "; ".join(found)
