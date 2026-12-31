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


ci_path = ROOT / ".github" / "workflows" / "ci.yml"
rel_path = ROOT / ".github" / "workflows" / "release.yml"
dep_path = ROOT / ".github" / "dependabot.yml"
for path in (ci_path, rel_path, dep_path):
    check(path.is_file() and path.stat().st_size > 200,
          f"missing/short {path.relative_to(ROOT)}")
ci = ci_path.read_text()
rel = rel_path.read_text()

# Matrix: all three OSes x both documented LLVM versions.
for needle in ("ubuntu-24.04", "windows-2022", "macos-14",
               'llvm: ["19.1", "17"]', "fail-fast: false"):
    check(needle in ci, f"ci.yml missing {needle}")
check(ci.count('llvm: ["19.1", "17"]') == 3,
      "ci.yml must run the LLVM matrix on all three OS jobs")

# Gate commands and honest labelling.
for needle in ("make test", "make selfhost-check",
               "continue-on-error: true", "native smoke owed",
               "install.ps1", "actions/cache@", "upload-artifact@",
               "SHA256SUMS", "timeout-minutes:", "cancel-in-progress: true"):
    check(needle in ci, f"ci.yml missing {needle}")
check("contents: read" in ci, "ci.yml must be read-only")
check("contents: write" not in ci, "ci.yml must not write")

# Release: tag trigger, reproducible zip, checksums, draft,
# signing placeholder that requires owner secrets.
for needle in ('tags:', '"v*"', "release.py", "sha256sum -c",
               "--draft", "RELEASE_SIGNING_KEY", "UNSIGNED",
               "contents: write", "SOURCE_DATE_EPOCH"):
    check(needle in rel, f"release.yml missing {needle}")

# Every action is version-pinned (no floating @main/@master).
for name, text in (("ci.yml", ci), ("release.yml", rel)):
    uses = re.findall(r"uses:\s*(\S+)", text)
    check(len(uses) >= 3, f"{name} has too few action steps")
    for use in uses:
        check(re.search(r"@(v\d+(\.\d+){0,2}|[0-9a-f]{40})$", use) is not None,
              f"{name} unpinned action {use}")

# Badge placeholders must not fake a live repository.
readme = (ROOT / "README.md").read_text()
check("add real CI/release badges only after the first" in readme,
      "README must state no live badges yet (item27 rewrite)")
check(not re.search(r"actions/workflows/ci\.yml/badge\.svg\)\]\("
                    r"https://github\.com/(?!OWNER/REPO)", readme),
      "README badge claims a live repo that does not exist yet")

# Enable steps are documented for the owner.
contrib = (ROOT / "CONTRIBUTING.md").read_text()
for needle in ("Enable GitHub Actions", "branch protection",
               "RELEASE_SIGNING_KEY", "first run"):
    check(needle.lower() in contrib.lower(),
          f"CONTRIBUTING.md missing enable step: {needle}")

print(f"ci: {checks} PASS")
