#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native CI prep gate (0.83): the GitHub Actions workflows exist,
cover the documented matrix, pin their actions, keep least-privilege
permissions, and never claim a native Windows/macOS run that has not
happened. Stdlib-only structural checks (no PyYAML dependency, so the
gate runs anywhere `make test` runs); full YAML syntax validation is
done at tranche time and, once enabled, by GitHub itself/actionlint.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0


def check(cond, why=""):
    global checks
    assert cond, why
    checks += 1


workflow = ROOT / ".github/workflows/selfhost.yml"
check(workflow.is_file(), "missing self-hosted CI")
check((ROOT / ".github/dependabot.yml").is_file())
text = workflow.read_text()
setup, release = text.split("\n  publish:\n")
for item in ("ubuntu-24.04", "windows-2022", "macos-15,", "macos-15-intel",
             "linux-x86_64", "windows-x86_64", "macos-arm64", "macos-x86_64",
             "fail-fast: false", "timeout-minutes:", "contents: read",
             "persist-credentials: false", "bootstrap.tag", "gh release download",
             "python3 tests/abi.py --self-hosted", "python3 tests/consolidation.py",
             "bash tools/performance_ci.sh",
             "tools/bootstrap-ci.sh", "tests/phase1_stabilization.py",
             "tools/cross-release.sh", "install.ps1", "install.sh",
             "kit-demo.nx", "desktop/window.nx", "desktop/x11.nx",
             "actions/upload-artifact@", "actions/download-artifact@"):
    check(item in setup, f"build or smoke jobs missing {item}")
for item in ("contents: write", "id-token: write", "attestations: write",
             "continue-on-error: true", "pull_request_target:"):
    check(item not in setup, f"unexpected build privilege or bypass: {item}")
for item in ("github.event_name == 'push'", "startsWith(github.ref, 'refs/tags/v')",
             "needs: [bootstrap, smoke]", "contents: write", "--verify-tag",
             "sha256sum --strict -c SHA256SUMS", "actions/attest-build-provenance@",
             "gh release create", "--prerelease", "--latest=false"):
    check(item in release, f"publish job missing {item}")
check("actions/checkout" not in release, "publish should only use validated artifacts")
for use in re.findall(r"uses:\s*(\S+)", text):
    check(re.search(r"@[0-9a-f]{40}$", use), f"unpinned action {use}")
bootstrap = (ROOT / "tools/bootstrap-ci.sh").read_text()
check(bootstrap.index("sha256sum --check") < bootstrap.index("make upgrade"))
check("tests/item9_bounds.py" in bootstrap)
check("src/nix.c" not in (ROOT / "tools/cross-release.sh").read_text())
print(f"ci: {checks} PASS")
