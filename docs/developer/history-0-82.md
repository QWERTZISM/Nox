# 0.82 — Package registry

State-of-the-art queue item: package registry, local proof only
(no public registry/domain; owner-to-fill).

- Server: pure Nox on std/web (`projects/registry-server/main.nx`,
  built by `make nx-registry` as a normal nx project). One
  worker, file state under `--data` (`index.json`, `tokens.json`
  with SHA-256 token hashes only, `packages/<name>/<version>.nxpkg`
  exact envelope bytes). Endpoints: register, publish, search,
  info, version, download, yank/unyank, index, generated HTML
  docs. Flat namespace ownership (first publisher owns the
  name), immutable versions, owner-only yank.
- Client: `tools/registry.py` dispatched from `nx`
  (publish/install/search/info/yank/unyank/register/keygen/
  mirror-export/mirror-import/registry-docs/registry-serve), so
  the launcher stays network-free for the offline gate.
  Ed25519 signing/verification is pure-Python RFC 8032,
  cross-checked against OpenSSL in `tests/registry.py`; the
  server stores but does not verify signatures, every
  install/cache/mirror read verifies SHA-256 + signature.
- Resolver: deterministic backtracking, highest-first, sorted
  names; `^ ~ >= <= =` comparator ranges; npm-style prerelease
  rule; conflicts name both constraints and requirers. Same
  grammar in client, `nx` launcher and `project_metadata.nx`.
- Lock integration: `vendor/<name>/.nx-registry.json` sidecar;
  format-2 lock gains `registry` pin (envelope sha256, signature,
  public key, yanked) emitted identically by native lockfile
  code, the Python fallback and `nx-native`. Yank policy: new
  resolves exclude yanked, lockfile installs warn and proceed.
- Cache is content-addressed (`sha256/<hash>.nxpkg`) with
  corruption rejection; mirror export/import/install work fully
  offline and preserve yank state; unverifiable versions are
  skipped on export with a warning, never mirrored.
- Manifest gains optional `description`; versions/constraints
  gain prereleases (build metadata rejected).
- Remainder: public registry/domain/TLS, account recovery,
  token revocation, advisory feed, multi-instance storage,
  native Windows/macOS server execution. See PACKAGES.md.
