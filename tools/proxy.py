#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Module proxy protocol (0.98): Go GOPROXY parity in Nox shape.

Server (`nx proxy-serve --mirror DIR [--host H] [--port P]`):
serves a verified registry mirror (the `nx mirror-export` layout:
index.json + packages/<name>/<version>.nxpkg) over the Go-shaped
proxy protocol:

    GET /<name>/@v/list            versions, one per line
                                   (yanked versions excluded)
    GET /<name>/@v/<ver>.info      JSON {Version, Time, Yanked,
                                   Sha256, Signature, PublicKey,
                                   Description, Dependencies, Api}
    GET /<name>/@v/<ver>.mod       the package nix.toml text
    GET /<name>/@v/<ver>.zip       deterministic zip of the signed
                                   envelope files under
                                   <name>@<ver>/ (Go layout), with
                                   X-Nox-Sha256/-Signature/
                                   -Public-Key headers
    GET /<name>/@latest            .info JSON for the latest
                                   non-yanked version
    GET /sumdb/lookup/<name>@<ver> checksum lines (envelope and
                                   zip SHA-256), Go sumdb shape
    GET /healthz                   "ok"

Every envelope is checksum+signature verified before it is
served; an unverifiable version is never served (404 + warning
on stderr at load). Unknown name/version is 404, which is the
signal clients use to fall through to the next proxy.

Client (`nx proxy list|info|mod|download|latest NAME[@VER]`,
and `nx install --proxy URL` / NXPROXY env): NXPROXY is a
comma-separated fallback list like GOPROXY; `off` forbids proxy
use, `direct` is refused with a labelled error (no VCS fetching
exists). Downloads are verified end to end: the reconstructed
signed envelope must hash to the .info Sha256 and pass Ed25519
signature verification, or the download is rejected and nothing
is cached. Verified artifacts land in the proxy cache
(~/.cache/nix-proxy or --cache-dir / NIX_PROXY_CACHE) and are
reused offline; a corrupted cache entry is rejected, never
silently replaced.

Loopback in tests; no public proxy exists (domain owner-to-fill,
same as the registry). Plain HTTP is for loopback/private use;
use HTTPS URLs for anything else (urllib verifies certificates).
"""
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registry as reg  # noqa: E402

NAME_RE = reg.NAME_RE


def _zip_bytes(name, version, files):
    """Deterministic Go-layout module zip."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(files):
            info = zipfile.ZipInfo(f"{name}@{version}/{rel}",
                                   date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, files[rel])
    return buf.getvalue()


class Mirror:
    """Verified in-memory view of a mirror directory."""

    def __init__(self, root):
        self.root = Path(root)
        index_path = self.root / "index.json"
        reg.require(index_path.is_file(),
                    f"not a mirror directory: {root} "
                    f"(no index.json; see nx mirror-export)")
        index = json.loads(index_path.read_text())["packages"]
        self.packages = {}
        for name in sorted(index):
            versions = {}
            for version, meta in sorted(
                    index[name].get("versions", {}).items()):
                path = (self.root / "packages" / name
                        / f"{version}.nxpkg")
                try:
                    data = path.read_bytes()
                    envelope = reg.verify_envelope(
                        data, meta["sha256"], name, version)
                except (OSError, ValueError, KeyError) as exc:
                    print(f"warning: proxy will not serve "
                          f"{name} {version}: {exc}",
                          file=sys.stderr)
                    continue
                versions[version] = (meta, envelope, data)
            if versions:
                self.packages[name] = versions

    def info(self, name, version):
        meta, envelope, data = self.packages[name][version]
        return {
            "Version": version,
            "Time": meta.get("published_at", ""),
            "Yanked": bool(meta.get("yanked")),
            "Sha256": hashlib.sha256(data).hexdigest(),
            "Signature": envelope["signature"],
            "PublicKey": envelope["public_key"],
            "Description": envelope.get("description", ""),
            "Dependencies": envelope.get("dependencies", {}),
            "Api": envelope.get("api", []),
        }


def make_handler(mirror):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype="text/plain"):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, sort_keys=True) + "\n",
                       "application/json")

        def do_GET(self):
            path = urllib.parse.unquote(
                urllib.parse.urlparse(self.path).path)
            try:
                self._route(path)
            except (KeyError, ValueError):
                self._json(404, {"error": "not found"})

        def _route(self, path):
            if path == "/healthz":
                return self._send(200, "ok\n")
            m = re.fullmatch(r"/sumdb/lookup/([^/@]+)@([^/]+)",
                             path)
            if m:
                name, version = m.groups()
                meta, envelope, data = \
                    mirror.packages[name][version]
                blob = _zip_bytes(name, version,
                                  envelope["files"])
                return self._send(
                    200,
                    f"{name} {version} "
                    f"sha256:{hashlib.sha256(data).hexdigest()}\n"
                    f"{name} {version}/zip "
                    f"sha256:{hashlib.sha256(blob).hexdigest()}\n")
            m = re.fullmatch(r"/([^/]+)/@latest", path)
            if m:
                name = m.group(1)
                versions = {v: meta for v, (meta, _, _) in
                            mirror.packages[name].items()}
                latest = reg.latest_version(versions)
                if latest is None:
                    raise KeyError(name)
                return self._json(200, mirror.info(name, latest))
            m = re.fullmatch(r"/([^/]+)/@v/list", path)
            if m:
                name = m.group(1)
                live = [v for v, (meta, _, _) in
                        mirror.packages[name].items()
                        if not meta.get("yanked")]
                live.sort(key=reg.version_key)
                return self._send(200, "".join(v + "\n"
                                               for v in live))
            m = re.fullmatch(r"/([^/]+)/@v/([^/]+)\.(info|mod|zip)",
                             path)
            if m:
                name, version, kind = m.groups()
                meta, envelope, data = \
                    mirror.packages[name][version]
                if kind == "info":
                    return self._json(
                        200, mirror.info(name, version))
                if kind == "mod":
                    return self._send(
                        200, envelope["files"]["nix.toml"])
                blob = _zip_bytes(name, version,
                                  envelope["files"])
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(blob)))
                self.send_header(
                    "X-Nox-Sha256",
                    hashlib.sha256(data).hexdigest())
                self.send_header("X-Nox-Signature",
                                 envelope["signature"])
                self.send_header("X-Nox-Public-Key",
                                 envelope["public_key"])
                self.end_headers()
                self.wfile.write(blob)
                return
            self._json(404, {"error": "not found"})

    return Handler


def serve(mirror_dir, host, port):
    mirror = Mirror(mirror_dir)
    server = ThreadingHTTPServer((host, port),
                                 make_handler(mirror))
    print(f"proxy serving {len(mirror.packages)} package(s) "
          f"from {mirror_dir} on http://{host}:{port}",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


# ---------------------------------------------------------------- client
class ProxyError(ValueError):
    pass


def proxy_list(explicit=None):
    """NXPROXY fallback list; [] means no proxy configured."""
    raw = explicit or os.environ.get("NXPROXY", "")
    entries = [e.strip() for e in raw.split(",") if e.strip()]
    if entries == ["off"]:
        raise ProxyError("NXPROXY=off: module proxy use is "
                         "disabled")
    for entry in entries:
        if entry == "direct":
            raise ProxyError(
                "NXPROXY=direct is not supported: Nox has no "
                "VCS fetching; use a proxy URL or a mirror")
        if entry == "off":
            entries = entries[:entries.index(entry)]
            break
        if not entry.startswith(("http://", "https://")):
            raise ProxyError(f"invalid proxy URL {entry!r}")
    return entries


def _get(url):
    request = urllib.request.Request(
        url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            return exc.code, exc.headers, b""
        raise ProxyError(f"proxy GET {url} failed ({exc.code})")
    except urllib.error.URLError as exc:
        raise ProxyError(f"cannot reach proxy {url}: {exc}")


def fetch_path(proxies, path):
    """GET path from the first proxy that has it (404 falls
    through, Go GOPROXY semantics)."""
    if not proxies:
        raise ProxyError("no module proxy configured: pass "
                         "--proxy URL or set NXPROXY")
    for base in proxies:
        status, headers, data = _get(base.rstrip("/") + path)
        if status == 200:
            return headers, data
    raise ProxyError(f"not found on any proxy: {path}")


def list_versions(proxies, name):
    reg.require(NAME_RE.fullmatch(name),
                f"invalid package name {name!r}")
    _, data = fetch_path(proxies, f"/{name}/@v/list")
    return [line for line in data.decode().splitlines() if line]


def info(proxies, name, version=None):
    if version:
        reg.parse_version(version)
        path = f"/{name}/@v/{version}.info"
    else:
        path = f"/{name}/@latest"
    _, data = fetch_path(proxies, path)
    return json.loads(data)


def mod_text(proxies, name, version):
    _, data = fetch_path(proxies, f"/{name}/@v/{version}.mod")
    return data.decode()


def download(proxies, name, version, cache_dir=None):
    """Verified envelope bytes for name@version, via cache.

    The zip is unpacked, the signed envelope reconstructed and
    verified (SHA-256 against .info, Ed25519 signature) before
    anything is cached or returned."""
    cache = Path(cache_dir or os.environ.get("NIX_PROXY_CACHE")
                 or Path.home() / ".cache" / "nix-proxy")
    meta = info(proxies, name, version)
    expect_sha = meta["Sha256"]
    cached = cache / "sha256" / f"{expect_sha}.nxpkg"
    if cached.is_file():
        data = cached.read_bytes()
        reg.verify_envelope(data, expect_sha, name, version)
        return data, meta
    headers, blob = fetch_path(
        proxies, f"/{name}/@v/{version}.zip")
    if headers.get("X-Nox-Sha256") not in (None, expect_sha):
        raise ProxyError(f"{name} {version}: zip header sha256 "
                         f"disagrees with .info (proxy "
                         f"substitution refused)")
    files = {}
    prefix = f"{name}@{version}/"
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            for entry in zf.namelist():
                reg.require(entry.startswith(prefix)
                            and ".." not in Path(entry).parts,
                            f"unsafe zip entry {entry!r}")
                files[entry[len(prefix):]] = \
                    zf.read(entry).decode()
    except zipfile.BadZipFile as exc:
        raise ProxyError(f"{name} {version}: invalid module "
                         f"zip: {exc}")
    envelope = {
        "format": 1, "name": name, "version": version,
        "kind": "lib", "description": meta.get("Description", ""),
        "dependencies": meta.get("Dependencies", {}),
        "files": files, "api": meta.get("Api", []),
        "public_key": meta["PublicKey"],
        "signature": meta["Signature"],
    }
    data = reg.canonical(envelope)
    reg.verify_envelope(data, expect_sha, name, version)
    cached.parent.mkdir(parents=True, exist_ok=True)
    tmp = cached.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(cached)
    return data, meta


def index_from_proxy(proxies, names):
    """Registry-shaped index for `nx install --proxy`: versions
    and metadata for the named packages plus, transitively, the
    dependencies their .info records declare."""
    index = {}
    queue = list(names)
    while queue:
        name = queue.pop(0)
        if name in index:
            continue
        versions = {}
        for version in list_versions(proxies, name):
            meta = info(proxies, name, version)
            versions[version] = {
                "sha256": meta["Sha256"],
                "signature": meta["Signature"],
                "public_key": meta["PublicKey"],
                "description": meta.get("Description", ""),
                "dependencies": meta.get("Dependencies", {}),
                "yanked": bool(meta.get("Yanked")),
            }
            for dep in meta.get("Dependencies", {}):
                if dep not in index and dep not in queue:
                    queue.append(dep)
        index[name] = {"owner": "proxy", "versions": versions}
    return index


# ------------------------------------------------- registry Source hooks
def source_proxies(source):
    if source._proxies is None:
        source._proxies = proxy_list(source.proxy_arg)
    return source._proxies


def source_use_proxy(source):
    return bool(source.proxy_arg or os.environ.get("NXPROXY")) \
        and not source.mirror and not source.offline \
        and not source.registry


def source_index(source):
    names = getattr(source, "proxy_names", None)
    reg.require(names, "proxy index needs package names "
                "(install/search/info supply them)")
    return index_from_proxy(source_proxies(source), names)


def source_fetch(source, name, version, expect_sha, cached):
    data, _meta = download(source_proxies(source), name, version,
                           str(source.cache / "proxy"))
    reg.verify_envelope(data, expect_sha, name, version)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(data)
    return data


def install_names(args, manifest, root):
    names = [spec.rsplit("@", 1)[0] for spec in args.packages]
    names += [dep for dep, spec in
              manifest.get("dependencies", {}).items()
              if isinstance(spec, dict) and "path" not in spec]
    lock = root / "nix.lock"
    if args.locked and lock.is_file():
        try:
            locked = json.loads(lock.read_text())
            names += [n for n, r in
                      locked.get("packages", {}).items()
                      if r.get("registry")]
        except ValueError:
            pass
    return sorted(set(names))


# ------------------------------------------------------------------- cli
def main(argv):
    import argparse
    parser = argparse.ArgumentParser(prog="nx proxy")
    commands = parser.add_subparsers(dest="action", required=True)
    serve_cmd = commands.add_parser("proxy-serve")
    serve_cmd.add_argument("--mirror", required=True)
    serve_cmd.add_argument("--host", default="127.0.0.1")
    serve_cmd.add_argument("--port", type=int, default=8735)
    proxy_cmd = commands.add_parser("proxy")
    proxy_cmd.add_argument("verb", choices=("list", "info", "mod",
                                            "download", "latest"))
    proxy_cmd.add_argument("spec", help="name[@version]")
    proxy_cmd.add_argument("--proxy", default=None)
    proxy_cmd.add_argument("--cache-dir", default=None)
    proxy_cmd.add_argument("--out", default=None,
                           help="download: write envelope here")
    args = parser.parse_args(argv[1:])
    try:
        if args.action == "proxy-serve":
            return serve(args.mirror, args.host, args.port)
        proxies = proxy_list(args.proxy)
        name, _, version = args.spec.partition("@")
        if args.verb == "list":
            for found in list_versions(proxies, name):
                print(found)
        elif args.verb in ("info", "latest"):
            print(json.dumps(
                info(proxies, name, version or None),
                indent=2, sort_keys=True))
        elif args.verb == "mod":
            if not version:
                version = info(proxies, name)["Version"]
            sys.stdout.write(mod_text(proxies, name, version))
        elif args.verb == "download":
            if not version:
                version = info(proxies, name)["Version"]
            data, meta = download(proxies, name, version,
                                  args.cache_dir)
            if args.out:
                Path(args.out).write_bytes(data)
            print(f"downloaded {name} {version} "
                  f"sha256 {meta['Sha256']} "
                  f"(checksum+signature verified)")
        return 0
    except (ValueError, OSError, KeyError) as exc:
        print(f"nx: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
