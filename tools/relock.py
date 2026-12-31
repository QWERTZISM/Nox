#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Regenerate every shipped nix.lock (0.74 hardening).

Lock files embed locked_by=<version>, so a version bump stales all
shipped locks even when dependencies are unchanged; previously
regeneration was manual per directory and the stale lock surfaced
mid-gate in tests/release.py. Run `make relock` (or this script)
after every version bump, before the gate suite. Also updates
compiler = "^X.Y.Z" pins in shipped nix.toml files to the current
version. Exits nonzero if any lock still disagrees afterwards.
"""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def version():
    for line in (ROOT / "nx").read_text().splitlines():
        if line.startswith('VERSION = "'):
            return line.split('"')[1]
    raise SystemExit("relock: VERSION not found in nx launcher")


def main():
    ver = version()
    # Compiler pins first: `nx lock` enforces them.
    pins = 0
    for toml in sorted(ROOT.glob("examples/**/nix.toml")) + \
            sorted(ROOT.glob("projects/**/nix.toml")):
        text = toml.read_text()
        new = re.sub(r'compiler = "\^[0-9]+\.[0-9]+\.[0-9]+"',
                     f'compiler = "^{ver}"', text)
        if new != text:
            toml.write_text(new)
            pins += 1
    locks = sorted(ROOT.glob("examples/**/nix.lock")) + \
        sorted(ROOT.glob("projects/**/nix.lock"))
    failed = []
    for lock in locks:
        r = subprocess.run([str(ROOT / "nx"), "lock"],
                           cwd=lock.parent, capture_output=True, text=True)
        if r.returncode != 0:
            failed.append((lock, (r.stdout + r.stderr)[:200]))
    stale = []
    for lock in locks:
        try:
            data = json.loads(lock.read_text())
        except Exception as exc:  # noqa: BLE001
            stale.append((lock, str(exc)))
            continue
        if data.get("locked_by") != ver:
            stale.append((lock, f"locked_by={data.get('locked_by')}"))
    print(f"relock: version {ver}, {pins} compiler pins updated, "
          f"{len(locks)} locks regenerated, {len(failed)} failures, "
          f"{len(stale)} stale")
    for lock, why in failed + stale:
        print(f"  {lock.relative_to(ROOT)}: {why}")
    return 1 if failed or stale else 0


if __name__ == "__main__":
    sys.exit(main())
