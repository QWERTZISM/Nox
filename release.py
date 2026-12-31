#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Deterministic release archive for Nox Bootstrap (P2 item 2).

Builds dist/Nox-<version>.zip from the source tree with sorted
entries, fixed timestamps/uid/gid/modes and stable compression, so two
clean extractions built in different directories at different times
produce byte-identical archives. The archive carries
RELEASE-MANIFEST.json with the version, backend identity, gate counts
and a SHA-256 per source file; a .sha256 sidecar records the archive
hash. Snapshots work offline. Public builds check reporting via GitHub CLI.

After writing, the archive is re-opened and self-checked: every
entry must be ZIP_DEFLATED and the archive must be smaller than
MAX_ARCHIVE_RATIO of the summed uncompressed size. A failed check
deletes the archive and its sidecar and exits non-zero, so a
stored (uncompressed) archive can never be shipped by accident --
that is exactly how an earlier item-10 zip, made outside this
script, ended up stored at 15.5 MB.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
# Build products and transient state never enter a release archive.
EXCLUDE_DIRS = {".git", "__pycache__", "build", "dist", "evidence",
                "dist-windows", "dist-macos",
                ".probe", ".wine-prefix"}
EXCLUDE_FILES = {
    ".nix-build-config", "nixc", "nxc", "nxc-hybrid", "nxc-self", "nxc-next", "nxc-recovered",
    "nxir", "nx-pkg", "nx-imports", "nx-native", "nx-registry",
    "ir-object", "mini",
    "tokenizer", "expression", "RELEASE-MANIFEST.json",
}
EXCLUDE_SUFFIXES = (".o", ".elf", ".a", ".pyc", ".cache", ".units",
                    ".vo", ".vos", ".vok", ".glob", ".aux", ".lia.cache", ".nia.cache",  # Coq proof caches
                    # Item 28-G: local secrets must never enter a
                    # release archive built from a dirty tree
                    # (.gitignore already bans these from commits;
                    # the archive must apply the same rule).
                    ".pem", ".key", ".p12", ".pfx", ".keystore")
EXCLUDE_SECRET_NAMES = {".env", ".npmrc", ".pypirc", ".netrc",
                        "credentials", "credentials.json",
                        "id_rsa", "id_ed25519", "id_ecdsa"}
EXECUTABLES = {"nx", "release.py"}
# Compression sanity bound for the self-check below. The tree is
# overwhelmingly text source, so deflate-9 lands far under this:
# measured 0.282 (4,173,274 archive bytes / 14,785,723 uncompressed,
# 1,435 entries) for the 0.122.0 dist archive, and ~0.30 for the
# tiny tests/packages.py fixture archive. A stored archive sits at
# ~1.0 plus zip overhead. 0.40 therefore catches stored or
# near-stored packaging with wide headroom for growth in binary
# assets (icons), while still failing loudly long before the
# archive approaches uncompressed size.
MAX_ARCHIVE_RATIO = 0.40


def version():
    for line in (ROOT / "nx").read_text().splitlines():
        if line.startswith('VERSION = "'):
            return line.split('"')[1]
    raise SystemExit("release: VERSION not found in nx launcher")


def backend():
    driver = ROOT / "nxc-self"
    if driver.is_file():
        result = subprocess.run([driver, "--version"], capture_output=True, text=True)
        if result.returncode == 0:
            return result.stdout.strip()
    return "unrecorded (driver not built)"


# Only these reviewed records may cross the evidence directory boundary.
REPORTS = tuple("evidence/" + name + ".md" for name in (
    "item28-final-audit", "item29-final-gate", "item29-campaigns",
    "item29-closure-formal", "item29-security-closure", "benchmark-item4-20261228",
))


def public_checks(files, gates):
    missing = [name for name in REPORTS if Path(name) not in files
               or not (ROOT / name).read_bytes().strip()]
    if missing:
        raise SystemExit("release: missing reviewed reports: " + ", ".join(missing))
    if not gates.strip() or gates.strip() == "unrecorded":
        raise SystemExit("release: supply --gates with the test run reference")
    try:
        result = subprocess.run(
            ["gh", "api", "repos/QWERTZISM/Nox/private-vulnerability-reporting",
             "--jq", ".enabled"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"release: cannot confirm private reporting: {exc}")
    if result.returncode or result.stdout.strip() != "true":
        raise SystemExit("release: GitHub private reporting is disabled or unverifiable")


def sources():
    found = []
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if rel == Path("out.ll") or ".o.tmp." in rel.name:
            continue
        if any(part in EXCLUDE_DIRS for part in rel.parts) and rel.as_posix() not in REPORTS:
            continue
        if any(part.startswith(("upgrade.", "nxir.", "recover.",
                                "tmp", ".abi-wine"))
               for part in rel.parts[:-1]):
            continue  # transient scratch dirs (0.95 zip carried a
            # stray tmp*/wine-prefix; never archive scratch)
        if rel.parts[:2] == ("libc", "cache"):
            continue  # 0.88 generated stub libraries, rebuilt on demand
        if not path.is_file() or path.is_symlink():
            continue
        if rel.name in EXCLUDE_FILES or rel.name.endswith(EXCLUDE_SUFFIXES):
            continue
        if (rel.name in EXCLUDE_SECRET_NAMES
                or rel.name.startswith((".env.", "id_rsa.",
                                        "id_ed25519.", "id_ecdsa."))
                or any(part in EXCLUDE_SECRET_NAMES
                       or part.startswith(".env.")
                       for part in rel.parts)):
            continue
        if len(rel.parts) == 1 and os.access(path, os.X_OK) and rel.name not in EXECUTABLES:
            continue  # stray built binary at the tree root
        found.append(rel)
    return found


def verify_archive(archive, max_ratio=MAX_ARCHIVE_RATIO):
    """Self-check a written release archive; fail loudly if bad.

    Every entry must use ZIP_DEFLATED and the archive file must be
    smaller than ``max_ratio`` of the summed uncompressed entry
    sizes. Raises SystemExit naming the first offending entry or
    the measured ratio. Returns (entries, archive_bytes,
    uncompressed_bytes, ratio) on success.
    """
    archive = Path(archive)
    try:
        with zipfile.ZipFile(archive) as zf:
            infos = zf.infolist()
    except (OSError, zipfile.BadZipFile) as exc:
        raise SystemExit(
            f"release: archive self-check failed: cannot read "
            f"{archive}: {exc}") from exc
    if not infos:
        raise SystemExit(
            f"release: archive self-check failed: {archive} "
            f"contains no entries")
    not_deflated = [info for info in infos
                    if info.compress_type != zipfile.ZIP_DEFLATED]
    if not_deflated:
        first = not_deflated[0]
        raise SystemExit(
            f"release: archive self-check failed: "
            f"{len(not_deflated)} of {len(infos)} entries in "
            f"{archive.name} are not ZIP_DEFLATED (first: "
            f"{first.filename} compress_type="
            f"{first.compress_type}); refusing to ship an "
            f"uncompressed archive")
    uncompressed = sum(info.file_size for info in infos)
    if uncompressed <= 0:
        raise SystemExit(
            f"release: archive self-check failed: {archive} "
            f"entries total {uncompressed} uncompressed bytes")
    archive_bytes = archive.stat().st_size
    ratio = archive_bytes / uncompressed
    if ratio >= max_ratio:
        raise SystemExit(
            f"release: archive self-check failed: {archive.name} "
            f"is {archive_bytes} bytes, {ratio:.1%} of "
            f"{uncompressed} uncompressed bytes (bound: under "
            f"{max_ratio:.0%}); entries are stored or poorly "
            f"compressed, refusing to ship")
    return len(infos), archive_bytes, uncompressed, ratio


def main():
    parser = argparse.ArgumentParser(prog="release.py", description=__doc__)
    parser.add_argument("--gates", default="unrecorded",
                        help="gate evidence recorded in the manifest, e.g. '6941 PASS'")
    parser.add_argument("--out", type=Path, default=ROOT / "dist",
                        help="output directory (default dist/)")
    parser.add_argument("--allow-placeholder-security-contact", "--snapshot",
                        action="store_true",
                        help="build an offline development snapshot without public release checks")
    args = parser.parse_args()
    # N60 gate: a release archive must not ship with the
    # owner-to-fill security reporting placeholder. No contact
    # is invented here; the owner supplies a real private
    # channel in SECURITY.md, or explicitly packages a
    # development snapshot with the flag above.
    security_path = ROOT / "SECURITY.md"
    security = (security_path.read_text()
                if security_path.is_file() else "Owner to fill")
    if ("Owner to fill" in security
            and not args.allow_placeholder_security_contact):
        raise SystemExit(
            "release: SECURITY.md still contains the "
            "owner-to-fill reporting placeholder (N60); "
            "supply a real private reporting channel, or pass "
            "--allow-placeholder-security-contact for a "
            "development snapshot only")
    snapshot = args.allow_placeholder_security_contact
    if not snapshot and "Private reporting verified: QWERTZISM/Nox" not in security.splitlines():
        raise SystemExit("release: private reporting pending (N60), use --snapshot for development")
    ver = version()
    # 0.74 preflight: a version bump stales every shipped lock
    # (locked_by embeds the version). Fail here with the fix named,
    # not mid-gate in tests/release.py.
    stale = []
    for lock in sorted(ROOT.glob("examples/**/nix.lock")) + \
            sorted(ROOT.glob("projects/**/nix.lock")):
        try:
            locked_by = json.loads(lock.read_text()).get("locked_by")
        except Exception:  # noqa: BLE001
            locked_by = None
        if locked_by != ver:
            stale.append(str(lock.relative_to(ROOT)))
    if stale:
        raise SystemExit(
            f"release: {len(stale)} stale lock(s) for version {ver} "
            f"(first: {stale[0]}); run `make relock` first")
    files = sources()
    if not snapshot:
        public_checks(files, args.gates)
    manifest = {
        "channel": "development snapshot" if snapshot else "public",
        "missing_reports": [name for name in REPORTS if Path(name) not in files],
        "format": 1,
        "version": ver,
        "backend": backend(),
        "gates": args.gates,
        "files": {rel.as_posix(): {
            "sha256": hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(),
            "size": (ROOT / rel).stat().st_size,
        } for rel in files},
    }
    args.out.mkdir(parents=True, exist_ok=True)
    archive = args.out / f"Nox-{ver}.zip"
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", "315532800"))  # 1980-01-01
    stamp = max(epoch, 315532800)
    import time
    date_time = time.gmtime(stamp)[:6]
    entries = [("nox/" + rel.as_posix(), (ROOT / rel).read_bytes(),
                0o755 if (rel.name in EXECUTABLES and len(rel.parts) == 1) or rel.as_posix() == "tools/z3_local.py" else 0o644)
               for rel in files]
    entries.append(("nox/RELEASE-MANIFEST.json",
                    (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(), 0o644))
    entries.sort(key=lambda item: item[0])
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name, date_time=date_time)
            info.create_system = 3
            info.external_attr = mode << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data, compresslevel=9)
    # Guard against a stored/oversized archive (see module
    # docstring): verify what was actually written, not what was
    # intended. On failure remove the archive and any stale
    # sidecar naming it, so neither can be shipped by mistake.
    try:
        _, _, uncompressed, ratio = verify_archive(archive)
    except SystemExit:
        archive.unlink(missing_ok=True)
        (args.out / (archive.name + ".sha256")).unlink(missing_ok=True)
        raise
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (args.out / (archive.name + ".sha256")).write_text(f"{digest}  {archive.name}\n")
    print(f"{archive} {len(entries)} entries sha256 {digest} "
          f"compressed {ratio:.1%} of {uncompressed} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
