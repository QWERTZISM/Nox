<!-- SPDX-License-Identifier: MIT -->
# Nox packages and registry (0.122.0)

Local proof only. There is **no public registry and no domain**
yet: the registry domain, hosting and security contact are
github.com/QWERTZISM/Nox. Everything below runs on loopback, from an offline
mirror directory, or from the local cache. Not stable/1.0.

## Model

A package is a `kind = "lib"` project: `nix.toml`
(name/version/kind, optional `description`, `compiler`
constraint, `targets`), `main.nx` (declaring a `namespace`) and
optional `src/**/*.nx`. Dependencies are declared with version
constraints; path dependencies keep working exactly as before
(0.56), and registry dependencies are materialized into
`vendor/<name>/` by `nx install`, after which the project is an
ordinary vendored/path project that builds fully offline.

The registry namespace is the package name (flat, crates.io
style): the first publisher of a name owns that namespace, and
publishes/yanks by anyone else are rejected (403). Published
versions are immutable (409 on re-publish).

## Commands

```text
make nx-registry                       # build the pure-Nox server
./nx-registry --port 8734 --data DIR   # or: nx registry-serve
nx register alice --registry URL --token-file alice.token
nx keygen --out alice.key
nx publish ./math --registry URL --token-file alice.token --key alice.key
nx search math --registry URL          # or --mirror DIR / --offline
nx info math --registry URL
nx install scale@^1.0.0 --registry URL # resolve, verify, vendor, lock
nx install --locked --offline          # exact lock pins, cache only
nx yank math 1.1.0 --reason "..." --registry URL --token-file alice.token
nx unyank math 1.1.0 --registry URL --token-file alice.token
nx registry-docs math --registry URL --out math.md
nx mirror-export --registry URL --out mirror/
nx install scale@^1.0.0 --mirror mirror/   # fully offline
nx mirror-import mirror/ --registry URL --token-file alice.token
```

`--registry` defaults to `$NIX_REGISTRY_URL`. Tokens come from
`$NIX_REGISTRY_TOKEN` or `--token-file`, never argv (argv leaks
through process listings). Signing keys come from `--key` or
`$NIX_REGISTRY_KEY`.

## Protocol

The server is pure Nox (`projects/registry-server/main.nx` on
`std/web`, one worker, state as files under `--data`:
`index.json`, `tokens.json`, `packages/<name>/<version>.nxpkg`).
The client is `tools/registry.py`, dispatched from `nx` like
`fmt`/`lint`, so the `nx` launcher itself stays network-free.

| Endpoint | Auth | Meaning |
|---|---|---|
| `GET /health` | – | liveness |
| `POST /api/v1/register` | – | create owner, return bearer token once |
| `POST /api/v1/packages` | bearer | publish signed envelope |
| `GET /api/v1/search?q=` | – | name/description search |
| `GET /api/v1/packages/:name` | – | package info, all versions |
| `GET /api/v1/packages/:name/:version` | – | version metadata |
| `GET /api/v1/packages/:name/:version/download` | – | envelope bytes (`X-Nox-Yanked`, `X-Nox-Sha256` headers) |
| `POST /api/v1/packages/:name/:version/yank` | owner | yank with optional reason |
| `POST /api/v1/packages/:name/:version/unyank` | owner | undo yank |
| `GET /api/v1/index` | – | full index (resolver/mirror) |
| `GET /docs/:name` | – | generated HTML package page |

Registration is open and unauthenticated by design in this local
proof (no email/identity proofing); that is one reason it must
not be exposed publicly as-is.

## Signed envelopes, checksums, lock pins

A published package is one canonical-JSON envelope (`format: 1`):
name, version, description, dependency constraints, source files,
extracted public API surface, Ed25519 public key and signature.
The signature (pure-Python RFC 8032 in the client, cross-checked
against OpenSSL in `tests/registry.py`) covers
`nix-registry-package-v1\n` + the canonical envelope without the
signature field. The envelope SHA-256 is its identity.

What this proves and does not prove:

- The **server does not verify signatures**. It enforces token
  auth, namespace ownership, immutability and envelope shape,
  and stores the exact bytes plus SHA-256.
- **Every install, mirror read and cache read verifies** the
  SHA-256 and the Ed25519 signature before materializing
  anything. A tampered package, mirror file or cache entry is
  rejected, never silently used or replaced.
- `nx install` writes `vendor/<name>/.nx-registry.json` and the
  format-2 `nix.lock` gains a `registry` record per package
  pinning envelope `sha256`, `signature`, `public_key` and
  `yanked`, beside the existing resolved `version`, content
  `sha256`, `origin` and `requires`. `nx lock --locked`,
  `nx-native lock --locked` and `nx install --locked` verify
  against those pins, so a compromised or substituted registry
  cannot change what a locked project builds. First install is
  trust-on-first-use for the publisher key: compare the
  `public_key` in `nx info` output out of band if that matters.
- Tokens are stored server-side only as SHA-256 hashes and are
  never logged (request logging is off; a test greps the data
  directory and the server log for the plaintext). A leaked
  token database does not leak usable tokens; a leaked token
  itself is a bearer credential for its owner's namespaces
  until the operator edits `tokens.json` (no revocation endpoint
  yet — remainder).
- Token lookup is a hash-table lookup on the SHA-256 digest,
  not a constant-time comparison; acceptable for the loopback
  proof, revisit before any public deployment.
- Transport is plain HTTP on loopback. There is no TLS
  termination in the server (std/web remainder: use a proxy);
  do not send tokens over an untrusted network.

## Resolver and semver

Versions are `X.Y.Z` with optional `-prerelease`; build metadata
(`+...`) is rejected. Constraints: `*`, exact, `^`, `~`, `>=`,
`<=`, `>`, `<`, `=`, and space-separated comparator ranges such
as `>=1.2.3 <2.0.0`. `^0.Y.Z` narrows to `<0.(Y+1).0` and
`^0.0.Z` is exact. Prerelease rule (npm-style): a prerelease
candidate matches only when some comparator names a prerelease
with the same `X.Y.Z` core, so `^1.0.0` never selects
`2.0.0-beta.1`, while `^2.0.0-beta.1` and `=2.0.0-beta.1` do;
`*` never selects a prerelease.

Resolution is deterministic backtracking: names in sorted order,
candidates highest-version-first, falling back when a transitive
constraint conflicts. A conflict diagnostic names every
constraint on the package and who required it, e.g.
`cannot resolve math: constraints ^2.0.0 (required by command
line), ^1.0.0 (required by scale 1.0.0) conflict with selected
math 2.0.0`. The same grammar and prerelease rule are implemented
in the client, the `nx` launcher and the native metadata tool
(`project_metadata.nx`), so manifest/lock validation agrees with
the resolver.

## Yank policy

Yanking marks a version bad (broken or vulnerable) without
deleting it:

- **New resolutions exclude yanked versions**, including exact
  `=X.Y.Z` installs; the diagnostic says the matching version is
  yanked.
- **Existing lockfiles keep working**: downloads stay available
  (labelled `X-Nox-Yanked: true`), `nx install --locked`
  installs the pin and prints
  `warning: <name> <version> is yanked; installing only because
  nix.lock pins it`, and `nx lock`/`build` warn about yanked
  pins via the sidecar. Reproducibility beats silent breakage;
  the warning is the label. A locked install after a yank also
  updates the `yanked` flag in the sidecar/lock record (the only
  lock change it makes; versions and hashes stay pinned).
- Only the namespace owner can yank/unyank. Unyank restores
  resolvability. Mirror export/import preserves yank state.
- There is no vulnerability database/advisory feed yet
  (remainder): yank reason is free text from the owner.

## Cache and offline mirror

Downloads go through a content-addressed cache
(`$NIX_REGISTRY_CACHE` or `~/.cache/nix-registry`, `--cache-dir`
to override): `sha256/<envelope-sha256>.nxpkg` plus the last
fetched `index.json`. Cache reads re-verify checksum and
signature; a corrupted entry is an error, not a silent refetch.
`nx install --offline` resolves and installs from cache only.

`nx mirror-export` writes a self-contained mirror directory
(`index.json`, `packages/<name>/<version>.nxpkg`,
`docs/<name>.md`, `MIRROR.json`), verifying every envelope;
versions that fail verification are skipped with a warning and
excluded from the mirror index, never mirrored. Installing from
`--mirror DIR` needs no network and no server.
`nx mirror-import` re-publishes a mirror into another registry
(signatures preserved; the target enforces namespace ownership;
yank state is restored).

## Module proxy (0.98)

`nx proxy-serve --mirror DIR` serves a verified mirror over
the Go-shaped module proxy protocol (`/<name>/@v/list`,
`.info`, `.mod`, `.zip`, `/<name>/@latest`,
`/sumdb/lookup/<name>@<ver>`); `nx proxy list|info|mod|
download|latest` is the client and `nx install --proxy URL`
(or `NXPROXY`, a comma-separated fallback list; `off` forbids,
`direct` is a labelled error — no VCS fetching) resolves and
installs through it with the same checksum+signature
verification and vendoring as a registry install. See
TOOLING.md. No public proxy exists (github.com/QWERTZISM/Nox, as above).

## Generated docs

`GET /docs/:name` (HTML) and `nx registry-docs` / mirror
`docs/<name>.md` (Markdown) are generated from registry metadata:
description, latest release, owner, SHA-256, public key, install
line, dependencies, extracted public API surface
(`public function`/`class`/`struct`/`enum` names from the
sources at publish time) and the version list with yank labels.

## Limits and remainder

- Local proof: no public registry, domain, hosting, TLS,
  account recovery, token revocation/rotation, rate limiting
  beyond std/web defaults, or advisory feed. Domain and
  security contact are github.com/QWERTZISM/Nox.
- Server is single-worker, one instance per data directory,
  state loaded/saved per request (no database, no replication).
  Native Windows/macOS execution of the registry server is
  unproven (Linux loopback is the executed platform; the seam
  labels in STDLIB.md/WEB.md apply).
- Only `kind = "lib"` packages publish; source files are
  `main.nx` + `src/**/*.nx` text (no binary assets, no build
  scripts — packages are pure source, compiled by the consumer).
- Description is printable ASCII without quotes (manifest
  grammar), at most 512 bytes.
- Proof: `tests/registry.py` in `make test` (loopback
  publish→install→build→run, negatives, yank, tamper, mirror,
  offline cache, OpenSSL Ed25519 cross-check).
