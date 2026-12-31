# Self-hosted Nox on GitHub

Only this directory goes into Git. The C frontend is absent. The native bridge, runtime and shared LLVM adapter still require a C compiler. Linux x86-64 is the only supported runner for this workflow. The bootstrap executable is a self-hosted Nox driver. It becomes a publicly downloadable release asset if you publish the repository. It stays outside Git.

## First setup

Use Bash and a current GitHub CLI. Put the supplied nxc-linux-x86_64 in the parent directory. Review the binary provenance before trusting it. A checksum verifies file consistency only. To establish your own trust anchor, use a privately built self-hosted nxc-self from the audited source instead, rename it and update bootstrap.sha256 before committing. Keep private seed files and Git history elsewhere.

Run from the extracted nox-self-hosted folder. Choose your actual repository. The example creates a new private repository for review. The initial commit skips CI because its bootstrap asset does not exist yet.

~~~bash
set -euo pipefail
gh auth login
gh auth setup-git
repo="$(gh api user --jq .login)/Nox"
(cd .. && sha256sum -c nox-self-hosted/bootstrap.sha256)
git init -b main
git add .
git diff --cached --stat
git ls-files --error-unmatch bootstrap.sha256 .github/workflows/selfhost.yml
git commit -m 'Import Nox self-hosted sources [skip ci]'
gh repo create "$repo" --private --source=. --remote=origin --push
git tag bootstrap-0.122.0
git push origin bootstrap-0.122.0
gh release create bootstrap-0.122.0 ../nxc-linux-x86_64 bootstrap.sha256 \
  --verify-tag --prerelease --latest=false --title 'Nox bootstrap 0.122.0' \
  --notes 'Unsigned Linux x86-64 bootstrap driver. Requires LLVM 19.1. Development use only.'
gh workflow run selfhost.yml --ref main
gh run list --workflow selfhost.yml --limit 5
~~~

Watch the dispatch with `gh run watch RUN_ID --exit-status`. If GitHub has not indexed the workflow yet, retry dispatch after it appears in `gh workflow list`. Review the repository, release assets, security contact and Actions logs before making it public. Update repository-specific links if using a different owner. Protect main, release tags and changes to bootstrap.tag, bootstrap.sha256 and workflows.

## Local build without C frontend

Install GNU Make, GCC, binutils, Python 3 and LLVM 19.1 shared libraries. From the project root run the same script CI uses.

~~~bash
bash tools/bootstrap-ci.sh ../nxc-linux-x86_64
~~~

This runs make upgrade, compares the second and third compiler objects, executes a sample and runs bounds tests. It produces nxc-self locally and a stripped compiler plus checksums in dist. The ordinary make nxc-self path in the split-source documentation still expects the separate seed. Use this script instead.

## Subsequent release candidates

Update version constants, locks and notes first. Merge reviewed changes to main. Use a fresh release commit without a skip directive. Set the example version to match both nx and the built driver. Keep bootstrap.tag pinned to the previous working driver.

~~~bash
git switch main
git pull --ff-only
tag=v0.123.0
git tag -a "$tag" -m "Nox $tag"
git push origin "$tag"
gh run list --workflow selfhost.yml --event push --commit "$(git rev-parse "$tag^{commit}")"
~~~

Select the run for the tag, not a branch build at the same commit. Check the URL and workflow before downloading. In the same Bash session run the following with the actual run ID.

~~~bash
read -rp 'Tag run ID: ' run
gh run watch "$run" --exit-status
test "$(gh run view "$run" --json headSha --jq .headSha)" = "$(git rev-parse "$tag^{commit}")"
test "$(gh run view "$run" --json headBranch --jq .headBranch)" = "$tag"
out=$(mktemp -d)
gh run download "$run" -n nox-linux-x86_64 -D "$out"
(cd "$out" && sha256sum -c SHA256SUMS)
gh release create "$tag" "$out/nxc-linux-x86_64" "$out/SHA256SUMS" \
  --verify-tag --draft --prerelease --generate-notes
gh release view "$tag" --web
~~~

GitHub attaches tagged source automatically. This is a focused bootstrap test, independent of the original full release checks. Keep the draft unpublished until review and the outstanding checks in docs/verification/SNAPSHOT.md are resolved. To publish an approved prerelease use `gh release edit "$tag" --draft=false --prerelease`.

After publication, promote a compatible driver in a separate reviewed commit. Keep old assets available for older commits.

~~~bash
printf '%s\n' "$tag" > bootstrap.tag
cp "$out/SHA256SUMS" bootstrap.sha256
git add bootstrap.tag bootstrap.sha256
git commit -m "Pin bootstrap driver to $tag"
~~~

Run CI before merging. For incompatible syntax changes, release a compiler that accepts both forms before switching the compiler source to the new syntax.
