#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Agent tooling verbs (queue item 8): `nx guide|map|show`.

Byte-capped, offline, deterministic views over the existing
search index (docs/reference/search-index.json, schema
nix-search-index/1) and the std import graph. Blood-inspired
agent-first surface, rewritten in Nox style; no new syntax.

  nx guide [topic]     Short offline cards: syntax essentials,
                       commands, cache behaviour, where to look.
  nx map [module]      Module tree with import deps and public
                       declaration counts; one module in detail.
  nx show NAME         Signature/docs pointer/callers for a
                       declaration name (exact, then substring).

Output is capped (default 8192 bytes, --max-bytes N) so an
agent can budget context; truncation is labelled. Drift is
tested in tests/incremental.py against the shipped index.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "docs" / "reference" / "search-index.json"
DEFAULT_CAP = 8192

CARDS = {
    "syntax": (
        "Nox syntax essentials: keyword is `function`, top-level "
        "statements run with no main() required, `fn main()` is "
        "rejected. Checked arithmetic traps (panic exit 101), "
        "no null, must-use Result, ownership/move + defer LIFO "
        "cleanup exactly once, Send/Sync auto-derived. Imports: "
        'import "std/hashmap.nx"; or import "std:nx/json" '
        "shaped specs per LANGUAGE.md."),
    "commands": (
        "nx check|build|test|run (project), nx compile build|obj|"
        "lib|asm (content-hash cached direct build), nx fmt|lint|"
        "vet|doc|lsp, nx guide|map|show. make test is the "
        "authoritative gate; make test-cached / test-affected "
        "are labelled helpers."),
    "cache": (
        "Incremental caches (item 8): nx compile artifact cache "
        "~/.cache/nix-compile; nx check/test verdict cache "
        "~/.cache/nix-incremental (HMAC-sealed, failures never "
        "cached, --no-cache/--rebuild/--cache-dir escapes, "
        "nx test --changed FILES selects reaching tests). A hit "
        "requires byte-identical tracked inputs."),
    "find": (
        "Find APIs: nx show NAME (signature + callers), nx map "
        "[std/module.nx] (deps + declarations), "
        "docs/reference/search-index.json (nix-search-index/1), "
        "STRUCTURE.md, BLOOD-MATRIX.md for adopted/rejected "
        "Blood features with queue mapping."),
}


def load_index():
    data = json.loads(INDEX.read_text())
    return [e for e in data["entries"]
            if e.get("visibility") == "public"]


def cap(text, limit):
    encoded = text.encode()
    if len(encoded) <= limit:
        return text
    return encoded[:limit].decode(errors="ignore") + \
        f"\n[truncated at {limit} bytes]\n"


def guide(topic):
    if topic:
        if topic not in CARDS:
            return (f"unknown topic {topic!r}; topics: "
                    + ", ".join(sorted(CARDS)) + "\n"), 2
        return f"# {topic}\n{CARDS[topic]}\n", 0
    return "".join(f"# {name}\n{text}\n\n"
                   for name, text in sorted(CARDS.items())), 0


def _imports(module):
    path = ROOT / module
    if not path.is_file():
        return []
    specs = re.findall(r'import\s+"([^"]+)"',
                       path.read_text(errors="replace"))
    deps = []
    for spec in specs:
        if spec.startswith("std:"):
            deps.append("std/" + spec[4:] + ".nx")
        elif spec.endswith(".nx") and ":" not in spec:
            child = Path(module).parent / spec
            deps.append(child.as_posix())
    return sorted(set(deps))


def map_view(module):
    entries = load_index()
    by_module = {}
    for entry in entries:
        by_module.setdefault(entry["module"], []).append(entry)
    if module:
        if module not in by_module and not (ROOT / module).is_file():
            return f"unknown module {module}\n", 2
        lines = [f"# {module}",
                 "deps: " + (", ".join(_imports(module))
                             or "none"),
                 f"public declarations: "
                 f"{len(by_module.get(module, []))}"]
        for entry in by_module.get(module, [])[:60]:
            lines.append(f"  {entry['kind']} {entry['name']}"
                         f"  {entry.get('signature', '')}")
        return "\n".join(lines) + "\n", 0
    lines = [f"# std map: {len(by_module)} modules, "
             f"{len(entries)} public declarations"]
    for name in sorted(by_module):
        deps = _imports(name)
        lines.append(f"{name} decls={len(by_module[name])} "
                     f"deps={len(deps)}")
    return "\n".join(lines) + "\n", 0


def show(name):
    entries = load_index()
    exact = [e for e in entries if e["name"] == name]
    matches = exact or [e for e in entries
                        if name.lower() in e["name"].lower()]
    if not matches:
        return f"no declaration matching {name!r}\n", 1
    lines = []
    for entry in matches[:20]:
        lines.append(
            f"{entry['kind']} {entry['name']} "
            f"[{entry['module']}] {entry.get('signature', '')} "
            f"docs=docs/reference/{entry.get('page', '')}")
    if exact:
        callers = []
        pattern = re.compile(r"\b" + re.escape(name) + r"\b")
        for base in ("std", "bootstrap", "examples", "projects"):
            for path in sorted((ROOT / base).rglob("*.nx")):
                if pattern.search(
                        path.read_text(errors="replace")):
                    callers.append(
                        path.relative_to(ROOT).as_posix())
        lines.append("callers: " + (", ".join(callers[:30])
                                    or "none found"))
    return "\n".join(lines) + "\n", 0


def main(argv):
    limit = DEFAULT_CAP
    args = []
    i = 0
    while i < len(argv):
        if argv[i] == "--max-bytes" and i + 1 < len(argv):
            i += 1
            try:
                limit = max(256, int(argv[i]))
            except ValueError:
                print("nx guide/map/show: bad --max-bytes",
                      file=sys.stderr)
                return 2
        else:
            args.append(argv[i])
        i += 1
    if not args or args[0] not in ("guide", "map", "show"):
        print("usage: nx guide [topic] | nx map [module] | "
              "nx show NAME [--max-bytes N]", file=sys.stderr)
        return 2
    verb, rest = args[0], args[1:]
    if verb == "guide":
        text, rc = guide(rest[0] if rest else None)
    elif verb == "map":
        text, rc = map_view(rest[0] if rest else None)
    else:
        if not rest:
            print("usage: nx show NAME", file=sys.stderr)
            return 2
        text, rc = show(rest[0])
    sys.stdout.write(cap(text, limit))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
