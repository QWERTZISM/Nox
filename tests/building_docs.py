#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""BUILDING.md + README quickstart gate (0.109).

The owner hit this friction building the 0.102 zip: plain `make`
only builds the C seed `nixc`, there was no `nxc-self`/`app.nx`
guidance, `std/host.o` was missing, and `ld.lld` read as a DLL
error. This gate keeps the documented chain exact: BUILDING.md
exists, the README quickstart sits above the release history,
both name the verified command chain and expected outputs, and
the Makefile still provides every target the docs tell users to
run. The literal extraction smoke (unzip, follow BUILDING.md)
is run per release and recorded in the tranche report.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0


def check(cond, why=""):
    global checks
    assert cond, why
    checks += 1


building = (ROOT / "BUILDING.md").read_text()
readme = (ROOT / "README.md").read_text()
makefile = (ROOT / "Makefile").read_text()
version = re.search(r'VERSION = "([^"]+)"',
                    (ROOT / "nx").read_text()).group(1)

# BUILDING.md names the exact verified chain and outputs.
for needle in [
        f"# Building Nox Bootstrap {version} from source",
        "source only",
        "make nxc-self std/host.o std/nx_host.o nx-tools",
        f"Nox driver {version} (LLVM 19.1.1)",
        'print("hello from Nox");',
        "./nxc-self build app.nx -o app",
        "hello from Nox",
        "./nxc-self build collections_demo.nx -o demo",
        "42\n-1\n42\n42",
        "make selfhost-check",
        "Stage 2 and 3 compiler objects are byte-identical. "
        "Stage 3 sample passed.",
        "make upgrade",
        "LLVM 19.1 or 17",
        "20.1 is the\n  measured fallback",
        "LLVM_VERSION=19.1",
        # Troubleshooting for the exact failures the owner hit.
        "plain `make` builds only the first Makefile target",
        "std/host.o: No such file or directory",
        "make std/host.o std/nx_host.o",
        "`ld.lld` is the LLVM linker",
        "not a Windows DLL",
        "sudo apt install clang lld",
        "NIX_CLANG",
        "NIX_LLD",
        "is not stable/1.0 yet",
]:
    check(needle in building, f"BUILDING.md missing {needle!r}")

# Every target the docs tell users to run exists in the Makefile.
for target in ["nxc-self", "std/host.o", "std/nx_host.o",
               "nx-tools", "selfhost-check", "upgrade", "test"]:
    check(re.search(rf"^{re.escape(target)}:", makefile, re.M),
          f"Makefile missing documented target {target}")
# Plain `make` really does build only the seed first: nixc is the
# first target, which BUILDING.md explains instead of hiding.
first = re.search(r"^([A-Za-z0-9_./-]+):", makefile, re.M)
check(first is not None and first.group(1) == "nixc",
      "first Makefile target is not nixc; BUILDING.md is stale")

# README quickstart is at the top, above the release history,
# and points at BUILDING.md for the full chain.
quick = readme.find("## Quickstart")
history = readme.find("## Formal verification compiler tranche")
check(quick != -1, "README missing Quickstart")
check(history == -1 or quick < history,
      "README Quickstart is below the release history")
for needle in [
        "make nxc-self std/host.o std/nx_host.o nx-tools",
        "./nxc-self --version",
        'print("hello from Nox");',
        "./nxc-self build app.nx -o app && ./app",
        "make selfhost-check",
        "[BUILDING.md](BUILDING.md)",
        "Plain `make` builds only the C seed",
        f"Version {version}",
]:
    check(needle in readme, f"README missing {needle!r}")

print(f"building_docs: {checks} PASS")
