# Tooling: fmt, vet, proxy, build tags, cross-compile

## The problem

Code that only its author can format, check, fetch dependencies
for, and build for one machine is a demo. A production language
needs the boring machinery: one canonical format, a static
checker for the mistakes the compiler cannot see, a dependency
protocol that works through mirrors and caches, per-platform
source selection, and a single command that builds every target.

## Why this feature exists

0.91–0.97 closed the Go backend surface and its verification;
0.98 closes the Go *tooling* surface around it. `nx fmt` gains
gofmt's flags (`-l`, `-d`, `-w`, stdin, `./...`) and depth
(import sorting, case dedent, comment alignment) with
idempotence proven over the whole shipped corpus. `nx vet`
adds fourteen narrow analyzers (printf verbs, div-by-zero,
defer-in-loop, lock copies, loop-variable capture, …).
Build constraints (`//nix:build linux && amd64`, filename
suffixes like `platform_windows_amd64.nx`) select files per
target and `--tags`. The module proxy protocol serves a
verified mirror over Go-shaped `@v/list`, `.info`, `.mod`,
`.zip`, `@latest` and sumdb endpoints, and `nx install` can
resolve through it with `NXPROXY` fallback semantics. Finally
`nx build --all-targets` cross-builds all seven targets
against the bundled libc stubs — zero SDK — with a hashed
manifest.

```Nox
function greet(name:string):string {
    return concat("hello ", name);
}
print(greet("tooling"));
```

```output
hello tooling
```

## What breaks without it

Without a canonical formatter every diff is noise. Without vet,
`printf("%d", name)` and `defer` inside a loop ship silently.
Without build constraints, platform code needs runtime branches
or forked trees. Without a proxy protocol, dependency fetching
is one registry or nothing — no mirrors, no offline cache, no
checksum database. Without one-command cross-compile, "supports
seven targets" means seven manual invocations nobody runs.

## Exercise

Run `nx fmt -l ./...` in a project, fix one file with
`nx fmt -w`, then write a `printf` with the wrong verb count
and watch `nx vet` catch it. Add a `platform_linux.nx` beside
a generic `platform.nx`, build with `nx build --all-targets`,
and read `build/dist/manifest.json` to see which files each
target excluded.

## Common mistake

Expecting `//nix:build` to work anywhere in the file. Like Go,
the constraint must sit in the leading comment block and be
followed by a blank line; a constraint after code is an ordinary
comment and selects nothing. The second classic is assuming
`NXPROXY=direct` fetches from version control — Nox has no VCS
fetching, so `direct` is a labelled error, not a fallback.
