#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Nox package registry client (0.122.0, local proof).

Implements publish/install/search/info/yank plus register/keygen,
offline mirror export/import and generated package docs. The
registry server is pure Nox (registry/server.nx, std/web); this
client is Python like the `nx` launcher it is dispatched from, so
the launcher itself stays network-free (offline-build gate).

Trust model (see PACKAGES.md): packages are Ed25519-signed by the
publisher's key (pure-Python RFC 8032 below, no dependency). The
server stores the envelope, its SHA-256 and the signature, but
does not verify the signature; every install/mirror/cache read
verifies SHA-256 and the Ed25519 signature before materializing.
The format-2 lockfile pins version + envelope SHA-256 + signature
+ public key, so a compromised registry cannot substitute a
package for a locked project. Tokens are bearer secrets read from
NIX_REGISTRY_TOKEN or --token-file, never from argv.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ed25519 import (ed25519_public_key, ed25519_sign,  # noqa: E402
                     ed25519_verify)

ROOT = Path(__file__).resolve().parent.parent
NAME_RE = re.compile(r"[a-zA-Z_][a-zA-Z_0-9-]{0,63}")
IDENT = r"(?:0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)"
VERSION_RE = re.compile(
    r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})"
    r"(?:-(" + IDENT + r"(?:\." + IDENT + r")*))?")
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX128 = re.compile(r"[0-9a-f]{128}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


# ---------------------------------------------------------------- semver
# Versions are X.Y.Z with an optional -prerelease (dot-separated
# identifiers). Build metadata (+...) is rejected: it has no
# precedence meaning and would make lock pins ambiguous.
# Constraints: *, exact, ^, ~, >=, <=, >, <, =, and space-separated
# comparator ranges such as ">=1.2.3 <2.0.0". A prerelease
# candidate only matches when some comparator in the constraint
# names a prerelease with the same X.Y.Z core (npm rule); "*" and
# plain ranges therefore never select prereleases.

def parse_version(value):
    match = isinstance(value, str) and VERSION_RE.fullmatch(value)
    require(match, f"expected semver X.Y.Z[-prerelease], got {value!r}")
    pre = match.group(4)
    return (int(match.group(1)), int(match.group(2)),
            int(match.group(3)),
            tuple(pre.split(".")) if pre else None)


def version_key(value):
    major, minor, patch, pre = parse_version(value)
    if pre is None:
        return (major, minor, patch, 1, ())
    key = tuple((0, int(p), "") if p.isdigit() else (1, 0, p)
                for p in pre)
    return (major, minor, patch, 0, key)


def comparators(constraint):
    """[(op, version)] for a constraint; ^ and ~ expand to a range."""
    require(isinstance(constraint, str) and constraint,
            f"expected version constraint, got {constraint!r}")
    if constraint == "*":
        return []
    if constraint[0] in "^~":
        base = constraint[1:]
        major, minor, patch, _ = parse_version(base)
        if constraint[0] == "~":
            high = f"{major}.{minor + 1}.0"
        elif major > 0:
            high = f"{major + 1}.0.0"
        elif minor > 0:
            high = f"0.{minor + 1}.0"
        else:
            return [("=", base)]
        return [(">=", base), ("<", high)]
    out = []
    for token in constraint.split(" "):
        for op in (">=", "<=", ">", "<", "="):
            if token.startswith(op):
                parse_version(token[len(op):])
                out.append((op, token[len(op):]))
                break
        else:
            parse_version(token)
            out.append(("=", token))
    require(out, f"expected version constraint, got {constraint!r}")
    return out


def valid_constraint(constraint):
    try:
        comparators(constraint)
        return True
    except ValueError:
        return False


def satisfies(found, constraint):
    have = version_key(found)
    comps = comparators(constraint)
    _, _, _, pre = parse_version(found)
    if pre is not None:
        core = parse_version(found)[:3]
        named = any(parse_version(v)[3] is not None
                    and parse_version(v)[:3] == core
                    for _, v in comps)
        if not named:
            return False
    for op, wanted in comps:
        want = version_key(wanted)
        if op == ">=" and not have >= want:
            return False
        if op == "<=" and not have <= want:
            return False
        if op == ">" and not have > want:
            return False
        if op == "<" and not have < want:
            return False
        if op == "=" and not have == want:
            return False
    return True


class Conflict(ValueError):
    pass


def resolve(requirements, index, allow_yanked=frozenset()):
    """Deterministic backtracking resolution.

    requirements: [(name, constraint, requirer)]. Candidates are
    tried highest-version-first, names in sorted order, so the
    same index + requirements always produce the same assignment.
    Yanked versions are excluded unless (name, version) is in
    allow_yanked (existing lockfile pins). On failure the message
    names every constraint on the conflicting package and who
    required it.
    """
    constraints = {}
    for name, constraint, requirer in requirements:
        require(NAME_RE.fullmatch(name), f"invalid package name {name!r}")
        comparators(constraint)
        constraints.setdefault(name, []).append((constraint, requirer))
    best_failure = [""]

    def candidates(name, cons):
        entry = index.get(name)
        if not entry:
            return [], "not found in registry index"
        versions = entry.get("versions", {})
        usable, yanked = [], []
        for ver in sorted(versions, key=version_key, reverse=True):
            if not all(satisfies(ver, c) for c, _ in cons):
                continue
            if versions[ver].get("yanked") and \
                    (name, ver) not in allow_yanked:
                yanked.append(ver)
            else:
                usable.append(ver)
        note = ""
        if yanked and not usable:
            note = (f"matching version(s) {', '.join(yanked)} are "
                    f"yanked and cannot be newly resolved")
        return usable, note

    def search(cons, assigned):
        pending = sorted(n for n in cons if n not in assigned)
        if not pending:
            return assigned
        name = pending[0]
        usable, note = candidates(name, cons[name])
        if not usable:
            detail = ", ".join(
                f"{c} (required by {r})" for c, r in cons[name])
            available = ", ".join(sorted(
                index.get(name, {}).get("versions", {}),
                key=version_key)) or "none"
            message = (f"cannot resolve {name}: constraints {detail} "
                       f"have no common available version; "
                       f"available: {available}")
            if note:
                message += f"; {note}"
            if len(message) > len(best_failure[0]):
                best_failure[0] = message
            return None
        for ver in usable:
            deps = index[name]["versions"][ver].get("dependencies", {})
            merged = {k: list(v) for k, v in cons.items()}
            ok = True
            for dep, constraint in sorted(deps.items()):
                merged.setdefault(dep, []).append(
                    (constraint, f"{name} {ver}"))
                if dep in assigned and not satisfies(
                        assigned[dep], constraint):
                    detail = ", ".join(
                        f"{c} (required by {r})"
                        for c, r in merged[dep])
                    message = (f"cannot resolve {dep}: constraints "
                               f"{detail} conflict with selected "
                               f"{dep} {assigned[dep]}")
                    if len(message) > len(best_failure[0]):
                        best_failure[0] = message
                    ok = False
            if not ok:
                continue
            result = search(merged, {**assigned, name: ver})
            if result is not None:
                return result
        return None

    result = search(constraints, {})
    if result is None:
        raise Conflict(best_failure[0] or "cannot resolve dependencies")
    return result


# ------------------------------------------------------------- Ed25519
# Pure-Python RFC 8032. Signing/verification only; keys are a
def canonical(data):
    return json.dumps(data, sort_keys=True,
                      separators=(",", ":")).encode()


def envelope_sha(data_bytes):
    return hashlib.sha256(data_bytes).hexdigest()


def signed_payload(envelope):
    body = {k: v for k, v in envelope.items() if k != "signature"}
    return b"nix-registry-package-v1\n" + canonical(body)


def verify_envelope(data_bytes, expect_sha="", expect_name="",
                    expect_version=""):
    """Parse + checksum + signature verification. Returns envelope."""
    sha = envelope_sha(data_bytes)
    if expect_sha:
        require(sha == expect_sha,
                f"checksum mismatch: expected sha256 {expect_sha}, "
                f"got {sha} (tampered or corrupted package)")
    try:
        envelope = json.loads(data_bytes)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"invalid package envelope: {exc}")
    require(isinstance(envelope, dict)
            and envelope.get("format") == 1,
            "unsupported package envelope format")
    name, version = envelope.get("name"), envelope.get("version")
    require(isinstance(name, str) and NAME_RE.fullmatch(name),
            f"invalid package name {name!r}")
    parse_version(version)
    if expect_name:
        require(name == expect_name,
                f"package name mismatch: expected {expect_name}, "
                f"got {name}")
    if expect_version:
        require(version == expect_version,
                f"package version mismatch: expected "
                f"{expect_version}, got {version}")
    public = envelope.get("public_key", "")
    signature = envelope.get("signature", "")
    require(isinstance(public, str) and HEX64.fullmatch(public),
            "package has no valid Ed25519 public key")
    require(isinstance(signature, str) and HEX128.fullmatch(signature),
            "package has no valid Ed25519 signature")
    require(ed25519_verify(bytes.fromhex(public),
                           signed_payload(envelope),
                           bytes.fromhex(signature)),
            f"signature verification failed for {name} {version} "
            f"(tampered package or wrong publisher key)")
    files = envelope.get("files")
    require(isinstance(files, dict) and "main.nx" in files,
            "package envelope has no main.nx")
    for rel, text in files.items():
        # Item 28-G: reject Windows spellings too. On POSIX,
        # Path("C:/evil.nx").parts and Path("..\\evil.nx").parts
        # hide the drive/backslash traversal that materialize()
        # would follow on Windows.
        require(isinstance(text, str)
                and not rel.startswith(("/", "\\"))
                and "\\" not in rel and ":" not in rel
                and all(part not in ("", ".", "..")
                        for part in rel.split("/"))
                and (rel == "nix.toml" or rel.endswith(".nx")),
                f"unsafe file path in package: {rel!r}")
    deps = envelope.get("dependencies", {})
    require(isinstance(deps, dict)
            and all(NAME_RE.fullmatch(k) and valid_constraint(v)
                    for k, v in deps.items()),
            "invalid dependencies in package envelope")
    return envelope


def extract_api(files):
    """Public API surface: public function/class/struct/enum names."""
    api = []
    pattern = re.compile(
        r"^\s*public\s+(?:static\s+|override\s+|virtual\s+|"
        r"const\s+)*function\s+([A-Za-z_]\w*)"
        r"|^\s*(?:public\s+)?(class|struct|enum|interface)\s+"
        r"([A-Za-z_]\w*)", re.M)
    for rel in sorted(files):
        if not rel.endswith(".nx"):
            continue
        for match in pattern.finditer(files[rel]):
            name = match.group(1) or match.group(3)
            kind = "function" if match.group(1) else match.group(2)
            entry = f"{kind} {name}"
            if entry not in api:
                api.append(entry)
    return sorted(api)


def read_package_dir(path):
    manifest_path = path / "nix.toml"
    require(manifest_path.is_file() and not manifest_path.is_symlink(),
            f"missing nix.toml in {path}")
    manifest = tomllib.loads(manifest_path.read_text())
    pkg = manifest.get("package", {})
    name = pkg.get("name", "")
    require(isinstance(name, str) and NAME_RE.fullmatch(name),
            f"invalid package name {name!r}")
    parse_version(pkg.get("version"))
    require(pkg.get("kind") == "lib",
            "only kind = \"lib\" packages can be published")
    description = pkg.get("description", "")
    require(isinstance(description, str) and len(description) <= 512
            and all(32 <= ord(c) <= 126 and c not in '"\\'
                     for c in description),
            "description must be printable ASCII without quotes")
    deps = {}
    for dep, spec in sorted(manifest.get("dependencies", {}).items()):
        require(NAME_RE.fullmatch(dep) and isinstance(spec, dict),
                f"invalid dependency {dep!r}")
        constraint = spec.get("version", "")
        require(valid_constraint(constraint),
                f"invalid constraint for {dep}: {constraint!r}")
        deps[dep] = constraint
    files = {"nix.toml": manifest_path.read_text()}
    sources = [path / "main.nx"]
    src = path / "src"
    if src.is_dir() and not src.is_symlink():
        sources += sorted(src.rglob("*.nx"))
    for source in sources:
        require(source.is_file() and not source.is_symlink(),
                f"expected regular source file {source}")
        data = source.read_bytes()
        require(len(data) <= 1048576, f"source too large {source}")
        files[source.relative_to(path).as_posix()] = data.decode()
    return pkg, description, deps, files


# -------------------------------------------------------------- sources
class Source:
    """Registry HTTP, mirror directory, or offline cache."""

    def __init__(self, args):
        self.registry = getattr(args, "registry", None) or \
            os.environ.get("NIX_REGISTRY_URL", "")
        self.mirror = getattr(args, "mirror", None)
        self.offline = getattr(args, "offline", False)
        # 0.98 module proxy: --proxy URL or NXPROXY fallback list.
        self.proxy_arg = getattr(args, "proxy", None)
        self._proxies = None
        cache = getattr(args, "cache_dir", None) or \
            os.environ.get("NIX_REGISTRY_CACHE") or \
            str(Path.home() / ".cache" / "nix-registry")
        self.cache = Path(cache)
        self._index = None

    def use_proxy(self):  # 0.98 proxy hooks live in proxy.py
        import proxy as proxy_mod
        return proxy_mod.source_use_proxy(self)

    def describe(self):
        if self.use_proxy():
            import proxy as proxy_mod
            return "proxy " + ",".join(
                proxy_mod.source_proxies(self))
        if self.mirror:
            return f"mirror {self.mirror}"
        if self.offline:
            return f"offline cache {self.cache}"
        return f"registry {self.registry}"

    def http(self, method, path, body=None, token=""):
        require(self.registry.startswith(("http://", "https://")),
                "no registry configured: pass --registry URL or "
                "set NIX_REGISTRY_URL (no public registry exists; "
                "the domain is owner-to-fill)")
        url = self.registry.rstrip("/") + path
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(
            url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=15) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as exc:
            data = exc.read()
            try:
                message = json.loads(data).get("error", data.decode())
            except Exception:
                message = data.decode(errors="replace")
            raise ValueError(
                f"registry {method} {path} failed "
                f"({exc.code}): {message}")
        except urllib.error.URLError as exc:
            raise ValueError(f"cannot reach registry {url}: {exc}")

    def index(self):
        if self._index is not None:
            return self._index
        if self.use_proxy():
            import proxy as proxy_mod
            self._index = proxy_mod.source_index(self)
            return self._index
        if self.mirror:
            path = Path(self.mirror) / "index.json"
            require(path.is_file(), f"mirror has no index.json: {path}")
            data = json.loads(path.read_text())
        elif self.offline:
            path = self.cache / "index.json"
            require(path.is_file(),
                    f"offline cache has no index.json: {path} "
                    f"(install online or from a mirror first)")
            data = json.loads(path.read_text())
        else:
            _, _, raw = self.http("GET", "/api/v1/index")
            data = json.loads(raw)
            self.cache.mkdir(parents=True, exist_ok=True)
            (self.cache / "index.json").write_bytes(raw)
        require(isinstance(data, dict)
                and isinstance(data.get("packages"), dict),
                "invalid registry index")
        self._index = data["packages"]
        return self._index

    def fetch(self, name, version, expect_sha):
        """Verified envelope bytes, via content-addressed cache."""
        cached = self.cache / "sha256" / f"{expect_sha}.nxpkg"
        if cached.is_file():
            data = cached.read_bytes()
            # A corrupted cache entry is rejected, never silently
            # used or silently replaced: the operator should know.
            verify_envelope(data, expect_sha, name, version)
            return data
        require(not self.offline,
                f"offline: {name} {version} (sha256 {expect_sha}) "
                f"is not in cache {self.cache}")
        if self.use_proxy():
            import proxy as proxy_mod
            return proxy_mod.source_fetch(
                self, name, version, expect_sha, cached)
        if self.mirror:
            path = (Path(self.mirror) / "packages" / name
                    / f"{version}.nxpkg")
            require(path.is_file(),
                    f"mirror is missing {name} {version}: {path}")
            data = path.read_bytes()
        else:
            quoted = urllib.parse.quote
            _, _, data = self.http(
                "GET", f"/api/v1/packages/{quoted(name)}/"
                       f"{quoted(version)}/download")
        verify_envelope(data, expect_sha, name, version)
        cached.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
                dir=cached.parent, delete=False) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        tmp_path.replace(cached)
        return data


def read_token(args):
    token_file = getattr(args, "token_file", None)
    if token_file:
        return Path(token_file).read_text().strip()
    token = os.environ.get("NIX_REGISTRY_TOKEN", "")
    require(token, "no registry token: set NIX_REGISTRY_TOKEN or "
                   "pass --token-file (tokens are never taken "
                   "from argv)")
    return token


def read_key(args):
    key_file = getattr(args, "key", None) or \
        os.environ.get("NIX_REGISTRY_KEY", "")
    require(key_file, "no signing key: run `nx keygen --out FILE` "
                      "and pass --key FILE or set NIX_REGISTRY_KEY")
    data = json.loads(Path(key_file).read_text())
    seed = bytes.fromhex(data["secret_seed"])
    require(ed25519_public_key(seed).hex() == data["public_key"],
            f"signing key file {key_file} is inconsistent")
    return seed


# -------------------------------------------------------------- commands
def cmd_keygen(args):
    out = Path(args.out)
    require(not out.exists(), f"refusing to overwrite {out}")
    seed = os.urandom(32)
    record = {"format": 1, "algorithm": "ed25519",
              "public_key": ed25519_public_key(seed).hex(),
              "secret_seed": seed.hex()}
    out.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(json.dumps(record, indent=2) + "\n")
    print(f"wrote Ed25519 signing key {out} "
          f"(public_key {record['public_key']})")
    print("keep the seed secret; it is the publisher identity "
          "installers verify against the lockfile pin")
    return 0


def cmd_register(args):
    source = Source(args)
    require(NAME_RE.fullmatch(args.owner),
            f"invalid owner name {args.owner!r}")
    _, _, raw = source.http(
        "POST", "/api/v1/register",
        canonical({"owner": args.owner}))
    record = json.loads(raw)
    if args.token_file:
        path = Path(args.token_file)
        require(not path.exists(),
                f"refusing to overwrite {path}")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                     0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(record["token"] + "\n")
        print(f"registered owner {args.owner}; token written to "
              f"{path} (shown nowhere else, stored hashed "
              f"server-side)")
    else:
        print(f"registered owner {args.owner}")
        print(record["token"])
        print("store this token now; the server keeps only its "
              "SHA-256 hash", file=sys.stderr)
    return 0


def build_envelope(path, seed):
    pkg, description, deps, files = read_package_dir(path)
    envelope = {
        "format": 1,
        "name": pkg["name"],
        "version": pkg["version"],
        "kind": "lib",
        "description": description,
        "dependencies": deps,
        "files": files,
        "api": extract_api(files),
        "public_key": ed25519_public_key(seed).hex(),
    }
    envelope["signature"] = ed25519_sign(
        seed, signed_payload(envelope)).hex()
    return envelope


def cmd_publish(args):
    source = Source(args)
    token = read_token(args)
    seed = read_key(args)
    envelope = build_envelope(Path(args.path), seed)
    data = canonical(envelope)
    verify_envelope(data)
    _, _, raw = source.http("POST", "/api/v1/packages", data, token)
    record = json.loads(raw)
    print(f"published {record['name']} {record['version']} "
          f"sha256 {record['sha256']}")
    return 0


def latest_version(versions):
    """Highest non-yanked release; prereleases only if no release."""
    live = [v for v, meta in versions.items()
            if not meta.get("yanked")]
    releases = [v for v in live if parse_version(v)[3] is None]
    pool = releases or live
    return max(pool, key=version_key) if pool else None


def cmd_search(args):
    source = Source(args)
    if args.query:
        source.proxy_names = [args.query]
    index = source.index()
    query = (args.query or "").lower()
    rows = []
    for name in sorted(index):
        entry = index[name]
        versions = entry.get("versions", {})
        latest = latest_version(versions) or "-"
        description = ""
        if latest != "-":
            description = versions[latest].get("description", "")
        if query and query not in name.lower() \
                and query not in description.lower():
            continue
        rows.append((name, latest, entry.get("owner", ""),
                     description))
    for name, latest, owner, description in rows:
        print(f"{name} {latest} owner={owner} {description}".rstrip())
    if not rows:
        print("no packages matched")
    return 0


def package_info(source, name):
    index = source.index()
    require(name in index,
            f"package {name} not found in {source.describe()}")
    return index[name]


def cmd_info(args):
    source = Source(args)
    source.proxy_names = [args.name]
    entry = package_info(source, args.name)
    print(f"name: {args.name}")
    print(f"owner: {entry.get('owner', '')}")
    for version in sorted(entry.get("versions", {}),
                          key=version_key, reverse=True):
        meta = entry["versions"][version]
        state = " yanked" if meta.get("yanked") else ""
        if meta.get("yank_reason"):
            state += f" ({meta['yank_reason']})"
        print(f"version: {version}{state}")
        if meta.get("description"):
            print(f"  description: {meta['description']}")
        print(f"  sha256: {meta.get('sha256', '')}")
        print(f"  public_key: {meta.get('public_key', '')}")
        for dep, constraint in sorted(
                meta.get("dependencies", {}).items()):
            print(f"  depends: {dep} {constraint}")
    return 0


def cmd_yank(args, yanked=True):
    source = Source(args)
    token = read_token(args)
    parse_version(args.version)
    action = "yank" if yanked else "unyank"
    body = canonical({"reason": args.reason or ""}) if yanked else b"{}"
    quoted = urllib.parse.quote
    _, _, raw = source.http(
        "POST",
        f"/api/v1/packages/{quoted(args.name)}/"
        f"{quoted(args.version)}/{action}",
        body, token)
    record = json.loads(raw)
    print(f"{action}ed {record['name']} {record['version']}"
          if yanked else
          f"unyanked {record['name']} {record['version']}")
    if yanked:
        print("yanked versions are excluded from new resolutions; "
              "existing lockfile installs still work and warn")
    return 0


def docs_page(name, entry):
    versions = entry.get("versions", {})
    latest = latest_version(versions)
    lines = [f"# {name}", ""]
    if latest:
        meta = versions[latest]
        lines += [meta.get("description") or "(no description)", "",
                  f"- Latest version: {latest}",
                  f"- Owner: {entry.get('owner', '')}",
                  f"- SHA-256: `{meta.get('sha256', '')}`",
                  f"- Ed25519 public key: "
                  f"`{meta.get('public_key', '')}`", "",
                  "## Install", "",
                  f"    nx install {name}@^{latest}", "",
                  "## Dependencies", ""]
        deps = meta.get("dependencies", {})
        lines += [f"- {dep} `{constraint}`"
                  for dep, constraint in sorted(deps.items())] \
            or ["- none"]
        lines += ["", "## API surface", ""]
        lines += [f"- `{item}`" for item in meta.get("api", [])] \
            or ["- (none extracted)"]
    lines += ["", "## Versions", ""]
    for version in sorted(versions, key=version_key, reverse=True):
        meta = versions[version]
        state = " (yanked)" if meta.get("yanked") else ""
        lines.append(f"- {version}{state} — "
                     f"`{meta.get('sha256', '')}`")
    lines.append("")
    lines.append("Generated from registry metadata by "
                 "`nx registry-docs` (0.82).")
    return "\n".join(lines) + "\n"


def cmd_docs(args):
    source = Source(args)
    entry = package_info(source, args.name)
    page = docs_page(args.name, entry)
    if args.out:
        Path(args.out).write_text(page)
        print(f"wrote {args.out}")
    else:
        print(page, end="")
    return 0


def cmd_mirror_export(args):
    source = Source(args)
    require(not source.mirror and not source.offline,
            "mirror-export needs --registry")
    index = source.index()
    out = Path(args.out)
    require(not out.exists() or not any(out.iterdir()),
            f"mirror output {out} must be empty")
    (out / "packages").mkdir(parents=True, exist_ok=True)
    (out / "docs").mkdir(exist_ok=True)
    count = 0
    skipped = []
    exported = {}
    for name in sorted(index):
        entry = index[name]
        kept = {}
        for version, meta in sorted(entry.get("versions", {}).items()):
            try:
                data = source.fetch(name, version, meta["sha256"])
            except ValueError as exc:
                # A version that fails checksum/signature
                # verification is never mirrored; warn and skip
                # it rather than failing the whole export.
                print(f"warning: skipping {name} {version}: {exc}",
                      file=sys.stderr)
                skipped.append(f"{name} {version}")
                continue
            dest = out / "packages" / name / f"{version}.nxpkg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            kept[version] = meta
            count += 1
        if kept:
            exported[name] = {**entry, "versions": kept}
            (out / "docs" / f"{name}.md").write_text(
                docs_page(name, exported[name]))
    (out / "index.json").write_text(json.dumps(
        {"format": 1, "packages": exported},
        indent=2, sort_keys=True) + "\n")
    (out / "MIRROR.json").write_text(json.dumps(
        {"format": 1, "exported_from": source.registry,
         "packages": len(exported), "versions": count,
         "skipped_unverifiable": skipped},
        indent=2, sort_keys=True) + "\n")
    print(f"exported {len(exported)} packages / {count} versions "
          f"to mirror {out} (all checksums + signatures verified"
          + (f"; skipped unverifiable: {', '.join(skipped)}"
             if skipped else "") + ")")
    return 0


def cmd_mirror_import(args):
    mirror = Path(args.mirror_dir)
    require((mirror / "index.json").is_file(),
            f"not a mirror directory: {mirror}")
    index = json.loads((mirror / "index.json").read_text())["packages"]
    source = Source(args)
    token = read_token(args)
    imported = skipped = 0
    for name in sorted(index):
        for version, meta in sorted(
                index[name].get("versions", {}).items()):
            path = mirror / "packages" / name / f"{version}.nxpkg"
            data = path.read_bytes()
            verify_envelope(data, meta["sha256"], name, version)
            try:
                source.http("POST", "/api/v1/packages", data, token)
                imported += 1
            except ValueError as exc:
                if "(409)" in str(exc):
                    skipped += 1
                else:
                    raise
            if meta.get("yanked"):
                quoted = urllib.parse.quote
                source.http(
                    "POST",
                    f"/api/v1/packages/{quoted(name)}/"
                    f"{quoted(version)}/yank",
                    canonical({"reason":
                               meta.get("yank_reason", "")}),
                    token)
    print(f"imported {imported} versions from mirror {mirror} "
          f"({skipped} already present); namespace ownership is "
          f"enforced by the target registry")
    return 0


def project_manifest(root):
    path = root / "nix.toml"
    require(path.is_file(), f"no nix.toml in {root} "
                            f"(run inside a project)")
    return tomllib.loads(path.read_text())


def write_manifest(root, manifest, direct):
    pkg = manifest["package"]
    lines = ["[package]"]
    for field in ("name", "version", "kind", "description",
                  "compiler", "targets"):
        if pkg.get(field):
            lines.append(f'{field} = "{pkg[field]}"')
    lines += ["", "[dependencies]"]
    for dep in sorted(direct):
        spec = direct[dep]
        lines.append(f'{dep} = {{ path = "{spec["path"]}", '
                     f'version = "{spec["version"]}" }}')
    (root / "nix.toml").write_text("\n".join(lines) + "\n")


def materialize(root, name, envelope, meta, resolved):
    dest = root / "vendor" / name
    staging = root / "vendor" / f".{name}.tmp"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    deps = envelope.get("dependencies", {})
    manifest = {"package": {
        "name": name, "version": envelope["version"],
        "kind": "lib",
        "description": envelope.get("description", "")}}
    direct = {dep: {"path": f"../{dep}", "version": constraint}
              for dep, constraint in deps.items()}
    for rel, text in envelope["files"].items():
        if rel == "nix.toml":
            continue
        target = staging / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    write_manifest(staging, manifest, direct)
    sidecar = {
        "name": name, "version": envelope["version"],
        "sha256": meta["sha256"], "signature": envelope["signature"],
        "public_key": envelope["public_key"],
        "yanked": bool(meta.get("yanked")),
    }
    (staging / ".nx-registry.json").write_text(
        json.dumps(sidecar, sort_keys=True,
                   separators=(",", ":")) + "\n")
    if dest.exists():
        shutil.rmtree(dest)
    staging.replace(dest)


def cmd_install(args):
    root = Path.cwd()
    manifest = project_manifest(root)
    source = Source(args)
    import proxy as proxy_mod
    source.proxy_names = proxy_mod.install_names(
        args, manifest, root)
    index = source.index()
    lock_path = root / "nix.lock"
    locked_records = {}
    locked_direct = {}
    if lock_path.is_file():
        try:
            lock_data = json.loads(lock_path.read_text())
            locked_records = lock_data.get("packages", {})
            locked_direct = lock_data.get("direct", {})
        except ValueError:
            locked_records = {}
    requirements = []
    direct_constraints = {}
    if args.locked:
        require(locked_records,
                "--locked needs an existing nix.lock with "
                "registry packages")
        for name, record in sorted(locked_records.items()):
            registry = record.get("registry")
            if registry:
                requirements.append(
                    (name, "=" + record["version"], "nix.lock"))
                # Only packages the lock already lists as direct
                # stay direct in the root manifest; transitive
                # pins must not mutate nix.toml/nix.lock.
                if name in locked_direct:
                    direct_constraints[name] = \
                        locked_direct[name]["version"]
        require(requirements,
                "nix.lock pins no registry packages")
    else:
        for spec in args.packages:
            if "@" in spec:
                name, constraint = spec.rsplit("@", 1)
            else:
                name, constraint = spec, "*"
            require(NAME_RE.fullmatch(name),
                    f"invalid package name {name!r}")
            comparators(constraint)
            requirements.append((name, constraint, "command line"))
            direct_constraints[name] = constraint
        # Keep already-vendored direct deps in the resolution so an
        # added package cannot silently break their constraints.
        for dep, spec in sorted(
                manifest.get("dependencies", {}).items()):
            if dep in direct_constraints:
                continue
            if isinstance(spec, dict) and \
                    spec.get("path", "").startswith("vendor/"):
                requirements.append(
                    (dep, spec["version"], "nix.toml"))
                direct_constraints[dep] = spec["version"]
            elif isinstance(spec, dict) and "path" not in spec:
                requirements.append(
                    (dep, spec["version"], "nix.toml"))
                direct_constraints[dep] = spec["version"]
        require(requirements,
                "nothing to install: pass name[@constraint] or "
                "declare registry dependencies in nix.toml")
    allow_yanked = frozenset(
        (name, record["version"])
        for name, record in locked_records.items()
        if record.get("registry")) if args.locked else frozenset()
    resolved = resolve(requirements, index, allow_yanked)
    # Fetch + verify everything before touching the project.
    fetched = {}
    for name in sorted(resolved):
        version = resolved[name]
        meta = index[name]["versions"][version]
        if args.locked:
            pin = locked_records[name]["registry"]
            require(meta["sha256"] == pin["sha256"]
                    and meta.get("signature", pin["signature"])
                    == pin["signature"]
                    and meta.get("public_key", pin["public_key"])
                    == pin["public_key"],
                    f"{name} {version} does not match the "
                    f"nix.lock pin (registry substitution refused)")
        data = source.fetch(name, version, meta["sha256"])
        envelope = verify_envelope(data, meta["sha256"], name, version)
        require(envelope["public_key"] == meta.get("public_key")
                and envelope["signature"] == meta.get("signature"),
                f"{name} {version} metadata does not match the "
                f"signed envelope")
        fetched[name] = (envelope, meta)
        if meta.get("yanked"):
            print(f"warning: {name} {version} is yanked"
                  + (f" ({meta['yank_reason']})"
                     if meta.get("yank_reason") else "")
                  + "; installing only because nix.lock pins it",
                  file=sys.stderr)
    for name in sorted(fetched):
        envelope, meta = fetched[name]
        materialize(root, name, envelope, meta, resolved)
    # Root manifest: direct registry deps become vendored paths;
    # unrelated local path deps are preserved verbatim.
    direct = {}
    for dep, spec in manifest.get("dependencies", {}).items():
        if isinstance(spec, dict) and "path" in spec and \
                not spec["path"].startswith("vendor/"):
            direct[dep] = spec
    for name, constraint in direct_constraints.items():
        if name in resolved:
            direct[name] = {"path": f"vendor/{name}",
                            "version": constraint}
    write_manifest(root, manifest, direct)
    result = subprocess.run([str(ROOT / "nx"), "lock"], cwd=root,
                            capture_output=True, text=True)
    require(result.returncode == 0,
            "installed packages but `nx lock` failed:\n"
            + result.stdout + result.stderr)
    for name in sorted(resolved):
        print(f"installed {name} {resolved[name]} "
              f"-> vendor/{name}")
    print(result.stdout.strip())
    return 0


def cmd_serve(args):
    binary = ROOT / "nx-registry"
    require(binary.is_file(),
            "registry server not built: run `make nx-registry`")
    argv = [str(binary), "--host", args.host, "--port",
            str(args.port), "--data", args.data]
    os.execv(str(binary), argv)
    return 1


def add_source(parser, registry=True):
    if registry:
        parser.add_argument("--registry", default=None,
                            help="registry base URL (or "
                                 "NIX_REGISTRY_URL)")
    parser.add_argument("--mirror", default=None,
                        help="offline mirror directory")
    parser.add_argument("--proxy", default=None,
                        help="module proxy base URL (or NXPROXY "
                             "comma-separated fallback list)")
    parser.add_argument("--offline", action="store_true",
                        help="use only the local cache")
    parser.add_argument("--cache-dir", default=None)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="nx", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="action", required=True)

    cmd = commands.add_parser("keygen")
    cmd.add_argument("--out", required=True)
    cmd.set_defaults(run=cmd_keygen)

    cmd = commands.add_parser("register")
    cmd.add_argument("owner")
    cmd.add_argument("--registry", default=None)
    cmd.add_argument("--token-file", default=None)
    cmd.set_defaults(run=cmd_register)

    cmd = commands.add_parser("publish")
    cmd.add_argument("path", nargs="?", default=".")
    cmd.add_argument("--registry", default=None)
    cmd.add_argument("--token-file", default=None)
    cmd.add_argument("--key", default=None)
    cmd.set_defaults(run=cmd_publish)

    cmd = commands.add_parser("search")
    cmd.add_argument("query", nargs="?", default="")
    add_source(cmd)
    cmd.set_defaults(run=cmd_search)

    cmd = commands.add_parser("info")
    cmd.add_argument("name")
    add_source(cmd)
    cmd.set_defaults(run=cmd_info)

    for action, yanked in (("yank", True), ("unyank", False)):
        cmd = commands.add_parser(action)
        cmd.add_argument("name")
        cmd.add_argument("version")
        cmd.add_argument("--reason", default="")
        cmd.add_argument("--registry", default=None)
        cmd.add_argument("--token-file", default=None)
        cmd.set_defaults(
            run=lambda a, y=yanked: cmd_yank(a, y))

    cmd = commands.add_parser("install")
    cmd.add_argument("packages", nargs="*",
                     help="name[@constraint]")
    cmd.add_argument("--locked", action="store_true",
                     help="install exactly what nix.lock pins "
                          "(yanked pins warn but install)")
    add_source(cmd)
    cmd.set_defaults(run=cmd_install)

    cmd = commands.add_parser("registry-docs")
    cmd.add_argument("name")
    cmd.add_argument("--out", default=None)
    add_source(cmd)
    cmd.set_defaults(run=cmd_docs)

    cmd = commands.add_parser("mirror-export")
    cmd.add_argument("--out", required=True)
    cmd.add_argument("--registry", default=None)
    cmd.add_argument("--cache-dir", default=None)
    cmd.set_defaults(run=cmd_mirror_export)

    cmd = commands.add_parser("mirror-import")
    cmd.add_argument("mirror_dir")
    cmd.add_argument("--registry", default=None)
    cmd.add_argument("--token-file", default=None)
    cmd.set_defaults(run=cmd_mirror_import)

    cmd = commands.add_parser("registry-serve")
    cmd.add_argument("--host", default="127.0.0.1")
    cmd.add_argument("--port", type=int, default=8734)
    cmd.add_argument("--data", default="registry-data")
    cmd.set_defaults(run=cmd_serve)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, OSError, KeyError) as exc:
        print(f"nx: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
