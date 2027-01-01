#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-tracked query cache for `nx check` / `nx test` (item 8).

Blood-inspired incremental design, rewritten in Nox style: a
query (check verdict, test verdict, sealed std unit) is memoised
under a content-addressed key derived from *every tracked input*
-- the SHA-256 of each file the query read (its import closure),
the compiler/toolchain fingerprint, flags, target and version.
A hit is therefore only possible when all tracked inputs are
byte-identical; there is no mtime trust anywhere in the key.

Entries are pairs `<key>.out` (payload) + `<key>.json`
(manifest) in one cache directory, the same shape the
`nx compile` cache uses, so the LRU eviction policy in
compile_cache.py bounds both. The manifest records the kind,
the tracked reads, the payload digest/size and an HMAC over
the manifest keyed by a per-user secret kept *outside* the
cache directory (`~/.config/nix/cache-hmac-key`, mode 0600,
override `NIX_CACHE_KEY_FILE`). Verification on a hit checks:
regular non-symlink files, manifest parses, manifest key and
recomputed input key match the requested key, payload digest
and size match, and the HMAC verifies. Bit corruption, torn
pairs (crash/concurrent store), a swapped artifact, or a
coherently forged artifact+manifest pair written by someone
with cache-directory write access but not the secret are all
rejected and rebuilt, never delivered. A cache restored from
another machine/user simply misses (different secret), which
is safe. If the secret cannot be created/read, the cache is
disabled (fail closed to uncached), never used unverified.

Stores are atomic: payload and manifest are staged with
O_EXCL in the cache directory and renamed into place,
artifact first, manifest second, so a concurrent reader sees
either the old verified pair, the new verified pair, or a
mismatched pair it rejects as a miss. Concurrent stores of
the same key write identical inputs; last rename wins.

This module is policy/mechanism only: callers in the `nx`
launcher compute tracked reads (import closures) and decide
what is cacheable. Failures are never cached by callers, so
diagnostics always come from a live run.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

FORMAT = 1
DOMAIN = "nix-incremental/1"
_KEY_RE = re.compile(r"[0-9a-f]{64}")
_SECRET_BYTES = 32


def canonical_key(kind, inputs):
    """Content-addressed key for one query.

    `inputs` must be JSON-canonicalisable and must cover every
    tracked read plus flags/target/toolchain identity; the
    caller owns that completeness argument. Domain-separated
    by kind so a check verdict can never collide with a test
    verdict or a sealed unit."""
    blob = json.dumps([DOMAIN, kind, inputs], sort_keys=True,
                      separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def _secret_path(env=None):
    env = os.environ if env is None else env
    override = env.get("NIX_CACHE_KEY_FILE")
    if override:
        return Path(override)
    config = env.get("XDG_CONFIG_HOME")
    base = Path(config) if config else Path.home() / ".config"
    return base / "Nox" / "cache-hmac-key"


def load_secret(env=None):
    """Per-user HMAC secret bytes, created 0600 on first use.

    Returns None when unavailable (caller disables the cache).
    Concurrent first creators race on O_EXCL; losers read the
    winner's secret, retrying briefly over a torn create."""
    path = _secret_path(env)
    for _ in range(50):
        try:
            if path.is_symlink():
                return None
            data = path.read_bytes()
            if len(data) == _SECRET_BYTES:
                return data
            if data:
                return None  # foreign/corrupt secret: fail closed
        except FileNotFoundError:
            pass
        except OSError:
            return None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         0o600)
        except FileExistsError:
            time.sleep(0.01)
            continue
        except OSError:
            return None
        try:
            secret = secrets.token_bytes(_SECRET_BYTES)
            os.write(fd, secret)
            os.fsync(fd)
            return secret
        except OSError:
            return None
        finally:
            os.close(fd)
    return None


def _manifest_hmac(secret, manifest):
    body = {k: v for k, v in manifest.items() if k != "hmac"}
    blob = json.dumps(body, sort_keys=True,
                      separators=(",", ":")).encode()
    return hmac.new(secret, blob, hashlib.sha256).hexdigest()


class Store:
    """Verified content-addressed entry store in one directory."""

    def __init__(self, cache_dir, secret=None, env=None):
        self.dir = Path(cache_dir)
        self.secret = load_secret(env) if secret is None else secret

    @property
    def usable(self):
        return self.secret is not None and not self.dir.is_symlink()

    def _paths(self, key):
        return self.dir / (key + ".out"), self.dir / (key + ".json")

    def get(self, kind, inputs):
        """Verified payload bytes for exactly these inputs, or
        None on any miss/corruption/tamper. Never raises."""
        if not self.usable:
            return None
        key = canonical_key(kind, inputs)
        artifact, stamp = self._paths(key)
        try:
            for path in (artifact, stamp):
                if path.is_symlink() or not path.is_file():
                    return None
            if stamp.stat().st_size > 1024 * 1024:
                return None
            manifest = json.loads(stamp.read_text())
            if not isinstance(manifest, dict):
                return None
            if manifest.get("format") != FORMAT:
                return None
            if manifest.get("kind") != kind:
                return None
            if manifest.get("key") != key:
                return None
            if canonical_key(kind, manifest.get("inputs")) != key:
                return None
            if not hmac.compare_digest(
                    str(manifest.get("hmac", "")),
                    _manifest_hmac(self.secret, manifest)):
                return None
            if artifact.stat().st_size != manifest.get("size"):
                return None
            payload = artifact.read_bytes()
            if len(payload) != manifest.get("size"):
                return None
            if hashlib.sha256(payload).hexdigest() \
                    != manifest.get("sha256"):
                return None
            return payload
        except (OSError, ValueError, TypeError, RecursionError):
            return None

    def put(self, kind, inputs, payload):
        """Store payload under its input key. Returns the key,
        or None when the cache is unusable/unwritable (the
        caller's result is already produced; caching is
        best-effort). Never raises."""
        if not self.usable:
            return None
        key = canonical_key(kind, inputs)
        artifact, stamp = self._paths(key)
        manifest = {
            "format": FORMAT,
            "kind": kind,
            "key": key,
            "inputs": inputs,
            "sha256": hashlib.sha256(payload).hexdigest(),
            "size": len(payload),
        }
        manifest["hmac"] = _manifest_hmac(self.secret, manifest)
        try:
            self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            if self.dir.is_symlink():
                return None
            self._stage(artifact, payload)
            self._stage(stamp, json.dumps(
                manifest, sort_keys=True).encode())
            return key
        except OSError:
            return None

    def _stage(self, dest, data):
        """Write data to dest atomically via an O_EXCL staging
        file in the same directory + rename."""
        for attempt in range(100):
            staged = self.dir / (".nx-inc-%d-%d-%s" % (
                os.getpid(), attempt,
                secrets.token_hex(6)))
            try:
                fd = os.open(staged,
                             os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                             0o600)
                break
            except FileExistsError:
                continue
        else:
            raise OSError("cannot stage cache entry")
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        except BaseException:
            os.close(fd)
            staged.unlink(missing_ok=True)
            raise
        os.close(fd)
        staged.replace(dest)


def affected(tests, changed):
    """Reaching-test selection over tracked import closures.

    `tests` maps test name -> iterable of logical paths in its
    tracked closure (including the test file itself);
    `changed` is a set of logical paths whose content changed.
    Returns the sorted names whose closure reaches a changed
    file. A test with an unknown/empty closure is always
    selected: selection must never skip what it cannot prove
    unaffected."""
    changed = set(changed)
    selected = []
    for name, closure in tests.items():
        paths = set(closure or ())
        if not paths or paths & changed:
            selected.append(name)
    return sorted(selected)


def verdict_inputs(kind, reads, toolchain, flags, extra=None):
    """Canonical input record for a verdict query: tracked
    reads ([logical, sha256] pairs), toolchain fingerprint,
    flags/target, and caller extras (lock digest, tags...)."""
    return {
        "reads": sorted([list(pair) for pair in reads]),
        "toolchain": toolchain,
        "flags": list(flags),
        "extra": extra or {},
    }
