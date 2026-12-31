"""Structure guards (0.85): file-size cap and root layout.

Every shipped source file (not docs/markdown) stays under
1,200 lines; the tree root holds only the documented entry
points; split facades exist. Aggregated checks so the count
is stable as files are added.

Standardization tranche A adds the STRUCTURE.md contract:
documented top-level directories exist, the std module count
(306 = 163 + 94 nx + 21 web + 28 nui) equals the generated
docs/reference api page count, and source-file naming in
std/, tools/ and tests/ is snake_case with enumerated
exceptions only.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0

def check(cond, why=""):
    global checks
    assert cond, why
    checks += 1

oversize = []
for pat in ("**/*.nx", "**/*.py", "**/*.c", "**/*.h", "**/*.inc"):
    for path in ROOT.glob(pat):
        if "__pycache__" in path.parts:
            continue
        n = len(path.read_text(errors="replace").splitlines())
        if n >= 1200:
            oversize.append(f"{path.relative_to(ROOT)}:{n}")
check(not oversize, f"source files >=1200 lines: {oversize}")

root_nx = sorted(p.name for p in ROOT.glob("*.nx"))
check(root_nx == ["atomic_workers.nx", "collections_demo.nx",
                  "compiler.nx", "endian_demo.nx",
                  "features_demo.nx", "freestanding.nx",
                  "nxir.nx", "parse_demo.nx",
                  "project_imports.nx", "project_interface.nx",
                  "project_metadata.nx", "project_native.nx",
                  "project_package.nx", "project_units.nx",
                  "threads_demo.nx", "utilities_demo.nx"],
      f"root .nx entry points drifted: {root_nx}")

for rel in ("std/web/http2_types.nx", "std/web/http2_connection.nx",
            "std/web/http2_client.nx", "std/web/http2_frames.nx", "tools/tooling/lex.py",
            "tools/tooling/format.py", "tools/tooling/lint.py",
            "tools/tooling/doc.py", "tools/tooling/lsp_analysis.py",
            "tools/tooling/lsp_server.py", "src/emit_state.h",
            "src/emit_value.h", "src/emit_stmt.h",
            "src/emit_module.h", "std/nx_host/common.inc",
            "project_package.nx",
            "collections_demo.nx"):
    check((ROOT / rel).is_file(), f"missing {rel}")

# ------------------------------------------------- STRUCTURE.md contract
check((ROOT / "STRUCTURE.md").is_file(), "STRUCTURE.md missing")

for rel in ("bootstrap", "src", "std", "std/nx", "std/web",
            "std/nui", "std/host", "std/nx_host", "tools",
            "tools/tooling", "tests", "examples", "formal",
            "formal/rocq", "docs", "docs/handbook",
            "docs/developer", "docs/reference", "website",
            "projects", "embedded", "baremetal", "libc",
            "editors/vscode", "assets", "evidence", ".github"):
    check((ROOT / rel).is_dir(), f"documented directory missing: {rel}")

std_counts = {
    "std": len(list((ROOT / "std").glob("*.nx"))),
    "std/nx": len(list((ROOT / "std/nx").glob("*.nx"))),
    "std/web": len(list((ROOT / "std/web").glob("*.nx"))),
    "std/nui": len(list((ROOT / "std/nui").glob("*.nx"))),
}
check(std_counts == {"std": 163, "std/nx": 94, "std/web": 21,
                     "std/nui": 28},
      f"std module breakdown drifted: {std_counts} "
      "(update STRUCTURE.md and regenerate docs/reference)")
std_total = sum(std_counts.values())
check(std_total == 306, f"std module count {std_total} != 306")
check(len(list((ROOT / "std").rglob("*.nx"))) == std_total,
      "std .nx files outside the four documented directories")
api_pages = len(list((ROOT / "docs/reference").glob("api-std-*.md")))
check(api_pages == std_total,
      f"docs/reference api pages {api_pages} != std modules "
      f"{std_total}; run tools/gen_reference.py")

# Naming: snake_case source files in std/, tools/, tests/, with
# exactly the exceptions enumerated in STRUCTURE.md. A new
# exception must be listed here explicitly; renaming an existing
# public module to satisfy this is forbidden (compat alias rule).
NAMING_EXCEPTIONS = {
    "tools/tooling/__init__.py",
    "tools/c2nix_pkg/__init__.py",
    "tests/adversarial_corpus/borrow-mut-loop-view.nx",
    "tests/adversarial_corpus/expose-one-arm-read.nx",
    "tests/adversarial_corpus/p01-loop-exposure.nx",
    "tests/adversarial_corpus/scoped-view-join.nx",
    "tests/adversarial_corpus/shorten-one-arm.nx",
}
SNAKE = re.compile(r"^[a-z][a-z0-9_]*\.(nx|py|c|h|inc)$")
bad_names = []
seen_exceptions = set()
for base in ("std", "tools", "tests"):
    for path in (ROOT / base).rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        if path.suffix not in (".nx", ".py", ".c", ".h", ".inc"):
            continue
        rel = str(path.relative_to(ROOT))
        if rel in NAMING_EXCEPTIONS:
            seen_exceptions.add(rel)
        elif not SNAKE.match(path.name):
            bad_names.append(rel)
check(not bad_names,
      f"non-snake_case source files in std/tools/tests: {bad_names}")
check(seen_exceptions == NAMING_EXCEPTIONS,
      f"naming exception list stale: "
      f"{sorted(NAMING_EXCEPTIONS - seen_exceptions)}")

print(checks, "structure checks passed")
