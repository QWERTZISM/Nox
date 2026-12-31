#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""LRU eviction for the `nx compile` content-hash cache.

The cache itself lives in the `nx` launcher (compile_cmd); this
module only bounds its size. It is split out because `nx` is
already near the tree's 1200-line file limit, and eviction is
policy that does not affect artifact correctness: a wrong or
failed eviction can only cause a later rebuild, never a wrong
artifact (hits are digest-verified by the launcher).

Configuration (flags in `nx compile` override the environment):
  NIX_COMPILE_CACHE_MAX_BYTES    default 512 MiB
  NIX_COMPILE_CACHE_MAX_ENTRIES  default 256
A value of 0 disables that cap. An unparseable or negative
value disables that cap and produces a warning string for the
caller to print: deleting files based on a misunderstood
configuration would be worse than not evicting.

Recency is the artifact (.out) mtime; the launcher touches the
pair on every hit, so mtime is last-use time (atime is not
reliable under relatime mounts). Eviction runs after a store
and after a hit (a shrunk cap takes effect on the next use of
the cache either way), oldest first, until both caps hold.
The entry just stored or just hit is never evicted, even if it
alone exceeds the byte cap: evicting it would make the cache
useless for exactly the large builds it exists for, so a
single oversized entry is retained and the cap is a bound on
everything else. Orphaned halves (a .out without its .json
stamp or vice versa, e.g. after a crash mid-store) count
toward the caps and are evicted by the same LRU order.
Symlinked entries are neither counted nor deleted: the
launcher never delivers through a symlink, and eviction does
not follow one either. Stale staging files (.nx-compile-*
older than an hour, left by a killed store) are removed;
they are not counted toward the caps.

Concurrency is best-effort, matching the rest of the cache:
two `nx compile` processes may evict while another delivers.
Delivery copies the artifact out (an open file keeps its
inode on POSIX), and a lost entry is just a later miss, so no
locking is taken here.
"""
import os
import re
import time
from pathlib import Path

DEFAULT_MAX_BYTES = 512 * 1024 * 1024
DEFAULT_MAX_ENTRIES = 256
ENV_MAX_BYTES = "NIX_COMPILE_CACHE_MAX_BYTES"
ENV_MAX_ENTRIES = "NIX_COMPILE_CACHE_MAX_ENTRIES"
_KEY_RE = re.compile(r"[0-9a-f]{64}")
_STALE_TEMP_SECONDS = 3600


def parse_limit(raw, default, name):
    """One cap value -> (limit_or_None, warning_or_None).

    None means uncapped. `raw` is the flag/environment string,
    or None when unset (use `default`)."""
    if raw is None:
        return default, None
    text = str(raw).strip()
    try:
        value = int(text, 10)
    except ValueError:
        return None, (f"nx: ignoring invalid {name}={raw!r} "
                      f"(want a non-negative integer; "
                      f"that cap is disabled)")
    if value < 0:
        return None, (f"nx: ignoring negative {name}={raw!r} "
                      f"(that cap is disabled)")
    if value == 0:
        return None, None
    return value, None


def limits(env=None, max_bytes_flag=None, max_entries_flag=None):
    """(max_bytes, max_entries, warnings) from flags over env.

    Either cap may be None (uncapped). Flags are raw strings as
    given on the command line, like the environment values."""
    env = os.environ if env is None else env
    max_bytes, warn_b = parse_limit(
        max_bytes_flag if max_bytes_flag is not None
        else env.get(ENV_MAX_BYTES),
        DEFAULT_MAX_BYTES, ENV_MAX_BYTES)
    max_entries, warn_e = parse_limit(
        max_entries_flag if max_entries_flag is not None
        else env.get(ENV_MAX_ENTRIES),
        DEFAULT_MAX_ENTRIES, ENV_MAX_ENTRIES)
    warnings = [w for w in (warn_b, warn_e) if w]
    return max_bytes, max_entries, warnings


def touch(artifact, stamp):
    """Mark a cache pair as just used (LRU recency)."""
    now = time.time()
    for path in (artifact, stamp):
        try:
            os.utime(path, (now, now))
        except OSError:
            pass  # recency is best-effort; the hit still counts


def _entries(cache_dir):
    """[(mtime, key, total_bytes, [paths])] for cache pairs.

    Only regular, non-symlink files named <64-hex>.out/.json
    are considered; anything else in the directory is left
    alone (except stale staging files, handled in evict())."""
    by_key = {}
    try:
        names = os.listdir(cache_dir)
    except OSError:
        return []
    for name in names:
        if not (name.endswith(".out") or name.endswith(".json")):
            continue
        key = name[:-4] if name.endswith(".out") else name[:-5]
        if not _KEY_RE.fullmatch(key):
            continue
        path = Path(cache_dir) / name
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
        except OSError:
            continue
        entry = by_key.setdefault(key, [0.0, key, 0, []])
        # Recency from the artifact when present; a lone stamp
        # falls back to its own mtime.
        if name.endswith(".out") or entry[0] == 0.0:
            entry[0] = stat.st_mtime
        entry[2] += stat.st_size
        entry[3].append(path)
    return sorted(by_key.values(), key=lambda e: (e[0], e[1]))


def _remove_stale_temps(cache_dir, now):
    try:
        names = os.listdir(cache_dir)
    except OSError:
        return
    for name in names:
        if not name.startswith(".nx-compile-"):
            continue
        path = Path(cache_dir) / name
        try:
            if path.is_symlink() or not path.is_file():
                continue
            if now - path.stat().st_mtime > _STALE_TEMP_SECONDS:
                path.unlink()
        except OSError:
            pass


def evict(cache_dir, max_bytes, max_entries, protect_key=None):
    """Evict oldest entries until both caps hold.

    Returns the number of entries evicted. `protect_key` (the
    entry just stored or hit) is never evicted. Never raises:
    eviction is best-effort and must not fail a build."""
    try:
        _remove_stale_temps(cache_dir, time.time())
        if max_bytes is None and max_entries is None:
            return 0
        entries = _entries(cache_dir)
        total_bytes = sum(e[2] for e in entries)
        remaining = len(entries)
        evicted = 0
        for _mtime, key, size, paths in entries:
            over_bytes = (max_bytes is not None
                          and total_bytes > max_bytes)
            over_entries = (max_entries is not None
                            and remaining > max_entries)
            if not over_bytes and not over_entries:
                break
            if key == protect_key:
                continue
            removed = False
            for path in paths:
                try:
                    path.unlink()
                    removed = True
                except OSError:
                    pass
            if removed:
                evicted += 1
                total_bytes -= size
                remaining -= 1
        return evicted
    except Exception:
        return 0


def apply_policy(cache_dir, key, max_bytes_flag=None,
                 max_entries_flag=None, touch_pair=None):
    """Launcher entry point: warn on bad config, mark the
    current entry used (on a hit), then evict to the caps.
    Returns the evicted count; never raises."""
    import sys
    try:
        max_bytes, max_entries, warnings = limits(
            max_bytes_flag=max_bytes_flag,
            max_entries_flag=max_entries_flag)
        for warning in warnings:
            print(warning, file=sys.stderr)
        if touch_pair is not None:
            touch(*touch_pair)
        return evict(cache_dir, max_bytes, max_entries,
                     protect_key=key)
    except Exception:
        return 0
