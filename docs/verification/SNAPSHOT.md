# Nox 0.122.0 repaired development snapshot

**Original combined-source audit.** These notes describe the earlier source snapshot. See [the workflow](../../GITHUB.md) for the self-hosted prerelease process. GitHub private reporting could not be confirmed. Six historical reports are missing. The manifest lists their paths in `missing_reports`. The [publication checklist](../../PUBLISH-CHECKLIST.md) describes the remaining steps.

## Reproduced checks

The input archive SHA-256 is recorded in [PROVENANCE.json](../../PROVENANCE.json). The original manifest matched all 1,867 payload files. The repaired snapshot has a new manifest and detached checksum. These verify consistency only. The archive is unsigned.

Tests ran on Debian 13 x86-64 with GCC 14.2.0, Python 3.12.14 and LLVM 19.1.7. SQLite, bzip2 and XZ development headers were extracted locally from the matching Debian packages. See [build requirements](../../BUILDING.md).

| Command or suite | Observed outcome |
|---|---|
| make -j2 nxc-self std/host.o std/nx_host.o nx-tools | Clean build passed |
| make selfhost-check | Compiler rules, parser and lexer matched. Stage 2 and 3 objects were identical. Stage 3 sample passed. |
| python3 tests/item9_bounds.py | 51 passed |
| python3 tests/ci.py | 55 passed |
| python3 tests/release.py | 573 passed |
| make test, completed prerequisite suites | Projects 215, separate compilation 62, packages 98, native tools 76, ownership 998, Valen group 39, standard library 153 |
| python3 release.py | Refused public packaging as expected while N60 is pending |

The broader serial run stopped at tests/phase1_stabilization.py with 12 failures in scheduler progress and Argon2 checks. This environment lacked libargon2.so.1. Follow-up testing passed all 28 stabilization checks without skips after servicing overdue timers before dequeuing more local work, supplying libargon2 and testing loader failure in an isolated child. The async suite passed 46/46. The entire serial suite has not been rerun.

The serial test run used a separate working copy. These counts cover only completed suites. They do not establish a full gate pass. The original LLVM 17 results, formal proofs, benchmarks and campaigns were not reproduced.

## Regression checks

After a clean build, run the following commands.

```sh
make -n -o .nix-build-config nxc-self ir-object
make -n -o .nix-build-config -W bootstrap/tiny_backend.inc nxc-self ir-object
```

The first command reported both targets current. The second scheduled nxc, nxc-hybrid, nxc-self and ir-object. The release suite checks those four dependencies, excludes generated IR and temporary objects, checks links inside the ZIP and tests the reporting gate using simulated API responses.

## Package an offline snapshot

From a clean source tree run the following commands. Use the same backend state, gate description, timestamp and compression toolchain when comparing builds.

```sh
python3 release.py --snapshot --gates 'Focused checks only, see docs/verification/SNAPSHOT.md'
(cd dist && sha256sum -c Nox-0.122.0.zip.sha256)
```

Public packaging requires the reviewed reports, a gate reference, explicit confirmation in SECURITY.md and a successful live GitHub check. The snapshot option skips public checks and marks the manifest accordingly.
