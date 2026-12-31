# Build and release Nox

## Bootstrap on Linux x86-64

Install GNU Make, GCC, binutils, Python 3, GitHub CLI and the LLVM 19.1 shared library. From the repository root run

```bash
gh release download "$(cat bootstrap.tag)" -R QWERTZISM/Nox -p nxc-linux-x86_64
bash tools/bootstrap-ci.sh ./nxc-linux-x86_64
```

The script verifies the pinned SHA-256 before running the downloaded driver, builds three generations, compares stage 2 and 3 compiler objects, runs a sample and tests bounds. It creates nxc-self and dist/nxc-linux-x86_64. The private C frontend is unnecessary.

## Automated publication

Pull requests, main pushes and manual runs test the build without publishing. For a release, update the compiler version, nx, locks and notes together. Merge to main and wait for the self-host workflow to pass. Use the actual version in the following example.

```bash
git switch main
git pull --ff-only
tag=v0.123.0
git tag -a "$tag" -m "Nox $tag"
git push origin "$tag"
gh run list -w selfhost.yml
```

Pushing a matching vMAJOR.MINOR.PATCH tag publishes a public GitHub prerelease automatically after checks pass. Only the publish job has write permission. Protect v* tags and review workflow and bootstrap pin changes. Never reuse a published version. Check the result with `gh release view "$tag"`.

The Linux job cross-compiles Windows x64 with MinGW and macOS 13+ Intel and Apple Silicon with Clang and LLD. Each platform must check and compile a program, link and execute it, then render a headless Nui sample and verify pixel values. CI also checks a visible X11 window under Xvfb, Win32 painting and Cocoa drawing. This covers selected runtime checks only. The optional -kit.N tag suffix identifies packaging revisions of the same compiler version. Keep bootstrap.tag on a plain version or bootstrap tag. See [known limitations](docs/verification/SNAPSHOT.md).

## Downloads

```bash
gh release download v0.122.0-kit.2 -R QWERTZISM/Nox -D downloads
(cd downloads && sha256sum -c SHA256SUMS)
```

On macOS use `shasum -a 256 -c SHA256SUMS`. On Windows use PowerShell Get-FileHash with SHA256. Choose the matching nox-* archive for the full standard library, Nui and runtime. See [KIT.md](KIT.md) for native dependencies and a working example. The standalone nxc-linux-x86_64 is a bootstrap driver. Verify the signed build provenance for the downloaded archive with a recent GitHub CLI.

```bash
gh attestation verify downloads/nox-linux-x86_64.tar.gz -R QWERTZISM/Nox
```

GitHub attestations identify the build workflow. Windows Authenticode and Apple Developer ID signing and notarization are still outstanding.

## Promote a new bootstrap compiler

Keep bootstrap.tag pinned until the release is available. To adopt a new version, download and verify all assets, then update both pins on a reviewed branch.

```bash
printf '%s\\n' "$tag" > bootstrap.tag
grep '  nxc-linux-x86_64$' downloads/SHA256SUMS > bootstrap.sha256
(cd downloads && sha256sum -c ../bootstrap.sha256)
git add bootstrap.tag bootstrap.sha256
git commit -m "Pin bootstrap driver to $tag"
```

Keep previous release assets available for older commits.
