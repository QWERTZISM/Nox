# Packages

## The problem
Real programs are many modules with versions.

## Why this feature exists
nx packages pin dependencies with lockfiles and content hashes; vendored, offline.

## What breaks without it
Copying folders by hand loses versions and reproducibility.

![diagram](../assets/13-packages.svg)

## Try it
```Nox
print("package ready");
```
```output
package ready
```

## Exercise
Print the lockfile idea in one line.

<details><summary>Solution</summary>

```Nox
print("lock pins versions");
```
```output
lock pins versions
```
</details>

## Common mistake
Editing a locked dependency fails lock --locked verification.

```nix-bad
nx lock --locked # after tampering
```
Compiler says (exact wording may include file/line): `error: content hash mismatch (shape)`

Next: see [handbook index](index.md).
