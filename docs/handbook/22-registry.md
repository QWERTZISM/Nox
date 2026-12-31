# Package registry

## The problem
Path dependencies work on one machine, but sharing a library
means copying folders, losing versions, and trusting whatever
bytes arrive.

## Why this feature exists
The 0.82 registry publishes signed library packages to a local
server (pure Nox on std/web), resolves semver constraints
deterministically, verifies checksum and Ed25519 signature on
every install, vendors the result into `vendor/<name>/`, and
pins version, envelope hash, signature and public key in the
format-2 lockfile. Yanked versions disappear from new
resolutions but lockfile installs still work with a warning.
Mirrors and the content-addressed cache install fully offline.
There is no public registry or domain yet — this is a local
proof. Full protocol and security model: PACKAGES.md.

## What breaks without it
A substituted or tampered package would build silently, a bad
release could not be yanked, and two machines could resolve the
same constraints to different versions.

## Try it
```Nox
print("registry ready");
```
```output
registry ready
```

Publish and install against a loopback registry:

```text
make nx-registry
./nx-registry --port 8734 --data registry-data
nx register alice --registry http://127.0.0.1:8734 --token-file alice.token
nx keygen --out alice.key
nx publish ./math --registry http://127.0.0.1:8734 --token-file alice.token --key alice.key
nx install math@^1.0.0 --registry http://127.0.0.1:8734
nx run --locked
```

## Exercise
Print which constraint form selects prereleases.

<details><summary>Solution</summary>

```Nox
print("^2.0.0-beta.1 selects prereleases of 2.0.0");
```
```output
^2.0.0-beta.1 selects prereleases of 2.0.0
```
</details>

## Common mistake
Expecting `^1.0.0` to select `2.0.0-beta.1`, or installing a
yanked version fresh. Prereleases need a constraint naming a
prerelease with the same core; yanked versions only install
from an existing lockfile pin, with a warning.

```nix-bad
nx install math@=1.1.0 # after math 1.1.0 was yanked
```
Compiler says (exact wording may include file/line): `error: yanked versions cannot be newly resolved (shape)`

Next: see [handbook index](index.md).
