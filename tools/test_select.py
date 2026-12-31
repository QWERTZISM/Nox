#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reaching-test selection + verdict cache for the Python
suites (queue item 8, Blood-inspired, rewritten in Nox style).

`make test` remains the authoritative gate. This helper adds
two labelled modes:

  test-cached    Verdict cache on identical global inputs.
                 A suite invocation (argv included) is skipped
                 only when the whole tracked tree, every driver
                 binary, the Python/platform identity, the
                 environment digest and the optional-tool
                 fingerprint are byte-identical to a previous
                 PASS. Any change invalidates everything; the
                 value is resume/rerun, not incremental savings.
                 Failures are never cached.

  test-affected  Conservative changed-path selection
                 (heuristic, opt-in, never the gate). Suites
                 are selected when a changed file reaches them
                 through literal tree paths with std import
                 closures expanded, when they read the whole
                 tree (glob suites), or when reach is unknown
                 (no literal entry). Toolchain changes
                 (bootstrap/, src/, tools/, nx, Makefile,
                 std seam objects) select everything, because
                 suites reach them through the driver binaries.

Both modes assume deterministic suites for cached PASS
replay (the standard memoised-test assumption); --no-cache
and plain `make test` are the escapes. Cache entries are
HMAC-sealed via tooling.incremental.Store, so corruption or
forgery is rejected and the suite reruns.

Usage:
  python3 tools/test_select.py [--no-cache] [--cache-dir DIR]
                               [--list] [--keep-going]
                               [--changed FILE ...]
With no --changed, every invocation runs or replays.
Prerequisite binaries are built first via make (content
hashes are taken after the build, so a deterministic rebuild
still hits). No network.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tooling.incremental import Store, canonical_key  # noqa: E402

PREREQS = ["nixc", "ir-object", "nxc", "nxc-hybrid", "nxc-self",
           "standalone", "std/host.o", "std/nx_host.o",
           "nx-registry", "nx-native", "nx-pkg", "nx-imports"]
BINARIES = ["nixc", "nxc", "nxc-hybrid", "nxc-self", "nxir",
            "ir-object", "nx-native", "nx-pkg", "nx-imports",
            "nx-registry", "nx", "std/host.o", "std/nx_host.o",
            "std/threads.o", "std/audit.o"]
TOOLS = ["cc", "clang", "ld", "ar", "nm", "objdump", "readelf",
         "openssl", "qemu-x86_64", "wine", "coqc", "gdb"]
EXCLUDE_DIRS = {".git", "__pycache__", "build", "dist",
                "evidence", ".probe", ".wine-prefix"}
EXCLUDE_SUFFIXES = (".o", ".elf", ".a", ".pyc", ".cache",
                    ".units", ".vo", ".vos", ".vok", ".glob",
                    ".aux")


def invocations():
    """[(argv...)] in Makefile order for test-projects,
    test-std and test bodies: `python3 tests/x.py [args]`."""
    by_section = {"test-projects": [], "test-std": [],
                  "test": []}
    section = None
    for line in (ROOT / "Makefile").read_text().splitlines():
        match = re.match(r"^(test|test-projects|test-std):", line)
        if match:
            section = match.group(1)
            continue
        if line and not line[0].isspace() and ":" in line:
            section = None
        if section and line.startswith("\tpython3 tests/"):
            by_section[section].append(
                line.strip().split()[1:])
    # `make test` runs prerequisites first: projects, std,
    # then the test body, whatever the file order.
    return (by_section["test-projects"] + by_section["test-std"]
            + by_section["test"])


def tracked_files():
    files = []
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if rel.parts[:2] == ("libc", "cache"):
            continue
        if not path.is_file() or path.is_symlink():
            continue
        if rel.name.endswith(EXCLUDE_SUFFIXES):
            continue
        if len(rel.parts) == 1 and os.access(path, os.X_OK) \
                and rel.name not in ("nx", "release.py"):
            continue
        files.append(rel)
    return files


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def global_inputs():
    tree = {rel.as_posix(): _hash(ROOT / rel)
            for rel in tracked_files()}
    binaries = {}
    for name in BINARIES:
        path = ROOT / name
        binaries[name] = _hash(path) if path.is_file() else None
    tools = {name: shutil.which(name) for name in TOOLS}
    env = sorted((k, v) for k, v in os.environ.items()
                 if k not in ("PWD", "OLDPWD", "SHLVL", "_",
                              "NIX_INCREMENTAL_CACHE_DIR",
                              "NIX_CACHE_KEY_FILE"))
    return {
        "tree": hashlib.sha256(json.dumps(
            tree, sort_keys=True).encode()).hexdigest(),
        "tree_files": len(tree),
        "binaries": binaries,
        "python": sys.version,
        "platform": sys.platform,
        "tools": tools,
        "env": hashlib.sha256(
            json.dumps(env).encode()).hexdigest(),
    }


# --- changed-path selection (heuristic, conservative) -----------

_IMPORT_RE = re.compile(r'import\s+"([^"]+)"')
_STD_LITERAL_RE = re.compile(r'std/([A-Za-z0-9_/]+\.nx)')
_STD_SPEC_RE = re.compile(r'std:([A-Za-z0-9_/]+)')
_PATH_LITERAL_RE = re.compile(
    r'((?:examples|projects|docs|formal|tests|std|bootstrap|'
    r'src|tools)/[A-Za-z0-9_./-]+)')


def _std_closure(entry):
    """Logical std paths reachable from std/<entry>."""
    seen, stack = set(), [entry]
    while stack:
        logical = stack.pop()
        if logical in seen:
            continue
        seen.add(logical)
        path = ROOT / "std" / logical
        if not path.is_file():
            continue
        for spec in _IMPORT_RE.findall(
                path.read_text(errors="replace")):
            if spec.startswith("std:"):
                stack.append(spec[4:] + ".nx")
            elif spec.endswith(".nx") and ":" not in spec:
                child = os.path.normpath(os.path.join(
                    os.path.dirname(logical), spec))
                if not child.startswith(".."):
                    stack.append(child)
    return {"std/" + name for name in seen}


def suite_profile(argv):
    """(literal paths, std reach, whole-tree flag) for a suite."""
    source = (ROOT / argv[0]).read_text(errors="replace")
    literals = set(_PATH_LITERAL_RE.findall(source))
    reach = set()
    for entry in _STD_LITERAL_RE.findall(source):
        reach |= _std_closure(entry)
    for spec in _STD_SPEC_RE.findall(source):
        reach |= _std_closure(spec + ".nx")
    whole_tree = bool(re.search(
        r'rglob\(|glob\(\s*["\']\*\*|ROOT\.glob', source))
    return literals, reach, whole_tree


def select(invocations_list, changed):
    """Conservative selection: unknown reach always runs."""
    changed = {c.lstrip("./") for c in changed}
    toolchain = any(
        c in ("nx", "Makefile", "release.py")
        or c.startswith(("bootstrap/", "src/", "tools/"))
        or (c.startswith("std/") and not c.endswith(".nx"))
        for c in changed)
    if toolchain:
        return list(invocations_list), []
    selected, skipped = [], []
    for argv in invocations_list:
        literals, reach, whole_tree = suite_profile(argv)
        hit = whole_tree or not literals and not reach
        hit = hit or bool(reach & changed)
        hit = hit or any(
            lit == c or lit.startswith(c.rstrip("/") + "/")
            or c.startswith(lit.rstrip("/") + "/")
            for lit in literals for c in changed)
        hit = hit or argv[0] in changed
        (selected if hit else skipped).append(argv)
    return selected, skipped


def main(argv):
    changed, cache_dir, no_cache = [], None, False
    list_only = keep_going = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--changed":
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                changed.extend(argv[i].split(","))
                i += 1
            continue
        if arg == "--cache-dir" and i + 1 < len(argv):
            i += 1
            cache_dir = argv[i]
        elif arg == "--no-cache":
            no_cache = True
        elif arg == "--list":
            list_only = True
        elif arg == "--keep-going":
            keep_going = True
        elif arg in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            print(f"test_select: unknown argument {arg}",
                  file=sys.stderr)
            return 2
        i += 1
    all_invocations = invocations()
    if changed:
        selected, skipped = select(all_invocations, changed)
    else:
        selected, skipped = all_invocations, []
    print(f"test_select: {len(selected)} selected, "
          f"{len(skipped)} skipped (unaffected) of "
          f"{len(all_invocations)} invocations")
    if list_only:
        for argv_ in selected:
            print("run", " ".join(argv_))
        for argv_ in skipped:
            print("skip", " ".join(argv_))
        return 0
    build = subprocess.run(["make", *PREREQS], cwd=ROOT)
    if build.returncode:
        return build.returncode
    store = None
    if not no_cache:
        store = Store(Path(cache_dir or os.environ.get(
            "NIX_INCREMENTAL_CACHE_DIR")
            or Path.home() / ".cache" / "nix-incremental"))
        if not store.usable:
            store = None
    inputs_global = global_inputs() if store else None
    ran = cached = failed = 0
    for argv_ in selected:
        label = " ".join(argv_)
        inputs = None
        if store:
            inputs = {"argv": argv_, "global": inputs_global}
            hit = store.get("suite", inputs)
            if hit is not None:
                try:
                    output = json.loads(hit)["output"]
                except (ValueError, KeyError, TypeError):
                    output = None
                if output is not None:
                    sys.stdout.write(output)
                    print(f"cached {label}")
                    cached += 1
                    continue
        proc = subprocess.run([sys.executable, *argv_], cwd=ROOT,
                              capture_output=True, text=True)
        sys.stdout.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        ran += 1
        if proc.returncode:
            failed += 1
            print(f"FAIL {label} (exit {proc.returncode})")
            if not keep_going:
                break
        elif store:
            output = proc.stdout + proc.stderr
            if len(output) <= 1048576:
                store.put("suite", inputs, json.dumps(
                    {"output": output}).encode())
    print(f"test_select: ran {ran}, cached {cached}, "
          f"skipped {len(skipped)}, failed {failed}")
    return int(failed != 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
